"""Read-only exact-tag selection for the ordinary public pipeline.

This module grants no execution/recovery authority and never changes Zotero.
A frozen selection supplies the ordinary intake's existing identity expectations.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
import hashlib
from itertools import chain
import json
import os
from pathlib import Path
import re
import stat
from types import SimpleNamespace
from urllib.parse import urlencode

from millefeuille.credentials import credential_value
from millefeuille.domain import paper_intake as intake
from millefeuille.domain import retained_provenance as historical
from millefeuille.domain import standalone_writeback as native
from millefeuille.domain.writeback_http import _identity, _project

ProcessError = intake.ProcessError
SCHEMA = "millefeuille-tag-selection/v1"
SCOPE_SCHEMA = "millefeuille-tag-retained-scope/v1"


class _Pages(list):
    def __init__(self):
        super().__init__()
        self.byte_count = 0


def _require(condition, message):
    if not condition:
        raise ProcessError(message)


def _wire(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _digest(value):
    return hashlib.sha256(_wire(value)).hexdigest()


def _seal(value, field):
    return {**value, field: _digest(value)}


def _checked(value, field):
    _require(isinstance(value, dict) and field in value, "Missing selection commitment")
    body = {k: v for k, v in value.items() if k != field}
    _require(value[field] == _digest(body), "Selection commitment changed")
    return value


def _library(library_id):
    _require(
        isinstance(library_id, str) and re.fullmatch(r"[1-9][0-9]{0,14}", library_id),
        "Invalid user library",
    )
    return library_id


def _tag(value):
    _require(
        isinstance(value, str)
        and 1 <= len(value) <= 128
        and not any(ord(c) < 32 for c in value),
        "Invalid exact input tag",
    )
    return value


def _integer(value, minimum, maximum, message):
    _require(type(value) is int and minimum <= value <= maximum, message)
    return value


def _custody(info):
    return {
        name: getattr(info, "st_" + name)
        for name in (
            "dev",
            "ino",
            "mode",
            "uid",
            "gid",
            "nlink",
            "size",
            "mtime_ns",
            "ctime_ns",
        )
    }


class _Inventory:
    """Complete custody witnesses; no read quotas or memory accounting."""

    def __init__(self):
        self.records = []

    def entry(self, name):
        pass

    def reserve(self, path, size=None, pdf=False):
        # Existing reader hook now validates data, not capacity/admission.
        if size is not None:
            _require(type(size) is int and size >= 0, "Invalid retained file size")

    def evidence(self, value):
        pass  # Actual proof remains in the caller's retained collection.

    def record(self, value):
        self.records.append(value)


def _values(values, convert):
    result = set()
    for value in values:
        result.add(convert(value))
    return sorted(result)


def _open_root_directory(path, flags):
    """Transfer one final descriptor after a no-follow walk from filesystem root."""
    absolute = Path(os.path.abspath(path))  # Lexical normalization, never resolve().
    _require(absolute.anchor == "/", "Retained root must use the local filesystem")
    components = absolute.parts[1:]
    # Ancestors are traversed only; O_NOATIME belongs to the final enumerated dir.
    ancestor_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", ancestor_flags if components else flags)
    try:
        for index, component in enumerate(components):
            next_fd = os.open(
                component,
                flags if index == len(components) - 1 else ancestor_flags,
                dir_fd=fd,
            )
            previous_fd, fd = fd, next_fd
            os.close(previous_fd)
        result, fd = fd, None  # Transfer final ownership to _directory's finally.
        return result
    finally:
        if fd is not None:
            os.close(fd)


@contextmanager
def _directory(path, budget, *, parent=None, name=None, expected=None):
    """Anchor descendants to a no-follow directory descriptor, check on exit."""
    intake._safe_path(path)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_NOATIME", 0)
    fd = (
        _open_root_directory(path, flags)
        if parent is None
        else os.open(name, flags, dir_fd=parent)
    )
    try:
        before = os.fstat(fd)
        _require(
            stat.S_ISDIR(before.st_mode) and before.st_uid == os.getuid(),
            "Invalid retained directory custody",
        )
        if expected is not None:
            _require(
                _custody(before) == expected, "Retained directory changed before open"
            )
        budget.reserve(path)
        budget.record(
            {"path": str(path), "kind": "directory", "custody": _custody(before)}
        )
        yield fd
        current = os.stat(
            path if parent is None else name, dir_fd=parent, follow_symlinks=False
        )
        intake._safe_path(path)
        _require(
            _custody(before) == _custody(os.fstat(fd)) == _custody(current),
            "Retained directory changed during inventory",
        )
    finally:
        os.close(fd)


def _entries(fd, budget):
    result = {}
    with os.scandir(fd) as stream:
        for entry in stream:
            budget.entry(entry.name)
            info = entry.stat(follow_symlinks=False)
            _require(
                not stat.S_ISLNK(info.st_mode), "Symlink in declared retained scope"
            )
            result[entry.name] = _custody(info)
    return result


def _file(fd, name, path, expected, budget, *, pdf=False):
    """Single bounded no-follow stable read: actual SHA256 and MD5, not declarations."""
    budget.reserve(path, expected["size"], pdf)
    handle = os.open(
        name,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_NOATIME", 0),
        dir_fd=fd,
    )
    try:
        before = os.fstat(handle)
        _require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.getuid()
            and before.st_nlink == 1
            and before.st_mode & 0o077 == 0
            and _custody(before) == expected,
            "Retained file custody changed",
        )
        sha = hashlib.sha256()
        md5 = hashlib.md5(usedforsecurity=False)
        raw = bytearray()
        prefix, count = b"", 0
        while count <= before.st_size:
            chunk = os.read(handle, min(65536, before.st_size + 1 - count))
            if not chunk:
                break
            count += len(chunk)
            _require(count <= before.st_size, "Retained file grew during read")
            sha.update(chunk)
            md5.update(chunk)
            if len(prefix) < 5:
                prefix = (prefix + chunk)[:5]
            if not pdf:
                raw.extend(chunk)
        current = os.stat(name, dir_fd=fd, follow_symlinks=False)
        _require(
            count == before.st_size
            and _custody(before) == _custody(os.fstat(handle)) == _custody(current),
            "Retained file changed during read",
        )
        result = {
            "path": str(path),
            "kind": "pdf" if pdf else "json",
            "custody": _custody(before),
            "byte_size": count,
            "sha256": sha.hexdigest(),
        }
        if pdf:
            result.update({"md5": md5.hexdigest(), "pdf_header": prefix == b"%PDF-"})
        budget.record(result)
        return result, bytes(raw) if not pdf else None
    finally:
        os.close(handle)


def _json_record(fd, name, path, entries, budget):
    record, raw = _file(fd, name, path, entries[name], budget)
    try:
        return record, native.parse(raw)
    except ValueError:
        return record, None  # Committed malformed bytes remain unresolved holds.


def _deny_pdf(pdfs, identity, source_sha=None):
    previous = pdfs.get(identity)
    _require(
        previous is None or source_sha is None or previous == source_sha,
        "Conflicting independently observed retained PDF identity",
    )
    if identity not in pdfs or source_sha is not None:
        pdfs[identity] = source_sha


def _paper_inventory(
    fd, path, key, library_id, budget, pdfs, unresolved, proven, pending
):
    entries = _entries(fd, budget)
    selected_runs, metadata, seeds = {}, {}, {}
    hold_start = len(unresolved)
    declared_identity = None
    missing_intent_reason = None

    def hold(reason):
        budget.reserve(path)
        unresolved.append({"item_key": key, "path": str(path), "reason": reason})

    if any(name.lower().endswith(".pdf") and name != "source.pdf" for name in entries):
        hold("unaccounted-retained-pdf-role")
    # Independently census every run BEFORE considering whether a manifest exists.
    if "runs" in entries:
        with _directory(
            path / "runs", budget, parent=fd, name="runs", expected=entries["runs"]
        ) as runs_fd:
            runs = _entries(runs_fd, budget)
            for run_name in sorted(runs):  # Entries already charged and bounded.
                with _directory(
                    path / "runs" / run_name,
                    budget,
                    parent=runs_fd,
                    name=run_name,
                    expected=runs[run_name],
                ) as run_fd:
                    files = _entries(run_fd, budget)
                    values, role_records = {}, {}
                    if any(name.lower().endswith(".pdf") for name in files):
                        hold("unaccounted-run-pdf-role")
                    for role in (
                        "00-selected.json",
                        "01-download-started.json",
                        "01-download-verified.json",
                    ):
                        if role in files:
                            role_records[role], values[role] = _json_record(
                                run_fd,
                                role,
                                path / "runs" / run_name / role,
                                files,
                                budget,
                            )
                    for role in values:
                        seeds[path / "runs" / run_name / role] = (
                            role_records[role],
                            values[role],
                        )
                    value = values.get("00-selected.json")
                    if value is None:
                        hold("run-without-valid-selection")
                        continue
                    try:
                        binding = ordinary_bindings(
                            value,
                            tag=value["item"]["data"]["tags"][0]["tag"],
                            library_id=library_id,
                        )
                        # Parent key, not tags[0], determines retained identity. The
                        # exact tag above is merely one genuine tag on that parent.
                        _require(
                            binding["item_key"] == key,
                            "Retained selection parent mismatch",
                        )
                    except (
                        ValueError,
                        KeyError,
                        TypeError,
                        IndexError,
                        AttributeError,
                    ):
                        hold("unresolved-selection-identity")
                        continue
                    pdf_id = (
                        binding["expected_pdf_md5"]
                        + ":"
                        + str(binding["expected_pdf_size"])
                    )
                    _deny_pdf(pdfs, pdf_id)  # Valid MD5/size deny, SHA still UNKNOWN.
                    selected_runs[run_name] = {
                        "binding": binding,
                        "pdf_id": pdf_id,
                        "selected": value,
                        "selected_sha256": role_records["00-selected.json"]["sha256"],
                        "members": tuple(sorted(files)),
                        "download_started": values.get("01-download-started.json"),
                    }
                    for role, receipt in values.items():
                        if role == "00-selected.json":
                            continue
                        if not isinstance(receipt, dict) or any(
                            receipt.get(k) != v
                            for k, v in (
                                ("run_id", run_name),
                                ("library_type", "user"),
                                ("library_id", library_id),
                                ("item_key", key),
                                ("attachment_key", binding["attachment_key"]),
                                ("item_version", binding["expected_item_version"]),
                                (
                                    "attachment_version",
                                    binding["expected_attachment_version"],
                                ),
                            )
                        ):
                            hold("download-receipt-selection-mismatch")
                        elif role == "01-download-verified.json" and receipt.get(
                            "source_identity"
                        ) != {
                            "byte_size": binding["expected_pdf_size"],
                            "md5": binding["expected_pdf_md5"],
                        }:
                            hold("download-verification-identity-mismatch")
    for role in ("manifest.json", "reservation.json"):
        if role in entries:
            record, metadata[role] = _json_record(
                fd, role, path / role, entries, budget
            )
            seeds[path / role] = (record, metadata[role])
    actual_pdf = None
    if "source.pdf" in entries:
        actual_pdf, _ = _file(
            fd,
            "source.pdf",
            path / "source.pdf",
            entries["source.pdf"],
            budget,
            pdf=True,
        )
        pdf_id = actual_pdf["md5"] + ":" + str(actual_pdf["byte_size"])
        _deny_pdf(pdfs, pdf_id, actual_pdf["sha256"])
        if not actual_pdf["pdf_header"]:
            hold("retained-source-not-complete-pdf")
    manifest = metadata.get("manifest.json")
    if not isinstance(manifest, dict):
        hold("missing-or-malformed-manifest")
    elif not selected_runs:
        hold("manifest-without-valid-retained-selection")
    else:
        run_id = manifest.get("run_id")
        selected = selected_runs.get(run_id) if isinstance(run_id, str) else None
        if selected is None:
            hold("manifest-selection-run-mismatch")
        else:
            binding = selected["binding"]
            source = manifest.get("source", {})
            relation = isinstance(source, dict) and all(
                manifest.get(k) == v
                for k, v in (
                    ("schema_version", "millefeuille-standalone-source-pack/v1"),
                    ("library_type", "user"),
                    ("library_id", library_id),
                    ("item_key", key),
                    ("attachment_key", binding["attachment_key"]),
                    ("item_version", binding["expected_item_version"]),
                    ("attachment_version", binding["expected_attachment_version"]),
                )
            )
            provenance = manifest.get("provenance")
            relation = (
                relation
                and source.get("ref") == "source.pdf"
                and isinstance(provenance, dict)
                and provenance.get("selection_ref")
                == "runs/" + str(run_id) + "/00-selected.json"
            )
            if (
                relation
                and type(source.get("byte_size")) is int
                and source["byte_size"] == binding["expected_pdf_size"]
                and isinstance(source.get("sha256"), str)
                and len(source["sha256"]) == 64
                and all(c in "0123456789abcdef" for c in source["sha256"])
            ):
                # Original metadata supplies DENY identity only. This does NOT
                # assert that the missing PDF exists or was validly retired.
                declared_identity = (str(path), selected["pdf_id"], source["sha256"])
            if not relation:
                hold("manifest-source-selection-relationship-mismatch")
            elif actual_pdf is None:
                hold("manifest-source-pdf-missing")
            elif not (
                source.get("sha256") == actual_pdf["sha256"]
                and type(source.get("byte_size")) is int
                and source["byte_size"]
                == actual_pdf["byte_size"]
                == binding["expected_pdf_size"]
                and actual_pdf["md5"] == binding["expected_pdf_md5"]
            ):
                hold("manifest-source-pdf-custody-mismatch")
            else:
                _deny_pdf(pdfs, selected["pdf_id"], actual_pdf["sha256"])
    if actual_pdf is None and selected_runs:
        hold("selected-source-pdf-unavailable")
    if actual_pdf is not None and any(
        row["binding"]["expected_pdf_md5"] != actual_pdf["md5"]
        or row["binding"]["expected_pdf_size"] != actual_pdf["byte_size"]
        for row in selected_runs.values()
    ):
        hold("retained-run-source-custody-unresolved")
    if not selected_runs and actual_pdf is None:
        hold("retained-paper-pdf-identity-unknown")
    reservation = metadata.get("reservation.json")
    if "reservation.json" in metadata and (
        not isinstance(reservation, dict)
        or reservation.get("library_id") != library_id
        or reservation.get("item_key") != key
        or not isinstance(reservation.get("run_id"), str)
        or reservation.get("run_id") not in selected_runs
    ):
        hold("reservation-selection-mismatch")

    if actual_pdf is None and isinstance(manifest, dict):
        selected = selected_runs.get(manifest.get("run_id"))
        if selected is not None and isinstance(reservation, dict):
            try:
                proof = historical.prove(
                    SimpleNamespace(
                        _directory=_directory,
                        _entries=_entries,
                        _file=_file,
                        ProcessError=ProcessError,
                    ),
                    fd,
                    path,
                    entries,
                    budget,
                    seeds,
                    manifest,
                    reservation,
                    selected,
                )
            except historical.UnprovedError as error:
                reason = "historical-retention-unproved: " + str(error)
                hold(reason)
                if str(error) == "missing original artifact: " + str(
                    path / "runs" / manifest["run_id"] / "07-retention-intent.json"
                ):
                    missing_intent_reason = reason
            else:
                removable = {
                    "manifest-source-pdf-missing",
                    "selected-source-pdf-unavailable",
                }
                unresolved[:] = [
                    r
                    for r in unresolved
                    if not (r.get("path") == str(path) and r["reason"] in removable)
                ]
                _deny_pdf(pdfs, selected["pdf_id"], proof["source_sha256"])
                budget.evidence(proof)
                proven.append(proof)
    elif (
        actual_pdf is None
        and "manifest.json" not in entries
        and len(selected_runs) == 1
    ):
        run_id, selected = next(iter(selected_runs.items()))
        if (
            isinstance(reservation, dict)
            and set(reservation) == set(historical.FIELDS)
            and reservation == selected["download_started"]
            and reservation.get("run_id") == run_id
            and reservation.get("max_items") == 1
            and reservation.get("zotero_writeback") == "none"
            and set(selected["members"])
            == {"00-selected.json", "01-download-started.json"}
            and set(entries) == {"reservation.json", "runs"}
        ):
            budget.reserve(path)
            pending.append(
                {
                    "paper": str(path),
                    "run_id": run_id,
                    "library_id": library_id,
                    "item_key": key,
                    "selected_sha256": selected["selected_sha256"],
                    "alias_key": list(
                        historical.alias_key(
                            selected["selected_sha256"], selected["binding"], library_id
                        )
                    ),
                }
            )

    # Separate missing completion evidence from unknown asset identity. Every
    # hold stays UNKNOWN/unaccepted; only this exact, fully bound missing-07
    # case can cease blocking unrelated candidates through the existing DENY.
    if (
        declared_identity is not None
        and missing_intent_reason is not None
        and isinstance(reservation, dict)
        and all(
            reservation[k] == manifest.get(k)
            for k in (
                "library_type",
                "library_id",
                "item_key",
                "run_id",
                "attachment_key",
                "item_version",
                "attachment_version",
            )
            if k in reservation and k in manifest
        )
        and all(
            record["reason"]
            in {
                "manifest-source-pdf-missing",
                "selected-source-pdf-unavailable",
                missing_intent_reason,
            }
            for record in unresolved[hold_start:]
        )
        and declared_identity[1] in pdfs
    ):
        # The old global gate also covered PDFs outside the named source. Use
        # existing descriptor census/hash helpers to ensure this exception does
        # not hide one. Do not add identities, waive custody, or accept cleanup.
        with ExitStack() as stack:
            directories = [(path, fd, entries)]
            while directories:
                parent, parent_fd, members = directories.pop()
                for name, custody in sorted(members.items()):
                    child = parent / name
                    if stat.S_ISDIR(custody["mode"]):
                        child_fd = stack.enter_context(
                            _directory(
                                child,
                                budget,
                                parent=parent_fd,
                                name=name,
                                expected=custody,
                            )
                        )
                        directories.append(
                            (child, child_fd, _entries(child_fd, budget))
                        )
                    elif not stat.S_ISREG(custody["mode"]):
                        return None
                    elif child.suffix.lower() == ".pdf":
                        record, _ = _file(
                            parent_fd, name, child, custody, budget, pdf=True
                        )
                        pdf_id = record["md5"] + ":" + str(record["byte_size"])
                        if (
                            not record["pdf_header"]
                            or pdf_id not in pdfs
                            or (
                                pdfs[pdf_id] is not None
                                and record["sha256"] != pdfs[pdf_id]
                            )
                            or (
                                pdf_id == declared_identity[1]
                                and record["sha256"] != declared_identity[2]
                            )
                        ):
                            return None
        return declared_identity
    return None


def capture_retained_scope(
    *,
    library_id,
    roots,
    taxonomy_store,
    excluded_keys=(),
    taxonomy_stores=(),
):
    """Bounded declared custody/deny observations, never recovery authority."""
    _library(library_id)
    roots = _values(roots, lambda p: str(intake._safe_path(p)))
    _require(roots, "Declare at least one retained root")
    store = str(intake._safe_path(taxonomy_store))
    stores = _values(
        chain((store,), taxonomy_stores), lambda p: str(intake._safe_path(p))
    )
    excluded_keys = _values(excluded_keys, intake._key)
    blocked = set(excluded_keys)
    budget = _Inventory()
    pdfs, directories, unresolved = {}, [], []
    proven, pending, identity_only = [], [], []
    observed_keys, custody_keys = set(), set()
    prefix = "user-" + library_id + "-"
    for name in roots:
        root = Path(name)
        with _directory(root, budget) as root_fd:
            entries = _entries(root_fd, budget)
            for child in sorted(entries):
                path = root / child
                if child.startswith(prefix):
                    key = intake._key(child[len(prefix) :])
                    blocked.add(key)
                    observed_keys.add(key)
                    directories.append(str(path))
                    with _directory(
                        path,
                        budget,
                        parent=root_fd,
                        name=child,
                        expected=entries[child],
                    ) as paper_fd:
                        declared = _paper_inventory(
                            paper_fd,
                            path,
                            key,
                            library_id,
                            budget,
                            pdfs,
                            unresolved,
                            proven,
                            pending,
                        )
                        if declared is not None:
                            identity_only.append(declared)
                elif child.startswith(
                    ("UNRESOLVED-", "HELD-", "FINAL-HELD-")
                ) and child.endswith(".json"):
                    _, value = _json_record(root_fd, child, path, entries, budget)
                    _require(
                        isinstance(value, dict), "Unresolved malformed retained hold"
                    )
                    key = intake._key(
                        value.get("item_key", path.stem.rsplit("-", 1)[-1])
                    )
                    _require(
                        value.get("library_id", library_id) == library_id,
                        "Retained hold library mismatch",
                    )
                    blocked.add(key)
                    custody_keys.add(key)
    for name in stores:
        declared_store = Path(name)
        with _directory(declared_store, budget) as store_fd:
            entries = _entries(store_fd, budget)
            for role in ("current.json", "initialization.json"):
                if role in entries:
                    _json_record(store_fd, role, declared_store / role, entries, budget)
            if "paper-lifecycle-ownership" not in entries:
                continue
            ownership = declared_store / "paper-lifecycle-ownership"
            with _directory(
                ownership,
                budget,
                parent=store_fd,
                name="paper-lifecycle-ownership",
                expected=entries["paper-lifecycle-ownership"],
            ) as owner_fd:
                fences = _entries(owner_fd, budget)
                for child in sorted(fences):
                    if child.startswith(library_id + "-") and child.endswith(
                        ".successors"
                    ):
                        _require(
                            child.removesuffix(".successors") + ".json" in fences,
                            "Orphan ownership successors; alias custody unresolved",
                        )
                    if not (
                        child.startswith(library_id + "-") and child.endswith(".json")
                    ):
                        continue
                    key = intake._key(child[len(library_id) + 1 : -5])
                    fence = ownership / child
                    _, value = _json_record(owner_fd, child, fence, fences, budget)
                    _require(
                        isinstance(value, dict)
                        and value.get("library_id") == library_id
                        and value.get("item_key") == key,
                        "Retained ownership identity mismatch",
                    )
                    _require(
                        str(intake._safe_path(value["output_dir"])) in roots,
                        "Declare every retained ownership output root",
                    )
                    blocked.add(key)
                    custody_keys.add(key)
                    successor_name = child[:-5] + ".successors"
                    if successor_name in fences:
                        with _directory(
                            ownership / successor_name,
                            budget,
                            parent=owner_fd,
                            name=successor_name,
                            expected=fences[successor_name],
                        ) as successor_fd:
                            successors = _entries(successor_fd, budget)
                            for item in sorted(successors):
                                _require(
                                    item.endswith(".json"),
                                    "Unknown ownership successor",
                                )
                                _, value = _json_record(
                                    successor_fd,
                                    item,
                                    ownership / successor_name / item,
                                    successors,
                                    budget,
                                )
                                value = value["successor"]
                                _require(
                                    value.get("library_id") == library_id
                                    and value.get("item_key") == key,
                                    "Successor identity mismatch",
                                )
                                _require(
                                    str(intake._safe_path(value["output_dir"]))
                                    in roots,
                                    "Declare every retained successor output root",
                                )
    for key in sorted(custody_keys - observed_keys):
        budget.reserve(key)
        unresolved.append(
            {"item_key": key, "reason": "retained-custody-reference-without-paper"}
        )
    unknown = historical.cover_unknown(pending, proven, unresolved, budget)
    # Check declared DENY metadata against each other and every independently
    # observed SHA using the existing conflict guard. Do not upgrade pdfs or
    # historical_retention with unproved custody/completion assertions.
    identities = dict(pdfs)
    for _, pdf_id, declared_sha in identity_only:
        _deny_pdf(identities, pdf_id, declared_sha)
    covered_paths = {path for path, _, _ in identity_only}
    body = {
        "schema": SCOPE_SCHEMA,
        "library_type": "user",
        "library_id": library_id,
        "roots": roots,
        "taxonomy_store": store,
        "taxonomy_stores": stores,
        "excluded_keys": excluded_keys,
        "blocked_keys": sorted(blocked),
        "paper_directories": sorted(directories),
        "records": sorted(budget.records, key=lambda r: (r["path"], r["kind"])),
        "pdf_identities": pdfs,
        "historical_retention": proven,
        "unknown_attempts": unknown,
        "unresolved_holds": unresolved,
        "alias_eligibility_complete": not any(
            hold.get("path") not in covered_paths for hold in unresolved
        ),
    }
    return _seal(body, "scope_sha256")


def _refresh_scope(scope, library_id):
    _checked(scope, "scope_sha256")
    _require(
        scope["schema"] == SCOPE_SCHEMA
        and scope["library_type"] == "user"
        and scope["library_id"] == library_id,
        "Retained scope library mismatch",
    )
    fresh = capture_retained_scope(
        library_id=library_id,
        roots=scope["roots"],
        taxonomy_store=scope["taxonomy_store"],
        excluded_keys=scope["excluded_keys"],
        taxonomy_stores=scope["taxonomy_stores"],
    )
    _require(fresh == scope, "Retained scope changed; inspect and select again")
    _require(
        scope.get("alias_eligibility_complete") is True,
        "Retained PDF custody unresolved; no candidate alias eligibility",
    )


def validate_record(row, library_id):
    """Validate actual ordinary Zotero envelope using the existing projector."""
    _require(isinstance(row, dict), "Invalid Zotero item envelope")
    key = intake._key(row.get("key"))
    identity = _identity({"library_type": "user", "library_id": library_id, "key": key})
    native.item_identity(row, key, library_id)
    _require(
        type(row["library"]["id"]) is int
        and type(row["data"]["version"]) is int
        and type(row["version"]) is int
        and 1 <= row["version"] <= 9007199254740991,
        "Invalid item version/library",
    )
    if row["data"].get("itemType") in ("attachment", "note"):
        # _project/_snapshot is intentionally PARENT-only. Use the ordinary
        # child envelope identity validator, not a manufactured parent proof.
        return {"data": row["data"]}, None
    return _project(identity, _wire(row), row.get("version"))


async def _read(url, pages):
    # Re-check the SAME invocation generation/expiry at every GET handoff.
    secret = credential_value("ZOTERO_READ_KEY", stage="discovery")
    _require(
        isinstance(secret, str) and re.fullmatch(r"[A-Za-z0-9]{1,128}", secret),
        "Library-readable Zotero credential required",
    )
    metadata = {}
    raw = await intake._get(url, secret, cap=None, response_metadata=metadata)
    value = intake._json(raw)
    metadata["request_path"] = url.removeprefix("https://api.zotero.org")
    metadata["sha256"] = hashlib.sha256(raw).hexdigest()
    metadata["raw_utf8"] = raw.decode("utf-8")
    pages.append(metadata)
    return value, metadata


def _header(value, name):
    raw = value.get(name)
    _require(
        isinstance(raw, str) and re.fullmatch(r"[0-9]{1,16}", raw),
        "Zotero pagination metadata missing",
    )
    return int(raw)


async def _paged(base, query, *, limit, page_size, pages, version=None):
    rows, seen, total, observed = [], set(), None, version
    while total is None or len(rows) < total:
        size = min(page_size, limit - len(rows))
        if size <= 0:
            return rows, total, observed, False
        value, metadata = await _read(
            base
            + "?"
            + urlencode(
                {
                    **query,
                    "start": len(rows),
                    "limit": size,
                    "format": "json",
                    "sort": "dateAdded",
                    "direction": "asc",
                }
            ),
            pages,
        )
        current = _header(metadata, "last_modified_version")
        count = _header(metadata, "total_results")
        _require(
            current >= 0 and (observed is None or current == observed),
            "Zotero library changed during selection; no partial admission",
        )
        _require(total is None or total == count, "Zotero result count changed")
        observed, total = current, count
        _require(
            isinstance(value, list)
            and len(value) == min(size, max(0, total - len(rows))),
            "Incomplete Zotero page",
        )
        for row in value:
            _require(isinstance(row, dict), "Invalid paginated Zotero envelope")
            key = intake._key(row.get("key"))
            _require(
                key not in seen, "Repeated Zotero page identity; pagination incomplete"
            )
            seen.add(key)
            rows.append(row)
        if not value:
            break
    return rows, total, observed, True


def children_records(selected):
    """Parse the existing complete raw/page transcript, never invent children."""
    raw = selected["children_raw_utf8"].encode("utf-8")
    _require(
        hashlib.sha256(raw).hexdigest() == selected["children_sha256"],
        "Children raw proof mismatch",
    )
    children = intake._json(raw)
    _require(isinstance(children, list), "Complete children list required")
    pages = selected["children_pages"]
    _require(isinstance(pages, list) and pages, "Children page proof required")
    observed, total, version = [], None, None
    for page in pages:
        page_raw = page["raw_utf8"].encode("utf-8")
        _require(
            hashlib.sha256(page_raw).hexdigest() == page["sha256"],
            "Children page hash mismatch",
        )
        rows = intake._json(page_raw)
        count = _header(page, "total_results")
        current = _header(page, "last_modified_version")
        _require(
            isinstance(rows, list)
            and (total is None or count == total)
            and (version is None or current == version),
            "Changed/incomplete children transcript",
        )
        if "start" in page:
            _require(
                type(page["start"]) is int and page["start"] == len(observed),
                "Children page offset mismatch",
            )
        _require(
            len(observed) + len(rows) <= count
            and (rows or (count == 0 and not observed and len(pages) == 1)),
            "Incomplete children page",
        )
        observed.extend(rows)
        total, version = count, current
    _require(
        len(observed) == total and observed == children,
        "Incomplete or reordered children transcript",
    )
    return children


def ordinary_bindings(selected, *, tag, library_id):
    """Exact, ordinary per-item argument bindings, without live/write approval."""
    item, attachment = selected["item"], selected["attachment"]
    validate_record(item, library_id)
    validate_record(attachment, library_id)
    _require(
        item["data"].get("itemType") not in ("note", "attachment")
        and not item["data"].get("parentItem"),
        "Parent paper required",
    )
    _require(
        tag
        in {t.get("tag") for t in item["data"].get("tags", []) if isinstance(t, dict)},
        "Frozen parent lacks exact input tag",
    )
    _require(
        attachment["data"].get("itemType") == "attachment"
        and attachment["data"].get("contentType") == "application/pdf"
        and attachment["data"].get("linkMode") in ("imported_file", "imported_url"),
        "Stored PDF attachment required",
    )
    parent_raw = selected["discovery_raw_utf8"].encode("utf-8")
    children_raw = selected["children_raw_utf8"].encode("utf-8")
    _require(
        hashlib.sha256(parent_raw).hexdigest() == selected["discovery_sha256"]
        and intake._json(parent_raw) == item,
        "Parent raw proof mismatch",
    )
    _require(
        hashlib.sha256(children_raw).hexdigest() == selected["children_sha256"],
        "Children raw proof mismatch",
    )
    children = intake._json(children_raw)
    _require(isinstance(children, list), "Complete children list required")
    pdfs, seen = [], set()
    for child in children:
        validate_record(child, library_id)
        _require(
            child["key"] not in seen and child["data"].get("parentItem") == item["key"],
            "Frozen child identity mismatch",
        )
        seen.add(child["key"])
        if (
            child["data"].get("itemType") == "attachment"
            and child["data"].get("contentType") == "application/pdf"
        ):
            pdfs.append(child)
    _require(
        len(pdfs) == 1
        and pdfs[0]["key"] == attachment["key"]
        and pdfs[0]["data"] == attachment["data"],
        "Ambiguous frozen PDF selection",
    )
    pdf = intake._selected_pdf_identity(selected, SimpleNamespace())
    return {
        "item_key": item["key"],
        "attachment_key": attachment["key"],
        "expected_attachment_key": attachment["key"],
        "expected_item_version": item["version"],
        "expected_attachment_version": attachment["version"],
        "expected_pdf_size": pdf["byte_size"],
        "expected_pdf_md5": pdf["md5"],
        "expected_source_sha256": None,
        "tag": _tag(tag),
        "library_type": "user",
        "max_items": 1,
    }


async def select_tagged(
    *,
    tag,
    library_id,
    selection_limit,
    scan_limit,
    retained_scope,
    exclude_tags=(),
    page_size=100,
    child_limit=1000,
):
    """Enumerate a finite exact-tag user-library selection, GET-only.

    Page incompleteness never becomes an executable prefix. Selection limit,
    enumeration bound and eventual execution concurrency are separate values.
    """
    _tag(tag)
    _library(library_id)
    _require(
        os.environ.get("ZOTERO_LIBRARY_ID") == library_id,
        "Selection must use the invocation credential library",
    )
    _integer(selection_limit, 1, 10000, "Finite selection limit required")
    _integer(
        scan_limit,
        selection_limit,
        10000,
        "Finite scan limit must cover selection limit",
    )
    _integer(page_size, 1, 100, "Zotero page size must be one to 100")
    _integer(child_limit, 1, 10000, "Finite child enumeration limit required")
    exclude_tags = sorted({_tag(t) for t in exclude_tags})
    _refresh_scope(retained_scope, library_id)
    pages = _Pages()
    base = "https://api.zotero.org/users/" + library_id
    # Leading minus/OR operators have server-side tag expression semantics.
    # Enumerate top-level rows without that filter rather than misquery an exact tag.
    query = {} if tag.startswith("-") or "||" in tag else {"tag": tag}
    rows, total, version, complete = await _paged(
        base + "/items/top",
        query,
        limit=scan_limit,
        page_size=page_size,
        pages=pages,
    )
    exact_rows, query_rejected = [], []
    for row in rows:
        observed, _ = validate_record(row, library_id)
        data = observed["data"]
        tags = {t.get("tag") for t in data.get("tags", []) if isinstance(t, dict)}
        if data.get("itemType") in ("attachment", "note") or data.get("parentItem"):
            query_rejected.append(
                {"item_key": row["key"], "reason": "not-parent-paper"}
            )
        elif tag not in tags:
            query_rejected.append(
                {"item_key": row["key"], "reason": "not-exact-input-tag"}
            )
        else:
            exact_rows.append(row)
    candidates, skipped = [], []
    pdf_seen = set(retained_scope["pdf_identities"])
    blocked = set(retained_scope["blocked_keys"])
    if complete:
        for row in sorted(exact_rows, key=lambda r: r["key"]):
            snapshot, _ = validate_record(row, library_id)
            key, data = row["key"], snapshot["data"]
            tags = {t.get("tag") for t in data.get("tags", []) if isinstance(t, dict)}
            reason = None
            if data.get("itemType") in ("attachment", "note") or data.get("parentItem"):
                reason = "not-parent-paper"
            elif tag not in tags:
                reason = "not-exact-input-tag"
            elif set(exclude_tags) & tags:
                reason = "excluded-tag"
            elif key in blocked:
                reason = "retained-completed-held-or-unknown"
            if reason:
                skipped.append({"item_key": key, "reason": reason})
                continue
            if len(candidates) >= selection_limit:
                continue
            item, parent_read = await _read(base + "/items/" + key, pages)
            _, proof = validate_record(item, library_id)
            _require(
                item["data"] == row["data"] and item["version"] == row["version"],
                "Selected parent changed during enumeration",
            )
            child_page_start = len(pages)
            children, _, _, child_complete = await _paged(
                base + "/items/" + key + "/children",
                {},
                limit=child_limit,
                page_size=page_size,
                pages=pages,
                version=version,
            )
            child_pages = pages[child_page_start:]
            if not child_complete:
                skipped.append(
                    {"item_key": key, "reason": "children-enumeration-limit"}
                )
                continue
            pdfs = []
            for child in children:
                validate_record(child, library_id)
                child_data = child["data"]
                _require(child_data.get("parentItem") == key, "Child parent mismatch")
                if (
                    child_data.get("itemType") == "attachment"
                    and child_data.get("contentType") == "application/pdf"
                ):
                    pdfs.append(child)
            if len(pdfs) != 1:
                skipped.append(
                    {
                        "item_key": key,
                        "reason": "missing-or-multiple-pdfs",
                        "pdf_attachment_keys": sorted(c["key"] for c in pdfs),
                    }
                )
                continue
            attachment = pdfs[0]
            if attachment["data"].get("linkMode") not in (
                "imported_file",
                "imported_url",
            ):
                skipped.append({"item_key": key, "reason": "pdf-not-zotero-stored"})
                continue
            fresh, _ = await _read(base + "/items/" + attachment["key"], pages)
            validate_record(fresh, library_id)
            _require(
                fresh["data"] == attachment["data"]
                and fresh["version"] == attachment["version"],
                "Selected attachment changed during enumeration",
            )
            selected = {
                "item": item,
                "item_proof": proof,
                "attachment": fresh,
                "discovery_raw_utf8": parent_read["raw_utf8"],
                "discovery_sha256": parent_read["sha256"],
                "children_raw_utf8": _wire(children).decode(),
                "children_sha256": hashlib.sha256(_wire(children)).hexdigest(),
                "children_pages": child_pages,
            }
            binding = ordinary_bindings(selected, tag=tag, library_id=library_id)
            pdf_id = (
                binding["expected_pdf_md5"] + ":" + str(binding["expected_pdf_size"])
            )
            if pdf_id in pdf_seen:
                skipped.append({"item_key": key, "reason": "duplicate-or-retained-pdf"})
                continue
            pdf_seen.add(pdf_id)
            identity = {
                name: binding[name]
                for name in (
                    "attachment_key",
                    "expected_attachment_key",
                    "expected_item_version",
                    "expected_attachment_version",
                    "expected_pdf_size",
                    "expected_pdf_md5",
                )
            }
            candidates.append({**binding, "identity": identity, "selected": selected})
        # An independent final collection GET detects library mutation since page one.
        _, final_total, final_version, _ = await _paged(
            base + "/items/top",
            query,
            limit=1,
            page_size=1,
            pages=pages,
            version=version,
        )
        _require(
            final_version == version and final_total == total,
            "Zotero library changed before selection freeze",
        )
    _refresh_scope(retained_scope, library_id)
    body = {
        "schema": SCHEMA,
        "created_at": datetime.now(UTC).isoformat(),
        "library_type": "user",
        "library_id": library_id,
        "tag": tag,
        "exclude_tags": exclude_tags,
        "selection_limit": selection_limit,
        "scan_limit": scan_limit,
        "page_size": page_size,
        "child_limit": child_limit,
        "retained_scope": retained_scope,
        "library_version": version,
        "complete": complete,
        "status": "selected" if candidates else ("empty" if complete else "incomplete"),
        "candidates": candidates,
        "skipped": skipped,
        "query_rejected": query_rejected,
        "query_filter": query,
        "pages": pages,
        "counts": {
            "matched": len(exact_rows) if complete else None,
            "observed_matching": len(exact_rows),
            "query_total": total,
            "selected": len(candidates),
            "skipped": len(skipped),
            "unprocessed": len(exact_rows) - len(candidates) - len(skipped)
            if complete
            else None,
        },
        "provider_calls": 0,
        "zotero_writeback": "none",
    }
    result = _seal(body, "snapshot_sha256")
    return result


def _validate_frozen_selection(
    snapshot,
    *,
    tag,
    library_id,
    selection_limit,
    scan_limit,
    retained_scope,
    exclude_tags=(),
    page_size=100,
    child_limit=1000,
):
    _checked(snapshot, "snapshot_sha256")
    _require(
        snapshot.get("schema") == SCHEMA and snapshot.get("complete") is True,
        "Incomplete tagged selection is not executable",
    )
    for name, expected in (
        ("tag", tag),
        ("library_id", library_id),
        ("selection_limit", selection_limit),
        ("scan_limit", scan_limit),
        ("retained_scope", retained_scope),
        ("exclude_tags", sorted({_tag(t) for t in exclude_tags})),
        ("page_size", page_size),
        ("child_limit", child_limit),
    ):
        _require(
            snapshot.get(name) == expected, "Frozen selection scope/bounds mismatch"
        )
    _require(snapshot.get("library_type") == "user", "User-library selection required")
    _require(
        snapshot.get("provider_calls") == 0
        and snapshot.get("zotero_writeback") == "none",
        "Selection cannot contain execution effects",
    )
    keys, pdfs = set(), set()
    for candidate in snapshot["candidates"]:
        binding = ordinary_bindings(
            candidate["selected"], tag=tag, library_id=library_id
        )
        _require(
            all(candidate.get(k) == v for k, v in binding.items()),
            "Candidate binding changed",
        )
        expected_identity = {
            name: binding[name]
            for name in (
                "attachment_key",
                "expected_attachment_key",
                "expected_item_version",
                "expected_attachment_version",
                "expected_pdf_size",
                "expected_pdf_md5",
            )
        }
        _require(
            candidate.get("identity") == expected_identity,
            "Worker identity binding mismatch",
        )
        _require(
            binding["item_key"] not in keys
            and binding["item_key"] not in retained_scope["blocked_keys"],
            "Repeated or retained candidate identity",
        )
        pdf = binding["expected_pdf_md5"] + ":" + str(binding["expected_pdf_size"])
        _require(
            pdf not in pdfs and pdf not in retained_scope["pdf_identities"],
            "Repeated or retained PDF",
        )
        tags = {
            t.get("tag")
            for t in candidate["selected"]["item"]["data"].get("tags", [])
            if isinstance(t, dict)
        }
        _require(
            not (set(snapshot["exclude_tags"]) & tags), "Excluded output-state tag"
        )
        keys.add(binding["item_key"])
        pdfs.add(pdf)
    _require(
        len(keys) <= selection_limit and snapshot["counts"]["selected"] == len(keys),
        "Candidate selection bound mismatch",
    )
    counts = snapshot["counts"]
    _require(
        all(
            type(counts.get(name)) is int and counts[name] >= 0
            for name in ("matched", "selected", "skipped", "unprocessed")
        )
        and counts["matched"]
        == counts["selected"] + counts["skipped"] + counts["unprocessed"]
        and counts["skipped"] == len(snapshot["skipped"]),
        "Selection count mismatch",
    )
    for page in snapshot["pages"]:
        _require(
            hashlib.sha256(page["raw_utf8"].encode("utf-8")).hexdigest()
            == page["sha256"],
            "Frozen discovery page hash mismatch",
        )
    return snapshot


def save_selection(path, snapshot):
    _checked(snapshot, "snapshot_sha256")
    path = intake._safe_path(path)
    native.save_new(path, snapshot)
    return {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "snapshot_sha256": snapshot["snapshot_sha256"],
    }


def load_selection(path):
    path = intake._safe_path(path)
    raw = native.read_bytes(path)
    return _checked(native.parse(raw), "snapshot_sha256")


def validate_selection(snapshot, **bounds):
    """Normal execution always refreshes custody; frozen validation is shared."""
    _refresh_scope(bounds["retained_scope"], bounds["library_id"])
    return _validate_frozen_selection(snapshot, **bounds)
