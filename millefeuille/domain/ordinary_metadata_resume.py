"""Explicit first-binding-only cold handoff, never automatic stage retry."""

from collections import Counter
import copy
from pathlib import Path
import re

from millefeuille.domain import ordinary_mixed_resume as mixed
from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.ordinary_continue import census
from millefeuille.domain.ordinary_continue import json_reference as json_reference
from millefeuille.domain.ordinary_retained import pin, pin_directory, ref
from millefeuille.domain.pipeline_guards import marker_identity
from millefeuille.domain.postrun_reuse import _ref
from millefeuille.domain.protected_recovery import protected_value
from millefeuille.domain.retained_native_metadata import (
    binding_metadata,
    historical_sources,
    qualify_source,
)

MODE = "millefeuille-native-metadata-only-interrupted-handoff/v1"
PREFIX = {
    "events",
    "held",
    "handoff-intent.json",
    "handoff-completed.json",
    "original-PAUSE",
    "retained-guard.json",
    "mixed-wave-continuation.json",
    "native-stage-recipe.json",
}


def _digest(value):
    n.require(type(value) is str and re.fullmatch("[a-f0-9]{64}", value) is not None)
    return value


PREFIX_MODE = "millefeuille-native-metadata-only-preserved-seed-prefix-recovery/v2"
PREFIX_ATTEMPT = "035be7c506184fceaebe8cee402a32e0"
PREFIX_PRIOR = "70984ef2aad4b02b171542c856149507d4c46a974e460cb721a231cda4d56fa0"
PREFIX_SOURCE = "110be6cee4a69e47f537dd55c876198b42fc7533a8b568ed0639acf4e9295c80"
PREFIX_KEYS = ("2BKNPQGD", "2EEMBGUW", "2IAQ3CP8", "2N7XXYLS")
PREFIX_NATIVE_HASHES = {
    "handoff-completed.json": (
        "4dc36e82b3d08812b06fe2109e252d617196d66aef908ad4e5e2fafd1be36f7a"
    ),
    "handoff-intent.json": (
        "4a893c2d71ca5fa59cca0b3d1cd1e8c81b61c78a0c9b4bc1666df658c9595e9d"
    ),
    "mixed-wave-continuation.json": (
        "a09463dcefdb11d355c1ffff06b3e5296bde85910417616bc025a7620ede84c5"
    ),
    "native-stage-recipe.json": (
        "1cd07341c3006c7e89e51a3b6fc7295ba7dc2723e00d131ce4e7365badd7152a"
    ),
    "original-PAUSE": (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    ),
    "retained-guard.json": (
        "0a0c429af8cbe02f99cd7546bab29bb25749bc22df5ed788d37c980efcf0e4f4"
    ),
}
PREFIX_OUTPUT_HASHES = {
    "PAUSE": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/events/2BKNPQGD"
        "-preserved-science-seed.json"
    ): ("ba48e3304f2210cf08d384d67a2878b4f85dafde323c551ea293d3ff7e9ddd10"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/events/2EEMBGUW"
        "-preserved-science-seed.json"
    ): ("aa0d91206fd33a98a39edbcb2ed643afcfc1c603f723659b701c3062f68a2eaa"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/events/2IAQ3CP8"
        "-preserved-science-seed.json"
    ): ("353a8ecfea6cc1eb43109776db8e529fafbc641552e1096f5ee2e24c4aad17ee"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/events/2N7XXYLS"
        "-preserved-science-seed.json"
    ): ("7582abe5e0b506a02f23d3300d8c0a33b91a8e76a65f83c4984e75477e7f4d59"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/handoff-complet"
        "ed.json"
    ): ("4dc36e82b3d08812b06fe2109e252d617196d66aef908ad4e5e2fafd1be36f7a"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/handoff-intent."
        "json"
    ): ("4a893c2d71ca5fa59cca0b3d1cd1e8c81b61c78a0c9b4bc1666df658c9595e9d"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/mixed-wave-cont"
        "inuation.json"
    ): ("a09463dcefdb11d355c1ffff06b3e5296bde85910417616bc025a7620ede84c5"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/native-stage-re"
        "cipe.json"
    ): ("1cd07341c3006c7e89e51a3b6fc7295ba7dc2723e00d131ce4e7365badd7152a"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/original-PAUSE"
    ): ("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/035be7c506184fceaebe8cee402a32e0/retained-guard."
        "json"
    ): ("0a0c429af8cbe02f99cd7546bab29bb25749bc22df5ed788d37c980efcf0e4f4"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/701bf1b114844a349bacde107e7ed06a/metadata-only-s"
        "top-created.json"
    ): ("be7def0e3ee1ccc39eb82593b33fa50e3d58e42461a7eb2e3df929b6324dbe57"),
    (
        "ordinary-invocations/c198cd7ad4ab4cacbbe0109facfeb30b/cont"
        "inuations/701bf1b114844a349bacde107e7ed06a/metadata-only-s"
        "top-intent.json"
    ): ("9b38eb3d44cad5f03af42ecb78d2413373ab40b180335139ecb9fb707251ab09"),
    (
        "user-16110807-2BKNPQGD/runs/07fb0eb71cc349abae40b150df9051"
        "4c/parallel-native/1a1ea23ec50f762bb2d4abd7f40573470d6be93"
        "6ca0a0c6c9343e6ad2a8788f5/binding.json"
    ): ("8727f31c8750a5c3fa5fb6ffb0f3063d75962a3a037e48f4fce79f9e1c1dfc5c"),
    (
        "user-16110807-2EEMBGUW/runs/663fa87c6ea54a42b0a23b903e11a6"
        "80/parallel-native/1a1ea23ec50f762bb2d4abd7f40573470d6be93"
        "6ca0a0c6c9343e6ad2a8788f5/binding.json"
    ): ("ee5ee1a822a27df4c9efe9fd9b1cea5e57cbf6809c5a8f5682cac145a800183d"),
    (
        "user-16110807-2IAQ3CP8/runs/b9f3edce07fe4384a83258e12435b1"
        "9e/parallel-native/1a1ea23ec50f762bb2d4abd7f40573470d6be93"
        "6ca0a0c6c9343e6ad2a8788f5/binding.json"
    ): ("ca1ebfdcf95196391b5453782d85909c57bbe4a1916cd242c9d0ba178d0d9e22"),
    (
        "user-16110807-2N7XXYLS/runs/36b986598a3a4692a365e6d21f91c5"
        "de/parallel-native/1a1ea23ec50f762bb2d4abd7f40573470d6be93"
        "6ca0a0c6c9343e6ad2a8788f5/binding.json"
    ): ("ea52170beee6a634f79723677ccc2dc4ff1799c6b920cc0d23db8136b52b2eef"),
}
# Private historical data is supplied only by the native protected-input scope.


def _names(path):
    return [name for name, _ in mixed.entries(path)]


def _normalized_prefix_record(
    record, prior, guard, previous, root, intent_ref, selection_ref
):
    """Exact R6 native stop normalization; NOT a new saved prior/receipt/actor."""
    from millefeuille.domain.parallel_stage_receipts import checked

    old = prior["metadata_only_recovery"]
    n.require(
        old["schema"] == MODE
        and Path(prior["previous_attempt"]).name == "701bf1b114844a349bacde107e7ed06a"
        and prior["pause"] is None
    )
    old_previous = Path(old["interrupted_record"]["path"]).parent
    n.require(old_previous == Path(prior["previous_attempt"]))
    n.require(
        set(_names(old_previous))
        == PREFIX
        | {"metadata-only-stop-intent.json", "metadata-only-stop-created.json"}
    )
    n.require(not _names(old_previous / "events") and not _names(old_previous / "held"))
    pin(old["interrupted_guard_custody"])
    archive_refs = [
        v
        for v in guard["continuation_history"]
        if v["path"] == str(old_previous / "original-PAUSE")
    ]
    n.require(len(archive_refs) == 1)
    original_archive = archive_refs[0]
    pin(original_archive)
    intent_path = old_previous / "metadata-only-stop-intent.json"
    done_path = old_previous / "metadata-only-stop-created.json"
    # Select already captured native full history refs; never refresh an old pin.
    journal_refs = []
    for path in (intent_path, done_path):
        found = [v for v in guard["continuation_history"] if v["path"] == str(path)]
        n.require(len(found) == 1)
        pin(found[0])
        journal_refs.append(found[0])
    stop = checked({k: journal_refs[0][k] for k in ("path", "sha256")})
    done = checked({k: journal_refs[1][k] for k in ("path", "sha256")})
    n.require(
        stop
        == {
            "schema": "millefeuille-native-metadata-only-stop-intent/v1",
            "diagnosis": record["diagnosis"],
            "interrupted_record": old["interrupted_record"],
            "inert_binding": old["inert_binding"],
            "old_archived_pause": original_archive,
            "before_root_pause": "ABSENT",
            "original_census_sha256": n.digest(prior["output_census"]),
            "new_stop_is_not_historical_stop": True,
        }
    )
    n.require(
        done
        == {
            "schema": "millefeuille-native-metadata-only-stop-created/v1",
            "intent": journal_refs[0],  # original FULL native ref, already pinned above
            "new_pause": record["original_pause"],
            "old_archived_pause": original_archive,
        }
    )
    normalized_census = sorted(
        [
            *prior["output_census"],
            {
                "path": "PAUSE",
                "bytes": int(record["original_pause"]["size"]),
                "sha256": ref(previous / "original-PAUSE")["sha256"],
            },
            *(
                {
                    "path": Path(v["path"]).relative_to(root).as_posix(),
                    "bytes": int(v["custody"]["size"]),
                    "sha256": v["sha256"],
                }
                for v in journal_refs
            ),
        ],
        key=lambda entry: entry["path"],
    )
    n.require(record["original_census"] == normalized_census)
    # Compare ONLY the two protocol-normalized fields separately; every other
    # literal native record field is checked by the unchanged closed validator.
    literal = {
        **record,
        "original_pause": prior["pause"],
        "original_census": prior["output_census"],
    }
    from millefeuille.domain.ordinary_recipe_resume import _record

    _record(literal, prior, intent_ref, selection_ref)
    return journal_refs


def _bound_prefix_files(
    root,
    previous,
    prior,
    adopted,
    checkpoints,
    recipe_ref,
    constraints,
    current,
    directories,
):
    (
        'Only real035: four completed bind+seed pairs, six native files, two prior '
        'journals, stop.'
    )
    from millefeuille.domain.parallel_stage_receipts import checked

    n.require(
        set(constraints)
        == {
            "schema",
            "currentContinuation",
            "currentNativeObservedCustody",
            "newPaperMetadataCustody",
            "nativePreservedSeedCustody",
            "rootPauseCustody",
        }
    )
    metadata = constraints["newPaperMetadataCustody"]
    seed_pins = constraints["nativePreservedSeedCustody"]
    n.require(set(seed_pins) == set(PREFIX_KEYS))
    pause_ref = constraints["rootPauseCustody"]
    n.require(pause_ref == protected_value("PREFIX_EXPECTED_FULL")[str(root / "PAUSE")])
    pin(pause_ref)
    infos = {}
    newdirs = {str(previous), str(previous / "events"), str(previous / "held")}
    expected_metadata = set()
    for key in PREFIX_KEYS:
        subject = checkpoints[key]
        n.require(subject["mode"] == "completed-preserved")
        run = Path(subject["run_dir"])
        stage = run / "parallel-native" / n.digest(recipe_ref)
        path = stage / "binding.json"
        reference = _ref(path)
        n.require(
            metadata[str(path)] == protected_value("PREFIX_EXPECTED_FULL")[str(path)]
        )
        pin(metadata[str(path)])
        binding = checked(reference)
        n.require(binding["item_key"] == key and binding["recipe"] == recipe_ref)
        n.require(set(_names(stage)) == {"binding.json"})
        old_dirs = set(adopted[key]["directories"])
        extra = {str(stage.parent), str(stage)} - old_dirs
        expected_parent_names = {
            Path(p).name for p in old_dirs if Path(p).parent == stage.parent
        } | {stage.name}
        n.require(set(_names(stage.parent)) == expected_parent_names)
        for item in extra:
            value = metadata[item]
            n.require(value["kind"] == "directory" and value["path"] == item)
            pin(value)  # unchanged exact native directory ref, all stable fields
            # pin(value) dispatches to existing directory_ref and compares ALL
            # stable native directory fields. Regular-file ref(item) is invalid.
        expected_metadata.update({str(path), *extra})
        newdirs.update(extra)
        seed_path = previous / "events" / (key + "-preserved-science-seed.json")
        seed_ref = seed_pins[key]
        n.require(seed_ref == protected_value("PREFIX_EXPECTED_FULL")[str(seed_path)])
        pin(seed_ref)
        seed = checked({k: seed_ref[k] for k in ("path", "sha256")})
        n.require(
            seed
            == {
                "schema": "millefeuille-native-preserved-science-seed/v1",
                "recipe": recipe_ref,
                "binding": reference,
                "item_key": key,
                "phase": "provisional",
                "revision": 0,
                "next_stage": None,
                "completed_checkpoint": subject,
                "science_replay": False,
            }
        )
        infos[key] = {
            "path": path,
            "reference": reference,
            "binding": binding,
            "run": run,
            "new_directories": extra,
        }
    n.require(set(metadata) == expected_metadata)
    n.require(len(newdirs) == 10)
    old_files = {v["path"]: v for v in prior["output_census"]}
    now_files = {v["path"]: v for v in current}
    n.require(all(now_files.get(k) == v for k, v in old_files.items()))
    added = set(now_files) - set(old_files)
    n.require(added == set(PREFIX_OUTPUT_HASHES) and len(added) == 17)
    n.require(all(now_files[k]["sha256"] == v for k, v in PREFIX_OUTPUT_HASHES.items()))
    old_dirs = prior["output_directories"]
    n.require(set(directories) == set(old_dirs) | newdirs)
    n.require(
        not (newdirs & set(old_dirs))
        and all(directories[k] == v for k, v in old_dirs.items())
    )
    return infos, newdirs, metadata


def _prefix(previous, seed_keys=()):
    n.require({name for name, _ in mixed.entries(previous)} == PREFIX)
    n.require(not mixed.entries(previous / "held"))
    if seed_keys:
        n.require(previous.name == PREFIX_ATTEMPT and tuple(seed_keys) == PREFIX_KEYS)
        n.require(
            set(_names(previous / "events"))
            == {key + "-preserved-science-seed.json" for key in PREFIX_KEYS}
        )
    else:
        n.require(not mixed.entries(previous / "events"))


def require_metadata_only_terminal_boundary(previous):
    """Deny rich terminal recovery until genuine native claim/effects proof.

    A terminal result or intake claim is NOT a harmless seed-only prefix. This
    function only denies: basename presence cannot grant execution, authorize
    a new census or clear UNKNOWN, and no observer report is read as authority.
    """
    previous = n.safe_path(previous)
    names = {name for name, _ in mixed.entries(previous)}
    events = previous / "events"
    event_names = (
        {name for name, _ in mixed.entries(events)}
        if events.is_dir() and not events.is_symlink()
        else set()
    )
    rich = "result.json" in names or any(
        name.endswith(
            (
                "-intake-started.json",
                "-intake-effect-scope.json",
                "-pdf-readmission-context.json",
            )
        )
        for name in event_names
    )
    if rich:
        raise n.WritebackError(
            "TERMINAL_NATIVE_CLAIM_RECOVERY_UNQUALIFIED: metadata-only "
            "prefix mode cannot consume stopped intake/admission claims"
            "; require exact native terminal guard/result/claim/effects"
            " and closed census with all old and new UNKNOWN holds pres"
            "erved; no replay, repin or observer authority"
        )


def observe(args, library, roots):
    """SAME complete native authentication for readonly plan and live reconcile."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_batch import (
        native_pdf_inputs,
        operator_config,
        runtime_config,
        selection_bounds,
    )
    from millefeuille.domain.ordinary_recipe_resume import _handoff, _record
    from millefeuille.domain.parallel_stage_receipts import _root_owned, checked
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    n.require(getattr(args, "resume_metadata_only", False) is True)
    n.require(not getattr(args, "resume_recipe_before_metadata", False))
    n.require(not getattr(args, "resume_bootstrap_before_metadata", False))
    n.require(getattr(args, "resume_baseline_input", None) is None)
    root = n.safe_path(args.output_dir)
    _root_owned(root)
    previous = n.safe_path(args.continue_invocation)
    original = previous.parent.parent
    require_metadata_only_terminal_boundary(previous)
    n.require(original.parent == root / "ordinary-invocations")
    n.require(previous.parent == original / "continuations" and previous != original)
    references = {
        name: {
            "path": str(previous / filename),
            "sha256": _digest(getattr(args, flag, None)),
        }
        for name, filename, flag in (
            ("guard", "retained-guard.json", "resume_metadata_guard_sha256"),
            ("record", mixed.RECORD, "resume_metadata_record_sha256"),
            ("recipe", "native-stage-recipe.json", "resume_metadata_recipe_sha256"),
        )
    }
    guard, record, recipe = (
        checked(references[k]) for k in ("guard", "record", "recipe")
    )
    constraint_ref = {
        "path": str(n.safe_path(args.resume_metadata_custody_input)),
        "sha256": _digest(args.resume_metadata_custody_sha256),
    }
    n.require(not Path(constraint_ref["path"]).is_relative_to(root))
    constraints = checked(constraint_ref)  # factual tuples only
    prefix_mode = constraints.get("schema") == PREFIX_MODE
    _prefix(previous, PREFIX_KEYS if prefix_mode else ())
    if prefix_mode:
        n.require(
            previous.name == PREFIX_ATTEMPT
            and references["record"]["sha256"] == PREFIX_NATIVE_HASHES[mixed.RECORD]
        )
        n.require(
            constraints["rootPauseCustody"]
            == protected_value("PREFIX_EXPECTED_FULL")[str(root / "PAUSE")]
        )
        pin(constraints["rootPauseCustody"])
        n.require(
            all(
                ref(previous / name)["sha256"] == sha
                for name, sha in PREFIX_NATIVE_HASHES.items()
            )
        )
    else:
        n.require(not (root / "PAUSE").exists() and not (root / "PAUSE").is_symlink())
    n.require(constraints["currentContinuation"] == str(previous))
    custody_records = constraints["currentNativeObservedCustody"]
    n.require(set(custody_records) == PREFIX - {"events", "held"})
    for name, item in custody_records.items():
        n.require(item["path"] == str(previous / name))
        pin(item)
    for name, filename in (
        ("guard", "retained-guard.json"),
        ("record", mixed.RECORD),
        ("recipe", "native-stage-recipe.json"),
    ):
        n.require(
            {k: custody_records[filename][k] for k in ("path", "sha256")}
            == references[name]
        )
    n.require(guard["schema"] == "millefeuille-retained-deny-snapshot/v1")
    prior = checked(record["diagnosis"])
    n.require(prior["schema"] == mixed.SCHEMA and prior["state"] == mixed.STATE)
    if prefix_mode:
        n.require(
            record["diagnosis"]["sha256"] == PREFIX_PRIOR
            and prior["metadata_only_recovery"]["schema"] == MODE
        )
        n.require(n.digest(record["execution_source_pins"]) == PREFIX_SOURCE)
    else:
        n.require("metadata_only_recovery" not in prior)
    n.require("prospective_baseline" not in prior and prior["result"] is None)
    intent_ref = _ref(original / "intent.json")
    selection_ref = _ref(original / "selection.json")
    intent, snapshot = checked(intent_ref), checked(selection_ref)
    if prefix_mode:
        journal_refs = _normalized_prefix_record(
            record, prior, guard, previous, root, intent_ref, selection_ref
        )
    else:
        journal_refs = []
        _record(record, prior, intent_ref, selection_ref)
    historical = qualify_source(
        args.resume_metadata_source, record["execution_source_pins"]
    )
    n.require(prior["execution_source_pins"] == record["execution_source_pins"])
    n.require(
        prior["execution_source_pins_sha256"] == n.digest(historical["source_pins"])
    )
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["library_id"] == library and intent["output_dir"] == str(root))
    n.require(intent["roots"] == list(roots) and intent["selection"] == selection_ref)
    config = operator_config(args, library)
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
    n.require(guard["rows"] == rows and guard["events"] == str(previous / "events"))
    n.require(
        guard["config"]
        == {
            **projection,
            "held_output_dir": str(previous / "held"),
            "invocation_intent": intent_ref,
            "selection_ref": selection_ref,
        }
    )
    n.require(guard["continuation_record"] == ref(previous / mixed.RECORD))
    old_guard = checked(prior["retained_guard"])
    n.require(
        guard["roots"] == old_guard["roots"] and set(roots) == set(guard["roots"])
    )
    n.require(guard["stores"] == old_guard["stores"])
    n.require(guard["reconciled_holds"] == prior["holds"])
    handoff_intent, handoff = _handoff(
        previous,
        references["record"],
        {**prior, "pause": record["original_pause"]} if prefix_mode else prior,
        intent_ref,
    )
    n.require(recipe["current_invocation"] == references["record"])
    n.require(recipe["execution_source_pins"] == historical["source_pins"])
    old_adopted = guard["reservation_continuations"]
    n.require(
        old_adopted
        == {
            k: {**v, "active_continuation": str(previous)}
            for k, v in prior["adopted"].items()
        }
    )
    history = [
        ref(root / e["path"])
        for e in prior["output_census"]
        if e["path"] != "PAUSE"
        and not any(
            (root / e["path"]).is_relative_to(Path(v["paper"]))
            for v in old_adopted.values()
        )
    ]
    history += [
        ref(record["diagnosis"]["path"]),
        *journal_refs,
        ref(previous / "original-PAUSE"),
    ]
    n.require(guard["continuation_history"] == history)
    for item in (*history, *guard["pins"], *prior["holds"]):
        pin(item)
    for item in guard["dirs"]:
        pin_directory(item)
    n.require(set(prior["partitions"]) == set(keys) == set(prior["fences"]))
    n.require(
        set(prior["passive_items"])
        == {k for k, v in old_adopted.items() if "passive_checkpoint" in v}
    )
    n.require(
        set(prior["checkpoints"])
        == {k for k, v in old_adopted.items() if "final_checkpoint" in v}
    )
    # First real native binding is the ONLY extra paper file allowed by this mode.
    current_census = census(root)
    old_files = {v["path"]: v for v in prior["output_census"]}
    now_files = {v["path"]: v for v in current_census}
    prefix = previous.relative_to(root)
    handoff_additions = {str(prefix / name) for name in PREFIX - {"events", "held"}}
    directories = mixed.inventory(root)[1]
    if prefix_mode:
        infos, new_dirs, metadata_custody = _bound_prefix_files(
            root,
            previous,
            prior,
            old_adopted,
            prior["checkpoints"],
            references["recipe"],
            constraints,
            current_census,
            directories,
        )
        additions = set(now_files) - set(old_files)
    else:
        n.require(set(old_files) - set(now_files) == {"PAUSE"})
        for name, item in old_files.items():
            if name != "PAUSE":
                n.require(now_files[name] == item)
        additions = set(now_files) - set(old_files)
        binding_names = additions - handoff_additions
        n.require(len(binding_names) == 1 and handoff_additions <= additions)
        binding_path = root / next(iter(binding_names))
        n.require(binding_path.name == "binding.json")
        binding_ref = _ref(binding_path)
        raw = checked(binding_ref)
        key_bound = raw["item_key"]
        n.require(key_bound in prior["checkpoints"])
        n.require(prior["checkpoints"][key_bound]["mode"] == "completed-preserved")
        run = Path(prior["checkpoints"][key_bound]["run_dir"])
        n.require(
            binding_path.parent
            == run / "parallel-native" / n.digest(references["recipe"])
        )
        n.require(raw["recipe"] == references["recipe"])
        metadata_custody = constraints["newPaperMetadataCustody"]
        n.require(
            set(metadata_custody)
            == {
                str(binding_path),
                str(binding_path.parent),
                str(run / "parallel-native"),
            }
        )
        n.require(
            {k: metadata_custody[str(binding_path)][k] for k in ("path", "sha256")}
            == binding_ref
        )
        pin(metadata_custody[str(binding_path)])
        for path in (run / "parallel-native", binding_path.parent):
            item = metadata_custody[str(path)]
            status = path.lstat()
            n.require(
                item["path"] == str(path)
                and item["kind"] == "directory"
                and not path.is_symlink()
                and path.is_dir()
            )
            n.require(set(item["custody"]) == {"dev", "ino", "mode", "uid", "gid"})
            n.require(
                all(
                    str(getattr(status, "st_" + field)) == wanted
                    for field, wanted in item["custody"].items()
                )
            )
            n.require(
                item["dev"] == str(status.st_dev) and item["ino"] == str(status.st_ino)
            )
        n.require(
            {name for name, _ in mixed.entries(binding_path.parent)} == {"binding.json"}
        )
        n.require(
            {name for name, _ in mixed.entries(run / "parallel-native")}
            == {binding_path.parent.name}
        )
        directories = mixed.inventory(root)[1]
        new_dirs = {
            str(previous),
            str(previous / "events"),
            str(previous / "held"),
            str(run / "parallel-native"),
            str(binding_path.parent),
        }
        n.require(set(directories) == set(prior["output_directories"]) | new_dirs)
        n.require(not new_dirs & set(prior["output_directories"]))
        for path, item in prior["output_directories"].items():
            n.require(directories[path] == item)
        infos = {
            key_bound: {
                "path": binding_path,
                "reference": binding_ref,
                "binding": raw,
                "run": run,
                "new_directories": {
                    str(run / "parallel-native"),
                    str(binding_path.parent),
                },
            }
        }
    adopted = copy.deepcopy(old_adopted)
    checkpoints = copy.deepcopy(prior["checkpoints"])
    sources = [historical]
    if prefix_mode:
        sources.append(prior["metadata_only_recovery"]["historical_source"])
    with historical_sources(sources):
        # Original strict reader invokes the typed retention extension, including
        # original external/global pins; no observer PASS is an input.
        readbacks = {}
        for item_key, info in infos.items():
            witness = n.load(info["run"] / "07-retention-intent.json")[
                "successor_witness"
            ]
            binding, _, _ = binding_metadata(info["reference"], info["run"], witness)
            n.require(binding["completed_checkpoint"] == checkpoints[item_key])
            readbacks[item_key] = {
                "binding": info["reference"],
                "recipe": references["recipe"],
                "native_binding_semantics_verified": True,
                "execution_authority": False,
                "original_science_producer_sha256": n.digest(
                    binding["source_producer_pins"]
                ),
                "historical_execution_source_sha256": n.digest(
                    historical["source_pins"]
                ),
                "original_retention_witness_source_sha256": n.digest(
                    witness["source_pins"]
                ),
                "original_retirement_verified_by_native_reader": True,
            }
        for row in rows:
            key = row["item_key"]
            paper = root / ("user-" + library + "-" + key)
            for other in roots:
                if Path(other) != root:
                    n.require(
                        not (Path(other) / paper.name).exists()
                        and not (Path(other) / paper.name).is_symlink()
                    )
            fence = (
                Path(config["taxonomy_store"])
                / "paper-lifecycle-ownership"
                / (library + "-" + key + ".json")
            )
            n.require(_ref(fence) == prior["fences"][key])
            owner = checked(prior["fences"][key])
            n.require(
                owner["authority_sha256"] == intent_ref["sha256"]
                and owner["output_dir"] == str(root)
            )
            item = old_adopted.get(key)
            if item is None:
                n.require(
                    prior["partitions"][key] == "untouched"
                    and not paper.exists()
                    and not paper.is_symlink()
                )
                continue
            n.require(item["paper"] == str(paper))
            if "passive_checkpoint" in item:
                mixed.validate_passive(item, row, config)
                n.require(
                    item["passive_checkpoint"]["item"] == prior["passive_items"][key]
                )
                continue
            cp = item["final_checkpoint"]
            if cp["mode"] == "completed-preserved":
                verified, files, dirs = mixed.completed_checkpoint(
                    cp["completed_reference"],
                    row,
                    config,
                    item,
                    producer_source=n.safe_path(args.resume_producer_source),
                )
            else:
                n.require(cp["mode"] == "sealed-science-resume")
                verified, files, dirs = mixed.science_checkpoint(
                    cp["science_receipt"], row, config, args.resume_producer_source
                )
            n.require(verified == cp)
            for path, record_ref in item["files"].items():
                n.require(files[path] == record_ref)
            for path, record_ref in item["directories"].items():
                n.require(dirs[path] == record_ref)
            info = infos.get(key)
            if info is None:
                n.require(files == item["files"] and dirs == item["directories"])
            else:
                n.require(set(files) - set(item["files"]) == {str(info["path"])})
                n.require(
                    set(dirs) - set(item["directories"]) == info["new_directories"]
                )
            start, end = mixed._actor(
                previous, guard, key, intent_ref, selection_ref, library
            )
            n.require(start == item["previous_start"] and end == item["previous_end"])
            adopted[key] = {**item, "files": files, "directories": dirs}
        from millefeuille.domain.ordinary_batch import adopted_custody
        from millefeuille.domain.parallel_stage_receipts import (
            historical_binding_preflight,
            producer_input_preflight,
        )

        science = historical_binding_preflight(
            rows, checkpoints, args.resume_producer_source
        )
        n.require(set(science) == set(checkpoints))
        custody, entered = adopted_custody(old_adopted)
        for item_key, info in infos.items():
            custody.inert_metadata[item_key] = {
                "binding": info["reference"],
                "checkpoint": checkpoints[item_key],
                "files": {str(info["path"]): metadata_custody[str(info["path"])]},
                "directories": {p: directories[p] for p in info["new_directories"]},
            }
        custody.enable_parallel()
        guard_custody = custody_records["retained-guard.json"]
        verified_guard, wire = producer_input_preflight(
            guard_custody,
            custody,
            entered,
            references["recipe"],
            args.resume_metadata_source,
            record["execution_source_pins"],
        )
        n.require(verified_guard == guard and wire == references["guard"])
    pins = source_pins()
    n.require(n.digest(pins) == args.resume_source_sha256)
    pdf_plan, candidates = native_pdf_inputs(
        args, intent_ref, selection_ref, prior["passive_items"]
    )
    n.require(
        pdf_plan == recipe["pdf_readmission_plan"]
        and candidates == set(recipe["readmission_candidate_keys"])
    )
    if candidates:
        from millefeuille.domain.parallel_stage_receipts import (
            pdf_admission_input_preflight,
        )

        pdf_admission_input_preflight(guard, pdf_plan)
    from millefeuille.cli.deferred_batch import coordinator_membership

    preserved, membership = coordinator_membership(
        {**projection, "invocation_intent": intent_ref, "selection_ref": selection_ref},
        rows,
        prior["passive_items"],
        checkpoints,
        pdf_readmission_plan=pdf_plan,
    )
    n.require(all(item.get("outcome") == "UNKNOWN" for item in preserved.values()))
    from millefeuille.domain.pipeline_guards import check_pause

    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    _prefix(previous, PREFIX_KEYS if prefix_mode else ())
    n.require(
        census(root) == current_census and mixed.inventory(root)[1] == directories
    )
    report = copy.deepcopy(prior)
    report.update(
        previous_attempt=str(previous),
        result=None,
        retained_guard=references["guard"],
        retained_pins=guard["pins"],
        retained_dirs=guard["dirs"],
        adopted=adopted,
        checkpoints=checkpoints,
        output_census=current_census,
        output_directories=directories,
        pause=marker_identity(root / "PAUSE") if prefix_mode else None,
        execution_source_pins=pins,
        execution_source_pins_sha256=n.digest(pins),
        execution_source_root=str(Path(__file__).resolve().parents[2]),
        producer_source=str(n.safe_path(args.resume_producer_source)),
    )
    report["metadata_only_recovery"] = {
        "schema": PREFIX_MODE if prefix_mode else MODE,
        "physical_custody_constraints": constraint_ref,
        "observation_fields_grant_authority": False,
        "interrupted_guard": references["guard"],
        "interrupted_guard_custody": guard_custody,
        "interrupted_record": references["record"],
        "recipe": references["recipe"],
        "prior_native_plan": record["diagnosis"],
        "handoff_intent": handoff_intent,
        "handoff_completed": handoff,
        "historical_source": historical,
        "historical_sources": sources,
        "inert_binding": next(iter(infos.values()))["reference"],
        "inert_bindings": {key: info["reference"] for key, info in infos.items()},
        "completed_checkpoints": {key: checkpoints[key] for key in infos},
        "preserved_seed_keys": list(PREFIX_KEYS) if prefix_mode else [],
        "new_file_paths": sorted(additions),
        "new_directory_paths": sorted(new_dirs),
        "native_commit_reconstructed": False,
        "historical_exit_code": None,
        "old_authority_restored": False,
        "producer_minted": False,
        "scope": (
            "exact035 four native completed binding+preserved-seed pair"
            "s; old701+PAUSE deny-only"
        )
        if prefix_mode
        else (
            "first-binding-only; no seed/claim/STARTED/provider/admissi"
            "on/epoch/stage namespace"
        ),
        "counts": dict(Counter(prior["partitions"].values())),
    }
    report["metadata_only_recovery"]["binding_readbacks"] = readbacks
    report["metadata_only_recovery"]["binding_readback"] = next(
        iter(readbacks.values())
    )
    report["binding_source_preflight"] = science
    report["coordinator_membership"] = membership
    report["producer_input_preflight"] = {
        "guard_wire": wire,
        "guard_custody": guard_custody,
        "recipe": references["recipe"],
        "entered_keys": sorted(entered),
        "opaque_producer_minted": False,
        "execution_source_pins_sha256": n.digest(record["execution_source_pins"]),
    }
    return report


def normalize_stop(context):
    """Journal a NEW protective stop after cold validation, before credentials.

    Partial journals are held. No auto-replay, no historical PAUSE restoration.
    """
    from millefeuille.domain.final_durability import sync
    from millefeuille.domain.parallel_stage_receipts import _root_owned
    from millefeuille.domain.pipeline_guards import create_pause, marker_identity

    plan = context["mixed_plan"]
    recovery = plan["metadata_only_recovery"]
    if recovery["schema"] == "millefeuille-native-nested-first-binding-recovery/v1":
        from millefeuille.domain.ordinary_nested_binding_resume import (
            normalize_stop as nested_stop,
        )

        return nested_stop(context)
    if recovery["schema"] == "millefeuille-native-stopped-six-seed-recovery/v1":
        from millefeuille.domain.ordinary_seeded_prefix_resume import (
            normalize_stop as validate_seeded_stop,
        )

        return validate_seeded_stop(context)
    if recovery["schema"] == "millefeuille-native-post-first-binding-recovery/v1":
        from millefeuille.domain.ordinary_post_binding_resume import (
            normalize_stop as validate_existing_stop,
        )

        return validate_existing_stop(context)
    if recovery["schema"] == PREFIX_MODE:
        root = Path(context["intent"]["output_dir"])
        previous = Path(context["previous_attempt"])
        _root_owned(root)
        _prefix(previous, PREFIX_KEYS)
        n.require(context["pause"] == marker_identity(root / "PAUSE"))
        n.require(
            census(root) == context["census"]
            and mixed.inventory(root)[1] == plan["output_directories"]
        )
        return
    n.require(recovery["schema"] == MODE)
    root = Path(context["intent"]["output_dir"])
    previous = Path(context["previous_attempt"])
    _root_owned(root)
    _prefix(previous)
    n.require(census(root) == context["census"])
    n.require(mixed.inventory(root)[1] == plan["output_directories"])
    n.require(not (root / "PAUSE").exists() and not (root / "PAUSE").is_symlink())
    intent_path = previous / "metadata-only-stop-intent.json"
    done_path = previous / "metadata-only-stop-created.json"
    n.require(not intent_path.exists() and not done_path.exists())
    archived = ref(previous / "original-PAUSE")
    pin(archived)
    intent = {
        "schema": "millefeuille-native-metadata-only-stop-intent/v1",
        "diagnosis": context["report_ref"],
        "interrupted_record": recovery["interrupted_record"],
        "inert_binding": recovery["inert_binding"],
        "old_archived_pause": archived,
        "original_census_sha256": n.digest(context["census"]),
        "before_root_pause": "ABSENT",
        "new_stop_is_not_historical_stop": True,
    }
    try:
        n.save_new(intent_path, intent)
        create_pause(root / "PAUSE")
        sync(root)
        marker = marker_identity(root / "PAUSE")
        n.save_new(
            done_path,
            {
                "schema": "millefeuille-native-metadata-only-stop-created/v1",
                "intent": ref(intent_path),
                "new_pause": marker,
                "old_archived_pause": archived,
            },
        )
        pin(archived)
        current = census(root)
        old = {v["path"]: v for v in context["census"]}
        now = {v["path"]: v for v in current}
        additions = {
            "PAUSE",
            str(intent_path.relative_to(root)),
            str(done_path.relative_to(root)),
        }
        n.require(set(now) == set(old) | additions and not set(old) & additions)
        for path, item in old.items():
            n.require(now[path] == item)
        n.require(mixed.inventory(root)[1] == plan["output_directories"])
        context["census"] = current
        context["pause"] = marker
        context["history"] += [ref(intent_path), ref(done_path)]
        context["metadata_stop_journal"] = ref(done_path)
    except BaseException:
        create_pause(root / "PAUSE")
        raise
