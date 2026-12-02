"""One source-qualified interrupted handoff BEFORE native recipe/metadata only.

Read-only reconciliation, not dispatch authority. Actual root ownership, complete
journal/census/guard/science/denial checks are rerun by ordinary native reconcile.
The ordinary begin journal then archives the exact current PAUSE into a NEW
continuation. Never repair an old guard, invent a result, or re-adopt a baseline.
"""

from collections import Counter
import copy
from pathlib import Path
import stat

from millefeuille.domain import ordinary_mixed_resume as mixed
from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.ordinary_continue import (
    _native_entries,
    census,
    json_reference,
)
from millefeuille.domain.ordinary_retained import pin, pin_directory, ref
from millefeuille.domain.parallel_stage_receipts import _root_owned, checked
from millefeuille.domain.postrun_reuse import _ref as state_ref

# The reviewed actual failed source writes/fsyncs native-stage-recipe.json
# BEFORE open_producer, worker credentials, coordinator/executor or stage calls.
# No other source/version/failure boundary is accepted by this recovery route.
FAILED_BOOTSTRAP_SOURCE = (
    "b4e6094e499b18319bb437579aea37084180e296582e201deda1735a93dd8bd9"
)
STAGE = "millefeuille-native-handoff-before-recipe/v1"
NAMES = {
    "events",
    "held",
    "handoff-intent.json",
    "handoff-completed.json",
    mixed.RECORD,
    "original-PAUSE",
    "retained-guard.json",
}
GUARD_FIELDS = {
    "schema",
    "scope_sha256",
    "pins",
    "dirs",
    "roots",
    "stores",
    "config",
    "rows",
    "events",
    "continuation_record",
    "reconciled_holds",
    "reservation_continuations",
    "continuation_history",
}


def _digest(value):
    n.require(
        type(value) is str
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )
    return value


def _prefix(previous):
    """No unknown/orphan metadata, claims, HELD, result or empty stage namespace."""
    entries = dict(_native_entries(previous))
    n.require(set(entries) == NAMES)
    for name, status in entries.items():
        if name in {"events", "held"}:
            n.require(stat.S_ISDIR(status.st_mode))
            n.require(stat.S_IMODE(status.st_mode) == 0o700)
            n.require(_native_entries(previous / name) == [])
        else:
            n.require(stat.S_ISREG(status.st_mode) and status.st_nlink == 1)
            if name != "original-PAUSE":
                n.require(stat.S_IMODE(status.st_mode) == 0o600)


def _failed_source(args, pins):
    from millefeuille.domain import deferred_final as final

    n.require(type(pins) is dict and n.digest(pins) == FAILED_BOOTSTRAP_SOURCE)
    n.require(getattr(args, "resume_bootstrap_source", None) is not None)
    source = n.safe_path(args.resume_bootstrap_source)
    # Verify the COMPLETE frozen package, never current pins or a physical subset.
    physical = {
        path.relative_to(source).as_posix(): final._sha(path)
        for path in sorted(
            final._checkpoint_entries(source / "millefeuille", recursive=True)
        )
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }
    n.require(physical == pins)
    mixed.producer_check(pins, source)
    return {"source_root": str(source), "source_pins_sha256": FAILED_BOOTSTRAP_SOURCE}


def observe(args, library, roots):
    """Must be called by the REAL ordinary CLI under its kernel root lock."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_batch import (
        native_pdf_inputs,
        operator_config,
        runtime_config,
        selection_bounds,
    )
    from millefeuille.domain.pipeline_guards import check_pause, marker_identity
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    n.require(getattr(args, "resume_bootstrap_before_metadata", None) is True)
    n.require(
        getattr(args, "resume_baseline_input", None) is None
        and getattr(args, "resume_baseline_sha256", None) is None
    )
    root = n.safe_path(args.output_dir)
    _root_owned(root)  # actual exclusive current native lock, never a stored bool
    previous = n.safe_path(args.continue_invocation)
    original = previous.parent.parent
    n.require(original.parent == root / "ordinary-invocations")
    n.require(previous.parent == original / "continuations")
    n.require(previous != original)
    _prefix(previous)
    guard_ref = {
        "path": str(previous / "retained-guard.json"),
        "sha256": _digest(getattr(args, "resume_bootstrap_guard_sha256", None)),
    }
    record_ref = {
        "path": str(previous / mixed.RECORD),
        "sha256": _digest(getattr(args, "resume_bootstrap_record_sha256", None)),
    }
    guard, record = checked(guard_ref), checked(record_ref)
    n.require(set(guard) == GUARD_FIELDS)
    n.require(guard["schema"] == "millefeuille-retained-deny-snapshot/v1")
    n.require(record["schema"] == "millefeuille-native-mixed-wave-continuation/v1")
    n.require(record["outcome"] == mixed.STATE)
    n.require(getattr(args, "resume_producer_source", None) is not None)
    failed_source = _failed_source(args, record["execution_source_pins"])
    prior = record["mixed_plan"]
    n.require(prior["schema"] == mixed.SCHEMA and prior["state"] == mixed.STATE)
    n.require("prospective_baseline" not in prior)
    n.require("bootstrap_recovery" not in prior)  # no generalized retry chain
    n.require(prior["execution_source_pins"] == record["execution_source_pins"])
    n.require(json_reference(record["diagnosis"]) == prior)
    prior_attempt = n.safe_path(prior["previous_attempt"])
    n.require(prior_attempt != previous and prior_attempt.is_relative_to(original))
    n.require(
        prior_attempt == original or prior_attempt.parent == original / "continuations"
    )
    intent_ref = state_ref(original / "intent.json")
    selection_ref = state_ref(original / "selection.json")
    intent, snapshot = json_reference(intent_ref), json_reference(selection_ref)
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["selection"] == selection_ref and intent["library_id"] == library)
    n.require(intent["output_dir"] == str(root) and intent["roots"] == list(roots))
    config = operator_config(args, library)  # ORIGINAL historical comparison unchanged
    projection = runtime_config(args, library, intent=intent)
    for field in ("max_items", "batch_size", "concurrency"):
        n.require(intent[field] == getattr(args, field))
    rows, keys = snapshot["candidates"], intent["keys"]
    n.require(
        keys and len(keys) == len(set(keys)) and [r["item_key"] for r in rows] == keys
    )
    bounds = selection_bounds(args, library, snapshot["retained_scope"])
    _validate_frozen_selection(snapshot, **bounds)
    n.require(prior["intent"] == intent_ref and prior["selection"] == selection_ref)
    n.require(guard["rows"] == rows)
    n.require(
        guard["config"]
        == {
            **config,
            "held_output_dir": str(previous / "held"),
            "invocation_intent": intent_ref,
            "selection_ref": selection_ref,
        }
    )
    n.require(guard["events"] == str(previous / "events"))
    n.require(guard["continuation_record"] == ref(previous / mixed.RECORD))
    prior_guard = checked(prior["retained_guard"])
    n.require(
        guard["roots"] == prior_guard["roots"] and set(guard["roots"]) == set(roots)
    )
    n.require(guard["stores"] == prior_guard["stores"])
    n.require(config["taxonomy_store"] in guard["stores"])
    expected_record = {
        "schema": "millefeuille-native-mixed-wave-continuation/v1",
        "mixed_plan": prior,
        "execution_source_pins": prior["execution_source_pins"],
        "final_checkpoint": prior["checkpoints"],
        "passive_items": prior["passive_items"],
        "outcome": mixed.STATE,
        "intent": intent_ref,
        "selection": selection_ref,
        "diagnosis": record["diagnosis"],
        "original_holds": prior["holds"],
        "original_pause": prior["pause"],
        "original_census": prior["output_census"],
        "download_checkpoint": None,
        "ocr_checkpoint": None,
        "previous_attempt": prior["previous_attempt"],
        "raw_pdf_get": "sealed science preserved; only untouched items may start",
        "basis": (
            "canonical completed reuse and immutable terminal denials; "
            "only original untouched items may start; UNKNOWN is not adjudicated"
        ),
    }
    n.require(record == expected_record)
    n.require(guard["reconciled_holds"] == prior["holds"])
    handoff_intent_ref = state_ref(previous / "handoff-intent.json")
    handoff_ref = state_ref(previous / "handoff-completed.json")
    handoff_intent, handoff = checked(handoff_intent_ref), checked(handoff_ref)
    n.require(
        set(handoff_intent)
        == {
            "same_invocation",
            "fences",
            "prior_workers_drained",
            "credential_expires_at",
            "archive_pause_to",
        }
    )
    n.require(
        handoff_intent["same_invocation"] == intent_ref
        and handoff_intent["fences"] == prior["fences"]
    )
    n.require(handoff_intent["prior_workers_drained"] is True)
    n.require(
        type(handoff_intent["credential_expires_at"]) in (int, float)
        and handoff_intent["credential_expires_at"] > 0
    )
    n.require(handoff_intent["archive_pause_to"] == str(previous / "original-PAUSE"))
    n.require(
        handoff
        == {
            "same_invocation": intent_ref,
            "fences": prior["fences"],
            "archived_pause": ref(previous / "original-PAUSE"),
            "download_continuation": record_ref,
        }
    )
    # This is the journal's archived file role, not an active stop marker.
    # Pin ALL current custody to the authentic completed handoff, including
    # ctime after rename; compare the pre-rename identity without relabeling it.
    archived = handoff["archived_pause"]
    pin(archived)
    n.require(archived["sha256"] == n.sha(b"") == prior["pause"]["sha256"])
    custody = archived["custody"]
    n.require(custody["size"] == "0" and custody["nlink"] == "1")
    n.require(stat.S_ISREG(int(custody["mode"])))
    n.require(stat.S_IMODE(int(custody["mode"])) in {0o600, 0o644})
    n.require(stat.S_IMODE(int(custody["mode"])) == prior["pause"]["mode"])
    for field, historical in (
        ("dev", "device"),
        ("ino", "inode"),
        ("size", "size"),
        ("mtime_ns", "mtime_ns"),
    ):
        n.require(custody[field] == str(prior["pause"][historical]))
    # The old expiry/drained facts are historical only. Actual current root
    # ownership and source-qualified absence of ANY recipe/executor are required.
    adopted = guard["reservation_continuations"]
    n.require(
        adopted
        == {
            key: {**value, "active_continuation": str(previous)}
            for key, value in prior["adopted"].items()
        }
    )
    expected_history = [
        ref(root / entry["path"])
        for entry in prior["output_census"]
        if entry["path"] != "PAUSE"
        and not any(
            (root / entry["path"]).is_relative_to(Path(v["paper"]))
            for v in adopted.values()
        )
    ]
    expected_history += [
        ref(record["diagnosis"]["path"]),
        ref(previous / "original-PAUSE"),
    ]
    n.require(guard["continuation_history"] == expected_history)
    for reference in guard["continuation_history"]:
        pin(reference)
    for reference in guard["pins"]:
        pin(reference)
    for reference in guard["dirs"]:
        pin_directory(reference)
    for reference in prior["holds"]:
        pin(reference)
    n.require(set(prior["partitions"]) == set(keys))
    n.require(
        dict(Counter(prior["partitions"].values()))
        == {
            "final-published": 6,
            "passive-terminal-preserved": 8,
            "completed-science": 1,
            "untouched": 70,
        }
    )
    n.require(set(prior["fences"]) == set(keys))
    n.require(
        set(prior["passive_items"])
        == {k for k, v in adopted.items() if "passive_checkpoint" in v}
    )
    n.require(
        set(prior["checkpoints"])
        == {k for k, v in adopted.items() if "final_checkpoint" in v}
    )
    for row in rows:
        key = row["item_key"]
        paper = root / ("user-" + library + "-" + key)
        for other in roots:
            if Path(other) != root:
                n.require(not (Path(other) / paper.name).exists())
                n.require(not (Path(other) / paper.name).is_symlink())
        fence = (
            Path(config["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (library + "-" + key + ".json")
        )
        n.require(state_ref(fence) == prior["fences"][key])
        owner = json_reference(prior["fences"][key])
        n.require(
            owner["output_dir"] == str(root)
            and owner["authority_sha256"] == intent_ref["sha256"]
        )
        item = adopted.get(key)
        if item is None:
            n.require(prior["partitions"][key] == "untouched")
            n.require(not paper.exists() and not paper.is_symlink())
            continue
        n.require(item["paper"] == str(paper))
        if "passive_checkpoint" in item:
            n.require(prior["partitions"][key] == "passive-terminal-preserved")
            mixed.validate_passive(item, row, config)
            n.require(item["passive_checkpoint"]["item"] == prior["passive_items"][key])
        else:
            checkpoint = item["final_checkpoint"]
            if checkpoint["mode"] == "completed-preserved":
                n.require(prior["partitions"][key] == "final-published")
                verified, files, directories = mixed.completed_checkpoint(
                    checkpoint["completed_reference"],
                    row,
                    config,
                    item,
                    producer_source=n.safe_path(args.resume_producer_source),
                )
            else:
                n.require(checkpoint["mode"] == "sealed-science-resume")
                n.require(prior["partitions"][key] == "completed-science")
                verified, files, directories = mixed.science_checkpoint(
                    checkpoint["science_receipt"],
                    row,
                    config,
                    args.resume_producer_source,
                )
            n.require(
                verified == checkpoint
                and files == item["files"]
                and directories == item["directories"]
            )
            start, end = mixed._actor(
                previous, guard, key, intent_ref, selection_ref, library
            )
            n.require(start == item["previous_start"] and end == item["previous_end"])
    # Compare EVERY output file and directory. Only the exact actual completed
    # handoff prefix and native recreated empty PAUSE may differ from priorplan.
    output_census = census(root)
    old_files = {v["path"]: v for v in prior["output_census"]}
    now_files = {v["path"]: v for v in output_census}
    prefix = previous.relative_to(root)
    additions = {str(prefix / name) for name in NAMES - {"events", "held"}}
    n.require(set(now_files) == set(old_files) | additions)
    n.require(not additions & set(old_files))
    for name, value in old_files.items():
        n.require(now_files[name] == value)  # PAUSE bytes remain empty, identity below
    n.require(
        now_files[str(prefix / "original-PAUSE")]["bytes"]
        == old_files["PAUSE"]["bytes"]
        == 0
    )
    n.require(
        now_files[str(prefix / "original-PAUSE")]["sha256"]
        == old_files["PAUSE"]["sha256"]
    )
    directories = mixed.inventory(root)[1]
    new_dirs = {str(previous), str(previous / "events"), str(previous / "held")}
    n.require(set(directories) == set(prior["output_directories"]) | new_dirs)
    n.require(not new_dirs & set(prior["output_directories"]))
    for name, value in prior["output_directories"].items():
        n.require(directories[name] == value)
    pause = marker_identity(root / "PAUSE")
    n.require(pause["mode"] == 0o600)
    current_pins = source_pins()
    n.require(n.digest(current_pins) == args.resume_source_sha256)
    pdf_plan, candidates = native_pdf_inputs(
        args, intent_ref, selection_ref, prior["passive_items"]
    )
    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    _prefix(previous)
    n.require(checked(guard_ref) == guard and checked(record_ref) == record)
    report = copy.deepcopy(prior)
    report.update(
        previous_attempt=str(previous),
        result=None,
        historical_result=prior["result"],
        retained_guard=guard_ref,
        retained_pins=guard["pins"],
        retained_dirs=guard["dirs"],
        adopted=adopted,
        output_census=output_census,
        output_directories=directories,
        pause=pause,
        execution_source_pins=current_pins,
        execution_source_pins_sha256=n.digest(current_pins),
        execution_source_root=str(Path(__file__).resolve().parents[2]),
        producer_source=str(n.safe_path(args.resume_producer_source)),
    )
    report["bootstrap_recovery"] = {
        "schema": STAGE,
        "interrupted_guard": guard_ref,
        "interrupted_record": record_ref,
        "handoff_intent": handoff_intent_ref,
        "handoff_completed": handoff_ref,
        "failed_source": failed_source,
        "prior_native_plan": record["diagnosis"],
        "historical_result": prior["result"],
        "exact_prefix": sorted(NAMES),
        "runtime_projection": {
            k: projection[k]
            for k in (
                "batch_size",
                "concurrency",
                "review_concurrency",
                "stage_scheduler",
            )
        },
        "pdf_readmission_plan": pdf_plan,
        "candidate_keys": sorted(candidates),
        "boundary": (
            "committed-handoff/no-recipe/no-events/no-held/no-executor/"
            "no-stage-provider"
        ),
        "journal_resume": (
            "ordinary_mixed_resume.reconcile -> ordinary_continue.begin; new child only"
        ),
        "old_guard_result_baseline": (
            "immutable; no new result, repin, adoption or consumed-baseline renewal"
        ),
    }
    return report
