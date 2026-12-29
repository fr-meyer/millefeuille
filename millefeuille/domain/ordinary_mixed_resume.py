"""Same-intent mixed-wave recovery, never a new selection or science replay.

Plans are factual observations, NOT owner/source approval receipts. An explicit
current package digest on the real CLI authorizes the source successor; old
producer maps stay original and are independently checked against frozen source.
"""

import os
from pathlib import Path
import stat

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.ordinary_retained import directory_ref, pin, pin_directory, ref
from millefeuille.domain.postrun_reuse import _ref as state_ref
from millefeuille.domain.protected_recovery import protected_value

STATE = "MIXED_WAVE_SAME_INTENT"
SCHEMA = "millefeuille-native-mixed-wave-plan/v1"
RECORD = "mixed-wave-continuation.json"


def entries(path):
    from millefeuille.domain.ordinary_continue import _native_entries

    return _native_entries(path)


def inventory(root):
    files, dirs, todo = {}, {}, [Path(root)]
    while todo:
        path = todo.pop()
        dirs[str(path)] = directory_ref(path)
        for name, status in entries(path):
            child = path / name
            if stat.S_ISDIR(status.st_mode):
                todo.append(child)
            else:
                n.require(stat.S_ISREG(status.st_mode))
                files[str(child)] = ref(child)
    return files, dirs


def producer_check(pins, source):
    source = n.safe_path(source)
    n.require(type(pins) is dict and pins)
    for name, digest in pins.items():
        relative = Path(name)
        n.require(not relative.is_absolute() and ".." not in relative.parts)
        n.require(relative.parts[0] == "millefeuille")
        n.require(ref(n.safe_path(source / relative))["sha256"] == digest)
    return n.digest(pins)


def science_checkpoint(reference, row, config, producer_source):
    """Allow only sealed science + its definitive provider ledger and observers."""
    from millefeuille.domain.batch_reporting import _response
    from millefeuille.domain.deferred_final import RECEIPT, verify
    from millefeuille.domain.ordinary_continue import compare_selected

    n.require(state_ref(reference["path"]) == reference)
    from millefeuille.domain.parallel_stage_receipts import checked

    sealed = checked(reference)
    native_root = Path(sealed["run_dir"]) / "parallel-native"
    metadata = None
    if (
        Path(sealed["run_dir"]) / "native-science-import.json"
    ).exists() and not native_root.exists():
        from millefeuille.domain.native_science_import import checkpoint

        return checkpoint(reference, row, config)
    if native_root.exists():
        from millefeuille.domain.ordinary_seeded_prefix_resume import science_metadata

        metadata = science_metadata(reference, row, config, producer_source)
        if metadata is None:
            from millefeuille.domain.parallel_stage_receipts import checkpoint

            return checkpoint(reference, row, config, producer_source)
    if metadata is None:
        value = verify(reference["path"])
    else:
        from millefeuille.domain.ordinary_seeded_prefix_resume import (
            stopped_science_read,
        )

        value = stopped_science_read(reference, row, producer_source)
        n.require(value == sealed)  # exact original24+fixed suffix, never a new seal
    run = Path(value["run_dir"])
    paper = Path(config["output_dir"]) / (
        "user-" + config["library_id"] + "-" + row["item_key"]
    )
    n.require(run.parent.parent == paper and run.parent.name == "runs")
    n.require(value["binding"]["item_key"] == row["item_key"])
    n.require(value["binding"]["library_id"] == config["library_id"])
    compare_selected(
        row["selected"],
        n.load(run / "00-selected.json"),
        tag=config["tag"],
        library=config["library_id"],
    )
    from millefeuille.domain.deferred_final import source_pins

    if value["source_pins"] == source_pins():
        producer_source = Path(__file__).resolve().parents[2]
    producer_digest = producer_check(value["source_pins"], producer_source)
    files, dirs = inventory(paper)
    permitted = {
        str(paper / relative): digest for relative, digest in value["files"].items()
    }
    for path, digest in permitted.items():
        n.require(Path(path).is_relative_to(paper))
        n.require(files[path]["sha256"] == digest)
    permitted[str(run / RECEIPT)] = reference["sha256"]
    if metadata is not None:
        permitted.update(metadata)  # fixed authenticated binding only, no stages
    observations = paper / "pipeline-observations"
    pairs = {}
    for path in files:
        p = Path(path)
        if p.parent != observations:
            continue
        observation = n.load(p)
        n.require(observation["run_dir"] == str(run))
        n.require(observation["item_key"] == row["item_key"])
        n.require(observation["library_id"] == config["library_id"])
        n.require(observation["stage"] in ("ocr", "science"))
        n.require(observation["binding_sha256"] == n.digest(value["binding"]))
        pairs.setdefault(observation["observation_id"], []).append(observation)
        permitted[path] = files[path]["sha256"]
    for pair in pairs.values():
        n.require(len(pair) == 2)
        start = next(v for v in pair if "started_at" in v)
        end = next(v for v in pair if "ended_at" in v)
        n.require(end["ended_at"] >= start["started_at"])
        n.require(end["stage"] == start["stage"])
    n.require(set(files) == set(permitted))
    # No final-attempt/Decision/review/note/tag namespace can hide in empty dirs.
    expected_dirs = {str(paper)}
    for path in files:
        expected_dirs.update(
            str(p) for p in Path(path).parents if p.is_relative_to(paper)
        )
    n.require(set(dirs) == expected_dirs)
    request = run / "analysis/summary-request.json"
    response = request.with_name("summary-response.json")
    n.require(str(request) in files and str(response) in files)
    _response(request, response)  # Native response validator, not success counters.
    for path in files:
        p = Path(path)
        if p.name.endswith("-request.json") or p.name == "request.json":
            n.require(p == request)  # no hidden/ambiguous extra provider intent
    admission_paths = sorted(
        p for p in files if Path(p).parent.name == request.name + ".admission"
    )
    n.require(
        [Path(p).name for p in admission_paths]
        == [f"{i:06d}.json" for i in range(1, len(admission_paths) + 1)]
    )
    admissions = [n.load(p) for p in admission_paths]
    n.require(admissions and admissions[-1]["state"] == "DISPATCH_RESERVED")
    n.require(sum(p["state"] == "DISPATCH_RESERVED" for p in admissions) == 1)
    for i, record in enumerate(admissions, 1):
        n.require(record["schema"] == "millefeuille-transport-admission/v1")
        n.require(record["sequence"] == i)
        n.require(
            record["reason"] == "admitted"
            if record["state"] == "DISPATCH_RESERVED"
            else record["reason"] in ("Paused", "ResourceFloorError")
        )
    for admission_path in admission_paths:
        p = Path(admission_path)
        if p.parent.name != request.name + ".admission":
            continue
        record = n.load(p)
        n.require(record["request_sha256"] == files[str(request)]["sha256"])
        n.require(record["state"] in ("NOT_STARTED", "DISPATCH_RESERVED"))
    ocr = run / "ocr/direct-mistral"
    completed = n.load(run / "03-ocr-completed.json")
    n.require(completed["result"]["requested_model"] == "mistral-ocr-latest")
    cleanup = n.load(ocr / "cleanup.json")
    upload = n.load(ocr / "upload.json")
    provider = n.load(ocr / "provider-response.json")
    n.require(
        cleanup["status"] == "deleted" and cleanup["file_id"] == upload["file_id"]
    )
    n.require(
        type(provider["pages"]) is list and provider["pages"] and provider["model"]
    )
    return (
        {
            "mode": "sealed-science-resume",
            "science_receipt": reference,
            "run_dir": str(run),
            "producer_source_pins_sha256": producer_digest,
            "producer_source_root": str(producer_source),
        },
        files,
        dirs,
    )


def completed_pdf_custody(run, files, prior_files=None):
    """Original07/08 tombstones, never a fresh pin of an absent PDF.

    The exact pre-unlink native witness supplies all original identity fields.
    Where an earlier adoption exists, that ORIGINAL science custody must agree.
    This helper is also independently usable to check real retired artifacts.
    """
    from millefeuille.domain.ordinary_retained import FIELDS
    from millefeuille.domain.standalone_retention import (
        _pdf_paths,
        validate_completed_retention,
    )

    run = n.safe_path(run)
    paper = run.parent.parent
    binding = validate_completed_retention(run)
    n.require(binding["run_dir"] == str(run))
    intent_path = run / "07-retention-intent.json"
    intent = n.load(intent_path)
    witness = intent["successor_witness"]
    n.require(intent["successor_witness_sha256"] == n.digest(witness))
    n.require(witness["run_dir"] == str(run))
    n.require(witness["binding"] == n.load(paper / "reservation.json"))
    pdfs = {str(path) for path in _pdf_paths(run)}
    n.require(len(pdfs) == 2 and set(intent["files"]) == pdfs)
    retirement_refs = [
        ref(run / name)
        for name in ("07-retention-intent.json", "08-retention-completed.json")
    ]
    result = dict(files)
    for path in sorted(pdfs):
        n.require(path not in result and not os.path.lexists(path))
        witness_pin = witness["paper_files"][str(Path(path).relative_to(paper))]
        identity = witness_pin["identity"]
        n.require(set(identity) == {"st_" + field for field in FIELDS})
        original = {
            "path": path,
            "sha256": witness_pin["sha256"],
            "dev": str(identity["st_dev"]),
            "ino": str(identity["st_ino"]),
            "custody": {field: str(identity["st_" + field]) for field in FIELDS},
        }
        if prior_files is not None:
            n.require(path in prior_files)
            prior = prior_files[path]
            if prior.get("kind") == "retired-pdf":
                pin(prior)
                n.require(prior["run_dir"] == str(run))
                prior = prior["original"]
            n.require(original == prior)
        tombstone = {
            **original,
            "kind": "retired-pdf",
            "original": original,
            "run_dir": str(run),
            "retirement_refs": retirement_refs,
        }
        pin(tombstone)  # Native07/08/source hash + exact original stat + absence.
        result[path] = tombstone
    return result


def completed_checkpoint(
    reference, row, config, prior_adoption=None, *, producer_source=None
):
    """Full native completion authentication, then immutable read-only custody.

    Current existing files are denial-only pins, not a producer/science grant.
    Canonical completion is independently rederived before AND after inventory;
    the coordinator skips this checkpoint before any effect scope and Custody
    marks every completed-preserved key completion-only (including keep-PDF).
    """
    from millefeuille.domain.deferred_final import read_sealed, verify_completed
    from millefeuille.domain.ordinary_continue import compare_selected

    reader = None
    if prior_adoption is not None:
        prior_checkpoint = prior_adoption["final_checkpoint"]
        if prior_checkpoint["mode"] == "completed-preserved":
            n.require(prior_checkpoint["completed_reference"] == reference)
            n.require(state_ref(reference["path"]) == reference)
            original = n.load(reference["path"])
            run = n.safe_path(original["science_receipt"]["path"]).parent
            n.require(prior_checkpoint["run_dir"] == prior_adoption["run"] == str(run))
            n.require(prior_adoption["paper"] == str(run.parent.parent))
            n.require(
                prior_checkpoint["science_receipt"] == original["science_receipt"]
            )
            inherited = prior_checkpoint.get("completed_reader")
            if inherited is not None:
                # This is the prior authenticated guard's exact reader, never a
                # caller-chosen replacement root or an observation-only grant.
                n.require(
                    type(inherited) is dict
                    and set(inherited)
                    == {"schema", "source_root", "source_pins", "completion", "witness"}
                )
                n.require(
                    inherited["schema"] == "millefeuille-qualified-completed-reader/v1"
                )
                n.require(inherited["completion"] == reference)
                n.require(
                    inherited["witness"] == state_ref(run / "07-retention-intent.json")
                )
                intent = n.load(inherited["witness"]["path"])
                witness = intent["successor_witness"]
                n.require(intent["successor_witness_sha256"] == n.digest(witness))
                n.require(witness["run_dir"] == str(run))
                n.require(witness["binding"] == original["binding"])
                n.require(
                    witness["chain"]["science_receipt"]
                    == prior_checkpoint["science_receipt"]
                )
                n.require(inherited["source_pins"] == witness["source_pins"])
                n.require(
                    str(n.safe_path(inherited["source_root"]))
                    == inherited["source_root"]
                )
                producer_check(inherited["source_pins"], inherited["source_root"])
                reader = inherited
    if reader is None and producer_source is not None:
        original = n.load(reference["path"])
        run = Path(original["science_receipt"]["path"]).parent
        intent = run / "07-retention-intent.json"
        if intent.exists():
            historical = n.load(intent)["successor_witness"]["source_pins"]
            from millefeuille.domain.deferred_final import source_pins

            if historical != source_pins():
                producer_check(historical, producer_source)
                reader = {
                    "schema": "millefeuille-qualified-completed-reader/v1",
                    "source_root": str(n.safe_path(producer_source)),
                    "source_pins": historical,
                    "completion": reference,
                    "witness": state_ref(intent),
                }
    completed = verify_completed(reference, completed_reader_pins=reader)
    science_ref = completed["science_receipt"]
    science = read_sealed(science_ref, completed_reader_pins=reader)
    run = n.safe_path(science["run_dir"])
    paper = Path(config["output_dir"]) / (
        "user-" + config["library_id"] + "-" + row["item_key"]
    )
    n.require(run.parent.parent == paper and run.parent.name == "runs")
    n.require(
        completed["binding"] == science["binding"] == n.load(paper / "reservation.json")
    )
    n.require(completed["binding"]["item_key"] == row["item_key"])
    n.require(completed["binding"]["library_id"] == config["library_id"])
    compare_selected(
        row["selected"],
        n.load(run / "00-selected.json"),
        tag=config["tag"],
        library=config["library_id"],
    )
    files, directories = inventory(paper)
    old_files = None if prior_adoption is None else prior_adoption["files"]
    if completed["local_pdfs_retained"] is False:
        files = completed_pdf_custody(run, files, old_files)
    for relative, digest in science["files"].items():
        path = Path(relative)
        n.require(
            not path.is_absolute() and ".." not in path.parts and str(path) == relative
        )
        absolute = n.safe_path(paper / path)
        n.require(absolute.is_relative_to(paper))
        n.require(files[str(absolute)]["sha256"] == digest)
        pin(files[str(absolute)])
    if prior_adoption is not None:
        n.require(
            prior_adoption["paper"] == str(paper) and prior_adoption["run"] == str(run)
        )
        n.require(prior_adoption["final_checkpoint"]["science_receipt"] == science_ref)
        for path, old in old_files.items():
            now = files[path]
            n.require(
                now == old
                or (now.get("kind") == "retired-pdf" and now["original"] == old)
            )
            pin(now)
        for path, old in prior_adoption["directories"].items():
            n.require(directories[path] == old)
            pin(old)
    n.require(str(paper / "reservation.json") in files)
    n.require(str(run / "00-selected.json") in files)
    n.require(str(paper / "manifest.json") in files)
    n.require(files[science_ref["path"]]["sha256"] == science_ref["sha256"])
    n.require(files[reference["path"]]["sha256"] == reference["sha256"])
    n.require(verify_completed(reference, completed_reader_pins=reader) == completed)
    for record in (*files.values(), *directories.values()):
        pin(record)
    checkpoint = {
        "mode": "completed-preserved",
        "science_receipt": science_ref,
        "run_dir": str(run),
        "completed_reference": reference,
        "completed_reader": reader,
    }
    return checkpoint, files, directories


def verify_completed_checkpoint(checkpoint):
    from millefeuille.domain.deferred_final import verify_completed

    return verify_completed(
        checkpoint["completed_reference"],
        completed_reader_pins=checkpoint.get("completed_reader"),
    )


def preserved_denials(adopted, row, config):
    """Keep discovery's factual DENYs, including old-reader failures, unchanged."""
    if "passive_checkpoint" in adopted:
        return passive_denials(adopted, row, config)
    n.require(adopted["final_checkpoint"]["mode"] == "completed-preserved")
    verify_completed_checkpoint(adopted["final_checkpoint"])
    expected = {
        path: record
        for path, record in adopted["files"].items()
        if record.get("kind") != "retired-pdf"
    }
    files, dirs = inventory(adopted["paper"])
    n.require(files == expected and dirs == adopted["directories"])
    from millefeuille.domain.retained_provenance import cover_unknown
    from millefeuille.domain.tag_selection import (
        _directory,
        _Inventory,
        _paper_inventory,
    )

    budget, pdfs, holds, proven, pending = _Inventory(), {}, [], [], []
    with _directory(Path(adopted["paper"]), budget) as fd:
        _paper_inventory(
            fd,
            Path(adopted["paper"]),
            row["item_key"],
            config["library_id"],
            budget,
            pdfs,
            holds,
            proven,
            pending,
        )
    unknown = cover_unknown(pending, proven, holds, budget)
    files, dirs = inventory(adopted["paper"])
    n.require(files == expected and dirs == adopted["directories"])
    return {"holds": holds, "unknown_attempts": unknown, "pdf_identities": pdfs}


def validate_passive(adoption, row, config, committed=None):
    """Authenticate immutable historical denial custody; NEVER dispatch authority."""
    from millefeuille.domain.ordinary_continue import compare_selected

    checkpoint = adoption["passive_checkpoint"]
    n.require(checkpoint["mode"] == "passive-terminal-preserved")
    n.require(checkpoint["effects_allowed"] is False)
    item = checkpoint["item"]
    key = row["item_key"]
    n.require(item["item_key"] == key)
    origin = checkpoint["result"]
    n.require(state_ref(origin["path"]) == origin)
    report = n.load(origin["path"])
    n.require(report["status"] == "stopped-with-unresolved")
    n.require(report["intent"] == checkpoint["intent"])
    n.require(report["selection"] == checkpoint["selection"])
    n.require(
        [value for value in report["items"] if value["item_key"] == key] == [item]
    )
    intent = n.load(checkpoint["intent"]["path"])
    n.require(state_ref(checkpoint["intent"]["path"]) == checkpoint["intent"])
    n.require(state_ref(checkpoint["selection"]["path"]) == checkpoint["selection"])
    original = Path(checkpoint["intent"]["path"]).parent
    root = Path(config["output_dir"])
    n.require(original.parent == root / "ordinary-invocations")
    predecessor = Path(origin["path"]).parent
    n.require(
        predecessor == original or predecessor.parent == original / "continuations"
    )
    n.require(intent["output_dir"] == str(root) and key in intent["keys"])
    n.require(intent["library_id"] == config["library_id"])
    n.require(intent["selection"] == checkpoint["selection"])
    pin(adoption["previous_start"])
    pin(adoption["previous_end"])
    actor = n.load(adoption["previous_start"]["path"])
    ended = n.load(adoption["previous_end"]["path"])
    n.require(
        actor["intent"] == checkpoint["intent"]
        and actor["selection"] == checkpoint["selection"]
    )
    n.require(actor["item_key"] == key and actor["library_id"] == config["library_id"])
    n.require(ended["started"] == actor.get("monotonic", actor.get("started")))
    n.require(ended["ended"] >= ended["started"])
    paper = root / ("user-" + config["library_id"] + "-" + key)
    n.require(adoption["paper"] == str(paper))
    files, directories = inventory(paper)
    n.require(files == adoption["files"] and directories == adoption["directories"])
    if committed is not None:
        n.require(committed == {**files, **directories})
    for record in (*files.values(), *directories.values()):
        pin(record)
    reservation = n.load(paper / "reservation.json")
    identity = row["identity"]
    expected = {
        "library_type": "user",
        "library_id": config["library_id"],
        "item_key": key,
        "attachment_key": identity["attachment_key"],
        "item_version": identity["expected_item_version"],
        "attachment_version": identity["expected_attachment_version"],
        "tag": config["tag"],
        "max_items": 1,
        "zotero_writeback": "none",
    }
    n.require(all(reservation[field] == value for field, value in expected.items()))
    run = paper / "runs" / reservation["run_id"]
    n.require(adoption["run"] == str(run))
    n.require([name for name, _ in entries(paper / "runs")] == [run.name])
    compare_selected(
        row["selected"],
        n.load(run / "00-selected.json"),
        tag=config["tag"],
        library=config["library_id"],
    )
    n.require(
        str(paper / "reservation.json") in files
        and str(run / "00-selected.json") in files
    )
    if str(paper / "manifest.json") in files:
        manifest = n.load(paper / "manifest.json")
        n.require(
            all(
                manifest[field] == value
                for field, value in {
                    **expected,
                    "run_id": reservation["run_id"],
                }.items()
            )
        )
        pdf = ref(paper / "source.pdf", identity)
        n.require(pdf == files[str(paper / "source.pdf")])
        n.require(manifest["source"]["sha256"] == pdf["sha256"])
        n.require(manifest["source"]["byte_size"] == identity["expected_pdf_size"])
    else:
        n.require(str(paper / "source.pdf") not in files)
        n.require(str(run / "01-download-started.json") in files)
    if item["status"] == "ineligible-before-provider":
        n.require(
            item["isolated_document_refusal"] is True
            and item["provider_dispatch"] == "NOT_STARTED"
        )
        failure = item["document_failure"]
        n.require(
            Path(failure["path"]) == run / "ocr/direct-mistral/DOCUMENT-FAILURE.json"
        )
        n.require(state_ref(failure["path"]) == failure)
        receipt = n.load(failure["path"])
        n.require(receipt["schema"] == "millefeuille-individual-document-failure/v1")
        n.require(
            receipt["stage"] == "local-admission" and receipt["cleanup_settled"] is True
        )
        n.require(receipt["automatic_retry"] is False)
        n.require(
            receipt["source_sha256"] == files[str(paper / "source.pdf")]["sha256"]
        )
        # Preserve the historical refusal even if newer PDF code can parse it.
        # No re-evaluation/replacement of this receipt is admission authority.
        n.require(checkpoint["hold"] is None)
    else:
        n.require(
            item["status"] == "held-do-not-replay" and item["outcome"] == "UNKNOWN"
        )
        held = checkpoint["hold"]
        n.require(Path(held["path"]).parent in (root, predecessor / "held"))
        n.require(
            Path(held["path"]).name
            in ("HELD-" + key + ".json", "FINAL-HELD-" + key + ".json")
        )
        pin(held)
        n.require(n.load(held["path"]) == item)
    return item


def passive_checkpoint(
    previous, original, guard, row, item, result_ref, intent_ref, selection_ref, config
):
    """Observe frozen rows, not a no-effect classification or a replay grant."""
    key = row["item_key"]
    old = guard.get("reservation_continuations", {}).get(key)
    if old is not None and "passive_checkpoint" in old:
        n.require(old["passive_checkpoint"]["item"] == item)
        validate_passive(old, row, config)
        return old
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    files, directories = inventory(paper)
    reservation = n.load(paper / "reservation.json")
    run = paper / "runs" / reservation["run_id"]
    start, end = _actor(
        previous, guard, key, intent_ref, selection_ref, config["library_id"]
    )
    held = None
    if item["status"] == "held-do-not-replay":
        location = (
            Path(config["output_dir"]) if previous == original else previous / "held"
        )
        options = [
            location / (prefix + key + ".json") for prefix in ("HELD-", "FINAL-HELD-")
        ]
        matches = [path for path in options if path.exists() and n.load(path) == item]
        n.require(len(matches) == 1)
        held = ref(matches[0])
    value = {
        "checkpoint": STATE,
        "paper": str(paper),
        "run": str(run),
        "files": files,
        "directories": directories,
        "previous_start": start,
        "previous_end": end,
        "passive_checkpoint": {
            "mode": "passive-terminal-preserved",
            "effects_allowed": False,
            "item": item,
            "result": result_ref,
            "intent": intent_ref,
            "selection": selection_ref,
            "hold": held,
        },
    }
    validate_passive(value, row, config)
    return value


def passive_denials(adopted, row, config):
    """Exact native discovery DENY observations from the authenticated closed tree."""
    from millefeuille.domain.retained_provenance import cover_unknown
    from millefeuille.domain.tag_selection import (
        _directory,
        _Inventory,
        _paper_inventory,
    )

    validate_passive(adopted, row, config)
    budget, pdfs, holds, proven, pending = _Inventory(), {}, [], [], []
    paper = Path(adopted["paper"])
    with _directory(paper, budget) as fd:
        declared = _paper_inventory(
            fd,
            paper,
            row["item_key"],
            config["library_id"],
            budget,
            pdfs,
            holds,
            proven,
            pending,
        )
    unknown = cover_unknown(pending, proven, holds, budget)
    n.require(not proven and declared is None)  # Passive isn't a completion proof.
    validate_passive(adopted, row, config)
    return {"holds": holds, "unknown_attempts": unknown, "pdf_identities": pdfs}


def validate_passive_context(context):
    """Before stage secrets; stopped-six-seed may already pin generation metadata."""
    for row in context["snapshot"]["candidates"]:
        adopted = context.get("downloads", {}).get(row["item_key"])
        if adopted is not None and "passive_checkpoint" in adopted:
            validate_passive(adopted, row, context["config"])


def _actor(previous, guard, key, intent, selection, library):
    start, end = (
        previous / "events" / (key + "-start.json"),
        previous / "events" / (key + "-end.json"),
    )
    if not start.exists():
        old = guard.get("reservation_continuations", {}).get(key)
        n.require(old is not None)
        start, end = (
            Path(old["previous_start"]["path"]),
            Path(old["previous_end"]["path"]),
        )
        pin(old["previous_start"])
        pin(old["previous_end"])
    actor, ended = n.load(start), n.load(end)
    n.require(actor["item_key"] == key and actor["library_id"] == library)
    n.require(actor["intent"] == intent and actor["selection"] == selection)
    n.require(ended["ended"] >= ended["started"])
    n.require(ended["started"] == actor.get("monotonic", actor.get("started")))
    return ref(start), ref(end)


def observe(args, library, roots):
    if getattr(args, "resume_metadata_only", False):
        from millefeuille.domain.ordinary_metadata_resume import (
            observe as metadata_observe,
        )

        return metadata_observe(args, library, roots)
    """Run under the native output root lock, before credential acquisition."""
    if getattr(args, "resume_recipe_before_metadata", False):
        n.require(not getattr(args, "resume_bootstrap_before_metadata", False))
        n.require(
            not any(
                getattr(args, name, None) is not None
                for name in (
                    "resume_bootstrap_guard_sha256",
                    "resume_bootstrap_record_sha256",
                    "resume_bootstrap_source",
                )
            )
        )
        from millefeuille.domain.ordinary_recipe_resume import observe as recipe_observe

        return recipe_observe(args, library, roots)
    n.require(
        not any(
            getattr(args, name, None) is not None
            for name in (
                "resume_recipe_guard_sha256",
                "resume_recipe_record_sha256",
                "resume_recipe_sha256",
                "resume_recipe_source",
            )
        )
    )
    if getattr(args, "resume_bootstrap_before_metadata", False):
        from millefeuille.domain.ordinary_bootstrap_resume import (
            observe as bootstrap_observe,
        )

        return bootstrap_observe(args, library, roots)
    n.require(
        not any(
            getattr(args, name, None) is not None
            for name in (
                "resume_bootstrap_guard_sha256",
                "resume_bootstrap_record_sha256",
                "resume_bootstrap_source",
            )
        )
    )
    from millefeuille.domain.batch_reporting import publication_success
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.ordinary_continue import census, json_reference
    from millefeuille.domain.pipeline_guards import check_pause, marker_identity
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    root = n.safe_path(args.output_dir)
    previous = n.safe_path(args.continue_invocation)
    original = (
        previous
        if previous.parent == root / "ordinary-invocations"
        else previous.parent.parent
    )
    n.require(original.parent == root / "ordinary-invocations")
    n.require(previous == original or previous.parent == original / "continuations")
    intent_ref, selection_ref = (
        state_ref(original / "intent.json"),
        state_ref(original / "selection.json"),
    )
    intent, snapshot = json_reference(intent_ref), json_reference(selection_ref)
    config = operator_config(args, library)
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["library_id"] == library and intent["roots"] == list(roots))
    n.require(
        intent["output_dir"] == str(root) and intent["selection"] == selection_ref
    )
    for field in ("max_items", "batch_size", "concurrency"):
        n.require(intent[field] == getattr(args, field))
    keys, rows = intent["keys"], snapshot["candidates"]
    n.require(keys and len(keys) == len(set(keys)))
    n.require([row["item_key"] for row in rows] == keys)
    bounds = selection_bounds(args, library, snapshot["retained_scope"])
    _validate_frozen_selection(snapshot, **bounds)
    guard_ref, result_ref = (
        state_ref(previous / "retained-guard.json"),
        state_ref(previous / "result.json"),
    )
    guard, result = json_reference(guard_ref), json_reference(result_ref)
    n.require(guard["rows"] == rows)
    n.require({key: guard["config"][key] for key in config} == config)
    n.require(guard["config"]["invocation_intent"] == intent_ref)
    n.require(guard["config"]["selection_ref"] == selection_ref)
    n.require(result["intent"] == intent_ref and result["selection"] == selection_ref)
    n.require(result["status"] == "stopped-with-unresolved")
    n.require(len(result["items"]) == len(keys))
    n.require(sorted(v["item_key"] for v in result["items"]) == sorted(keys))
    current_pins = source_pins()
    n.require(n.digest(current_pins) == args.resume_source_sha256)
    n.require(args.resume_producer_source is not None)
    # Old retained witnesses remain denial evidence. Selected papers are adopted
    # below; no unrelated pin/hold/source-identity exception is introduced.
    retained_pins, taxonomy_proofs = retained_successors(
        guard,
        guard_ref,
        intent_ref,
        selection_ref,
        current_pins,
        args.resume_producer_source,
    )
    retained_pins, baseline = approved_baseline(
        args,
        previous,
        intent_ref,
        selection_ref,
        config,
        retained_pins,
        taxonomy_proofs,
    )
    for record in retained_pins:
        pin(record)
    for directory in guard["dirs"]:
        pin_directory(directory)
    for record in guard.get("reconciled_holds", ()):
        pin(record)
    partitions, adopted, checkpoints, holds, fences = {}, {}, {}, {}, {}
    for row in rows:
        key = row["item_key"]
        prior = next(v for v in result["items"] if v["item_key"] == key)
        paper = root / ("user-" + library + "-" + key)
        for other in roots:
            if Path(other) != root:
                n.require(not os.path.lexists(Path(other) / paper.name))
        fence = (
            Path(config["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (library + "-" + key + ".json")
        )
        owner = n.load(fence)
        n.require(
            owner["output_dir"] == str(root)
            and owner["authority_sha256"] == intent_ref["sha256"]
        )
        fences[key] = state_ref(fence)
        if prior["status"] == "not-admitted":
            n.require(not os.path.lexists(paper))
            n.require(not os.path.lexists(previous / "events" / (key + "-start.json")))
            partitions[key] = "untouched"
            continue
        if publication_success(prior["status"]):
            checkpoint, files, directories = completed_checkpoint(
                prior["final_receipt"],
                row,
                config,
                guard.get("reservation_continuations", {}).get(key),
                producer_source=n.safe_path(args.resume_producer_source),
            )
            n.require(checkpoint["science_receipt"] == prior["science_receipt"])
            start, end = _actor(
                previous, guard, key, intent_ref, selection_ref, library
            )
            checkpoints[key] = checkpoint
            adopted[key] = {
                "checkpoint": STATE,
                "final_checkpoint": checkpoint,
                "paper": str(paper),
                "run": checkpoint["run_dir"],
                "files": files,
                "directories": directories,
                "previous_start": start,
                "previous_end": end,
            }
            partitions[key] = "final-published"
            continue
        passive = prior["status"] == "ineligible-before-provider" or (
            prior["status"] == "held-do-not-replay"
            and not (
                prior.get("exception_class") == "ResourceFloorError"
                and "science_receipt" in prior
            )
        )
        if passive or "passive_checkpoint" in guard.get(
            "reservation_continuations", {}
        ).get(key, {}):
            preserved = passive_checkpoint(
                previous,
                original,
                guard,
                row,
                prior,
                result_ref,
                intent_ref,
                selection_ref,
                config,
            )
            adopted[key] = preserved
            partitions[key] = "passive-terminal-preserved"
            hold = preserved["passive_checkpoint"]["hold"]
            if hold is not None:
                holds[hold["path"]] = hold
            continue
        n.require(prior["status"] in ("science-ready-not-final", "held-do-not-replay"))
        checkpoint, files, directories = science_checkpoint(
            prior["science_receipt"], row, config, args.resume_producer_source
        )
        start, end = _actor(previous, guard, key, intent_ref, selection_ref, library)
        if prior["status"] == "held-do-not-replay":
            # Narrow pre-first-final resource refusal only. UNKNOWN itself is
            # never a safe state; complete sealed ledger + namespace above is proof.
            n.require(
                prior["exception_class"] == "ResourceFloorError"
                and prior["outcome"] == "UNKNOWN"
            )
            groups = prior["exception_locations"]
            locations = [p for group in groups for p in group["locations"]]
            n.require(
                any(
                    p["file"] == "ordinary_batch.py"
                    and p["function"] == "invocation_admission"
                    for p in locations
                )
            )
            n.require(
                any(
                    p["file"] == "pipeline_resources.py" and p["function"] == "check"
                    for p in locations
                )
            )
            held = (root if previous == original else previous / "held") / (
                "FINAL-HELD-" + key + ".json"
            )
            n.require(n.load(held) == prior)
            holds[str(held)] = ref(held)
            partitions[key] = "held-resource-before-final-proven-no-effect"
        else:
            partitions[key] = "completed-science"
        checkpoints[key] = checkpoint
        adopted[key] = {
            "checkpoint": STATE,
            "final_checkpoint": checkpoint,
            "paper": str(paper),
            "run": checkpoint["run_dir"],
            "files": files,
            "directories": directories,
            "previous_start": start,
            "previous_end": end,
        }
    for record in guard.get("reconciled_holds", ()):
        holds[record["path"]] = record
    # Any selected-key hold not explicitly verified above is a hard stop.
    for name, _retained_status in entries(root):
        if name.startswith(("HELD-", "FINAL-HELD-", "UNRESOLVED-")):
            marker = root / name
            value = n.load(marker)
            if value.get("item_key") in keys:
                n.require(str(marker) in holds)
    if baseline is not None:
        approved = baseline["approved_scope"]
        n.require(
            sum("passive_checkpoint" in v for v in adopted.values())
            == approved["passivePreserved"]
        )
        n.require(
            sum(
                v.get("final_checkpoint", {}).get("mode") == "completed-preserved"
                for v in adopted.values()
            )
            == approved["completedPreserved"]
        )
        n.require(len(rows) - len(adopted) == approved["untouchedEligible"])
    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    return {
        "schema": SCHEMA,
        "state": STATE,
        "previous_attempt": str(previous),
        "intent": intent_ref,
        "selection": selection_ref,
        "result": result_ref,
        "retained_guard": guard_ref,
        "retained_pins": retained_pins,
        "retained_dirs": guard["dirs"],
        "taxonomy_proofs": taxonomy_proofs,
        "output_census": census(root),
        "output_directories": inventory(root)[1],
        "pause": marker_identity(root / "PAUSE"),
        "partitions": partitions,
        "checkpoints": checkpoints,
        "adopted": adopted,
        **({"prospective_baseline": baseline} if baseline is not None else {}),
        "passive_items": {
            key: value["passive_checkpoint"]["item"]
            for key, value in adopted.items()
            if "passive_checkpoint" in value
        },
        "holds": list(holds.values()),
        "fences": fences,
        "producer_source": str(n.safe_path(args.resume_producer_source)),
        "execution_source_pins": current_pins,
        "execution_source_pins_sha256": n.digest(current_pins),
        "execution_source_root": str(Path(__file__).resolve().parents[2]),
        "approval_receipt": False,
        "automatic_retry": False,
    }


def plan(args, library, roots, *, root_owner_fd=None):
    from millefeuille.domain import ordinary_nested_binding_resume as nested
    from millefeuille.domain import ordinary_post_binding_resume as post_binding
    from millefeuille.domain import ordinary_seeded_prefix_resume as seeded

    if nested.candidate(args):
        value = nested.plan(args, library, roots, root_owner_fd=root_owner_fd)
    elif seeded.candidate(args):
        value = seeded.plan(args, library, roots, root_owner_fd=root_owner_fd)
    elif post_binding.candidate(args):
        value = post_binding.plan(args, library, roots, root_owner_fd=root_owner_fd)
    else:
        value = observe(args, library, roots)
    destination = n.safe_path(args.resume_plan)
    n.require(not destination.is_relative_to(n.safe_path(args.output_dir)))
    n.save_new(destination, value)
    return {
        "status": "mixed-wave-plan-written-not-executed",
        "plan": state_ref(destination),
        "partition_counts": {
            v: list(value["partitions"].values()).count(v)
            for v in set(value["partitions"].values())
        },
        "source_successor_sha256": value["execution_source_pins_sha256"],
        "provider_calls": 0,
        "writeback_calls": 0,
        "exit_code": 0,
    }


def reconcile(args, library, roots, report_ref, report):
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.ordinary_continue import json_reference

    n.require(observe(args, library, roots) == report)
    intent, snapshot = (
        json_reference(report["intent"]),
        json_reference(report["selection"]),
    )
    root = n.safe_path(args.output_dir)
    original = Path(report["intent"]["path"]).parent
    adopted = report["adopted"]
    history = [
        ref(root / rec["path"])
        for rec in report["output_census"]
        if rec["path"] != "PAUSE"
        and not any(
            (root / rec["path"]).is_relative_to(Path(v["paper"]))
            for v in adopted.values()
        )
    ]
    history.append(ref(report_ref["path"]))
    return {
        "checkpoint": STATE,
        "invocation": original,
        "root": root,
        "intent": intent,
        "intent_ref": report["intent"],
        "selection_ref": report["selection"],
        "snapshot": snapshot,
        "bounds": selection_bounds(args, library, snapshot["retained_scope"]),
        "config": operator_config(args, library),
        "report_ref": report_ref,
        "census": report["output_census"],
        "pause": report["pause"],
        "holds": report["holds"],
        "fences": report["fences"],
        "downloads": adopted,
        "final_checkpoint": report["checkpoints"],
        "passive_items": report["passive_items"],
        "history": history,
        "record_name": RECORD,
        "previous_attempt": report["previous_attempt"],
        "mixed_plan": report,
    }


def check_resume_alias_scope(context, current):
    """Recognize only this intent's untouched reservation-only DENY records.

    Discovery must keep reporting these as unresolved: no PDF/paper exists yet.
    Continuation already owns their exact fences and immutable selection; it
    does not request new alias eligibility or reinterpret unrelated provenance.
    The raw current scope and its false global completeness flag stay untouched.
    """
    from collections import Counter

    from millefeuille.domain.tag_selection import _checked

    _checked(current, "scope_sha256")
    old = context["snapshot"]["retained_scope"]
    _checked(old, "scope_sha256")
    n.require(old["alias_eligibility_complete"] is True)
    n.require(current["roots"] == old["roots"] == list(context["intent"]["roots"]))
    n.require(
        current["library_id"] == old["library_id"] == context["config"]["library_id"]
    )
    n.require(current["taxonomy_stores"] == old["taxonomy_stores"])
    n.require(current["excluded_keys"] == old["excluded_keys"])
    untouched = {
        key
        for key, state in context["mixed_plan"]["partitions"].items()
        if state == "untouched"
    }
    n.require(untouched <= set(context["intent"]["keys"]))
    expected = []
    for key in sorted(untouched):
        fence = context["mixed_plan"]["fences"][key]
        n.require(state_ref(fence["path"]) == fence)
        owner = n.load(fence["path"])
        n.require(owner["library_id"] == context["config"]["library_id"])
        n.require(
            owner["item_key"] == key and owner["output_dir"] == str(context["root"])
        )
        n.require(owner["authority_sha256"] == context["intent_ref"]["sha256"])
        n.require(
            Path(fence["path"])
            == Path(context["config"]["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (owner["library_id"] + "-" + key + ".json")
        )
        for root in current["roots"]:
            paper = Path(root) / ("user-" + owner["library_id"] + "-" + key)
            n.require(not os.path.lexists(paper))
            n.require(str(paper) not in current["paper_directories"])
        n.require(key in current["blocked_keys"])  # DENY remains in global inventory.
        expected.append(
            {"item_key": key, "reason": "retained-custody-reference-without-paper"}
        )
    # Exact multiplicities: no new reason/path/key (even selected) is waived,
    # and no original unrelated hold may be lost or silently reclassified.
    passive_holds = []
    for row in context["snapshot"]["candidates"]:
        adopted = context["downloads"].get(row["item_key"])
        if adopted is None:
            continue
        if (
            "passive_checkpoint" not in adopted
            and adopted.get("final_checkpoint", {}).get("mode") != "completed-preserved"
        ):
            continue
        observed = preserved_denials(adopted, row, context["config"])
        passive_holds.extend(observed["holds"])
        n.require(row["item_key"] in current["blocked_keys"])
        for alias, digest in observed["pdf_identities"].items():
            n.require(current["pdf_identities"][alias] == digest)
        n.require(
            all(
                record in current["unknown_attempts"]
                for record in observed["unknown_attempts"]
            )
        )

    def counts(holds):
        return Counter(n.canonical(value) for value in holds)

    n.require(
        counts(current["unresolved_holds"])
        == counts(old["unresolved_holds"]) + counts(expected) + counts(passive_holds)
    )
    n.require(
        current["alias_eligibility_complete"] is (not bool(expected or passive_holds))
    )
    for alias, digest in old["pdf_identities"].items():
        n.require(alias in current["pdf_identities"])
        n.require(current["pdf_identities"][alias] == digest)
    return {
        "same_intent_reservation_only_denials": len(expected),
        "unrelated_holds_preserved": len(old["unresolved_holds"]),
        "immutable_passive_denials": len(passive_holds),
        "global_alias_eligibility_complete": current["alias_eligibility_complete"],
    }


def current_scope(context, current):
    if "prospective_baseline" in context["mixed_plan"]:
        validate_baseline(context["mixed_plan"]["prospective_baseline"])
    for record in context["mixed_plan"]["retained_pins"]:
        pin(record)
    for directory in context["mixed_plan"]["retained_dirs"]:
        pin_directory(directory)
    for value in context["downloads"].values():
        for record in (*value["files"].values(), *value["directories"].values()):
            pin(record)
    check_resume_alias_scope(context, current)
    n.require(current["roots"] == list(context["intent"]["roots"]))
    known = {r["path"] for r in context["mixed_plan"]["retained_pins"]}
    known.update(r["path"] for r in context["mixed_plan"]["retained_dirs"])
    root, store = context["root"], Path(context["config"]["taxonomy_store"])
    for record in current["records"]:
        path = Path(record["path"])
        if path.is_relative_to(root) or path.is_relative_to(store):
            continue  # this root's native handoff and authenticated store CAS
        n.require(record["path"] in known)
    for field in ("historical_retention", "unknown_attempts"):
        # Never silently lose an unrelated retained denial during continuation.
        old = context["snapshot"]["retained_scope"][field]
        now = current[field]
        if isinstance(old, list):
            n.require(all(value in now for value in old))
        elif isinstance(old, dict):
            n.require(
                all(key in now and now[key] == value for key, value in old.items())
            )
        else:
            n.require(now == old)


def validate_execution(reference, receipt, *, current=False):
    """Canonical old-producer/new-executor link, not a retroactive old hash."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_continue import json_reference

    handoff = json_reference(reference)
    n.require(handoff["schema"] == "millefeuille-native-mixed-wave-continuation/v1")
    plan = handoff["mixed_plan"]
    n.require(plan["schema"] == SCHEMA and plan["state"] == STATE)
    n.require(
        handoff["intent"] == plan["intent"]
        and handoff["selection"] == plan["selection"]
    )
    key = receipt["binding"]["item_key"]
    checkpoint = handoff["final_checkpoint"][key]
    n.require(checkpoint == plan["checkpoints"][key])
    n.require(checkpoint["mode"] == "sealed-science-resume")
    n.require(
        checkpoint["science_receipt"]
        == state_ref(Path(receipt["run_dir"]) / "05-science-ready-not-final.json")
    )
    n.require(
        checkpoint["producer_source_pins_sha256"] == n.digest(receipt["source_pins"])
    )
    producer_check(receipt["source_pins"], checkpoint["producer_source_root"])
    n.require(handoff["execution_source_pins"] == plan["execution_source_pins"])
    n.require(
        n.digest(handoff["execution_source_pins"])
        == plan["execution_source_pins_sha256"]
    )
    if current:
        n.require(handoff["execution_source_pins"] == source_pins())
        n.require(
            plan["execution_source_root"] == str(Path(__file__).resolve().parents[2])
        )
    original = json_reference(plan["intent"])
    n.require(original["selection"] == plan["selection"] and key in original["keys"])
    n.require(original["library_id"] == receipt["binding"]["library_id"])
    n.require(
        str(Path(receipt["run_dir"]).parent.parent.parent) == original["output_dir"]
    )
    n.require(
        Path(reference["path"]).parent.parent
        == Path(plan["intent"]["path"]).parent / "continuations"
    )
    return reference


def retained_successors(
    guard, guard_ref, intent_ref, selection_ref, current_pins, producer_source
):
    """Follow only genuine native CAS records from this exact previous attempt."""
    from millefeuille.domain.ordinary_retained import verify_taxonomy_successor

    original = {p["path"]: p for p in guard["pins"]}
    pointer = str(Path(guard["config"]["taxonomy_store"]) / "current.json")
    n.require(pointer in original)
    proofs = []
    for row in guard["rows"]:
        paper = Path(guard["config"]["output_dir"]) / (
            "user-" + guard["config"]["library_id"] + "-" + row["item_key"]
        )
        if not paper.exists():
            continue
        files, _dirs = inventory(paper)
        for path in files:
            if Path(path).name != "retained-taxonomy-custody.json":
                continue
            proof = n.load(path)
            if proof["guard"] != guard_ref:
                continue
            n.require(proof["schema"] == "millefeuille-native-taxonomy-cas-custody/v1")
            n.require(
                proof["intent"] == intent_ref and proof["selection"] == selection_ref
            )
            n.require(
                proof["item_key"] == row["item_key"]
                and proof["stage"] == "classification"
            )
            n.require(Path(proof["run_dir"]).parent == paper / "runs")
            n.require(proof["reservation"] == ref(paper / "reservation.json"))
            n.require(
                proof["fence"]
                == state_ref(
                    Path(guard["config"]["taxonomy_store"])
                    / "paper-lifecycle-ownership"
                    / (guard["config"]["library_id"] + "-" + row["item_key"] + ".json")
                )
            )
            source = (
                Path(__file__).resolve().parents[2]
                if proof["execution_source_pins"] == current_pins
                else producer_source
            )
            producer_check(proof["execution_source_pins"], source)
            verify_taxonomy_successor(proof)
            proofs.append((files[path], proof))
    pending, ordered = list(proofs), []
    while pending:
        matching = [(r, p) for r, p in pending if p["old_pointer"] == original[pointer]]
        n.require(matching)
        # Native no-op CAS may share the pointer, but distinct changing successors
        # cannot compete for the same predecessor.
        noop = [(r, p) for r, p in matching if p["old_pointer"] == p["new_pointer"]]
        chosen = noop or matching
        n.require(noop or len(chosen) == 1)
        for record, proof in chosen:
            n.require(
                proof["old_pointer"]["path"] == proof["new_pointer"]["path"] == pointer
            )
            original[pointer] = proof["new_pointer"]
            ordered.append(record)
            pending.remove((record, proof))
    return list(original.values()), ordered


def approved_baseline(
    args, previous, intent_ref, selection_ref, config, retained, proofs
):
    """Explicit owner-authorized NEW baseline; never a historical CAS proof."""
    from millefeuille.domain.clean_final import directory, prepare, verify
    from millefeuille.domain.clean_retention import verify_witness
    from millefeuille.domain.ordinary_continue import json_reference
    from millefeuille.domain.ordinary_retained import attributes, retained_directory
    from millefeuille.domain.standalone_retention import validate_completed_retention

    path = getattr(args, "resume_baseline_input", None)
    digest = getattr(args, "resume_baseline_sha256", None)
    n.require((path is None) == (digest is None))
    if path is None:
        return retained, None
    input_pin = ref(path)
    input_ref = {k: input_pin[k] for k in ("path", "sha256")}
    n.require(input_ref["sha256"] == digest)
    value = json_reference(input_ref)
    n.require(
        set(value)
        == {
            "schema",
            "approval",
            "book_terminal",
            "book_producer_source",
            "book_independent_readback",
            "predecessor",
        }
    )
    n.require(value["schema"] == "millefeuille-native-approved-baseline-input/v1")
    from millefeuille.domain.postrun_reuse import read_role

    # Owner/decision/evidence reports are explicit0644 technical roles;
    # private product and completion roles keep their strict native0600 reader.
    approval = read_role(value["approval"], technical=True)
    n.require(
        approval["schema"] == "millefeuille.owner-prospective-baseline-approval.v1"
    )
    n.require(approval["state"] == "APPROVED_EXACT_ONE_TIME_PROSPECTIVE_BASELINE")
    n.require(approval["approvedBy"] == "gateway-owner")
    decision_ref = {
        "path": approval["decisionPath"],
        "sha256": approval["decisionSha256"],
    }
    decision = read_role(decision_ref, technical=True)
    n.require(decision["scope"] == approval["scope"])
    n.require(approval["historicalCasProved"] is False)
    n.require(approval["historicalPhysicalCustodyGapAcknowledged"] is True)
    n.require(decision["mustNot"] == approval["constraints"])
    scope = approval["scope"]
    original = Path(intent_ref["path"]).parent
    n.require(original.name == scope["originalIntent"])
    n.require(previous.parent == original / "continuations")
    n.require(
        value["predecessor"]["guard"] == state_ref(previous / "retained-guard.json")
    )
    n.require(value["predecessor"]["result"] == state_ref(previous / "result.json"))
    for option, field in (
        ("batch_size", "batchSize"),
        ("concurrency", "concurrency"),
        ("max_revision_rounds", "maxRevisionRounds"),
    ):
        n.require(getattr(args, option) == scope[field])
    selection = json_reference(selection_ref)
    n.require(
        len(selection["candidates"])
        == sum(
            scope[k]
            for k in ("completedPreserved", "passivePreserved", "untouchedEligible")
        )
    )
    pointer = n.safe_path(config["taxonomy_store"]) / "current.json"
    n.require(str(pointer) == scope["path"])
    old = next(record for record in retained if record["path"] == str(pointer))
    n.require(old["sha256"] == scope["priorAuthenticatedSha256"])
    current = ref(pointer)
    n.require(current["sha256"] == scope["verifiedBookSuccessorSha256"])
    n.require(set(approval["currentPointer"]) == {"path", "sha256", "custody"})
    n.require(
        {k: current[k] for k in approval["currentPointer"]}
        == approval["currentPointer"]
    )
    gap_ref = {
        "path": str(Path(decision_ref["path"]).parent / decision["evidence"]),
        "sha256": decision["evidenceSha256"],
    }
    gap = read_role(gap_ref, technical=True)
    n.require(gap["oneUnavailableGate"]["last85AuthenticatedOldPointer"] == old)
    n.require(gap["oneUnavailableGate"]["actualBookNewPointer"] == current)
    terminal = json_reference(value["book_terminal"])
    run = n.safe_path(terminal["run_dir"])
    binding = validate_completed_retention(run)
    n.require(binding["item_key"] == scope["book"])
    n.require(binding["library_id"] == config["library_id"])
    n.require(terminal["library_id"] == config["library_id"])
    n.require(terminal["taxonomy_store"] == str(pointer.parent))
    n.require(terminal["status"] == "scientific-publication-verified-no-local-pdf")
    witness_ref = state_ref(run / "07-retention-intent.json")
    witness = json_reference(witness_ref)["successor_witness"]
    n.require(
        witness["kind"] == "publication" and terminal["retention_witness"] == witness
    )
    producer_check(witness["source_pins"], value["book_producer_source"])
    reader = {
        "schema": "millefeuille-qualified-standalone-publication-reader/v1",
        "source_root": value["book_producer_source"],
        "source_pins": witness["source_pins"],
        "completion": value["book_terminal"],
        "witness": witness_ref,
    }
    verify_witness(run, witness, completed_reader_pins=reader)
    chain = witness["chain"]
    n.require(
        chain["execution_authority"] is False and chain["admissions_verified"] is True
    )
    n.require(chain["fresh_independent_readback"] is True)
    n.require(chain["note_key"] == scope["publishedNote"])
    for path, sha in chain["refs"].items():
        n.require(state_ref(path)["sha256"] == sha)
    context = prepare(run, pointer.parent, revision=terminal["revision"])
    verify(context)
    final = directory(run, terminal["revision"])
    selected = n.load(final / "selected-taxonomy.json")
    successor = n.load(final / "taxonomy-lock.json")["registry_snapshot"]
    n.require(
        n.digest({k: selected[k] for k in ("taxonomy_version", "content_identity")})
        == old["sha256"]
    )
    n.require(
        n.digest({k: successor[k] for k in ("taxonomy_version", "content_identity")})
        == current["sha256"]
    )
    transition = n.load(final / "transition.json")
    adoption = pointer.parent / (".adoption-" + context["binding_sha256"] + ".json")
    n.require(n.load(final / "installation.json") == transition == n.load(adoption))
    n.require(transition["predecessor"] == selected["content_identity"])
    n.require(transition["successor"] == successor["content_identity"])
    readback = json_reference(value["book_independent_readback"])
    n.require(readback["state"] == "BOOK_FULL_CYCLE_INDEPENDENT_LIVE_READBACK_PASS")
    n.require(readback["nativeTerminalSha256"] == value["book_terminal"]["sha256"])
    n.require(readback["parentKey"] == binding["item_key"])
    n.require(
        readback["noteKey"] == chain["note_key"]
        and readback["noteVersion"] == chain["note_version"]
    )
    n.require(
        all(
            readback[k] is True
            for k in (
                "parentDataExact",
                "allChildrenDataExact",
                "cloudOriginalAttachmentPreserved",
            )
        )
    )
    # A previous establishment cannot be silently consumed a second time.
    for child, status in entries(original / "continuations"):
        if stat.S_ISDIR(status.st_mode):
            journal = (
                original
                / "continuations"
                / child
                / "prospective-taxonomy-baseline.json"
            )
            if journal.exists():
                n.require(n.load(journal)["approval"] != value["approval"])
    files, dirs = inventory(run.parent.parent)
    inputs = [
        input_ref,
        value["approval"],
        decision_ref,
        value["book_terminal"],
        value["book_independent_readback"],
        state_ref(adoption),
        gap_ref,
        value["predecessor"]["guard"],
        value["predecessor"]["result"],
    ]
    inputs.extend(
        ref(Path(value["book_producer_source"]) / name)
        for name in witness["source_pins"]
    )
    pins = dict(files.items())
    pins.update({record["path"]: ref(record["path"]) for record in inputs})
    proof = {
        "schema": "millefeuille-native-prospective-taxonomy-baseline-plan/v1",
        "state": "APPROVED_NOT_YET_ESTABLISHED",
        "historical_physical_cas_proved": False,
        "historical_gap": (
            "Book native semantic/publication/retention receipts do not"
            " contain operation-time prior physical pointer custody. Ow"
            "ner explicitly authorizes this NEW prospective baseline."
        ),
        "input": input_ref,
        "approval": value["approval"],
        "decision": decision_ref,
        "intent": intent_ref,
        "selection": selection_ref,
        "previous": str(previous),
        "prior_authenticated_pointer": old,
        "new_current_pointer": current,
        "native_prior_cas_proofs": proofs,
        "book_terminal": value["book_terminal"],
        "book_reader": reader,
        "book_independent_readback": value["book_independent_readback"],
        "pins": list(pins.values()),
        "directories": [
            retained_directory(path, attributes(Path(path).lstat()), mutable=False)
            for path in dirs
        ],
        "approved_scope": scope,
    }
    validate_baseline(proof)
    return [
        current if record["path"] == str(pointer) else record for record in retained
    ], proof


# Existing immutable proof only, scoped to the already-consumed original85.
# Factual anchors are NOT a new approval, producer, baseline, CAS, or pointer pin.
# Private historical data is supplied only by the native protected-input scope.


def inherited_established_baseline(guard):
    """Pin/validate original established proof via native lineage, return SAME full ref.

    Does NOT call approved_baseline/validate_baseline/establish_baseline, re-pin
    its historical pointer, replay its book pipeline, or turn old evidence into
    current taxonomy authority. Current retained guard/CAS remains independent.
    """
    from millefeuille.domain.native_epoch_contracts import pinned_wire
    from millefeuille.domain.ordinary_recipe_resume import _handoff
    from millefeuille.domain.parallel_stage_receipts import checked
    from millefeuille.domain.postrun_reuse import read_role

    expected = protected_value("_INHERITED_BASELINE")
    intent_ref, selection_ref = expected["intent"], expected["selection"]
    original = Path(intent_ref["path"]).parent
    origin = Path(expected["originalContinuation"])
    n.require(origin.parent == original / "continuations")
    n.require(guard["schema"] == "millefeuille-retained-deny-snapshot/v1")
    n.require(
        guard["config"]["invocation_intent"] == intent_ref
        and guard["config"]["selection_ref"] == selection_ref
    )
    history = guard["continuation_history"]
    protected = []

    def find(records, path):
        selected = [r for r in records if r["path"] == str(path)]
        n.require(selected and all(r == selected[0] for r in selected))
        return selected[0]  # only byte-identical native duplicate pins, no ambiguity

    def load(full):
        wire = pinned_wire(full)  # stored original FULL custody first; never ref(path)
        protected.append(full)
        return checked(wire)

    candidates = [
        r
        for r in history
        if Path(r["path"]).name == "prospective-taxonomy-baseline.json"
        and Path(r["path"]).parent.parent == original / "continuations"
    ]
    n.require(
        len(candidates) == 1 and candidates[0] == expected["existingFullReference"]
    )
    reference = candidates[0]
    baseline = load(reference)
    n.require(
        baseline["schema"] == "millefeuille-native-prospective-taxonomy-baseline/v1"
        and baseline["state"] == "ESTABLISHED_PROSPECTIVE_BASELINE"
    )
    n.require(
        baseline["intent"] == intent_ref and baseline["selection"] == selection_ref
    )
    n.require(
        baseline["continuation"] == str(origin)
        and baseline["previous"] == expected["originalPrevious"]
    )
    n.require(
        baseline["approval"] == expected["originalApproval"]
        and baseline["decision"] == expected["originalDecision"]
    )
    n.require(baseline["approved_scope"] == expected["originalApprovedScope"])
    n.require(baseline["historical_physical_cas_proved"] is False)
    n.require("historical_gap" in baseline and type(baseline["historical_gap"]) is str)
    if "prospective_baseline" in guard:
        n.require(guard["prospective_baseline"] == reference)

    # Walk ONLY native same-intent predecessor links already retained in history.
    # No discovery/replay, no scanning arbitrary roots or restoring old actors.
    current = Path(guard["events"]).parent
    n.require(current != origin and current.parent == original / "continuations")
    hop, hop_guard = current, guard
    seen = set()
    original_guard = None
    for _retained_depth in range(32):
        n.require(hop not in seen and hop.parent == original / "continuations")
        seen.add(hop)
        n.require(hop_guard["schema"] == guard["schema"])
        n.require(Path(hop_guard["events"]).parent == hop)
        n.require(
            hop_guard["config"]["invocation_intent"] == intent_ref
            and hop_guard["config"]["selection_ref"] == selection_ref
        )
        full_record = hop_guard["continuation_record"]
        n.require(Path(full_record["path"]) == hop / "mixed-wave-continuation.json")
        if hop != current:
            n.require(find(history, full_record["path"]) == full_record)
        record = load(full_record)
        n.require(
            record["schema"] == "millefeuille-native-mixed-wave-continuation/v1"
            and record["outcome"] == STATE
        )
        n.require(
            record["intent"] == intent_ref and record["selection"] == selection_ref
        )
        prior = record["mixed_plan"]
        n.require(prior["intent"] == intent_ref and prior["selection"] == selection_ref)
        n.require(record["previous_attempt"] == prior["previous_attempt"])
        archive = find(hop_guard["continuation_history"], hop / "original-PAUSE")
        pin(archive)
        protected.append(archive)
        if hop != current:
            n.require(find(history, archive["path"]) == archive)
            for filename in ("handoff-intent.json", "handoff-completed.json"):
                load(find(history, hop / filename))
        # Native immutable handoff schema and archived inode checks, including
        # R6's explicit stop normalization: original_pause, NOT old saved None.
        _handoff(
            hop,
            {k: full_record[k] for k in ("path", "sha256")},
            {"fences": prior["fences"], "pause": record["original_pause"]},
            intent_ref,
        )
        if hop == origin:
            original_guard = hop_guard
            n.require(original_guard["prospective_baseline"] == reference)
            original_guard_ref = find(history, origin / "retained-guard.json")
            n.require(
                {k: original_guard_ref[k] for k in ("path", "sha256")}
                == expected["originalProducerGuard"]
            )
            # Exact original native creation semantics, not a new receipt.
            proof = prior["prospective_baseline"]
            n.require(proof["state"] == "APPROVED_NOT_YET_ESTABLISHED")
            n.require(
                baseline
                == {
                    **proof,
                    "schema": "millefeuille-native-prospective-taxonomy-baseline/v1",
                    "state": "ESTABLISHED_PROSPECTIVE_BASELINE",
                    "continuation": str(origin),
                    "execution_source_pins": prior["execution_source_pins"],
                }
            )
            n.require(
                record["execution_source_pins"] == baseline["execution_source_pins"]
            )
            break
        previous = Path(record["previous_attempt"])
        n.require(previous.parent == original / "continuations" and previous != hop)
        previous_guard_ref = find(history, previous / "retained-guard.json")
        n.require(
            find(hop_guard["continuation_history"], previous_guard_ref["path"])
            == previous_guard_ref
        )
        hop, hop_guard = previous, load(previous_guard_ref)
    n.require(original_guard is not None)
    # Original immutable approval/decision pins, NOT a second approval consume.
    for role in ("approval", "decision", "input"):
        full = find(original_guard["pins"], baseline[role]["path"])
        n.require(find(baseline["pins"], full["path"]) == full)
        n.require({k: full[k] for k in ("path", "sha256")} == baseline[role])
        pin(full)
        protected.append(full)
    approval = read_role(baseline["approval"], technical=True)
    decision = read_role(baseline["decision"], technical=True)
    n.require(
        approval["schema"] == "millefeuille.owner-prospective-baseline-approval.v1"
        and approval["state"] == "APPROVED_EXACT_ONE_TIME_PROSPECTIVE_BASELINE"
    )
    n.require(approval["approvedBy"] == "gateway-owner")
    n.require(approval["scope"] == baseline["approved_scope"] == decision["scope"])
    n.require(approval["constraints"] == decision["mustNot"])
    n.require(
        approval["historicalCasProved"] is False
        and approval["historicalPhysicalCustodyGapAcknowledged"] is True
    )
    n.require(
        {"path": approval["decisionPath"], "sha256": approval["decisionSha256"]}
        == baseline["decision"]
    )
    scope = baseline["approved_scope"]
    n.require(
        scope["originalIntent"] == original.name
        and scope["path"]
        == str(Path(guard["config"]["taxonomy_store"]) / "current.json")
    )
    n.require(guard["config"]["max_revision_rounds"] == scope["maxRevisionRounds"])
    selection = checked(selection_ref)
    n.require(
        len(selection["candidates"])
        == sum(
            scope[k]
            for k in ("completedPreserved", "passivePreserved", "untouchedEligible")
        )
        == 85
    )
    checked(intent_ref)
    # Compare historical DATA only. NEVER pin/read/refresh the historical pointer.
    n.require(
        {k: baseline["new_current_pointer"][k] for k in ("path", "sha256")}
        == {k: approval["currentPointer"][k] for k in ("path", "sha256")}
    )
    for full in protected:
        pin(full)
    return reference


def validate_baseline(proof):
    """Revalidate exact approved current custody until native guarded admission."""
    n.require(proof["state"] == "APPROVED_NOT_YET_ESTABLISHED")
    n.require(proof["historical_physical_cas_proved"] is False)
    pin(proof["new_current_pointer"])
    for record in proof["pins"]:
        pin(record)
    for record in proof["directories"]:
        pin_directory(record)


def baseline_admission_lock(context):
    """Existing native taxonomy CAS lock, released only after guard capture."""
    from contextlib import ExitStack, contextmanager
    import fcntl

    @contextmanager
    def locked():
        with ExitStack() as lease:
            proof = context.get("mixed_plan", {}).get("prospective_baseline")
            if proof is not None:
                path = (
                    n.safe_path(context["config"]["taxonomy_store"]) / ".current.lock"
                )
                fd = os.open(
                    path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NOATIME", 0)
                )
                lease.callback(os.close, fd)
                fcntl.flock(fd, fcntl.LOCK_EX)
                validate_baseline(proof)
            yield lease

    return locked()


def establish_baseline(context, child, lease):
    """Parent/live CLI only: durable prospective adoption, not a reconstructed CAS."""
    proof = context.get("mixed_plan", {}).get("prospective_baseline")
    if proof is None:
        return None
    n.require(lease is not None)
    validate_baseline(proof)
    value = {
        **proof,
        "schema": "millefeuille-native-prospective-taxonomy-baseline/v1",
        "state": "ESTABLISHED_PROSPECTIVE_BASELINE",
        "continuation": str(child),
        "execution_source_pins": context["mixed_plan"]["execution_source_pins"],
    }
    path = child / "prospective-taxonomy-baseline.json"
    n.save_new(path, value)
    n.require(n.load(path) == value)
    return ref(path)
