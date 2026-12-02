"""Closed native terminal-result recovery, never an UNKNOWN-effect retry.

This is a distinct, deliberately narrow successor to first-binding recovery:
completed bindings/seeds and a provisional snapshot, followed by failed
*pre-dispatch* coordinator events. Every added file has a literal producer role.
Provider/stage claims, publication attempts, arbitrary partial papers and empty
extra namespaces fail closed. The root lock excludes the previous native owner;
no historical PID/birth record is invented for a generation that did not save one.
"""

import copy
import math
import os
from pathlib import Path

from millefeuille.domain import standalone_writeback as n

KIND = "millefeuille-native-pre-dispatch-terminal-result-recovery/v1"
HISTORY = "millefeuille-native-pre-dispatch-terminal-result-history/v1"


def require(value, reason):
    if not value:
        raise n.WritebackError("native-terminal-result:" + reason)


def is_plan(value):
    return value.get("metadata_only_recovery", {}).get("kind") == KIND


def _wire(reference):
    return {key: reference[key] for key in ("path", "sha256")}


def _read(reference):
    from millefeuille.domain.parallel_stage_receipts import checked

    return checked(_wire(reference))


def _partitions(record, result):
    """Derive from exact original rows, not summary counts or exception names."""
    from millefeuille.domain import ordinary_mixed_resume as mixed

    prior = record["mixed_plan"]
    intent, selected = _read(record["intent"]), _read(record["selection"])
    ordered = intent["keys"]
    require(
        ordered == [row["item_key"] for row in selected["candidates"]]
        and len(ordered) == len(set(ordered))
        and result["intent"] == record["intent"] == prior["intent"]
        and result["selection"] == record["selection"] == prior["selection"]
        and result["schema"] == "millefeuille-ordinary-full-batch-result/v1"
        and result["status"] == "stopped-with-unresolved"
        and result["automatic_retry"] is False,
        "native-result-original-intent-selection",
    )
    items = result["items"]
    require(
        type(items) is list
        and len(items) == len(ordered)
        and len({item["item_key"] for item in items}) == len(items)
        and {item["item_key"] for item in items} == set(ordered),
        "complete-unique-result-membership",
    )
    by_key = {item["item_key"]: item for item in items}
    groups = {name: [] for name in ("completed", "held", "untouched")}
    for key in ordered:
        item = by_key[key]
        if item["status"] == "held-do-not-replay":
            require(item["outcome"] == "UNKNOWN", "unknown-hold-never-cleared")
            groups["held"].append(key)
        elif item["status"] == "not-admitted":
            require(prior["partitions"][key] == "untouched", "originally-untouched")
            groups["untouched"].append(key)
        else:
            require(
                item["status"] == "science-preserved-final-pass-pending"
                and item["science_replay"] is False
                and item["current_final_epoch_complete"] is False
                and prior["checkpoints"][key]["mode"] == "completed-preserved",
                "only-original-completion-is-preserved",
            )
            groups["completed"].append(key)
    require(
        set(prior["passive_items"]) <= set(groups["held"])
        and all(by_key[key] == item for key, item in prior["passive_items"].items())
        and groups["completed"] == result["prior_final_published_keys"]
        and set(groups["completed"])
        == {
            key
            for key, checkpoint in prior["checkpoints"].items()
            if checkpoint["mode"] == "completed-preserved"
        },
        "prior-holds-and-completions-not-reinterpreted",
    )
    groups["new_held"] = [
        key for key in groups["held"] if key not in prior["passive_items"]
    ]
    science = [
        key
        for key in groups["new_held"]
        if prior["partitions"][key] == "completed-science"
    ]
    intake = [
        key for key in groups["new_held"] if prior["partitions"][key] == "untouched"
    ]
    require(
        len(science) == len(intake) == 1
        and set(science + intake) == set(groups["new_held"]),
        "bounded-science-and-pre-intake-terminal-cut",
    )
    groups.update(science=science[0], intake=intake[0])
    require(prior["state"] == mixed.STATE, "native-mixed-predecessor")
    return groups, by_key


def inspect_cut(
    previous,
    record,
    recipe,
    guard,
    source,
    *,
    _snapshot=None,
    _producer_inputs=None,
    _producer_args=None,
):
    """Read-only literal graph/custody inspection. Not execution authority.

    Useful independently for genuine artifact diagnosis. observe additionally
    authenticates the materialized historical lineage and owns the kernel lock.
    """
    from millefeuille.domain import ordinary_mixed_resume as mixed
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain.native_readmission_paths import final_root
    from millefeuille.domain.ordinary_retained import ref
    from millefeuille.domain.postrun_reuse import _ref

    previous = n.safe_path(previous)
    prior = record["mixed_plan"]
    root = n.safe_path(_read(record["intent"])["output_dir"])
    require(
        previous.parent == Path(record["intent"]["path"]).parent / "continuations"
        and previous.parent.parent.parent == root / "ordinary-invocations"
        and recipe["current_invocation"] == _ref(previous / mixed.RECORD)
        and recipe["execution_source_pins"]
        == record["execution_source_pins"]
        == source["source_pins"]
        and guard["continuation_record"] == ref(previous / mixed.RECORD),
        "native-terminal-controls-and-generation",
    )
    result_ref = _ref(previous / "result.json")
    result = _read(result_ref)
    groups, by_key = _partitions(record, result)
    files, directories = t._scan(root) if _snapshot is None else _snapshot
    roles = {
        str(previous / name): "control:" + name
        for name in (
            mixed.RECORD,
            "retained-guard.json",
            "native-stage-recipe.json",
            "stopped-terminal-closure.json",
            "handoff-intent.json",
            "handoff-completed.json",
            "original-PAUSE",
            "result.json",
        )
    }
    recipe_ref = _ref(previous / "native-stage-recipe.json")
    guard_ref = _ref(previous / "retained-guard.json")
    bindings = {}
    for key in groups["completed"] + [groups["science"]]:
        adoption = prior["adopted"][key]
        checkpoint = adoption["final_checkpoint"]
        run = n.safe_path(adoption["run"])
        stage_root = final_root(run) / "parallel-native" / n.digest(recipe_ref)
        path = stage_root / "binding.json"
        reference = _ref(path)
        science = _read(checkpoint["science_receipt"])
        expected = {
            "schema": "millefeuille-parallel-native-binding/v1",
            "item_key": key,
            "run_dir": str(run),
            "science_receipt": checkpoint["science_receipt"],
            "recipe": recipe_ref,
            "original_intent": record["intent"],
            "selection": record["selection"],
            "reservation": _ref(run.parent.parent / "reservation.json"),
            "source_producer_pins": science["source_pins"],
            "execution_source_pins": source["source_pins"],
            "root": str(stage_root),
        }
        if key in groups["completed"]:
            expected["completed_checkpoint"] = checkpoint
            seed_path = previous / "events" / (key + "-preserved-science-seed.json")
            require(
                _read(_ref(seed_path))
                == {
                    "schema": "millefeuille-native-preserved-science-seed/v1",
                    "recipe": recipe_ref,
                    "binding": reference,
                    "item_key": key,
                    "phase": "provisional",
                    "revision": 0,
                    "next_stage": None,
                    "completed_checkpoint": checkpoint,
                    "science_replay": False,
                },
                "literal-completion-seed",
            )
            roles[str(seed_path)] = "completed-preserved:seed"
        require(_read(reference) == expected, "literal-original-science-binding")
        bindings[key] = files[str(path)]
        roles[str(path)] = (
            "completed-preserved:binding"
            if key in groups["completed"]
            else "held-science:binding"
        )

    science_key, intake_key = groups["science"], groups["intake"]
    science_binding = _read(bindings[science_key])
    science_seed_path = Path(science_binding["root"]) / "provisional-seed.json"
    science_seed_ref = _ref(science_seed_path)
    science_seed = _read(science_seed_ref)
    epoch_ref = science_seed["epoch"]
    epoch = _read(epoch_ref)
    epoch_path = previous / "classification-epochs" / epoch_ref["sha256"] / "epoch.json"
    require(
        epoch_ref == ref(epoch_path)
        and science_seed
        == {
            "schema": "millefeuille-native-stage-seed/v1",
            "binding": _wire(bindings[science_key]),
            "epoch": epoch_ref,
            "item_key": science_key,
            "phase": "provisional",
            "revision": 0,
            "predecessor": None,
            "next_stage": "classify_provisional",
        }
        and epoch["schema"] == "millefeuille-native-classification-epoch/v1"
        and epoch["kind"] == "provisional"
        and epoch["state"] == "SNAPSHOT_FROZEN"
        and epoch["parent"] is None
        and epoch["automatic_final_reclassification_retries"] == 0
        and epoch["concurrency"] == recipe["aggregate_concurrency"]
        and epoch["guard_ref"] == ref(previous / "retained-guard.json")
        and _wire(epoch["invocation_ref"]) == record["intent"]
        and _wire(epoch["selection_ref"]) == record["selection"]
        and epoch["source_pins"] == source["source_pins"]
        and epoch["excluded_keys"] == list(prior["passive_items"])
        and epoch["members"]
        == [
            {
                "item_key": science_key,
                "science_ref": science_binding["science_receipt"],
                "provider_reservation_ref": ref(science_binding["reservation"]["path"]),
                "revision": 0,
            }
        ],
        "authentic-singleton-pre-dispatch-epoch",
    )
    for full in (epoch["invocation_ref"], epoch["selection_ref"]):
        require(ref(full["path"]) == full, "epoch-original-full-input")
    # The old snapshot's pointer is mutable after a genuine successor CAS.
    # Only the initial locked observation requires it still be the current one.
    if _snapshot is None:
        require(
            ref(epoch["pointer_ref"]["path"]) == epoch["pointer_ref"],
            "original-pre-dispatch-taxonomy-pointer",
        )
    require(
        epoch["store"] == guard["config"]["taxonomy_store"]
        and epoch["library_id"] == guard["config"]["library_id"],
        "epoch-original-taxonomy-and-library",
    )
    roles[str(epoch_path)] = "held-science:provisional-snapshot"
    roles[str(science_seed_path)] = "held-science:pre-dispatch-seed"
    intake_path = previous / "events" / (intake_key + "-intake-seed.json")
    rows = {row["item_key"]: row for row in guard["rows"]}
    require(
        _read(_ref(intake_path))
        == {
            "schema": "millefeuille-native-intake-seed/v1",
            "recipe": recipe_ref,
            "guard": guard_ref,
            "item_key": intake_key,
            "row": rows[intake_key],
            "phase": "provisional",
            "revision": 0,
            "next_stage": "science",
            "source_pins": source["source_pins"],
            "execution_authority": False,
        },
        "literal-pre-intake-seed-not-provider-authority",
    )
    roles[str(intake_path)] = "held-intake:pre-dispatch-seed"
    for key, seed, stage in (
        (science_key, science_seed_ref, "classify_provisional"),
        (intake_key, _ref(intake_path), "science"),
    ):
        start_path = previous / "events" / (key + "-stage-000001-start.json")
        end_path = previous / "events" / (key + "-stage-000001-end.json")
        start, end = _read(_ref(start_path)), _read(_ref(end_path))
        clock = start["started"]
        common = {
            "schema": "millefeuille-native-coordinator-event/v1",
            "item_key": key,
            "intent": record["intent"],
            "selection": record["selection"],
            "execution_source_pins": source["source_pins"],
            "phase": "provisional",
            "stage": stage,
            "sequence": 1,
            "input": seed,
            "started": clock,
        }
        require(
            type(clock) in (int, float)
            and math.isfinite(clock)
            and type(end["ended"]) in (int, float)
            and math.isfinite(end["ended"])
            and end["ended"] >= clock
            and start == {**common, "event_kind": "stage-start"}
            and end
            == {
                **common,
                "event_kind": "stage-end",
                "ended": end["ended"],
                "exception_class": "Paused",
                "output": None,
            }
            and by_key[key]["failed_stage"] == stage
            and by_key[key]["phase"] == "provisional",
            "paired-failed-events-not-settlement-or-retry-authority",
        )
        held_path = previous / "held" / ("FINAL-HELD-" + key + ".json")
        require(_read(_ref(held_path)) == by_key[key], "exact-terminal-unknown-hold")
        for path in (start_path, end_path, held_path):
            roles[str(path)] = "held:closed-coordinator-event"

    # The complete independently closed census is supplied to the chain reader.
    # Actor evidence is separately qualified; neither epoch nor seal is its donor.
    from millefeuille.domain.retained_native_metadata import qualify_source

    qualify_source(source["source_root"], source["source_pins"])
    actor = None
    epoch_inputs = None
    events = Path(guard["events"])
    if any(
        Path(path).parent == events and Path(path).name.startswith("credential-epoch-")
        for path in files
    ):
        from millefeuille.domain import ordinary_nested_binding_resume as nested

        epoch_inputs = _producer_inputs
        if epoch_inputs is None and _producer_args is not None:
            epoch_inputs = nested._launch_inputs(_producer_args, record, source)
        require(epoch_inputs is not None, "independent-epoch-producer-lineage-required")
        stop = nested._lineage(epoch_inputs, record, recipe, source, root, previous)
        native = stop["native"]
        actor = {
            "pid": native["pid"],
            "start_ticks": str(native["startTicks"]),
            "boot_id": native["bootId"],
        }
    credential_epochs = t.closed_epoch_inventory(
        files,
        recipe=recipe_ref,
        guard=guard_ref,
        intent=record["intent"],
        selection=record["selection"],
        producer_actor=actor,
    )
    require(
        not set(credential_epochs["roles"]) & set(roles),
        "distinct-credential-epoch-roles",
    )
    roles.update(credential_epochs["roles"])

    old_facts = _read(prior["terminal_recovery"]["closure"])
    original_files = dict(old_facts["closed_metadata_fullrefs"])
    for adoption in prior["adopted"].values():
        original_files.update(adoption["files"])
    for full in guard["pins"] + guard["continuation_history"]:
        original_files[full["path"]] = full
    old_census = t._census_paths(prior["output_census"], root)
    preserved = set(old_census) - {str(root / "PAUSE")}
    require(
        not set(roles) & preserved
        and set(files) == preserved | set(roles) | {str(root / "PAUSE")},
        "closed-file-grammar-no-provider-claim-or-unaccounted-output",
    )
    for path in preserved:
        require(
            files[path] == original_files[path]
            and files[path]["sha256"] == old_census[path]["sha256"],
            "original-full-custody-not-readopted",
        )
    expected_dirs = set(prior["output_directories"])
    for path in roles:
        expected_dirs.update(
            str(p) for p in Path(path).parents if p.is_relative_to(root)
        )
    require(set(directories) == expected_dirs, "no-unaccounted-empty-namespace")
    require(
        all(
            directories[path] == full
            for path, full in prior["output_directories"].items()
        ),
        "original-directory-custody",
    )
    if _snapshot is None:
        for key in groups["untouched"] + [intake_key]:
            require(
                not os.path.lexists(
                    root / ("user-" + guard["config"]["library_id"] + "-" + key)
                ),
                "untouched-or-held-pre-intake-paper-absent",
            )
    return (
        {
            "schema": HISTORY,
            "previous": str(previous),
            "result": files[str(previous / "result.json")],
            "record": files[str(previous / mixed.RECORD)],
            "recipe": files[str(previous / "native-stage-recipe.json")],
            "guard": files[str(previous / "retained-guard.json")],
            "prior_terminal_closure": prior["terminal_recovery"]["closure"],
            "historical_source": source,
            "groups": groups,
            "bindings": bindings,
            "roles": roles,
            "closed_files": {path: files[path] for path in roles},
            "new_directories": {
                path: full
                for path, full in directories.items()
                if path not in prior["output_directories"]
            },
            "pause_full": files[str(root / "PAUSE")],
            "old_authority_restored": False,
            "execution_authority": False,
            "automatic_retry": False,
            "unrecorded_birth_custody_claimed": False,
            **(
                {
                    "credential_epochs": credential_epochs,
                    "epoch_producer_inputs": epoch_inputs,
                }
                if credential_epochs["tip"] is not None
                else {}
            ),
        },
        files,
        directories,
    )


def observe(args, library, roots, *, root_owner_fd):
    from millefeuille.domain import ordinary_nested_binding_resume as nested
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.ordinary_continue import census
    from millefeuille.domain.ordinary_mixed_resume import inherited_established_baseline
    from millefeuille.domain.ordinary_recipe_resume import _handoff
    from millefeuille.domain.ordinary_retained import ref
    from millefeuille.domain.parallel_stage_receipts import _root_owned
    from millefeuille.domain.pipeline_guards import marker_identity
    from millefeuille.domain.postrun_reuse import _ref
    from millefeuille.domain.retained_native_metadata import historical_sources
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    root, previous = n.safe_path(args.output_dir), n.safe_path(args.continue_invocation)
    _root_owned(root)
    t._lock(root_owner_fd, root)
    source = nested.prepare_inputs(args)
    record = _read(_ref(previous / "mixed-wave-continuation.json"))
    recipe = _read(_ref(previous / "native-stage-recipe.json"))
    guard = _read(_ref(previous / "retained-guard.json"))
    prior = record["mixed_plan"]
    require(
        not is_plan(prior)
        and prior["metadata_only_recovery"]["legacy_inputs"]["qualified_launch_inputs"]
        == ref(args.recover_stopped_launch),
        "original-imported-launch-not-new-runtime-helper-or-recursive-retry",
    )
    config = operator_config(args, library)
    require(
        all(guard["config"][key] == value for key, value in config.items()),
        "unchanged-operator-config",
    )
    intent, selection = _read(record["intent"]), _read(record["selection"])
    require(
        intent["roots"] == list(roots)
        and intent["library_id"] == library
        and intent["output_dir"] == str(root)
        and intent["operation"] == "process-full"
        and intent["live"] is intent["writeback"] is True
        and all(
            intent[key] == getattr(args, key)
            for key in ("max_items", "batch_size", "concurrency")
        )
        and args.max_revision_rounds == guard["config"]["max_revision_rounds"],
        "same-original-intent-and-finite-policy",
    )
    _validate_frozen_selection(
        selection, **selection_bounds(args, library, selection["retained_scope"])
    )
    pause = marker_identity(root / "PAUSE")
    require(pause is not None, "existing-genuine-native-pause-required")
    descriptors = copy.deepcopy(
        _read(prior["terminal_recovery"]["closure"])["reader_descriptors"]
    )
    if source not in descriptors:
        descriptors.append(source)
    require(len(descriptors) <= 16, "bounded-authentic-source-chain")
    with historical_sources(descriptors):
        t.materialized_binding_plan(record, recipe, guard, source)
        _handoff(
            previous,
            _ref(previous / "mixed-wave-continuation.json"),
            prior,
            record["intent"],
        )
        history, files, directories = inspect_cut(
            previous, record, recipe, guard, source, _producer_args=args
        )
        baseline = inherited_established_baseline(guard)
    old_facts = _read(prior["terminal_recovery"]["closure"])
    require(
        baseline == old_facts["original_baseline_full"],
        "original-baseline-not-readopted",
    )
    groups = history["groups"]
    result = _read(history["result"])
    items = {item["item_key"]: item for item in result["items"]}
    adopted = copy.deepcopy(prior["adopted"])
    for adoption in adopted.values():
        paper = Path(adoption["paper"])
        adoption["files"].update(
            {
                path: full
                for path, full in files.items()
                if Path(path).is_relative_to(paper)
            }
        )
        adoption["directories"].update(
            {
                path: full
                for path, full in directories.items()
                if Path(path).is_relative_to(paper)
            }
        )
    science_key = groups["science"]
    adopted[science_key]["passive_checkpoint"] = {
        "mode": "passive-terminal-preserved",
        "effects_allowed": False,
        "item": items[science_key],
        "result": _wire(history["result"]),
        "intent": record["intent"],
        "selection": record["selection"],
        "hold": files[str(previous / "held" / ("FINAL-HELD-" + science_key + ".json"))],
    }
    checkpoints = {key: prior["checkpoints"][key] for key in groups["completed"]}
    passive = {key: items[key] for key in groups["held"]}
    facts = copy.deepcopy(old_facts)
    for key in (
        "target_invocation",
        "execution_source_pins",
        "pre_handoff_denial",
        "nested_binding_history",
    ):
        facts.pop(key, None)
    facts.update(
        schema=nested.CLOSURE,
        previous=str(previous),
        record=history["record"],
        recipe=history["recipe"],
        guard=history["guard"],
        result=history["result"],
        reader_descriptors=descriptors,
        source_generations={"producer": t.R7, "current": n.digest(source_pins())},
        eligible_keys=[key for key in intent["keys"] if key not in passive],
        passive_keys=groups["held"],
        completed_final_keys=groups["completed"],
        sealed_science_keys=[],
        untouched_keys=groups["untouched"],
        terminal_result_history=history,
        original_file_census_count=len(files),
    )
    for path, full in files.items():
        if path != str(root / "PAUSE"):
            facts["closed_metadata_fullrefs"][path] = full
            facts["metadata_roles"][path] = history["roles"].get(
                path, "original:preserved-custody"
            )
    report = copy.deepcopy(prior)
    report.update(
        previous_attempt=str(previous),
        result=_wire(history["result"]),
        historical_result=_wire(history["result"]),
        pause=pause,
        retained_guard=_wire(history["guard"]),
        retained_pins=guard["pins"],
        retained_dirs=guard["dirs"],
        adopted=adopted,
        checkpoints=checkpoints,
        passive_items=passive,
        holds=prior["holds"]
        + [
            files[str(previous / "held" / ("FINAL-HELD-" + key + ".json"))]
            for key in groups["new_held"]
        ],
        partitions={
            key: "passive-terminal-preserved"
            if key in passive
            else "final-published"
            if key in checkpoints
            else "untouched"
            for key in intent["keys"]
        },
        output_census=census(root),
        output_directories=directories,
        execution_source_pins=source_pins(),
        execution_source_root=str(Path(__file__).resolve().parents[2]),
        execution_source_pins_sha256=n.digest(source_pins()),
        terminal_recovery={
            "schema": t.PLAN_SCHEMA,
            "frozen_reader": prior["terminal_recovery"]["frozen_reader"],
            "closure": None,
            "facts": facts,
            "execution_authority": False,
        },
        metadata_only_recovery={
            "schema": nested.MODE,
            "kind": KIND,
            "historical_source": source,
            "historical_sources": descriptors,
            "actual_previous_result_present": True,
            "old_owner_excluded_by_native_root_lock": True,
            "unrecorded_birth_custody_claimed": False,
            "observational_fields_grant_authority": False,
            "old_authority_restored": False,
            "automatic_retry": False,
        },
    )
    report.pop("coordinator_membership", None)  # Live engine rederives membership.
    observation = t.TerminalObservation(
        t._SEAL, facts, report, root_owner_fd, root, files, directories
    )
    t.revalidate(observation)
    return observation


def validate_closure(
    value, rows, current_invocation, execution_pins, expected_pdf_plan=None
):
    """Cold denial-only projection. Never rescan an active successor's papers."""
    from millefeuille.domain import ordinary_nested_binding_resume as nested
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.retained_native_metadata import (
        historical_sources,
        qualify_source,
    )

    history = value["terminal_result_history"]
    require(
        value["schema"] == nested.CLOSURE
        and history["schema"] == HISTORY
        and value["state"] == "NATIVE_CLOSED_DENIAL_ONLY"
        and value["target_invocation"] == str(current_invocation)
        and value["execution_source_pins"] == execution_pins
        and value["source_generations"]
        == {"producer": t.R7, "current": n.digest(execution_pins)}
        and Path(value["previous"]).parent == Path(current_invocation).parent
        and value["previous"] != str(current_invocation),
        "typed-same-intent-denial-only-successor",
    )
    for field in (
        "execution_authority",
        "old_authority_restored",
        "automatic_retry",
        "provider_zero_effects_claimed",
        "unrecorded_birth_custody_claimed",
    ):
        require(value[field] is False, "no-restored-authority-or-unknown-replay")
    for field in (
        "execution_authority",
        "old_authority_restored",
        "automatic_retry",
        "unrecorded_birth_custody_claimed",
    ):
        require(history[field] is False, "historical-inspection-not-authority")
    previous = Path(value["previous"])
    for field, filename in (
        ("record", "mixed-wave-continuation.json"),
        ("recipe", "native-stage-recipe.json"),
        ("guard", "retained-guard.json"),
        ("result", "result.json"),
    ):
        require(
            value[field] == history[field]
            and history[field]["path"] == str(previous / filename),
            "canonical-terminal-control-role",
        )
        pin(history[field])
    record, recipe, guard = (
        _read(history[field]) for field in ("record", "recipe", "guard")
    )
    source = qualify_source(
        history["historical_source"]["source_root"],
        history["historical_source"]["source_pins"],
    )
    old = _read(history["prior_terminal_closure"])
    require(
        record["mixed_plan"]["terminal_recovery"]["closure"]
        == history["prior_terminal_closure"],
        "original-materialized-closure-lineage",
    )
    require(
        value["reader_descriptors"][: len(old["reader_descriptors"])]
        == old["reader_descriptors"]
        and source in value["reader_descriptors"]
        and len(value["reader_descriptors"]) <= 16,
        "complete-historical-reader-chain",
    )
    with historical_sources(value["reader_descriptors"]):
        t.materialized_binding_plan(record, recipe, guard, source)
    original = record["mixed_plan"]
    root = n.safe_path(_read(record["intent"])["output_dir"])
    snapshot_files = {
        path: value["closed_metadata_fullrefs"][path]
        for path in t._census_paths(original["output_census"], root)
        if path != str(root / "PAUSE")
    }
    snapshot_files.update(history["closed_files"])
    snapshot_files[str(root / "PAUSE")] = history["pause_full"]
    snapshot_directories = {
        **original["output_directories"],
        **history["new_directories"],
    }
    rederived, _, _ = inspect_cut(
        previous,
        record,
        recipe,
        guard,
        source,
        _snapshot=(snapshot_files, snapshot_directories),
        _producer_inputs=history.get("epoch_producer_inputs"),
    )
    require(
        rederived == history,
        "literal-closed-graph-rederived-without-active-output-census",
    )
    for full in snapshot_directories.values():
        pin(full)
    groups = rederived["groups"]
    changed = {
        "schema",
        "previous",
        "record",
        "recipe",
        "guard",
        "result",
        "reader_descriptors",
        "source_generations",
        "eligible_keys",
        "passive_keys",
        "completed_final_keys",
        "sealed_science_keys",
        "untouched_keys",
        "original_file_census_count",
        "closed_metadata_fullrefs",
        "metadata_roles",
        "target_invocation",
        "execution_source_pins",
        "pre_handoff_denial",
        "nested_binding_history",
    }
    require(
        all(
            value.get(field) == original_value
            for field, original_value in old.items()
            if field not in changed
        ),
        "historical-denial-controls-not-weakened",
    )
    for path, full in old["closed_metadata_fullrefs"].items():
        require(
            value["closed_metadata_fullrefs"][path] == full,
            "original-metadata-custody-preserved",
        )
    ordered = [row["item_key"] for row in rows]
    require(
        _read(value["selection"])["candidates"] == rows
        and value["ordered85"] == old["ordered85"] == ordered
        and value["intent"] == old["intent"] == record["intent"]
        and value["selection"] == old["selection"] == record["selection"]
        and value["eligible_keys"]
        == [key for key in ordered if key not in groups["held"]]
        and value["passive_keys"] == groups["held"]
        and value["completed_final_keys"] == groups["completed"]
        and value["sealed_science_keys"] == []
        and value["untouched_keys"] == groups["untouched"]
        and value["historical_admissions"] == old["historical_admissions"]
        and value["pdf_plan"] == old["pdf_plan"]
        and value["original_baseline_full"] == old["original_baseline_full"],
        "exact-original-intent-and-conservative-terminal-partition",
    )
    if expected_pdf_plan is not None:
        require(value["pdf_plan"] == expected_pdf_plan, "original-pdf-plan")
    require(
        set(history["closed_files"]) == set(history["roles"]),
        "closed-grammar-pin-coverage",
    )
    for path, full in history["closed_files"].items():
        require(
            full == value["closed_metadata_fullrefs"][path],
            "terminal-closed-file-not-repinned",
        )
    for full in value["closed_metadata_fullrefs"].values():
        pin(full)
    pin(value["original_baseline_full"])
    return value


def validate_materialized_membership(facts, recipe, ordered):
    """Peer-owned materialized reader seam, AFTER validate_closure.

    The legacy reader's 77/8/1 predicate must remain unchanged for its original
    cut. This typed successor derives its own partition from authentic results.
    """
    history = facts["terminal_result_history"]
    require(history["schema"] == HISTORY, "typed-terminal-membership")
    record = _read(history["record"])
    groups, _ = _partitions(record, _read(history["result"]))
    eligible = [key for key in ordered if key not in groups["held"]]
    require(
        facts["ordered85"] == _read(record["intent"])["keys"] == ordered
        and len(ordered) == len(set(ordered)) == 85
        and groups == history["groups"]
        and facts["eligible_keys"] == eligible
        and facts["passive_keys"] == groups["held"]
        and facts["completed_final_keys"] == groups["completed"]
        and facts["sealed_science_keys"] == []
        and facts["untouched_keys"] == groups["untouched"]
        and set(eligible) == set(groups["completed"] + groups["untouched"])
        and set(facts["historical_admissions"]) <= set(groups["held"])
        and recipe["admitted_keys"] == eligible
        and recipe["pdf_readmission_plan"] == facts["pdf_plan"]
        and recipe["readmission_candidate_keys"] == [],
        "materialized-terminal-membership-no-unknown-readmission",
    )
