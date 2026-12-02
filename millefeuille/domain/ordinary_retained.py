"""Deny-only retention/custody checks; never renew or recapture old evidence."""

import ast
from contextlib import contextmanager
from contextvars import ContextVar
import copy
import hashlib
import os
from pathlib import Path
import re
import stat
import threading

from millefeuille.domain import standalone_writeback as n

FIELDS = ("dev", "ino", "mode", "uid", "gid", "nlink", "size", "mtime_ns", "ctime_ns")


def canonical_custody(value):
    """Lossless signed decimal strings, including nanoseconds beyond JS Number."""
    n.require(set(value) == set(FIELDS))
    result = {}
    for field, item in value.items():
        n.require(type(item) is int or (type(item) is str and str(int(item)) == item))
        result[field] = str(item)
    return result


def attributes(s):
    return canonical_custody({field: getattr(s, "st_" + field) for field in FIELDS})


class Custody(dict):
    """One invocation's committed refs; shared with its actual producer writes."""

    def __init__(self):
        super().__init__()
        self.lock = threading.RLock()
        self.initializing = set()
        self.failed = set()
        self.retired = set()
        self.frozen = set()
        self.taxonomy = []
        self.parallel = False
        self.retirements = {}
        self.retirement_intents = {}
        self.producers = {}
        self.metadata_pending = {}
        self.metadata_committed = {}
        self.inert_metadata = {}  # denial-only cold append, NEVER COMMITTED authority
        self.metadata_used = set()
        self.completed_anchors = {}
        self.readmissions = {}
        self.admission_bootstraps = {}

    def enable_parallel(self):
        """Use stable-snapshot validation; this switch grants no effect authority."""
        with self.lock:
            n.require(not self.failed and not self.initializing)
            self.parallel = True

    def wire_refs(self, value, entered, key):
        if self.parallel:
            n.require(not native_metadata_active())
            n.require(key in entered and key not in self.metadata_pending)
            if key in self.retired:
                _final_only_access(value, self, key)
            elif key in self.frozen:
                _readmission_access(self, key)
            for _ in range(8):
                stamp = validate(value, self, key, entered)
                with self.lock:
                    if stamp != _custody_stamp(self):
                        continue
                    n.require(not self.failed and key not in self.metadata_pending)
                    return copy.deepcopy(
                        [
                            *self.get(key, {}).values(),
                            *self.metadata_committed.get(key, {}).values(),
                            *self.taxonomy,
                        ]
                    )
            # One complete local validation while native custody commits are
            # excluded closes the validate->wire projection race. This is NOT
            # a provider/stage retry or a serialized scientific pipeline.
            with self.lock:
                n.require(not self.failed and key not in self.metadata_pending)
                _validate_parallel(value, self, key, entered)
                return copy.deepcopy(
                    [
                        *self.get(key, {}).values(),
                        *self.metadata_committed.get(key, {}).values(),
                        *self.taxonomy,
                    ]
                )
        with self.lock:
            n.require(key not in self.retired and key not in self.frozen)
            validate(value, self, key, entered)
            return [*self.get(key, {}).values(), *self.taxonomy]


def directory_ref(path):
    path = n.safe_path(path)
    s = path.lstat()
    n.require(path.is_dir() and not path.is_symlink())
    return {
        "path": str(path),
        "kind": "directory",
        "dev": str(s.st_dev),
        "ino": str(s.st_ino),
        "custody": {
            field: str(getattr(s, "st_" + field))
            for field in ("dev", "ino", "mode", "uid", "gid")
        },
    }


def ref(path, pdf_identity=None):
    path = n.safe_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NOATIME", 0))
    try:
        before = os.fstat(fd)
        n.require(
            stat.S_ISREG(before.st_mode)
            and before.st_nlink == 1
            and before.st_uid == os.getuid()
        )
        md5 = hashlib.md5(usedforsecurity=False) if pdf_identity is not None else None
        if md5 is None:
            from millefeuille.domain.evidence_reads import sha256

            with os.fdopen(fd, "rb", closefd=False) as stream:
                digest = sha256(stream, before)
        else:
            hasher = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                raw = os.read(fd, min(65536, remaining))
                n.require(raw)
                hasher.update(raw)
                md5.update(raw)
                remaining -= len(raw)
            digest = hasher.hexdigest()
        n.require(
            attributes(before) == attributes(os.fstat(fd)) == attributes(path.lstat())
        )
        if md5 is not None:
            n.require(before.st_size == pdf_identity["expected_pdf_size"])
            n.require(md5.hexdigest() == pdf_identity["expected_pdf_md5"])
        return {
            "path": str(path),
            "sha256": digest,
            "dev": str(before.st_dev),
            "ino": str(before.st_ino),
            "custody": attributes(before),
        }
    finally:
        os.close(fd)


def pin(value):
    if value.get("kind") == "retired-native-pdf":
        _pin_native_retired(value)
        return
    if value.get("kind") == "retired-pdf":
        from millefeuille.domain.standalone_retention import (
            _pdf_paths,
            validate_completed_retention,
        )

        original = value["original"]
        n.require("kind" not in original)
        n.require(
            {
                k: v
                for k, v in value.items()
                if k not in ("kind", "original", "run_dir", "retirement_refs")
            }
            == original
        )
        run = n.safe_path(value["run_dir"])
        paths = {str(path) for path in _pdf_paths(run)}
        n.require(len(paths) == 2 and value["path"] in paths)
        receipts = value["retirement_refs"]
        n.require(
            [record["path"] for record in receipts]
            == [
                str(run / name)
                for name in ("07-retention-intent.json", "08-retention-completed.json")
            ]
        )
        for receipt in receipts:
            pin(receipt)
        binding = validate_completed_retention(run)
        n.require(binding["run_dir"] == str(run))
        n.require(binding["source"]["sha256"] == original["sha256"])
        n.require(original["custody"]["nlink"] == "1")
        n.require(original["custody"]["size"] == str(binding["source"]["byte_size"]))
        intent = n.load(run / "07-retention-intent.json")
        n.require(set(intent["files"]) == paths)
        expected = intent["files"][original["path"]]
        n.require(set(expected) == {"dev", "ino", "size", "mtime_ns", "ctime_ns"})
        n.require(
            all(
                str(item) == original["custody"][field]
                for field, item in expected.items()
            )
        )
        n.require(
            not os.path.lexists(value["path"])
            and all(not os.path.lexists(path) for path in paths)
        )
        return
    actual = (
        directory_ref(value["path"])
        if value.get("kind") == "directory"
        else ref(value["path"])
    )
    n.require(actual == value)


def bounded(path, budget=None):
    budget = [0] if budget is None else budget
    n.require(not path.is_symlink())
    if not path.exists():
        return
    from millefeuille.domain.ordinary_continue import _native_entries

    for name, _ in _native_entries(path):
        budget[0] += 1
        yield path / name


def retained_directory(path, custody, *, mutable):
    """Normalize ORIGINAL pinned values; never replace them with a fresh stat."""
    path = n.safe_path(path)
    expected = canonical_custody(custody)
    current = path.lstat()
    n.require(path.is_dir() and not path.is_symlink())
    n.require(
        all(
            str(getattr(current, "st_" + field)) == expected[field]
            for field in ("dev", "ino", "mode", "uid", "gid")
        )
    )
    return {
        "path": str(path),
        "dev": expected["dev"],
        "ino": expected["ino"],
        "mode": expected["mode"],
        "uid": expected["uid"],
        "immutable_custody": None if mutable else expected,
    }


def pin_directory(expected):
    path = n.safe_path(expected["path"])
    s = path.lstat()
    n.require(path.is_dir() and not path.is_symlink())
    n.require(str(s.st_dev) == expected["dev"] and str(s.st_ino) == expected["ino"])
    n.require(str(s.st_mode) == expected["mode"] and str(s.st_uid) == expected["uid"])
    if expected["immutable_custody"] is not None:
        n.require(
            all(
                str(getattr(s, "st_" + field)) == item
                for field, item in expected["immutable_custody"].items()
            )
        )


def capture(scope, config, rows, events):
    pins, dirs = [], []
    roots = set(scope["roots"])
    stores = tuple(Path(path) for path in scope["taxonomy_stores"])
    for record in scope["records"]:
        path = n.safe_path(record["path"])
        if record["kind"] == "directory":
            mutable = str(path) in roots or any(
                path == store or store in path.parents for store in stores
            )
            dirs.append(retained_directory(path, record["custody"], mutable=mutable))
        else:
            actual = ref(path)
            n.require(actual["sha256"] == record["sha256"])
            n.require(actual["custody"] == canonical_custody(record["custody"]))
            n.require(
                actual["dev"] == str(record["custody"]["dev"])
                and actual["ino"] == str(record["custody"]["ino"])
            )
            pins.append(actual)
    return {
        "schema": "millefeuille-retained-deny-snapshot/v1",
        "scope_sha256": scope["scope_sha256"],
        "pins": pins,
        "dirs": dirs,
        "roots": scope["roots"],
        "stores": scope["taxonomy_stores"],
        "config": config,
        "rows": rows,
        "events": str(events),
    }


def validate(value, custody, current_key=None, entered=None):
    # Legacy producers retain their original locking. New item producers use
    # stable committed snapshots: expensive hashes never hold the global lock.
    if custody.parallel:
        return _validate_parallel(value, custody, current_key, entered)
    with custody.lock:
        n.require(not custody.failed and not custody.initializing)
        _validate(value, custody, current_key, entered)


def _validate(value, custody, current_key, entered):
    budget = [0]
    config = value["config"]
    keys = {row["item_key"] for row in value["rows"]}
    if "not_started" in value:
        pin(value["not_started"])
    if "continuation_record" in value:
        pin(value["continuation_record"])
    pointer_successors = taxonomy_successors(value, custody)
    for history in value.get("continuation_history", ()):
        pin(pointer_successors.get(n.digest(history), history))
    from millefeuille.domain.native_campaign_checkpoint import reconciled_stops

    reconciled_holds = (*value.get("reconciled_holds", ()), *reconciled_stops(value))
    for held in reconciled_holds:
        pin(held)
    if "native_final_failure" in value:
        from millefeuille.domain.ordinary_continue import _pin_native_final_failure

        failure = value["native_final_failure"]
        n.require(failure["marker"] in value["reconciled_holds"])
        n.require(failure["result"] in value["continuation_history"])
        _pin_native_final_failure(failure)
    reconciled = {record["path"]: record for record in reconciled_holds}
    for expected in value["pins"]:
        pin(pointer_successors.get(n.digest(expected), expected))
    for expected in value["dirs"]:
        pin_directory(expected)
    # Only bounded negative discovery. We never replace the original census.
    for root in value["roots"]:
        for path in bounded(Path(root), budget):
            if path.name.startswith(("HELD-", "FINAL-HELD-", "UNRESOLVED-")):
                if str(path) in reconciled:
                    pin(reconciled[str(path)])
                    continue
                marker = n.load(n.safe_path(path))
                n.require(
                    marker.get("item_key") is not None
                    or str(path) in {pin["path"] for pin in value["pins"]}
                )
                n.require(marker.get("item_key") not in keys)
                n.require(not any(key in path.name for key in keys))
    original = {entry["path"] for entry in value["pins"]}
    library = config["library_id"]
    for store in value["stores"]:
        namespace = Path(store) / "paper-lifecycle-ownership"
        for path in bounded(namespace, budget):
            if not path.name.startswith(library + "-"):
                continue
            key = path.name[len(library) + 1 :].split(".")[0]
            if key not in keys:
                # Preserve successors of every original custody record as well.
                if path.name.endswith(".successors"):
                    for successor in bounded(path, budget):
                        n.require(str(successor) in original)
                continue
            if path.name.endswith(".successors"):
                # Only the closed-native campaign birth may add an immutable
                # successor. Passive UNKNOWN keys never enter this allowlist.
                n.require(str(path) in value.get("campaign_successor_dirs", ()))
                n.require(
                    value["campaign_prior"]["dispositions"][key]["kind"]
                    in (
                        "initial-admission",
                        "qualified-science",
                        "known-partial-source",
                    )
                )
                for successor in bounded(path, budget):
                    native = value.get("campaign_successor_refs", {}).get(
                        str(successor)
                    )
                    n.require(native is not None)
                    pin(native)
            else:
                n.require(
                    str(path)
                    == str(
                        Path(config["taxonomy_store"])
                        / "paper-lifecycle-ownership"
                        / (library + "-" + key + ".json")
                    )
                )
    for records in custody.metadata_committed.values():
        for record in records.values():
            pin(record)
    for pending in custody.metadata_pending.values():
        _check_metadata_progress(pending)
    for row in value["rows"]:
        key = row["item_key"]
        if key in value.get("campaign_passive", ()):
            # Already protected by the full immutable original census above;
            # no worker/effect capability is ever issued for a passive row.
            continue
        if key in custody.inert_metadata:
            if (
                custody.inert_metadata[key]["checkpoint"]["mode"]
                == "sealed-science-resume"
            ):
                from millefeuille.domain.ordinary_seeded_prefix_resume import (
                    validate_inert_science_metadata,
                )

                validate_inert_science_metadata(value, custody, key)
            else:
                from millefeuille.domain.retained_native_metadata import (
                    validate_inert_metadata,
                )

                validate_inert_metadata(value, custody, key)
            continue
        if key in custody.completed_anchors:
            adopted = _historical_adoption(value, custody, key)
            n.require(adopted["final_checkpoint"] == custody.completed_anchors[key])
            n.require(key in custody.retired)
            continue
        if (
            key in custody.readmissions
            or key in custody.admission_bootstraps
            or (
                key in custody.metadata_pending
                and custody.metadata_pending[key]["facts"]["kind"] == "admission"
            )
        ):
            adopted = _historical_adoption(value, custody, key)
            item = adopted["passive_checkpoint"]["item"]
            n.require(
                item["status"] == "ineligible-before-provider"
                and item.get("outcome") != "UNKNOWN"
            )
            continue
        paper = Path(config["output_dir"]) / ("user-" + library + "-" + key)
        # The exact authenticated initial producer is registered atomically
        # with its new per-item custody BEFORE native mkdir. Recognize it
        # before the ordinary absent-paper rule, never any unrelated key.
        if str(paper) in custody.producers.get(key, {}):
            n.require(entered is not None and key in entered and key in custody)
            _pin_initializing_paper(value, custody, row, paper)
            continue
        if not paper.exists():
            n.require(not paper.is_symlink())
            n.require(key not in custody)
            continue
        n.require(paper.is_dir() and not paper.is_symlink())
        n.require(entered is not None and key in entered)
        started = Path(value["events"]) / (key + "-start.json")
        previous = value.get("reservation_continuations", {}).get(key)
        if previous is not None and not os.path.lexists(started):
            pin(previous["previous_start"])
            pin(previous["previous_end"])
            actor = n.load(previous["previous_start"]["path"])
        else:
            actor = n.load(started)
            if previous is not None and "final_checkpoint" in previous:
                from millefeuille.domain.postrun_reuse import _ref

                n.require(actor["phase"] == "final-only")
                n.require(actor["science_reused"] is True)
                n.require(actor["checkpoint"] == previous["final_checkpoint"])
                n.require(
                    actor["science_receipt"]
                    == previous["final_checkpoint"]["science_receipt"]
                )
                n.require(
                    actor["continuation_record"]
                    == _ref(value["continuation_record"]["path"])
                )
        n.require(actor["item_key"] == key and actor["library_id"] == library)
        n.require(
            actor["intent"] == config["invocation_intent"]
            and actor["selection"] == config["selection_ref"]
        )
        adopted = value.get("reservation_continuations", {}).get(key)
        if adopted is not None and "passive_checkpoint" in adopted:
            from millefeuille.domain.ordinary_mixed_resume import validate_passive

            n.require(key in custody.frozen)
            n.require(not os.path.lexists(started))
            validate_passive(adopted, row, config, custody.get(key, {}))
            continue
        previous = custody.get(key, {})
        if adopted is not None and "final_checkpoint" in adopted:
            from millefeuille.domain.standalone_retention import _pdf_paths

            pdfs = {str(path) for path in _pdf_paths(Path(adopted["run"]))}
            for path, original_ref in adopted["files"].items():
                committed = previous.get(path)
                n.require(committed is not None)
                if committed != original_ref:
                    n.require(path in pdfs)
                    n.require(
                        committed["kind"]
                        in {"retired-pdf", "retired-native-pdf", "retiring-pdf"}
                    )
                    n.require(committed["original"] == original_ref)
                    n.require(committed["run_dir"] == adopted["run"])
                _pin_owned(custody, key, committed)
        for expected in previous.values():
            _pin_owned(custody, key, expected)
        # There is no adoption based on existence. Creation/publication holds
        # the shared lock through close/fsync AND owner registration.
        n.require(str(paper / "reservation.json") in previous)
        reservation = n.load(paper / "reservation.json")
        if row.get("source_kind") == "multi":
            from millefeuille.domain.native_multi_custody import validate_item

            validate_item(value, custody, row, paper, previous)
            continue
        identity = row["identity"]
        expected = {
            "library_type": "user",
            "library_id": library,
            "item_key": key,
            "attachment_key": identity["attachment_key"],
            "item_version": identity["expected_item_version"],
            "attachment_version": identity["expected_attachment_version"],
            "tag": config["tag"],
            "max_items": 1,
            "zotero_writeback": "none",
        }
        n.require(all(reservation[name] == item for name, item in expected.items()))
        run = paper / "runs" / reservation["run_id"]
        n.require(
            run.parent == paper / "runs" and run.is_dir() and not run.is_symlink()
        )
        n.require([path.name for path in bounded(run.parent, budget)] == [run.name])
        selected = run / "00-selected.json"
        n.require(str(selected) in previous)
        observed = n.load(selected)
        # Fresh normal intake can have newer global pagination/header metadata
        # after this invocation's own earlier publications. Per-item custody may
        # NOT change: preserve actual selected parent/PDF/complete child data.
        for role in ("item", "attachment"):
            n.require(observed[role]["key"] == row["selected"][role]["key"])
            n.require(observed[role]["data"] == row["selected"][role]["data"])
        from millefeuille.domain.tag_selection import (
            children_records,
            ordinary_bindings,
        )

        if config.get("selection_mode") == "explicit-scope":
            from millefeuille.domain.full_scope_selection import (
                explicit_single_bindings,
            )

            n.require(config["tag"] is None)
            explicit_single_bindings(observed, library_id=library)
            explicit_single_bindings(row["selected"], library_id=library)
        else:
            ordinary_bindings(observed, tag=config["tag"], library_id=library)
            ordinary_bindings(row["selected"], tag=config["tag"], library_id=library)
        n.require(
            {child["key"]: child["data"] for child in children_records(observed)}
            == {
                child["key"]: child["data"]
                for child in children_records(row["selected"])
            }
        )
        manifest = paper / "manifest.json"
        pdf = paper / "source.pdf"
        # Unregistered tracked paths are external/failed writes, not a reason
        # to freshly pin a foreign worker's possible partial publication.
        for path in (manifest, pdf):
            committed = previous.get(str(path))
            retired = committed is not None and committed.get("kind") in {
                "retired-pdf",
                "retired-native-pdf",
            }
            if str(path) in custody.producers.get(key, {}):
                _pin_producer(value, custody, key, path)
            elif committed is not None and committed.get("kind") == "retiring-pdf":
                _pin_owned(custody, key, committed)
            else:
                n.require(path.exists() == (committed is not None and not retired))
        if str(manifest) in previous:
            source = n.load(manifest)
            n.require(all(source[name] == item for name, item in reservation.items()))
            if (run / "native-science-import.json").exists():
                from millefeuille.domain.native_science_import import prior

                descriptor, _ = prior(run)
            else:
                descriptor = None
            if descriptor is not None and descriptor["imported_retired_source"]:
                n.require(str(pdf) not in previous and not pdf.exists())
            else:
                n.require(str(pdf) in previous)
                n.require(source["source"]["sha256"] == previous[str(pdf)]["sha256"])
            n.require(source["source"]["byte_size"] == identity["expected_pdf_size"])


@contextmanager
def _publishing_legacy(value, custody, entered, key, path, *, taxonomy=None):
    """Actual owner's producer checkpoint, not prospective dispatch authority.

    The lock spans creation/write, flush, fsync, close and registration. On any
    incomplete publication, all subsequent prospective callbacks deny. Cleanup
    and terminal commitments can settle after expiry; dispatch still admits.
    """
    n.require(key not in custody.frozen)
    if taxonomy is not None:
        with installing_taxonomy(value, custody, entered, key, path, taxonomy):
            yield
        return
    config = value["config"]
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    path = n.safe_path(path)
    selected = path.name == "00-selected.json" and path.parent.parent == paper / "runs"
    checkpoint = value.get("reservation_continuations", {}).get(key)
    exact_metadata = False
    if (
        checkpoint is not None
        and checkpoint.get("checkpoint") == "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED"
    ):
        request = Path(checkpoint["summary_request"]["path"])
        exact_metadata = path == Path(str(request) + ".native-pre-dispatch.json") or (
            path.parent == Path(str(request) + ".admission")
            and path.name in {"000002.json", "000003.json"}
        )
    retirement_metadata = (
        checkpoint is not None
        and checkpoint.get("final_checkpoint", {}).get("mode")
        == "publication-complete-retirement-pending"
        and path == Path(checkpoint["run"]) / "deferred-retirement-execution.json"
    )
    if (
        path
        not in (
            paper,
            paper / "reservation.json",
            paper / "manifest.json",
            paper / "source.pdf",
        )
        and not selected
        and not exact_metadata
        and not retirement_metadata
    ):
        yield
        return
    with custody.lock:
        n.require(key in entered and key not in custody.failed)
        initialization = path == paper
        if initialization:
            n.require(
                key not in custody and not paper.exists() and not paper.is_symlink()
            )
            custody.initializing.add(key)
        else:
            n.require(key in custody.initializing or key in custody)
            n.require(str(path) not in custody.get(key, {}))
        try:
            yield
            refs = custody.setdefault(key, {})
            if initialization:
                reservation = n.load(paper / "reservation.json")
                run = paper / "runs" / reservation["run_id"]
                for directory in (paper, paper / "runs", run):
                    refs[str(directory)] = directory_ref(directory)
                started = Path(value["events"]) / (key + "-start.json")
                refs[str(started)] = ref(started)
                custody.initializing.remove(key)
            else:
                if retirement_metadata:
                    from millefeuille.domain.deferred_final import completion_chain

                    current = completion_chain(
                        checkpoint["final_checkpoint"]["science_receipt"]["path"],
                        writeback=True,
                        max_revision_rounds=1,
                    )
                    expected = current["retirement_execution"]
                    n.require(expected["path"] == str(path))
                    n.require(expected["sha256"] == ref(path)["sha256"])
                identity = next(
                    row["identity"] for row in value["rows"] if row["item_key"] == key
                )
                refs[str(path)] = ref(
                    path, identity if path == paper / "source.pdf" else None
                )
            if key not in custody.initializing:
                validate(value, custody, key, entered)
        except BaseException:
            custody.failed.add(key)
            raise
        finally:
            if initialization:
                custody.initializing.discard(key)


@contextmanager
def _retiring_legacy(value, custody, entered, key, run):
    """Exact current owner07/08 successor; foreign/history custody never dropped."""
    from millefeuille.domain.standalone_retention import (
        _pdf_paths,
        validate_completed_retention,
    )

    n.require(key not in custody.frozen)
    run = n.safe_path(run)
    config = value["config"]
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    with custody.lock:
        validate(value, custody, key, entered)
        n.require(key in entered and key not in custody.retired)
        n.require(config["keep_pdf"] is False)
        reservation = n.load(paper / "reservation.json")
        n.require(run == paper / "runs" / reservation["run_id"])
        n.require(n.load(run / "00-selected.json")["item"]["key"] == key)
        for name in ("07-retention-intent.json", "08-retention-completed.json"):
            path = run / name
            n.require(not path.exists() and not path.is_symlink())
        originals = {str(path): ref(path) for path in _pdf_paths(run)}
        n.require(len(originals) == 2)
        n.require(
            originals[str(paper / "source.pdf")]
            == custody[key][str(paper / "source.pdf")]
        )
        checkpoint = (
            value.get("reservation_continuations", {})
            .get(key, {})
            .get("final_checkpoint")
        )
        if checkpoint is not None:
            from millefeuille.domain.clean_retention import _verification_refs
            from millefeuille.domain.deferred_final import completion_chain

            canonical = completion_chain(
                checkpoint["science_receipt"]["path"],
                writeback=config["writeback"],
                max_revision_rounds=config["max_revision_rounds"],
            )
            n.require(canonical["binding"]["item_key"] == key)
            n.require(canonical["execution_authority"] is False)
            # Only independently computed canonical refs/admission receipts may
            # extend dynamic custody. Do not trust a crawl of new paper files.
            for path, digest in _verification_refs(canonical).items():
                absolute = n.safe_path(path)
                if not absolute.is_relative_to(paper):
                    continue
                if path in custody[key]:
                    n.require(custody[key][path]["sha256"] == digest)
                    pin(custody[key][path])
                else:
                    record = ref(absolute)
                    n.require(record["sha256"] == digest)
                    custody[key][path] = record
            validate(value, custody, key, entered)
        try:
            yield
            binding = validate_completed_retention(run)
            n.require(
                binding["item_key"] == key
                and str(binding["library_id"]) == config["library_id"]
            )
            n.require(binding["run_dir"] == str(run))
            intent = n.load(run / "07-retention-intent.json")
            n.require(
                type(intent["successor_witness_sha256"]) is str
                and len(intent["successor_witness_sha256"]) == 64
            )
            receipts = [
                ref(run / name)
                for name in ("07-retention-intent.json", "08-retention-completed.json")
            ]
            successors = {}
            for path, original in originals.items():
                expected = intent["files"][path]
                n.require(
                    set(expected) == {"dev", "ino", "size", "mtime_ns", "ctime_ns"}
                )
                n.require(
                    original["sha256"] == binding["source"]["sha256"]
                    and original["custody"]["nlink"] == "1"
                    and original["custody"]["size"]
                    == str(binding["source"]["byte_size"])
                )
                n.require(
                    all(
                        str(expected[field]) == original["custody"][field]
                        for field in (
                            "dev",
                            "ino",
                            "size",
                            "mtime_ns",
                            "ctime_ns",
                        )
                    )
                )
                successors[path] = {
                    **original,
                    "kind": "retired-pdf",
                    "original": original,
                    "run_dir": str(run),
                    "retirement_refs": receipts,
                }
            # Atomic, lock-held successor; BOTH original records remain embedded.
            custody[key].update(successors)
            custody.retired.add(key)
            validate(value, custody, key, entered)
        except BaseException:
            custody.failed.add(key)
            raise


def taxonomy_successors(value, custody):
    """Only actual lock-held producer commitments can succeed an original pin."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.postrun_reuse import _ref, read_role

    result = {}
    records = {}
    for reference in custody.taxonomy:
        pin(reference)
        proof = read_role(reference)
        n.require(
            proof["schema"]
            in {
                "millefeuille-native-taxonomy-cas-custody/v1",
                "millefeuille-native-taxonomy-epoch-cas-custody/v1",
            }
        )
        n.require(
            proof["guard"] == _ref(Path(value["events"]).parent / "retained-guard.json")
        )
        n.require(proof["execution_source_pins"] == source_pins())
        n.require(proof["intent"] == value["config"]["invocation_intent"])
        n.require(proof["selection"] == value["config"]["selection_ref"])
        key = proof["item_key"]
        n.require(key in {row["item_key"] for row in value["rows"]})
        fence = Path(value["config"]["taxonomy_store"]) / "paper-lifecycle-ownership"
        run = n.safe_path(proof["run_dir"])
        paper = Path(value["config"]["output_dir"]) / (
            "user-" + value["config"]["library_id"] + "-" + key
        )
        n.require(run.parent == paper / "runs")
        n.require(proof["reservation"] == ref(paper / "reservation.json"))
        n.require(n.load(paper / "reservation.json")["run_id"] == run.name)
        n.require(proof["stage"] == "classification")
        n.require(type(proof["revision"]) is int and proof["revision"] in (0, 1))
        n.require(
            proof["fence"]
            == _ref(fence / (value["config"]["library_id"] + "-" + key + ".json"))
        )
        n.require(
            read_role(proof["fence"])["authority_sha256"] == proof["intent"]["sha256"]
        )
        before, after = proof["old_pointer"], proof["new_pointer"]
        path = str(Path(value["config"]["taxonomy_store"]) / "current.json")
        n.require(before["path"] == after["path"] == path)
        originals = [p for p in value["pins"] if p["path"] == path]
        n.require(len(originals) == 1)
        n.require(before == records.get(path, originals[0]))
        verify_taxonomy_successor(proof)
        records[path] = after
        for original in [
            originals[0],
            *[p for p in value.get("continuation_history", ()) if p["path"] == path],
        ]:
            n.require(original == originals[0])
            result[n.digest(original)] = after
    for successor in records.values():
        pin(successor)
    return result


def taxonomy_role_paths(context, successor):
    """Role shape comes from native intent/outcome, never missing-file tolerance."""
    from millefeuille.domain.clean_final import directory, outcome
    from millefeuille.domain.final_classification import CREATE

    root = directory(context["run"], context.get("revision", 0))
    store = n.safe_path(context["store"])
    n.require(type(context["binding"]["bootstrap"]) is bool)
    derived, chosen, decision = outcome(context, root)
    n.require(derived == successor)
    final = n.load(root / "final.json")
    n.require(final["binding"] == context["binding"])
    n.require(final["decision"] == decision and final["chosen_id"] == chosen)
    lock = {
        "schema_version": "millefeuille-clean-paper-lock/v1",
        "binding_sha256": context["binding_sha256"],
        "registry_snapshot": successor,
    }
    n.require(n.load(root / "taxonomy-lock.json") == lock)
    n.require(
        final["final_lock_identity"]
        == "sha256:" + hashlib.sha256(n.canonical(lock)).hexdigest()
    )
    paths = {
        "intent": root / "intent.json",
        "selected": root / "selected-taxonomy.json",
        "request": root / "request.json",
        "final": root / "final.json",
        "lock": root / "taxonomy-lock.json",
        "transition": root / "transition.json",
        "installation": root / "installation.json",
        "adoption": store / (".adoption-" + context["binding_sha256"] + ".json"),
        "before_version": store / (context["registry"]["taxonomy_version"] + ".json"),
        "after_version": store / (successor["taxonomy_version"] + ".json"),
    }
    if context["binding"]["bootstrap"]:
        paths["bootstrap"] = root / "bootstrap.json"
        forbidden = ("response.json", "http.json")
    else:
        paths.update(response=root / "response.json", http=root / "http.json")
        forbidden = ("bootstrap.json",)
    n.require(
        not any(
            (root / name).exists() or (root / name).is_symlink() for name in forbidden
        )
    )
    if decision["chosen_id"] == CREATE:
        paths.update(
            category_request=root / "category-request.json",
            category_response=root / "category-response.json",
        )
    return paths


def verify_taxonomy_successor(proof):
    if proof.get("schema") == "millefeuille-native-taxonomy-epoch-cas-custody/v1":
        from millefeuille.domain.parallel_stage_receipts import (
            verify_taxonomy_epoch_custody,
        )

        n.require(
            verify_taxonomy_epoch_custody.__module__
            == "millefeuille.domain.parallel_stage_receipts"
        )
        n.require(verify_taxonomy_epoch_custody(proof) is True)
        return
    """Exact native Decision/install/adoption and pointer bytes, no ancestry search."""
    from millefeuille.domain.postrun_reuse import read_role

    run = n.safe_path(proof["run_dir"])
    from millefeuille.domain.clean_final import directory, prepare, verify

    store = n.safe_path(proof["old_pointer"]["path"]).parent
    context = prepare(run, store, revision=proof["revision"])
    root = directory(run, proof["revision"])
    verify(context)
    refs = proof["refs"]
    paths = taxonomy_role_paths(
        context, n.load(root / "taxonomy-lock.json")["registry_snapshot"]
    )
    n.require(set(refs) == set(paths))
    n.require(all(record["path"] == str(paths[role]) for role, record in refs.items()))
    n.require(context["binding_sha256"] == proof["binding_sha256"])
    for record in refs.values():
        pin(record)
    transition = read_role(refs["transition"])
    n.require(
        transition == read_role(refs["installation"]) == read_role(refs["adoption"])
    )
    final, lock = read_role(refs["final"]), read_role(refs["lock"])
    selected = read_role(refs["selected"])
    successor = lock["registry_snapshot"]
    n.require(read_role(refs["before_version"]) == selected)
    n.require(read_role(refs["after_version"]) == successor)
    binding = n.digest(read_role(refs["intent"]))
    n.require(binding == proof["binding_sha256"] == transition["binding_sha256"])
    n.require(final["binding"] == read_role(refs["intent"]))
    n.require(final["final_lock_identity"] == "sha256:" + refs["lock"]["sha256"])
    n.require(final["binding"]["registry_identity"] == selected["content_identity"])
    if "category_response" in refs:
        n.require(transition["proposal_sha256"] == refs["category_response"]["sha256"])
    else:
        n.require(transition["proposal_sha256"] is None)
    n.require(lock["binding_sha256"] == binding)
    n.require(transition["final_sha256"] == refs["final"]["sha256"])
    n.require(transition["lock_sha256"] == refs["lock"]["sha256"])
    n.require(transition["predecessor"] == selected["content_identity"])
    n.require(transition["successor"] == successor["content_identity"])
    before = {k: selected[k] for k in ("taxonomy_version", "content_identity")}
    after = {k: successor[k] for k in ("taxonomy_version", "content_identity")}
    n.require(proof["before"] == before and proof["after"] == after)
    n.require(n.digest(before) == proof["old_pointer"]["sha256"])
    n.require(n.digest(after) == proof["new_pointer"]["sha256"])
    old, new = proof["old_pointer"], proof["new_pointer"]
    n.require(set(old) == set(new))
    for field in ("dev", "mode", "uid", "gid", "nlink"):
        n.require(old["custody"][field] == new["custody"][field])
    n.require(new["custody"]["nlink"] == "1")
    if proof["before"] == proof["after"]:
        n.require(old == new)  # Native install does not replace a no-op pointer.
    else:
        n.require(old["ino"] != new["ino"])
    return transition


@contextmanager
def installing_taxonomy(value, custody, entered, key, path, taxonomy):
    """Own the actual install through CAS, durability and append-only succession."""
    from millefeuille.domain.clean_final import directory, verify
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.postrun_reuse import _ref

    n.require(not custody.parallel)  # New epochs use installing_parallel_taxonomy.
    context = taxonomy["context"]
    run, store = n.safe_path(context["run"]), n.safe_path(context["store"])
    root = directory(run, context.get("revision", 0))
    config = value["config"]
    n.require(store == n.safe_path(config["taxonomy_store"]))
    n.require(n.safe_path(path) == store / "current.json")
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    n.require(run.parent.parent == paper and key in entered)
    n.require(n.load(paper / "reservation.json")["run_id"] == run.name)
    with custody.lock:
        validate(value, custody, key, entered)
        n.require(key not in custody.retired and key not in custody.failed)
        before = ref(path)
        n.require(
            n.load(path)
            == {
                k: context["registry"][k]
                for k in ("taxonomy_version", "content_identity")
            }
        )
        n.require(not (root / "installation.json").exists())
        # Native branch and immutable pre-install roles must bind BEFORE CAS.
        paths = taxonomy_role_paths(context, taxonomy["successor"])
        n.require(n.load(root / "transition.json") == taxonomy["transition"])
        preinstall = {
            role: ref(target)
            for role, target in paths.items()
            if role not in {"installation", "adoption", "after_version"}
        }
        try:
            yield
            verify(context)
            n.require(n.load(root / "transition.json") == taxonomy["transition"])
            n.require(
                n.load(root / "taxonomy-lock.json")["registry_snapshot"]
                == taxonomy["successor"]
            )
            after = ref(path)
            n.require(
                n.load(path)
                == {
                    k: taxonomy["successor"][k]
                    for k in ("taxonomy_version", "content_identity")
                }
            )
            refs = {role: ref(target) for role, target in paths.items()}
            n.require(
                all(refs[role] == expected for role, expected in preinstall.items())
            )
            proof = {
                "schema": "millefeuille-native-taxonomy-cas-custody/v1",
                "guard": _ref(Path(value["events"]).parent / "retained-guard.json"),
                "intent": config["invocation_intent"],
                "selection": config["selection_ref"],
                "item_key": key,
                "run_dir": str(run),
                "stage": "classification",
                "revision": context.get("revision", 0),
                "reservation": ref(paper / "reservation.json"),
                "execution_source_pins": source_pins(),
                "fence": _ref(
                    store
                    / "paper-lifecycle-ownership"
                    / (config["library_id"] + "-" + key + ".json")
                ),
                "binding_sha256": context["binding_sha256"],
                "old_pointer": before,
                "new_pointer": after,
                "refs": refs,
                "before": {
                    k: context["registry"][k]
                    for k in ("taxonomy_version", "content_identity")
                },
                "after": {
                    k: taxonomy["successor"][k]
                    for k in ("taxonomy_version", "content_identity")
                },
            }
            verify_taxonomy_successor(proof)
            record = root / "retained-taxonomy-custody.json"
            n.save_new(record, proof)
            custody.taxonomy.append(ref(record))
            validate(value, custody, key, entered)
        except BaseException:
            custody.failed.add(key)
            raise


def _custody_stamp(custody):
    return n.digest(
        {
            "refs": dict(custody),
            "taxonomy": custody.taxonomy,
            "initializing": sorted(custody.initializing),
            "failed": sorted(custody.failed),
            "retired": sorted(custody.retired),
            "frozen": sorted(custody.frozen),
            "retirements": custody.retirements,
            "retirement_intents": custody.retirement_intents,
            "producers": custody.producers,
            "metadata_pending": custody.metadata_pending,
            "metadata_committed": custody.metadata_committed,
            "inert_metadata": custody.inert_metadata,
            "metadata_used": sorted(custody.metadata_used),
            "completed_anchors": custody.completed_anchors,
            "readmissions": custody.readmissions,
            "admission_bootstraps": custody.admission_bootstraps,
        }
    )


def _validate_parallel(value, custody, current_key, entered):
    for _ in range(8):
        with custody.lock:
            n.require(not custody.failed and not custody.initializing)
            stamp = _custody_stamp(custody)
            snapshot = Custody()
            snapshot.update(copy.deepcopy(dict(custody)))
            for name in ("initializing", "failed", "retired", "frozen"):
                setattr(snapshot, name, set(getattr(custody, name)))
            snapshot.taxonomy = copy.deepcopy(custody.taxonomy)
            snapshot.retirements = copy.deepcopy(custody.retirements)
            snapshot.retirement_intents = copy.deepcopy(custody.retirement_intents)
            snapshot.producers = copy.deepcopy(custody.producers)
            snapshot.metadata_pending = copy.deepcopy(custody.metadata_pending)
            snapshot.metadata_committed = copy.deepcopy(custody.metadata_committed)
            snapshot.inert_metadata = copy.deepcopy(custody.inert_metadata)
            snapshot.metadata_used = set(custody.metadata_used)
            snapshot.completed_anchors = copy.deepcopy(custody.completed_anchors)
            snapshot.readmissions = copy.deepcopy(custody.readmissions)
            snapshot.admission_bootstraps = copy.deepcopy(custody.admission_bootstraps)
        error = None
        try:
            _validate(value, snapshot, current_key, entered)
        except Exception as exc:
            error = exc
        with custody.lock:
            if stamp != _custody_stamp(custody):
                continue  # Only local validation repeats, never provider work.
            if error is not None:
                raise error
            return stamp
    # Churn is not an integrity failure. After bounded optimistic attempts,
    # perform ONE complete native read-only validation under the existing
    # custody RLock. It excludes concurrent local commits, not provider work.
    # No expensive provider/science/CLI operation or callback runs here. Genuine
    # validation errors still propagate; no stale snapshot is accepted.
    with custody.lock:
        n.require(not custody.failed and not custody.initializing)
        stamp = _custody_stamp(custody)
        _validate(value, custody, current_key, entered)
        n.require(stamp == _custody_stamp(custody))
        return stamp


def _pin_owned(custody, key, record):
    if record.get("kind") == "retired-native-pdf":
        _pin_native_retired(record)
        return
    if record.get("kind") == "retired-pdf" and key in custody.completed_anchors:
        _pin_preserved_retired(record)
        return
    if record.get("kind") != "retiring-pdf":
        pin(record)
        return
    transition = custody.retirements.get(key)
    n.require(transition is not None and record["transition"] == transition)
    pin(transition)
    value = n.load(transition["path"])
    n.require(value["schema"] == "millefeuille-native-retirement-transition/v1")
    n.require(value["state"] == "REGISTERED_NOT_REPLAYABLE")
    n.require(value["item_key"] == key and record["run_dir"] == value["run_dir"])
    original = record["original"]
    n.require(value["originals"].get(record["path"]) == original)
    n.require(
        {
            k: v
            for k, v in record.items()
            if k not in {"kind", "original", "run_dir", "transition"}
        }
        == original
    )
    # Existing source remains byte/physical pinned. Only THIS exact authorized
    # transition may tolerate its absence after the real native07 is durable.
    if os.path.lexists(original["path"]):
        try:
            pin(original)
        except (OSError, ValueError):
            # A genuine native07-authorized unlink may race with pin's open,
            # hash or final identity check. Never suppress an error for a
            # still-present altered file; only exact authorized absence below.
            if os.path.lexists(original["path"]):
                raise
        else:
            return
    # Re-pin the immutable registered authority after a possible unlink race.
    n.require(custody.retirements.get(key) == transition)
    pin(transition)
    from millefeuille.domain.standalone_retention import _pdf_paths, _receipt

    run = n.safe_path(value["run_dir"])
    paths = {str(p) for p in _pdf_paths(run)}
    n.require(paths == set(value["originals"]))
    intent = _authorized_retirement_intent(custody, key, transition, value)
    n.require(intent["schema"] == "millefeuille-standalone-retention/v1")
    binding = intent["binding"]
    n.require(binding["run_dir"] == str(run) and binding["item_key"] == key)
    if binding.get("source_kind") in {"multi", "known-partial-source"}:
        from millefeuille.domain.standalone_retention import source_identity

        source = source_identity(binding, Path(record["path"]))
    else:
        source = binding["source"]
    n.require(source["sha256"] == original["sha256"])
    n.require(str(source["byte_size"]) == original["custody"]["size"])
    n.require(original["custody"]["nlink"] == "1")
    n.require(set(intent["files"]) == paths)
    _receipt(intent["cloud_readback"], binding)
    witness = intent["successor_witness"]
    n.require(n.digest(witness) == intent["successor_witness_sha256"])
    n.require(witness["run_dir"] == str(run))
    for path, source in value["originals"].items():
        identity = intent["files"][path]
        n.require(set(identity) == {"dev", "ino", "size", "mtime_ns", "ctime_ns"})
        n.require(
            all(
                str(item) == source["custody"][field]
                for field, item in identity.items()
            )
        )


@contextmanager
def retiring(value, custody, entered, key, run):
    from millefeuille.domain.parallel_item_scope import current_capability

    if current_capability() is None:
        n.require(not custody.parallel)  # No silent old serial fallback.
        with _retiring_legacy(value, custody, entered, key, run):
            yield
    else:
        with _retiring_parallel(value, custody, entered, key, run):
            yield


@contextmanager
def _retiring_parallel(value, custody, entered, key, run):
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.standalone_retention import (
        _pdf_paths,
        validate_completed_retention,
    )

    run = n.safe_path(run)
    facts = dict(require_current(run, role="retention"))
    _require_retirement_publication_hook(facts)
    config = value["config"]
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    n.require(custody.parallel and key in entered and key not in custody.retired)
    n.require(key not in custody.metadata_pending and not native_metadata_active())
    if key in custody.frozen:
        _readmission_access(custody, key)
    n.require(facts["item_key"] == key and facts["run"] == str(run))
    n.require(facts["intent"] == config["invocation_intent"])
    n.require(facts["selection"] == config["selection_ref"])
    n.require(config["keep_pdf"] is False)
    validate(value, custody, key, entered)
    reservation = n.load(paper / "reservation.json")
    n.require(run == paper / "runs" / reservation["run_id"])
    for name in ("07-retention-intent.json", "08-retention-completed.json"):
        n.require(not os.path.lexists(run / name))
    # Typed epoch provenance is fixed native readback, never legacy SCIENCE05.
    typed = (
        facts.get("retention07_hook", {}).get("source_path")
        == "millefeuille/domain/parallel_native_stages.py"
    )
    owner = _native_retention_owner(facts["proof"]) if typed else None
    if owner:
        n.require(owner["item_key"] == key and owner["run_dir"] == str(run))
        _retained_native = n.load(owner["native_binding"]["path"])
        started = n.load(facts["ownership"]["path"])
        n.require(started["binding"] == owner["native_binding"])
        n.require(started["predecessor"] == owner["canonical_refs"][0])
    # Canonical legacy ancestors are independently derived, never crawled.
    checkpoint = (
        value.get("reservation_continuations", {}).get(key, {}).get("final_checkpoint")
    )
    if checkpoint is not None and owner is None:
        from millefeuille.domain.clean_retention import _verification_refs
        from millefeuille.domain.deferred_final import completion_chain

        canonical = completion_chain(
            checkpoint["science_receipt"]["path"],
            writeback=config["writeback"],
            max_revision_rounds=config["max_revision_rounds"],
        )
        n.require(canonical["binding"]["item_key"] == key)
        n.require(canonical["execution_authority"] is False)
        additions = {}
        for path, digest in _verification_refs(canonical).items():
            if n.safe_path(path).is_relative_to(paper):
                record = ref(path)
                n.require(record["sha256"] == digest)
                additions[path] = record
        with custody.lock:
            for path, record in additions.items():
                if path in custody[key]:
                    n.require(custody[key][path] == record)
                else:
                    custody[key][path] = record
    paths = (
        [n.safe_path(path) for path in owner["deletion_set"]]
        if owner
        else _pdf_paths(run)
    )
    additions = {}
    if owner:
        for reference in owner["canonical_refs"]:
            if n.safe_path(reference["path"]).is_relative_to(paper):
                record = ref(reference["path"])
                n.require(record["sha256"] == reference["sha256"])
                additions[record["path"]] = record
    originals = {str(p): ref(p) for p in paths}
    n.require(2 <= len(originals) <= 128)
    n.require(set(originals) == {str(path) for path in paths})
    marker = Path(value["events"]) / (key + "-retirement-in-progress.json")
    n.require(not os.path.lexists(marker))  # Orphan is a typed hold, not retry.
    journal = {
        "schema": "millefeuille-native-retirement-transition/v1",
        "state": "REGISTERED_NOT_REPLAYABLE",
        "item_key": key,
        "run_dir": str(run),
        "intent": facts["intent"],
        "selection": facts["selection"],
        "epoch": facts["epoch"],
        "revision": facts["revision"],
        "effect_proof": facts["proof"],
        "ownership": facts["ownership"],
        "execution_source_pins": source_pins(),
        "originals": originals,
    }
    # Small journal fsync occurs before registration and before any unlink.
    if owner:
        journal["native_epoch_owner"] = owner
    n.save_new(marker, journal)
    transition = ref(marker)
    with custody.lock:
        n.require(key not in custody.retirements and key not in custody.retired)
        n.require(not custody.failed)
        n.require(key not in custody.frozen or key in custody.readmissions)
        for path, record in additions.items():
            n.require(attributes(Path(path).lstat()) == record["custody"])
            if path in custody[key]:
                n.require(custody[key][path] == record)
            else:
                custody[key][path] = record
        if reservation.get("source_kind") == "multi":
            selected_source_paths = [
                path
                for path in originals
                if str(Path(path).relative_to(paper)).startswith(
                    ("members/", "source-pack/")
                )
            ]
            n.require(selected_source_paths)
            for source_path in selected_source_paths:
                n.require(custody[key].get(source_path) == originals[source_path])
        else:
            n.require(
                custody[key][str(paper / "source.pdf")]
                == originals[str(paper / "source.pdf")]
            )
        for path, original in originals.items():
            n.require(attributes(n.safe_path(path).lstat()) == original["custody"])
        custody.retirements[key] = transition
        for path, original in originals.items():
            custody[key][path] = {
                **original,
                "kind": "retiring-pdf",
                "original": original,
                "run_dir": str(run),
                "transition": transition,
            }
    try:
        # Full hashes, cloud verification, native07/08, unlink and fsync are
        # item-owned and intentionally OUTSIDE the shared custody lock.
        yield
        if owner:
            from millefeuille.domain.parallel_stage_receipts import (
                verify_native_epoch_completed_retention,
            )

            binding = verify_native_epoch_completed_retention(str(run))
            n.require(binding["native_binding"] == owner["native_binding"])
        else:
            binding = validate_completed_retention(run)
        n.require(binding["item_key"] == key and binding["run_dir"] == str(run))
        n.require(str(binding["library_id"]) == config["library_id"])
        intent = n.load(run / "07-retention-intent.json")
        receipts = [
            ref(run / name)
            for name in ("07-retention-intent.json", "08-retention-completed.json")
        ]
        successors = {}
        for path, original in originals.items():
            _pin_owned(custody, key, custody[key][path])
            from millefeuille.domain.standalone_retention import source_identity

            source = source_identity(binding, Path(path))
            n.require(original["sha256"] == source["sha256"])
            n.require(original["custody"]["nlink"] == "1")
            n.require(original["custody"]["size"] == str(source["byte_size"]))
            expected = intent["files"][path]
            n.require(
                all(
                    str(item) == original["custody"][field]
                    for field, item in expected.items()
                )
            )
            successor = {
                **original,
                "kind": "retired-native-pdf" if owner else "retired-pdf",
                "original": original,
                "run_dir": str(run),
                "retirement_refs": receipts,
            }
            if owner:
                successor["native_binding"] = owner["native_binding"]
                successor["deletion_set"] = sorted(owner["deletion_set"])
                _pin_native_retired(successor)
            successors[path] = successor
        with custody.lock:
            n.require(custody.retirements.get(key) == transition)
            custody[key].update(successors)
            custody.retired.add(key)
            del custody.retirements[key]
            del custody.retirement_intents[key]
        validate(value, custody, key, entered)
    except BaseException:
        with custody.lock:
            custody.failed.add(key)  # Original transition remains immutable.
        raise


def retirement_transition_status(transition):
    """Read-only crash classification, never a replay or cleanup permit."""
    from millefeuille.domain.standalone_retention import validate_completed_retention

    pin(transition)
    value = n.load(transition["path"])
    n.require(value["schema"] == "millefeuille-native-retirement-transition/v1")
    run = n.safe_path(value["run_dir"])
    if os.path.lexists(run / "08-retention-completed.json"):
        binding = validate_completed_retention(run)
        n.require(binding["item_key"] == value["item_key"])
        return "COMPLETED_REQUIRES_NATIVE_SUCCESSOR_READMISSION"
    return "HELD_INCOMPLETE_LOCAL_RETIREMENT_NO_REPLAY"


@contextmanager
def installing_parallel_taxonomy(
    value, custody, entered, key, path, proof_path, proof_sha256
):
    """Short actual pointer commit, never enclose model/network work here.

    The fixed native reader authenticates a PREPARED immutable epoch receipt
    outside the shared lock. The yielded region is only CAS/rename/fsync.
    Missing native producer implementation fails closed; no callback injection.
    """
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.parallel_stage_receipts import (
        verify_taxonomy_epoch_precommit,
    )

    facts = dict(require_current(role="classification"))
    n.require(custody.parallel and facts["item_key"] == key and key in entered)
    config = value["config"]
    n.require(facts["intent"] == config["invocation_intent"])
    n.require(facts["selection"] == config["selection_ref"])
    path = n.safe_path(path)
    n.require(path == n.safe_path(config["taxonomy_store"]) / "current.json")
    proof_path = n.safe_path(proof_path)
    n.require(n.sha(n.read_bytes(proof_path)) == proof_sha256)
    n.require(
        verify_taxonomy_epoch_precommit.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    prepared = verify_taxonomy_epoch_precommit(proof_path, proof_sha256)
    n.require(prepared["schema"] == "millefeuille-native-taxonomy-epoch-precommit/v1")
    n.require(prepared["producer_authenticated"] is True)
    n.require(prepared["intent"] == facts["intent"])
    n.require(prepared["selection"] == facts["selection"])
    n.require(prepared["epoch"] == facts["epoch"])
    n.require(prepared["execution_source_pins"] == facts["source_pins"])
    n.require(prepared["old_pointer"]["path"] == str(path))
    n.require(set(prepared["after"]) == {"taxonomy_version", "content_identity"})
    destination = n.safe_path(prepared["custody_record_path"])
    paper = n.safe_path(facts["paper"])
    store = n.safe_path(config["taxonomy_store"])
    n.require(destination.is_relative_to(paper) or destination.is_relative_to(store))
    n.require(destination.name == "retained-taxonomy-custody.json")
    n.require(not os.path.lexists(destination))
    reservation_ref = ref(paper / "reservation.json")
    fence_path = (
        store
        / "paper-lifecycle-ownership"
        / (config["library_id"] + "-" + key + ".json")
    )
    fence_ref = {"path": str(fence_path), "sha256": n.sha(n.read_bytes(fence_path))}
    validate(value, custody, key, entered)
    with custody.lock:
        n.require(not custody.failed and key not in custody.retired)
        n.require(key not in custody.retirements and key not in custody.frozen)
        before = ref(path)  # Small pointer only; full refs checked pre-lock.
        n.require(before == prepared["old_pointer"])
        n.require(n.load(path) == prepared["before"])
        try:
            yield
            after = ref(path)
            n.require(n.load(path) == prepared["after"])
            proof = {
                "schema": "millefeuille-native-taxonomy-epoch-cas-custody/v1",
                "intent": facts["intent"],
                "selection": facts["selection"],
                "item_key": key,
                "run_dir": facts["run"],
                "epoch": facts["epoch"],
                "stage": "classification",
                "revision": facts["revision"],
                "guard": {
                    "path": str(Path(value["events"]).parent / "retained-guard.json"),
                    "sha256": n.sha(
                        n.read_bytes(
                            Path(value["events"]).parent / "retained-guard.json"
                        )
                    ),
                },
                "prepared": {"path": str(proof_path), "sha256": proof_sha256},
                "effect_proof": facts["proof"],
                "reservation": reservation_ref,
                "fence": fence_ref,
                "execution_source_pins": facts["source_pins"],
                "old_pointer": before,
                "new_pointer": after,
                "before": prepared["before"],
                "after": prepared["after"],
            }
            n.save_new(destination, proof)
            custody.taxonomy.append(ref(destination))
        except BaseException:
            custody.failed.add(key)
            raise
    # Historical native receipt validation can be expensive, never lock-held.
    try:
        verify_taxonomy_successor(proof)
        validate(value, custody, key, entered)
    except BaseException:
        with custody.lock:
            custody.failed.add(key)
        raise


@contextmanager
def publishing(value, custody, entered, key, path, *, taxonomy=None):
    if custody.parallel:
        n.require(not native_metadata_active() and key not in custody.metadata_pending)
        if key in custody.retired:
            _final_only_access(value, custody, key)
        elif key in custody.frozen:
            _readmission_access(custody, key)
    if not custody.parallel:
        with _publishing_legacy(value, custody, entered, key, path, taxonomy=taxonomy):
            yield
        return
    # Parallel mode never reaches a legacy critical section, even when the
    # historical taxonomy keyword is used by a native caller. A plain dict
    # cannot grant permission: typed precommit refs are natively verified.
    if taxonomy is not None:
        n.require(type(taxonomy) is dict)
        proof = taxonomy["precommit_ref"]
        with installing_parallel_taxonomy(
            value, custody, entered, key, path, proof["path"], proof["sha256"]
        ):
            yield
    elif n.safe_path(path).name == "07-retention-intent.json":
        with _publishing_retirement_intent(value, custody, entered, key, path):
            yield
    else:
        with _publishing_parallel(value, custody, entered, key, path):
            yield


def _producer_path_kind(paper, path):
    from millefeuille.domain.native_multi_custody import kind

    multi = kind(paper, path)
    if multi is not None:
        return multi
    from millefeuille.domain.native_known_partial_custody import kind as derived_kind

    derived = derived_kind(paper, path)
    if derived is not None:
        return derived
    if path == paper:
        return "initial-paper"
    if path.parent == paper and path.name in {
        "reservation.json",
        "manifest.json",
        "source.pdf",
    }:
        return path.name
    if (
        path.parent.parent == paper / "runs"
        and re.fullmatch(r"[a-f0-9]{32}", path.parent.name)
        and path.name in {"00-selected.json", "01-download-started.json"}
    ):
        return path.name
    return None


def _producer_record(value, custody, key, path):
    reference = custody.producers.get(key, {}).get(str(path))
    n.require(reference is not None)
    pin(reference)
    journal = n.load(reference["path"])
    n.require(journal["schema"] == "millefeuille-native-source-producer-transition/v1")
    n.require(journal["state"] == "REGISTERED_NOT_REPLAYABLE")
    n.require(journal["item_key"] == key and journal["path"] == str(path))
    config = value["config"]
    n.require(journal["intent"] == config["invocation_intent"])
    n.require(journal["selection"] == config["selection_ref"])
    row = next(row for row in value["rows"] if row["item_key"] == key)
    n.require(journal["row"] == row)
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    n.require(journal["kind"] == _producer_path_kind(paper, path))
    if journal["kind"].startswith("derived-"):
        from millefeuille.domain.native_known_partial_custody import check_path

        check_path(value, row, paper, path, journal["kind"])
    if journal["kind"].startswith("multi-"):
        from millefeuille.domain.native_multi_custody import check_path

        check_path(row, paper, path, journal["kind"])
    n.require(journal["stage"] == "intake" and journal["epoch"])
    # These are immutable authenticated native facts captured by the live mint.
    for name in ("effect_proof", "ownership"):
        record = journal[name]
        n.require(n.sha(n.read_bytes(n.safe_path(record["path"]))) == record["sha256"])
    pin(journal["actor"])
    actor = n.load(journal["actor"]["path"])
    n.require(actor["item_key"] == key and actor["library_id"] == config["library_id"])
    n.require(actor["intent"] == config["invocation_intent"])
    n.require(actor["selection"] == config["selection_ref"])
    n.require(actor["output_dir"] == config["output_dir"])
    n.require(actor["max_items"] == 1 and actor["batch_size"] == 1)
    n.require(actor["stages"] == config["stages"])
    n.require(actor["science_first"] == config["science_first"])
    n.require(actor["writeback"] == config["writeback"])
    n.require(actor["execution_source_pins"] == journal["execution_source_pins"])
    return journal


def _producer_file(path):
    if not os.path.lexists(path):
        return  # Native producer has reserved, but has not opened it yet.
    status = path.lstat()
    n.require(stat.S_ISREG(status.st_mode) and status.st_nlink == 1)
    n.require(status.st_uid == os.getuid() and not path.is_symlink())


def _producer_directory(path):
    status = path.lstat()
    n.require(stat.S_ISDIR(status.st_mode) and not path.is_symlink())
    n.require(status.st_uid == os.getuid() and stat.S_IMODE(status.st_mode) == 0o700)


def _pin_producer(value, custody, key, path):
    path = n.safe_path(path)
    journal = _producer_record(value, custody, key, path)
    n.require(journal["kind"] != "initial-paper")
    if journal["kind"] == "multi-source-pack":
        if path.exists():
            info = path.lstat()
            n.require(stat.S_ISDIR(info.st_mode) and not path.is_symlink())
            n.require(
                info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) & 0o022 == 0
            )
    elif journal["kind"] in {"multi-source-directory", "derived-source-directory"}:
        if path.exists():
            _producer_directory(path)
    else:
        _producer_file(path)


def _pin_initializing_paper(value, custody, row, paper):
    key = row["item_key"]
    _producer_record(value, custody, key, paper)
    for committed in custody.get(key, {}).values():
        _pin_owned(custody, key, committed)
    # The first native mkdir is not yet physically committed. Only its finite
    # native reservation/selected/download-started namespace may be in-flight.
    # No other key, old committed file, manifest, PDF, provider or science path
    # is exempted. Exact whole identity/MD5 is required before provider use.
    if not os.path.lexists(paper):
        return
    from millefeuille.domain.ordinary_continue import _native_entries as entries

    _producer_directory(paper)
    for path, _retained_status in entries(paper):
        actual = paper / path
        if path == "reservation.json":
            _producer_file(actual)
            if str(actual) in custody[key]:
                pin(custody[key][str(actual)])
        else:
            n.require(path == "runs")
            _producer_directory(actual)
            runs = list(entries(actual))
            n.require(len(runs) <= 1)
            for name, _ in runs:
                n.require(re.fullmatch(r"[a-f0-9]{32}", name))
                run = actual / name
                _producer_directory(run)
                for child, _ in entries(run):
                    n.require(child in {"00-selected.json", "01-download-started.json"})
                    target = run / child
                    _producer_file(target)
                    if str(target) in custody[key]:
                        pin(custody[key][str(target)])


@contextmanager
def _publishing_parallel(value, custody, entered, key, path):
    from millefeuille.domain.parallel_item_scope import require_current

    path = n.safe_path(path)
    config = value["config"]
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    n.require(key in entered and not native_metadata_active())
    n.require(key not in custody.metadata_pending)
    if key in custody.retired:
        with _publishing_final_only(value, custody, entered, key, path):
            yield
        return
    if key in custody.frozen:
        with _publishing_readmission(value, custody, entered, key, path):
            yield
        return
    kind = _producer_path_kind(paper, path)
    if kind is None:
        # Review/science/final artifacts have their own authenticated stage
        # admission and are NOT initial source-producer custody transitions.
        yield
        return
    facts = dict(require_current(path))
    n.require(facts["stage"] == "intake" and facts["run"] is None)
    n.require(facts["item_key"] == key and facts["paper"] == str(paper))
    n.require(facts["intent"] == config["invocation_intent"])
    n.require(facts["selection"] == config["selection_ref"])
    n.require(key in entered and key not in custody.frozen)
    validate(value, custody, key, entered)
    n.require(not os.path.lexists(path))
    row = next(row for row in value["rows"] if row["item_key"] == key)
    if kind.startswith("derived-"):
        from millefeuille.domain.native_known_partial_custody import check_path

        check_path(value, row, paper, path, kind)
    if kind.startswith("multi-"):
        from millefeuille.domain.native_multi_custody import check_path

        check_path(row, paper, path, kind)
    actor_path = Path(value["events"]) / (key + "-start.json")
    actor_ref = ref(actor_path)
    name = key + "-source-producer-" + n.sha(str(path).encode())[:24] + ".json"
    marker = Path(value["events"]) / name
    journal = {
        "schema": "millefeuille-native-source-producer-transition/v1",
        "state": "REGISTERED_NOT_REPLAYABLE",
        "kind": kind,
        "path": str(path),
        "item_key": key,
        "intent": facts["intent"],
        "selection": facts["selection"],
        "epoch": facts["epoch"],
        "stage": "intake",
        "row": row,
        "effect_proof": facts["proof"],
        "ownership": facts["ownership"],
        "actor": actor_ref,
        "execution_source_pins": facts["source_pins"],
    }
    # Include durable marker creation/registration in fail-closed handling.
    # A partial pre-yield marker is held, never silently retried or deleted.
    try:
        n.require(not os.path.lexists(marker))  # Orphan is held, never retried.
        n.save_new(marker, journal)
        transition = ref(marker)
        with custody.lock:
            n.require(not custody.failed and key not in custody.retired)
            n.require(key not in custody.retirements and key not in custody.frozen)
            n.require(not os.path.lexists(path))
            n.require(attributes(actor_path.lstat()) == actor_ref["custody"])
            if kind == "initial-paper":
                n.require(key not in custody and key not in custody.producers)
                custody[key] = {str(actor_path): actor_ref}
            else:
                n.require(key in custody and str(path) not in custody[key])
                n.require(custody[key][str(actor_path)] == actor_ref)
            producers = custody.producers.setdefault(key, {})
            n.require(str(path) not in producers)
            producers[str(path)] = transition
        # No shared lock spans creation, fsync, SHA/MD5, or full validation.
        yield
        additions = {}
        if kind == "initial-paper":
            _pin_initializing_paper(value, custody, row, paper)
            reservation = n.load(paper / "reservation.json")
            run = paper / "runs" / reservation["run_id"]
            n.require(re.fullmatch(r"[a-f0-9]{32}", reservation["run_id"]))
            for directory in (paper, paper / "runs", run):
                additions[str(directory)] = directory_ref(directory)
            for file in (
                paper / "reservation.json",
                run / "00-selected.json",
                run / "01-download-started.json",
                actor_path,
            ):
                additions[str(file)] = ref(file)
            n.require(n.load(run / "01-download-started.json") == reservation)
        elif kind.startswith("derived-"):
            from millefeuille.domain.native_known_partial_custody import (
                additions as derived_additions,
            )

            additions = derived_additions(value, row, paper, path, kind)
        elif kind.startswith("multi-"):
            from millefeuille.domain.native_multi_custody import (
                additions as multi_additions,
            )

            additions = multi_additions(row, paper, path, kind)
        else:
            identity = row["identity"] if kind == "source.pdf" else None
            additions[str(path)] = ref(path, identity)
            if kind == "manifest.json":
                manifest = n.load(path)
                n.require(manifest["item_key"] == key)
                n.require(str(manifest["library_id"]) == config["library_id"])
                if (
                    paper
                    / "runs"
                    / n.load(paper / "reservation.json")["run_id"]
                    / "native-science-import.json"
                ).exists():
                    from millefeuille.domain.native_science_import import prior

                    descriptor, _ = prior(paper / "runs" / manifest["run_id"])
                else:
                    descriptor = None
                if row.get("source_kind") == "multi":
                    from millefeuille.domain.native_multi_custody import validate_item

                    validate_item(value, custody, row, paper, custody[key])
                elif descriptor is not None and descriptor["imported_retired_source"]:
                    n.require(not (paper / "source.pdf").exists())
                else:
                    n.require(
                        manifest["source"]["sha256"]
                        == custody[key][str(paper / "source.pdf")]["sha256"]
                    )
            if kind == "01-download-started.json":
                n.require(n.load(path) == n.load(paper / "reservation.json"))
        # Metadata recheck and committed-reference registration are the only
        # lock-held steps. Hashes above remain physical-identity bound.
        with custody.lock:
            n.require(not custody.failed)
            n.require(custody.producers.get(key, {}).get(str(path)) == transition)
            for item, record in additions.items():
                if record.get("kind") != "directory":
                    n.require(
                        attributes(n.safe_path(item).lstat()) == record["custody"]
                    )
                else:
                    n.require(directory_ref(item) == record)
                if item in custody[key]:
                    n.require(custody[key][item] == record)
            custody[key].update(additions)
            custody[key][str(marker)] = transition
            del custody.producers[key][str(path)]
            if not custody.producers[key]:
                del custody.producers[key]
        validate(value, custody, key, entered)
    except BaseException:
        with custody.lock:
            custody.failed.add(key)
        raise


def _retirement_intent_auth(intent_ref, transition, transition_value, *, phase):
    from millefeuille.domain.parallel_stage_receipts import (
        verify_retirement_intent_successor,
    )

    n.require(
        verify_retirement_intent_successor.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    n.require(phase in {"before-unlink", "authorized-absence"})
    pin(transition)
    pin(intent_ref)
    authenticated = verify_retirement_intent_successor(
        intent_ref["path"],
        intent_ref["sha256"],
        transition["path"],
        transition["sha256"],
        phase=phase,
    )
    n.require(
        authenticated["schema"] == "millefeuille-native-retirement-intent-successor/v1"
    )
    n.require(authenticated["producer_authenticated"] is True)
    n.require(
        authenticated["intent_ref"] == {k: intent_ref[k] for k in ("path", "sha256")}
    )
    n.require(
        authenticated["transition_ref"]
        == {k: transition[k] for k in ("path", "sha256")}
    )
    n.require(authenticated["item_key"] == transition_value["item_key"])
    n.require(authenticated["run_dir"] == transition_value["run_dir"])
    n.require(
        authenticated["execution_source_pins"]
        == transition_value["execution_source_pins"]
    )
    canonical = authenticated["canonical_successor_ref"]
    n.require(canonical["path"] not in {intent_ref["path"], transition["path"]})
    n.require(n.sha(n.read_bytes(canonical["path"])) == canonical["sha256"])
    receipt = n.load(canonical["path"])
    n.require(
        receipt["schema"] == "millefeuille-native-preunlink-retirement-successor/v1"
    )
    for name in (
        "intent_ref",
        "transition_ref",
        "item_key",
        "run_dir",
        "successor_witness_sha256",
        "execution_source_pins",
    ):
        n.require(receipt[name] == authenticated[name])
    intent = n.load(intent_ref["path"])
    witness = intent["successor_witness"]
    n.require(
        authenticated["successor_witness_sha256"]
        == intent["successor_witness_sha256"]
        == n.digest(witness)
    )
    n.require(receipt["canonical_chain_sha256"] == n.digest(witness["chain"]))
    # The fixed native reader authenticates actual canonical producer lineage,
    # result, original refs and independent readback. Selfhash is integrity only.
    return authenticated


@contextmanager
def _publishing_retirement_intent(value, custody, entered, key, path):
    from millefeuille.domain.parallel_item_scope import require_current

    path = n.safe_path(path)
    facts = dict(require_current(path, role="retention"))
    n.require(facts["stage"] == "retention" and facts["item_key"] == key)
    n.require(path == Path(facts["run"]) / "07-retention-intent.json")
    n.require(key in entered and not os.path.lexists(path))
    with custody.lock:
        n.require(not custody.failed and key not in custody.retirement_intents)
        transition = copy.deepcopy(custody.retirements[key])
    try:
        # Native save_new writes/fsyncs exact07 without any global lock. Its
        # context completion is synchronous and precedes the first unlink.
        yield
        intent_ref = ref(path)
        transition_value = n.load(transition["path"])
        n.require(transition_value["effect_proof"] == facts["proof"])
        n.require(transition_value["ownership"] == facts["ownership"])
        authenticated = _retirement_intent_auth(
            intent_ref, transition, transition_value, phase="before-unlink"
        )
        canonical_ref = ref(authenticated["canonical_successor_ref"]["path"])
        n.require(
            canonical_ref["sha256"]
            == authenticated["canonical_successor_ref"]["sha256"]
        )
        marker = Path(value["events"]) / (key + "-retirement07-successor.json")
        n.require(not os.path.lexists(marker))
        sealed = {
            "schema": "millefeuille-native-committed-retirement07/v1",
            "item_key": key,
            "run_dir": facts["run"],
            "transition": transition,
            "intent": intent_ref,
            "canonical_successor": canonical_ref,
            "authenticated": authenticated,
        }
        n.save_new(marker, sealed)
        reference = ref(marker)
        with custody.lock:
            n.require(not custody.failed and custody.retirements.get(key) == transition)
            n.require(key not in custody.retirement_intents)
            for record in (intent_ref, canonical_ref, reference):
                n.require(
                    attributes(n.safe_path(record["path"]).lstat()) == record["custody"]
                )
                if record["path"] in custody[key]:
                    n.require(custody[key][record["path"]] == record)
            custody.retirement_intents[key] = reference
            for record in (intent_ref, canonical_ref, reference):
                custody[key][record["path"]] = record
    except BaseException:
        with custody.lock:
            custody.failed.add(key)
        raise


def _authorized_retirement_intent(custody, key, transition, transition_value):
    reference = custody.retirement_intents.get(key)
    n.require(reference is not None)  # No sealed pre-unlink proof: absence fails.
    pin(reference)
    sealed = n.load(reference["path"])
    n.require(sealed["schema"] == "millefeuille-native-committed-retirement07/v1")
    n.require(sealed["transition"] == transition and sealed["item_key"] == key)
    n.require(sealed["run_dir"] == transition_value["run_dir"])
    n.require(
        sealed["intent"]["path"]
        == str(Path(sealed["run_dir"]) / "07-retention-intent.json")
    )
    pin(sealed["intent"])
    pin(sealed["canonical_successor"])
    authenticated = _retirement_intent_auth(
        sealed["intent"], transition, transition_value, phase="authorized-absence"
    )
    n.require(authenticated == sealed["authenticated"])
    n.require(
        authenticated["canonical_successor_ref"]
        == {k: sealed["canonical_successor"][k] for k in ("path", "sha256")}
    )
    return n.load(sealed["intent"]["path"])


def _require_retirement_publication_hook(facts):
    """Fail before destructive body unless exact native save07 is hooked."""
    descriptor = facts.get("retention07_hook")
    n.require(type(descriptor) is dict)
    n.require(
        descriptor.get("schema") == "millefeuille-native-preunlink-publication-hook/v1"
    )
    legacy_path = "millefeuille/domain/standalone_retention.py"
    epoch_path = "millefeuille/domain/parallel_native_stages.py"
    module_path = descriptor.get("source_path")
    n.require(module_path in {legacy_path, epoch_path})
    # These are existing facts authenticated by the fixed native reader, not
    # a caller selector. A native epoch actor cannot claim an unused legacy
    # function's hook. The reader must also bind the actual live effect.
    if (
        facts.get("schema") == "millefeuille-native-item-effect-scope/v1"
        and facts.get("producer_authenticated") is True
        and facts.get("stage") == "retention"
        and facts.get("epoch")
    ):
        n.require(module_path == epoch_path)
    n.require(descriptor.get("source_sha256") == facts["source_pins"][module_path])
    if module_path == legacy_path:
        from millefeuille.domain import standalone_retention as selected_module

        effect = selected_module.retain
        effect_module, effect_name = (
            "millefeuille.domain.standalone_retention",
            "retain",
        )
    else:
        from millefeuille.domain import parallel_native_stages as selected_module

        effect = selected_module.retain_epoch_native
        effect_module = "millefeuille.domain.parallel_native_stages"
        effect_name = "retain_epoch_native"
    n.require(effect.__module__ == effect_module and effect.__name__ == effect_name)
    origin = n.safe_path(Path(selected_module.__file__))
    n.require(origin == n.safe_path(Path(__file__).parent / Path(module_path).name))
    n.require(n.safe_path(effect.__code__.co_filename) == origin)
    raw = n.read_bytes(origin)
    n.require(n.sha(raw) == descriptor["source_sha256"])
    tree = ast.parse(raw)
    aliases = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "millefeuille.domain.deferred_execution"
        for alias in node.names
        if alias.name == "publishing"
    }
    retain = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == effect_name
    )
    n.require(retain.lineno == effect.__code__.co_firstlineno)
    unlinks = [
        node.lineno
        for node in ast.walk(retain)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "unlink"
    ]
    n.require(bool(unlinks))
    covered = []
    for node in ast.walk(retain):
        if not isinstance(node, ast.With) or node.end_lineno >= min(unlinks):
            continue
        for item in node.items:
            call = item.context_expr
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id in aliases
                and len(call.args) == 1
                and isinstance(call.args[0], ast.Name)
                and call.args[0].id == "intent_path"
            ):
                covered.extend(
                    child
                    for child in ast.walk(node)
                    if isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Name)
                    and child.func.id == "save_new"
                    and child.args
                    and isinstance(child.args[0], ast.Name)
                    and child.args[0].id == "intent_path"
                )
    all_saves = [
        node
        for node in ast.walk(retain)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "save_new"
        and node.args
        and isinstance(node.args[0], ast.Name)
        and node.args[0].id == "intent_path"
    ]
    n.require(len(all_saves) == 1 and covered == all_saves)


@contextmanager
def publishing_retirement_intent(value, custody, entered, key, path):
    """Explicit adapter API for the native save07-before-unlink hook."""
    n.require(custody.parallel)
    with _publishing_retirement_intent(value, custody, entered, key, path):
        yield


# R4 native metadata bootstrap is distinct from any item/provider capability.

_METADATA_ACTIVE = ContextVar("native_custody_metadata_active", default=False)


def native_metadata_active():
    return _METADATA_ACTIVE.get()


def _pair(reference):
    n.require(type(reference) is dict)
    return {k: reference[k] for k in ("path", "sha256")}


def _fixed_reference(reference):
    pair = _pair(reference)
    path = n.safe_path(pair["path"])
    n.require(str(path) == pair["path"])
    n.require(re.fullmatch("[0-9a-f]{64}", pair["sha256"]) is not None)
    n.require(n.sha(n.read_bytes(path)) == pair["sha256"])
    return pair


def _native_retention_owner(proof):
    from millefeuille.domain.parallel_stage_receipts import (
        verify_native_epoch_retention_owner,
    )

    n.require(
        verify_native_epoch_retention_owner.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    proof = _fixed_reference(proof)
    facts = verify_native_epoch_retention_owner(proof["path"], proof["sha256"])
    n.require(facts["schema"] == "millefeuille-native-epoch-retention-owner/v1")
    n.require(facts["producer_authenticated"] is True)
    binding = n.load(_fixed_reference(facts["native_binding"])["path"])
    n.require(
        binding["item_key"] == facts["item_key"]
        and binding["run_dir"] == facts["run_dir"]
    )
    from millefeuille.domain.standalone_retention import _pdf_paths

    n.require(
        set(facts["deletion_set"])
        == {str(p) for p in _pdf_paths(Path(facts["run_dir"]))}
    )
    n.require(
        2 <= len(facts["deletion_set"]) <= 128 and len(facts["canonical_refs"]) >= 5
    )
    for record in facts["canonical_refs"]:
        _fixed_reference(record)
    # First canonical reference is the genuine native independent-readback predecessor.
    previous = n.load(facts["canonical_refs"][0]["path"])
    n.require(previous["stage"] == "readback" and previous["next_stage"] == "retain")
    n.require(previous["binding"] == facts["native_binding"])
    return copy.deepcopy(facts)


def _pin_preserved_retired(record):
    n.require(record["kind"] == "retired-pdf")
    original = record["original"]
    n.require(
        {
            k: v
            for k, v in record.items()
            if k not in {"kind", "original", "run_dir", "retirement_refs"}
        }
        == original
    )
    run = n.safe_path(record["run_dir"])
    from millefeuille.domain.standalone_retention import _pdf_paths

    paths = {str(p) for p in _pdf_paths(run)}
    n.require(record["path"] in paths and len(paths) == 2)
    n.require(
        [r["path"] for r in record["retirement_refs"]]
        == [
            str(run / x)
            for x in ("07-retention-intent.json", "08-retention-completed.json")
        ]
    )
    for r in record["retirement_refs"]:
        pin(r)
    intent, done = (n.load(r["path"]) for r in record["retirement_refs"])
    n.require(done["status"] == "no-local-pdf")
    n.require(done["intent_sha256"] == record["retirement_refs"][0]["sha256"])
    n.require(done["binding_sha256"] == n.digest(intent["binding"]))
    n.require(done["cloud_readback"] == intent["cloud_readback"])
    n.require(set(intent["files"]) == paths)
    n.require(
        all(
            str(v) == original["custody"][k]
            for k, v in intent["files"][record["path"]].items()
        )
    )
    n.require(original["sha256"] == intent["binding"]["source"]["sha256"])
    n.require(
        original["custody"]["size"] == str(intent["binding"]["source"]["byte_size"])
    )
    n.require(
        original["custody"]["nlink"] == "1"
        and all(not os.path.lexists(p) for p in paths)
    )


def _pin_native_retired(record):
    from millefeuille.domain.parallel_stage_receipts import (
        verify_native_epoch_completed_retention,
    )

    n.require(
        verify_native_epoch_completed_retention.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    n.require(record["kind"] == "retired-native-pdf")
    original = record["original"]
    n.require(
        {
            k: v
            for k, v in record.items()
            if k
            not in {
                "kind",
                "original",
                "run_dir",
                "retirement_refs",
                "native_binding",
                "deletion_set",
            }
        }
        == original
    )
    binding = verify_native_epoch_completed_retention(record["run_dir"])
    n.require(binding["native_binding"] == record["native_binding"])
    if binding.get("source_kind") in {"multi", "known-partial-source"}:
        from millefeuille.domain.standalone_retention import source_identity

        source = source_identity(binding, Path(record["path"]))
    else:
        source = binding["source"]
    n.require(original["sha256"] == source["sha256"])
    n.require(original["custody"]["size"] == str(source["byte_size"]))
    n.require(original["custody"]["nlink"] == "1")
    run = Path(record["run_dir"])
    n.require(
        [r["path"] for r in record["retirement_refs"]]
        == [
            str(run / x)
            for x in ("07-retention-intent.json", "08-retention-completed.json")
        ]
    )
    for r in record["retirement_refs"]:
        pin(r)
    intent = n.load(run / "07-retention-intent.json")
    n.require(
        set(intent["files"]) == set(record["deletion_set"])
        and record["path"] in record["deletion_set"]
    )
    n.require(
        all(
            str(v) == original["custody"][k]
            for k, v in intent["files"][record["path"]].items()
        )
    )
    n.require(all(not os.path.lexists(p) for p in record["deletion_set"]))


def _historical_adoption(value, custody, key):
    adopted = value.get("reservation_continuations", {}).get(key)
    n.require(adopted is not None)
    for record in (*adopted["files"].values(), *adopted["directories"].values()):
        expected = custody.get(key, {}).get(record["path"])
        if expected != record:
            n.require(key in custody.readmissions and expected is not None)
            n.require(expected.get("kind") in {"retiring-pdf", "retired-native-pdf"})
            n.require(
                expected["original"] == record and expected["run_dir"] == adopted["run"]
            )
            _pin_owned(custody, key, expected)
            continue
        if record.get("kind") == "retired-pdf" and (
            key in custody.completed_anchors or key in custody.inert_metadata
        ):
            _pin_preserved_retired(record)
        else:
            pin(record)
    pin(adopted["previous_start"])
    pin(adopted["previous_end"])
    if "passive_checkpoint" in adopted:
        checkpoint = adopted["passive_checkpoint"]
        n.require(checkpoint["effects_allowed"] is False)
        for role in ("result", "intent", "selection"):
            _fixed_reference(checkpoint[role])
        n.require(checkpoint["item"]["item_key"] == key)
        if checkpoint["hold"] is not None:
            pin(checkpoint["hold"])
    return adopted


def _readmission_access(custody, key, path=None):
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.parallel_stage_receipts import (
        verify_pdf_readmission_adjudication,
    )

    n.require(not native_metadata_active() and key in custody.readmissions)
    n.require(key not in custody.metadata_pending and not custody.failed)
    record = custody.readmissions[key]
    admission = record["admission"]
    n.require(
        verify_pdf_readmission_adjudication(admission["path"], admission["sha256"])
        is True
    )
    facts = dict(require_current(path))
    n.require(facts["item_key"] == key and facts["paper"] == record["paper"])
    # Native reader binds all stages to this actual admission. Source read may
    # still use original paper PDF, but producer mutations are suffix-only.
    if path is not None:
        actual = n.safe_path(path)
        root = Path(record["stage_root"])
        n.require(actual == root or actual.is_relative_to(root))
    proof = n.load(facts["proof"]["path"])
    refs = facts.get("pdf_readmission")
    if refs is None:
        # Non-intake final stage binding must descend from this suffix.
        binding = n.load(proof["binding"]["path"])
        n.require(Path(binding["root"]).is_relative_to(Path(record["stage_root"])))
    else:
        n.require(
            refs["admission"] == admission
            and refs["stage_root"] == record["stage_root"]
        )
    return facts


def _final_only_access(value, custody, key, path=None):
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.parallel_stage_receipts import (
        verify_native_epoch_final_pass,
    )

    n.require(not native_metadata_active() and key not in custody.metadata_pending)
    n.require(
        key in custody.retired and key not in custody.frozen and not custody.failed
    )
    facts = dict(require_current(path))
    proof = facts["proof"]
    n.require(
        verify_native_epoch_final_pass.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    final = verify_native_epoch_final_pass(proof["path"], proof["sha256"])
    n.require(final["schema"] == "millefeuille-native-completed-science-final-pass/v1")
    n.require(
        final["producer_authenticated"] is True
        and final["item_key"] == key == facts["item_key"]
    )
    n.require(
        final["science_replay"] is False
        and final["original_pdf_retirement_unchanged"] is True
    )
    checkpoint = value["reservation_continuations"][key]["final_checkpoint"]
    n.require(checkpoint["mode"] == "completed-preserved")
    n.require(
        final["completed_checkpoint"] == checkpoint == custody.completed_anchors[key]
    )
    n.require(final["original_science"] == checkpoint["science_receipt"])
    n.require(
        final["stage"]
        in {"classify_reconciled", "review", "correction", "publish", "readback"}
    )
    n.require(type(final["revision"]) is int and final["revision"] in (0, 1))
    n.require(final["revision"] == facts["revision"])
    n.require(final["allowed_roles"] == facts["allowed_roles"])
    roles = {
        "classify_reconciled": {"classification"},
        "review": {"review"},
        "correction": {"science"},
        "publish": {"note", "taxonomy-tag", "readback"},
        "readback": {"readback"},
    }
    # 'science' here is a native final correction ONLY, never original OCR/analysis.
    n.require(set(final["allowed_roles"]) == roles[final["stage"]])
    binding = n.load(_fixed_reference(final["native_binding"])["path"])
    root = n.safe_path(final["new_stage_root"])
    n.require(binding["root"] == str(root) and binding["item_key"] == key)
    run = n.safe_path(binding["run_dir"])
    n.require(root == run / "parallel-native" / n.digest(binding["recipe"]))
    n.require(facts["run"] == str(run))
    if path is not None:
        actual = n.safe_path(path)
        n.require(actual == root or actual.is_relative_to(root))
    return final


@contextmanager
def _publishing_final_only(value, custody, entered, key, path):
    n.require(key in entered)
    _final_only_access(value, custody, key, path)
    with _publishing_suffix(value, custody, entered, key, path):
        yield


@contextmanager
def _publishing_readmission(value, custody, entered, key, path):
    n.require(key in entered)
    _readmission_access(custody, key, path)
    with _publishing_suffix(value, custody, entered, key, path):
        yield


@contextmanager
def _publishing_suffix(value, custody, entered, key, path):
    path = n.safe_path(path)
    n.require(not os.path.lexists(path))
    n.require(
        path.suffix != ".pdf"
        and path.name not in {"07-retention-intent.json", "08-retention-completed.json"}
    )
    validate(value, custody, key, entered)
    try:
        yield
        record = directory_ref(path) if path.is_dir() else ref(path)
        with custody.lock:
            n.require(not custody.failed and key not in custody.metadata_pending)
            records = custody.metadata_committed.setdefault(key, {})
            n.require(
                str(path) not in records and str(path) not in custody.get(key, {})
            )
            if record.get("kind") != "directory":
                n.require(attributes(path.lstat()) == record["custody"])
            records[str(path)] = record
    except BaseException:
        with custody.lock:
            custody.failed.add(key)
        raise


def _invocation_metadata(value, key, facts):
    """Denial-only finite control namespace, no item/effect admission or entry."""
    control = facts.get("invocation_metadata")
    if control is None:
        return False
    n.require(
        control in {"credential-epoch", "campaign-checkpoint", "prior-current-outcome"}
    )
    n.require(facts["kind"] == "claim" and facts["run"] is facts["stage_root"] is None)
    recipe = n.load(_fixed_reference(facts["recipe_ref"])["path"])
    n.require(key == recipe["admitted_keys"][0])
    n.require(recipe["original_intent"] == facts["intent"])
    n.require(recipe["selection"] == facts["selection"])
    n.require(recipe["current_invocation"] == facts["current_invocation"])
    n.require(recipe["execution_source_pins"] == facts["source_pins"])
    n.require(len(facts["new_paths"]) == 1)
    entry = facts["new_paths"][0]
    n.require(set(entry) == {"path", "kind"} and entry["kind"] == "json")
    path = n.safe_path(entry["path"])
    if control == "prior-current-outcome":
        n.require(value["config"].get("selection_mode") == "explicit-scope")
        n.require(path.parent == Path(value["events"]).parent)
        match = re.fullmatch(
            r"prior-current-outcome-\d{6}-([A-Z0-9]{8})(?:\.commit)?\.json", path.name
        )
        n.require(match is not None)
        n.require(
            value["campaign_prior"]["dispositions"][match[1]]["kind"]
            == "prior-publication-needs-native-readback"
        )
    else:
        if control == "campaign-checkpoint":
            n.require(value["config"].get("selection_mode") == "explicit-scope")
        n.require(path.parent == Path(value["events"]))
        n.require(
            re.fullmatch(control + r"-\d{6}(?:\.commit)?\.json", path.name) is not None
        )
    return True


def _metadata_facts(value, custody, entered, key, facts):
    from millefeuille.domain.deferred_final import source_pins

    n.require(
        type(facts) is dict
        and facts["schema"] == "millefeuille-native-metadata-transaction/v1"
    )
    n.require(
        facts["producer_authenticated"] is True and facts["metadata_only"] is True
    )
    invocation_metadata = _invocation_metadata(value, key, facts)
    n.require(
        facts["allowed_roles"] == []
        and key == facts["item_key"]
        and (key in entered or invocation_metadata)
    )
    n.require(facts["kind"] in {"bind", "seed", "claim", "epoch-task", "admission"})
    n.require(re.fullmatch("[0-9a-f]{64}", facts["transaction_id"]) is not None)
    config = value["config"]
    n.require(
        facts["intent"] == config["invocation_intent"]
        and facts["selection"] == config["selection_ref"]
    )
    n.require(facts["source_pins"] == source_pins())
    guard = n.load(_fixed_reference(facts["guard"])["path"])
    n.require(guard == value)
    n.require(
        facts["guard"]["path"]
        == str(Path(value["events"]).parent / "retained-guard.json")
    )
    current = _fixed_reference(facts["current_invocation"])
    n.require(Path(current["path"]).parent == Path(value["events"]).parent)
    _fixed_reference(facts["intent"])
    _fixed_reference(facts["selection"])
    keys = [row["item_key"] for row in value["rows"]]
    n.require(len(keys) == len(set(keys)) and key in keys)
    selected = n.load(facts["selection"]["path"])
    n.require(selected["candidates"] == value["rows"])
    n.require(set(n.load(facts["intent"]["path"])["keys"]) == set(keys))
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    n.require(facts["paper"] == str(paper))
    applied = None if invocation_metadata else custody.readmissions.get(key)
    if applied is not None:
        # Registry entry is installed only by genuine native adjudication, not
        # by a caller-supplied admission_reference or a writable proof flag.
        from millefeuille.domain.parallel_stage_receipts import (
            verify_pdf_readmission_adjudication,
        )

        n.require(
            verify_pdf_readmission_adjudication.__module__
            == "millefeuille.domain.parallel_stage_receipts"
        )
        admission = _fixed_reference(applied["admission"])
        n.require(facts.get("admission_reference") == admission)
        n.require(
            verify_pdf_readmission_adjudication(admission["path"], admission["sha256"])
            is True
        )
        started = n.load(admission["path"])
        adjudication = n.load(_fixed_reference(started["adjudication"])["path"])
        n.require(adjudication["stage_root"] == applied["stage_root"])
        n.require(
            admission["path"]
            == str(Path(applied["stage_root"]) / "ADMISSION-STARTED.json")
        )
        n.require(adjudication["original_run"] == facts["run"])
        n.require(adjudication["current_invocation"] == facts["current_invocation"])
        n.require(adjudication["execution_source_pins"] == facts["source_pins"])
        n.require(applied["paper"] == str(paper))
    root = None
    if facts["run"] is not None:
        run = n.safe_path(facts["run"])
        n.require(run.parent == paper / "runs")
        n.require(run == paper / "runs" / n.load(paper / "reservation.json")["run_id"])
        root = n.safe_path(facts["stage_root"])
        if facts["kind"] == "admission":
            if applied is not None:
                n.require(str(root) == applied["stage_root"])
            n.require(root.parent == run / "document-readmissions")
            n.require(re.fullmatch("[0-9a-f]{64}", root.name) is not None)
        else:
            recipe = _fixed_reference(facts["recipe_ref"])
            recipe_value = n.load(recipe["path"])
            n.require(recipe_value["current_invocation"] == facts["current_invocation"])
            n.require(
                recipe_value["original_intent"] == facts["intent"]
                and recipe_value["selection"] == facts["selection"]
            )
            base = (
                Path(custody.readmissions[key]["stage_root"]) / "final"
                if key in custody.readmissions
                else run
            )
            n.require(root == base / "parallel-native" / n.digest(recipe))
    else:
        n.require(
            facts["kind"] in {"claim", "admission", "seed"}
            and facts["stage_root"] is None
        )
        if facts["kind"] == "seed":
            # Only the actual coordinator's immutable initial intake seed. No
            # arbitrary pre-intake seed paths, paper mkdir or provider grant.
            recipe = _fixed_reference(facts["recipe_ref"])
            recipe_value = n.load(recipe["path"])
            n.require(recipe_value["current_invocation"] == facts["current_invocation"])
            n.require(recipe_value["original_intent"] == facts["intent"])
            n.require(recipe_value["selection"] == facts["selection"])
            n.require(recipe_value["execution_source_pins"] == facts["source_pins"])
            n.require(
                facts["new_paths"]
                == [
                    {
                        "path": str(
                            Path(value["events"]) / (key + "-intake-seed.json")
                        ),
                        "kind": "json",
                    }
                ]
            )
    paths = facts["new_paths"]
    n.require(type(paths) is list and 0 < len(paths) <= 128)
    n.require(len({p["path"] for p in paths}) == len(paths))
    events = Path(value["events"])
    for spec in paths:
        n.require(
            set(spec) == {"path", "kind"}
            and spec["kind"] in {"directory", "json", "lock"}
        )
        path = n.safe_path(spec["path"])
        n.require(str(path) == spec["path"])
        event = (
            path.parent == events
            and path.name.startswith(key + "-")
            or path == events / (key + "-native-metadata")
            or path.is_relative_to(events / (key + "-native-metadata"))
        )
        in_root = root is not None and (path == root or path.is_relative_to(root))
        # A missing exact parent may be created once, not an arbitrary sibling.
        parent = (
            root is not None and path == root.parent and spec["kind"] == "directory"
        )
        if applied is not None and root is not None and spec["kind"] == "directory":
            # Only this literal additional missing final directory. The hashed
            # root equality above still binds recipe and registered admission.
            final = Path(applied["stage_root"]) / "final"
            parent = parent or (
                path == root.parent.parent == final
                and root.parent == final / "parallel-native"
            )
        barrier = (
            facts["kind"] == "admission"
            and spec["kind"] == "json"
            and path == events.parent / "native-pdf-admission-open.json"
        )
        n.require(event or in_root or parent or barrier or invocation_metadata)
        if spec["kind"] == "json":
            n.require(path.suffix == ".json")
        elif spec["kind"] == "lock":
            n.require(path.suffix == ".lock")
        else:
            n.require(path.suffix not in {".pdf", ".json", ".lock"})
    return root


def _check_metadata_progress(pending):
    for spec in pending["facts"]["new_paths"]:
        path = n.safe_path(spec["path"])
        if not os.path.lexists(path):
            continue
        s = path.lstat()
        n.require(not path.is_symlink() and s.st_uid == os.getuid())
        if spec["kind"] == "directory":
            n.require(stat.S_ISDIR(s.st_mode))
        else:
            n.require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1)
            n.require(
                s.st_size == 0
                if spec["kind"] == "lock"
                else s.st_size <= 8 * 1024 * 1024
            )


@contextmanager
def native_metadata_transaction(value, custody, entered, key, authority):
    """Two-phase fixed native object reader, never a proof/dict-minted grant.

    Reserve/commit alone hold the short shared lock. Native bounded metadata
    writes and verification run outside it. No item capability may be used
    until the opaque transaction commits. Failed partials remain held.
    """
    n.require(
        type(authority)
        not in (dict, list, tuple, str, bytes, int, float, bool, type(None))
    )
    from millefeuille.domain.parallel_stage_receipts import (
        verify_native_metadata_authority,
    )

    n.require(
        verify_native_metadata_authority.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    n.require(custody.parallel and not native_metadata_active())
    before = copy.deepcopy(verify_native_metadata_authority(authority, phase="before"))
    n.require("outputs" not in before)
    _metadata_facts(value, custody, entered, key, before)
    validate(value, custody, key, entered)
    adopted = value.get("reservation_continuations", {}).get(key, {})
    checkpoint = adopted.get("final_checkpoint")
    invocation_metadata = _invocation_metadata(value, key, before)
    if key in custody.retired and not invocation_metadata:
        from millefeuille.domain.ordinary_mixed_resume import (
            verify_completed_checkpoint,
        )

        n.require(
            checkpoint is not None and checkpoint["mode"] == "completed-preserved"
        )
        n.require(before.get("completed_checkpoint") == checkpoint)
        # Verify canonical historical completion BEFORE first suffix writes.
        if key not in custody.completed_anchors:
            verify_completed_checkpoint(checkpoint)
    if key in custody.frozen and not invocation_metadata:
        old = adopted["passive_checkpoint"]["item"]
        n.require(
            old["status"] == "ineligible-before-provider"
            and old.get("outcome") != "UNKNOWN"
        )
        if key not in custody.readmissions:
            n.require(before["kind"] == "admission")
        else:
            # _metadata_facts has independently authenticated this exact live
            # registry admission, source and suffix using the fixed reader.
            n.require(
                before["kind"] in {"seed", "bind", "claim", "epoch-task", "admission"}
            )
            n.require(
                _fixed_reference(before["admission_reference"])
                == _pair(custody.readmissions[key]["admission"])
            )
    for spec in before["new_paths"]:
        n.require(not os.path.lexists(spec["path"]))
    with custody.lock:
        n.require(not custody.failed and key not in custody.metadata_pending)
        n.require(before["transaction_id"] not in custody.metadata_used)
        reserved = {
            p["path"]
            for pending in custody.metadata_pending.values()
            for p in pending["facts"]["new_paths"]
        }
        n.require(not reserved.intersection(p["path"] for p in before["new_paths"]))
        custody.metadata_used.add(before["transaction_id"])
        custody.metadata_pending[key] = {"facts": before}
        if key in custody.retired and not invocation_metadata:
            custody.completed_anchors[key] = copy.deepcopy(checkpoint)
        if before["kind"] == "admission":
            custody.admission_bootstraps[key] = copy.deepcopy(before)
    token = _METADATA_ACTIVE.set(True)
    try:
        yield
        after = copy.deepcopy(
            verify_native_metadata_authority(authority, phase="after")
        )
        outputs = after.pop("outputs")
        n.require(after == before)
        _metadata_facts(value, custody, entered, key, after)
        n.require(type(outputs) is list and len(outputs) == len(before["new_paths"]))
        n.require(len({x["path"] for x in outputs}) == len(outputs))
        specs = {x["path"]: x["kind"] for x in before["new_paths"]}
        n.require({x["path"]: x["kind"] for x in outputs} == specs)
        _check_metadata_progress({"facts": before})
        declared = set(specs)
        for spec in before["new_paths"]:
            if spec["kind"] == "directory":
                with os.scandir(spec["path"]) as entries:
                    children = list(entries)
                n.require(len(children) <= 128)
                n.require(all(entry.path in declared for entry in children))
        additions = {}
        for output in outputs:
            path = n.safe_path(output["path"])
            if output["kind"] == "directory":
                n.require(set(output) == {"path", "kind"})
                additions[str(path)] = directory_ref(path)
            else:
                n.require(set(output) == {"path", "kind", "sha256"})
                record = ref(path)
                n.require(record["sha256"] == output["sha256"])
                if output["kind"] == "json":
                    payload = n.load(path)
                    n.require(
                        type(payload) is dict and type(payload.get("schema")) is str
                    )
                additions[str(path)] = record
        with custody.lock:
            n.require(
                not custody.failed and custody.metadata_pending[key]["facts"] == before
            )
            records = custody.metadata_committed.setdefault(key, {})
            for path, record in additions.items():
                n.require(path not in records and path not in custody.get(key, {}))
                if record.get("kind") == "directory":
                    n.require(directory_ref(path) == record)
                else:
                    n.require(attributes(Path(path).lstat()) == record["custody"])
            records.update(additions)
            del custody.metadata_pending[key]
    except BaseException:
        with custody.lock:
            custody.failed.add(key)
        raise
    finally:
        _METADATA_ACTIVE.reset(token)


def register_native_pdf_readmission(
    value, custody, entered, key, context_reference, admission_reference
):
    """Register a genuine newly adjudicated suffix; never unfreeze history."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.parallel_stage_receipts import (
        verify_pdf_readmission_adjudication,
        verify_pdf_readmission_context,
    )

    n.require(custody.parallel and key in entered and key in custody.frozen)
    n.require(not native_metadata_active() and key not in custody.metadata_pending)
    for reader in (verify_pdf_readmission_context, verify_pdf_readmission_adjudication):
        n.require(reader.__module__ == "millefeuille.domain.parallel_stage_receipts")
    context_reference = _fixed_reference(context_reference)
    admission_reference = _fixed_reference(admission_reference)
    facts = verify_pdf_readmission_context(
        context_reference["path"], context_reference["sha256"]
    )
    n.require(facts["schema"] == "millefeuille-native-pdf-readmission-context/v1")
    n.require(
        facts["producer_authenticated"] is True
        and facts["native_root_and_taxonomy_locks_held"] is True
    )
    n.require(
        facts["prior_unknown_effects"] == "NONE"
        and facts["final_epoch_state"] == "ADMISSION_OPEN"
    )
    config = value["config"]
    n.require(
        facts["item_key"] == key and facts["intent"] == config["invocation_intent"]
    )
    n.require(
        facts["selection"] == config["selection_ref"]
        and facts["execution_source_pins"] == source_pins()
    )
    n.require(facts["output_root"] == config["output_dir"])
    n.require(
        verify_pdf_readmission_adjudication(
            admission_reference["path"], admission_reference["sha256"]
        )
        is True
    )
    adopted = _historical_adoption(value, custody, key)
    old = adopted["passive_checkpoint"]["item"]
    n.require(
        old["status"] == "ineligible-before-provider"
        and old.get("outcome") != "UNKNOWN"
    )
    root = n.safe_path(facts["stage_root"])
    n.require(
        root
        == Path(adopted["run"]) / "document-readmissions" / facts["admission_identity"]
    )
    n.require(re.fullmatch("[0-9a-f]{64}", root.name) is not None)
    n.require(admission_reference["path"] == str(root / "ADMISSION-STARTED.json"))
    started = n.load(admission_reference["path"])
    adjudication = n.load(_fixed_reference(started["adjudication"])["path"])
    n.require(
        adjudication["context"] == context_reference
        and adjudication["old_refusal"] == old["document_failure"]
    )
    n.require(adjudication["original_run"] == adopted["run"])
    # Every bootstrap write was already committed by an opaque native transaction.
    records = custody.metadata_committed.get(key, {})
    for reference in (context_reference, admission_reference, started["adjudication"]):
        n.require(
            reference["path"] in records
            and _pair(records[reference["path"]]) == _pair(reference)
        )
    n.require(
        not any(
            (root / x).exists()
            for x in (
                "02-ocr-started.json",
                "05-analysis-completed.json",
                "07-retention-intent.json",
            )
        )
    )
    record = {
        "context": context_reference,
        "admission": admission_reference,
        "stage_root": str(root),
        "paper": adopted["paper"],
    }
    with custody.lock:
        n.require(
            not custody.failed
            and key not in custody.readmissions
            and key not in custody.retired
        )
        custody.readmissions[key] = record
    # Frozen/passive/old checkpoint and original custody are deliberately intact.
    return copy.deepcopy(record)
