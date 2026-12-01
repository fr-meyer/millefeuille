"""One supported-stop after F7's first completed-paper binding; never replay.

All inputs are observational data. Only a freshly acquired ordinary native
root-owner fd can mint a current observation. No result/PAUSE repair or executor.
"""

import copy
import os
from pathlib import Path
from millefeuille.domain.native_readmission_paths import final_root
from millefeuille.domain import standalone_writeback as n

INPUT = "millefeuille-native-post-first-binding-custody/v1"
MODE = "millefeuille-native-post-first-binding-recovery/v1"
CLOSURE = "millefeuille-native-post-first-binding-closure/v1"
PREVIOUS = "11ec586b3eaa49cc871a6418393c4d3c"
F7 = "070ed0d8e4a8d35e46792da808b43575677b3428958521c230648adbc67dedbc"
LAUNCH = "76915b8739b7ff8411ad7cd2526b6c3ccc8b20f08480239db7e618e34974f9c3"
RUNNER = "6688f66c4dcbe38013be942fc9e250c0841367639a8f75f1751573fc219a7cad"
KEY = "2BKNPQGD"
FIELDS = {
    "schema",
    "root",
    "previous",
    "first_binding",
    "frozen_source",
    "historical_sources",
    "qualified_launch_inputs",
    "runner_ref",
    "spec_ref",
    "launch_intent_ref",
    "birth_ref",
    "exit_ref",
    "trace_ref",
    "checkpoint_ref",
    "pause_ref",
    "preserved_files",
    "before_directories",
    "preserved_directories",
    "output_atime_ns",
}


def require(value, reason):
    if not value:
        raise SystemExit("post-first-binding:" + reason)


def _input(args):
    path = getattr(args, "resume_metadata_custody_input", None)
    digest = getattr(args, "resume_metadata_custody_sha256", None)
    require(bool(path) == bool(digest), "custody-input-pair")
    if not path:
        return None
    from millefeuille.domain.postrun_reuse import _ref

    require(_ref(path)["sha256"] == digest, "custody-input-sha256")
    value = n.load(path)
    require(type(value) is dict, "custody-input-object")
    if value.get("schema") != INPUT:
        return None
    require(set(value) == FIELDS, "closed-input-schema")
    return value


def candidate(args):
    return _input(args) is not None


def _flags(args):
    require(
        getattr(args, "resume_metadata_only", False),
        "existing-metadata-only-cli-required",
    )
    require(
        not any(
            getattr(args, name, None) is not None
            for name in (
                "resume_pre_handoff_denial",
                "resume_pre_handoff_denial_sha256",
            )
        )
        and not getattr(args, "resume_bootstrap_before_metadata", False)
        and not getattr(args, "resume_recipe_before_metadata", False),
        "not-stale-r7-terminal-dispatch",
    )


def _lineage(d, record, recipe, source, root, previous):
    """Actual immutable launcher records + exact qualified source and actor birth."""
    from millefeuille.domain import ordinary_pre_handoff_prefix as p
    from millefeuille.domain.ordinary_stopped_terminal import _actor_gone
    from millefeuille.domain.ordinary_stopped_terminal import _digest
    import ast
    from millefeuille.domain.ordinary_retained import ref
    from millefeuille.domain import parallel_stage_receipts as j

    launch = p._json(d["qualified_launch_inputs"])
    require(
        d["qualified_launch_inputs"]["sha256"] == LAUNCH,
        "qualified-original-launch-inputs",
    )
    require(
        d["runner_ref"]["sha256"] == RUNNER == launch["runnerSha256"],
        "unchanged-native-launcher",
    )
    p._raw(d["runner_ref"])
    require(d["runner_ref"]["path"] == launch["runnerPath"], "launcher-path")
    spec = p._json(d["spec_ref"])
    require(
        d["spec_ref"]["path"] == launch["specPath"]
        and d["spec_ref"]["sha256"] == launch["specSha256"]
        and spec["schema"] == "millefeuille-parent-owned-native-launch/v1"
        and spec["checkpoint_mode"] == "required",
        "exact-original-spec",
    )
    native = p._json(spec["native_argv_ref"])
    observer = p._json(spec["observer_argv_ref"])
    p._raw(spec["observer_ref"])
    require(
        spec["observer_ref"]["sha256"]
        == launch["observerSha256"]
        == p.ANCHORS["observer_ref"],
        "qualified-readonly-observer",
    )
    require(
        native[:3] == observer[:3]
        and native[1:6] == ["-I", "-B", "-m", "millefeuille", "process"]
        and "--live" in native
        and "--writeback" in native
        and len(observer) == 10
        and observer[3] == spec["observer_ref"]["path"]
        and observer[4::2] == ["--argv", "--trace-output", "--metadata-checkpoint"]
        and p._flag(observer, "--argv") == spec["native_argv_ref"]["path"],
        "real-native-cli-lineage",
    )
    for flag, expected in {
        "--output-dir": str(root),
        "--batch-size": "4",
        "--concurrency": "4",
        "--max-revision-rounds": "1",
        "--continue-invocation": record["previous_attempt"],
        "--pre-effect-reconciliation": record["diagnosis"]["path"],
    }.items():
        require(p._flag(native, flag) == expected, "original-native-argv:" + flag)
    require(
        {key: spec["original_intent_ref"][key] for key in ("path", "sha256")}
        == record["intent"]
        and {key: spec["selection_ref"][key] for key in ("path", "sha256")}
        == record["selection"],
        "original-intent-and-selection-spec-links",
    )
    require(
        spec["site_packages"] == record["mixed_plan"]["execution_source_root"]
        and launch["sourcePinsSha256"] == _digest(source["source_pins"]) == F7
        and source["source_pins"]
        == record["execution_source_pins"]
        == record["mixed_plan"]["execution_source_pins"]
        == recipe["execution_source_pins"]
        and launch["nativeArgvSha256"] == spec["native_argv_ref"]["sha256"],
        "original-f7-lineage-not-future-installed-root",
    )
    package = p._json(spec["package_manifest_ref"])
    require(
        type(package) is dict
        and set(package) == set(source["source_pins"])
        and len(package) == 289,
        "exact-original-installed-package-keys",
    )
    metadata_source = None
    for rel, digest in source["source_pins"].items():
        full = ref(Path(source["source_root"]) / rel)
        raw = p._raw(full)
        row = package[rel]
        require(
            type(row) is dict
            and set(row) == {"bytes", "sha256"}
            and type(row["bytes"]) is int
            and type(row["sha256"]) is str
            and row["bytes"] == len(raw)
            and row["sha256"] == full["sha256"] == digest,
            "accepted-original-package-source-bytes:" + rel,
        )
        if rel == "millefeuille/domain/parallel_stage_receipts.py":
            metadata_source = raw
    require(metadata_source is not None, "qualified-native-metadata-boundary-source")
    boundary_tree = ast.parse(metadata_source)
    functions = [
        node
        for node in boundary_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_metadata_enter"
    ]
    require(len(functions) == 1, "unique-qualified-native-metadata-function")
    matches = []
    for node in ast.walk(functions[0]):
        if not isinstance(node, ast.Try) or not node.finalbody:
            continue
        committed = [
            value
            for statement in node.body
            for value in ast.walk(statement)
            if isinstance(value, ast.Assign)
            and isinstance(value.value, ast.Constant)
            and value.value.value == "COMMITTED"
            and any(
                isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Name)
                and target.value.id == "record"
                and isinstance(target.slice, ast.Constant)
                and target.slice.value == "state"
                for target in value.targets
            )
        ]
        if len(committed) == 1:
            matches.append(
                (
                    node.finalbody[0].lineno,
                    committed[0].lineno,
                    node.finalbody[-1].end_lineno,
                )
            )
    require(len(matches) == 1, "unique-qualified-committed-finally-boundary")
    boundary = {
        "file": str(
            Path(spec["site_packages"])
            / "millefeuille/domain/parallel_stage_receipts.py"
        ),
        "function": functions[0].name,
        "finallyLine": matches[0][0],
        "committedAssignmentLine": matches[0][1],
        "finallyExitLine": matches[0][2],
        "pauseEvent": "return-after-finally-cleanup",
    }
    intent = p._json(d["launch_intent_ref"])
    birth = p._json(d["birth_ref"])
    ended = p._json(d["exit_ref"])
    trace = p._json(d["trace_ref"])
    logs = n.safe_path(spec["private_log_directory"])
    for key, name in [
        ("launch_intent_ref", "EXECUTION-INTENT.json"),
        ("birth_ref", "EXECUTION-PROCESS.json"),
        ("exit_ref", "EXECUTION-EXIT.json"),
    ]:
        require(d[key]["path"] == str(logs / name), "actual-launch-ledger-path")
    require(
        intent["argvRef"] == spec["native_argv_ref"]
        and intent["specSha256"] == d["spec_ref"]["sha256"]
        and intent["automaticRetry"] is False
        and intent["checkpointMode"] == "required",
        "native-launch-intent",
    )
    require(
        ended["state"] == "NATIVE_EXIT_REQUIRES_INDEPENDENT_PRODUCT_READBACK"
        and ended["nativeExitCode"] is None
        and ended["nativeSignal"] == 2
        and ended["requestedSignals"] == []
        and ended["automaticRetry"] is False,
        "supported-observer-stop-not-runner-signal-or-retry",
    )
    require(
        d["trace_ref"]["path"]
        == p._flag(observer, "--trace-output")
        == ended["observerExceptionReport"]
        and d["trace_ref"]["sha256"] == ended["observerExceptionSha256"]
        and d["checkpoint_ref"]["path"] == p._flag(observer, "--metadata-checkpoint"),
        "actual-stop-checkpoint-trace",
    )
    checkpoint = p._json(d["checkpoint_ref"])
    require(
        type(checkpoint) is dict
        and checkpoint
        and trace["schema"] == "millefeuille-observational-native-exceptions/v2"
        and trace["metadataCheckpointReached"] is True
        and trace["nativeLive"] is True
        and trace["sourceRoot"]
        == spec["site_packages"]
        == record["mixed_plan"]["execution_source_root"]
        and trace["executionSourcePinsSha256"] == launch["sourcePinsSha256"] == F7
        and trace["noProductFunctionMonkeypatchOrSourceInstrumentation"] is True
        and trace["candidateSourceSelectionOnly"] is False
        and trace["lineEventsDisabled"] is True
        and trace["metadataPauseAfterAuthorityAndLockCleanup"] is True
        and type(trace["exceptionFramesDropped"]) is int
        and trace["exceptionFramesDropped"] == 0
        and trace["metadataBoundary"] == checkpoint["boundary"] == boundary
        and checkpoint["state"] == "OBSERVED_REAL_NATIVE_METADATA_COMMITTED_FINALLY"
        and checkpoint["metadataAuthorityRemovedAndLockReleased"] is True
        and checkpoint["operationalCompletion"] is False,
        "qualified-observer-reached-native-metadata-checkpoint",
    )
    require(
        type(birth["native"]["pid"]) is int
        and type(birth["native"]["startTicks"]) is str
        and birth["native"]["startTicks"].isdigit()
        and birth["startedUnix"] <= ended["endedUnix"],
        "actual-native-birth-and-end",
    )
    _actor_gone(
        {
            "pid": birth["native"]["pid"],
            "start_ticks": str(birth["native"]["startTicks"]),
            "boot_id": birth["native"]["bootId"],
        }
    )
    require(
        j.checked(record["diagnosis"])["previous_attempt"] != str(previous),
        "new-predecessor-is-stopped-child-not-original-r7",
    )
    return {
        "native": birth["native"],
        "launch_intent": d["launch_intent_ref"],
        "birth": d["birth_ref"],
        "exit": d["exit_ref"],
        "trace": d["trace_ref"],
        "checkpoint": d["checkpoint_ref"],
        "qualified_launch_inputs": d["qualified_launch_inputs"],
        "old_authority_restored": False,
        "automatic_retry": False,
    }


def observe(args, library, roots, *, root_owner_fd):
    """Fresh same-fd full-census proof. Counts follow exact typed decomposition."""
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain import ordinary_metadata_resume as m
    from millefeuille.domain import ordinary_continue as c
    from millefeuille.domain import ordinary_mixed_resume as mixed
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain import ordinary_retained as retained
    from millefeuille.domain.retained_native_metadata import (
        qualify_source,
        historical_sources,
        binding_metadata,
    )
    from millefeuille.domain.pipeline_guards import marker_identity
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_stopped_terminal import _digest
    from millefeuille.domain.postrun_reuse import _ref

    _flags(args)
    d = _input(args)
    require(d is not None, "typed-input-required")
    root = n.safe_path(args.output_dir)
    previous = n.safe_path(args.continue_invocation)
    original = previous.parent.parent
    require(
        str(root) == d["root"]
        and str(previous) == d["previous"]
        and previous.name == PREVIOUS
        and original.parent == root / "ordinary-invocations"
        and previous.parent == original / "continuations",
        "specific-stopped-first-binding-predecessor",
    )
    t._lock(root_owner_fd, root)
    require(
        not any(
            os.path.lexists(previous / name)
            for name in ("result.json", "metadata-prefix-closure.json")
        ),
        "no-invented-result-or-new-pre-effect-prefix-closure",
    )
    files, directories = t._scan(root)
    require(
        len(files) == 773
        and files == d["preserved_files"]
        and directories == d["preserved_directories"],
        "complete-current-census-not-count-only",
    )
    require(set(d["output_atime_ns"]) == set(files), "all-file-atime-map")
    for path in files:
        require(
            type(d["output_atime_ns"][path]) is str
            and str(os.stat(path, follow_symlinks=False).st_atime_ns)
            == d["output_atime_ns"][path],
            "lossless-current-file-atime",
        )
    require(
        files[str(root / "PAUSE")] == d["pause_ref"],
        "actual-new-supported-stop-full-custody",
    )
    pause = marker_identity(root / "PAUSE")
    record_path = previous / mixed.RECORD
    record = n.load(record_path)
    prior = record["mixed_plan"]
    require(
        record["schema"] == "millefeuille-native-mixed-wave-continuation/v1"
        and record["outcome"] == mixed.STATE
        and prior["terminal_recovery"]["closure"] is not None
        and record["intent"]
        == prior["intent"]
        == _ref(previous.parent.parent / "intent.json")
        and record["selection"]
        == prior["selection"]
        == _ref(previous.parent.parent / "selection.json"),
        "actual-native-no-result-terminal-record",
    )
    guard_ref = _ref(previous / "retained-guard.json")
    recipe_ref = _ref(previous / "native-stage-recipe.json")
    for flag, reference in (
        ("resume_metadata_guard_sha256", guard_ref),
        ("resume_metadata_record_sha256", _ref(record_path)),
        ("resume_metadata_recipe_sha256", recipe_ref),
    ):
        require(
            getattr(args, flag, None) == reference["sha256"],
            "actual-native-control-cli-pin:" + flag,
        )

    recipe = j.checked(recipe_ref)
    guard = j.checked(guard_ref)
    intent = j.checked(record["intent"])
    selection = j.checked(record["selection"])
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    config = operator_config(args, library)
    require(
        intent["library_id"] == library
        and intent["roots"] == list(roots)
        and intent["output_dir"] == str(root)
        and intent["operation"] == "process-full"
        and intent["live"] is True
        and intent["writeback"] is True,
        "same-original-native-intent",
    )
    require(
        [row["item_key"] for row in selection["candidates"]] == intent["keys"]
        and len(intent["keys"]) == len(set(intent["keys"])) == 85,
        "original85-selection",
    )
    _validate_frozen_selection(
        selection, **selection_bounds(args, library, selection["retained_scope"])
    )
    for field in ("max_items", "batch_size", "concurrency"):
        require(
            intent[field] == getattr(args, field), "same-native-original-bound:" + field
        )
    require(
        args.batch_size == args.concurrency == 4 and args.max_revision_rounds == 1,
        "same-b4c4-revision1",
    )
    require(
        {key: guard["config"][key] for key in config} == config
        and getattr(args, "resume_source_sha256", None) == _digest(source_pins()),
        "fresh-current-operator-and-explicit-source-gate",
    )

    controls = {
        str(previous / name)
        for name in (
            mixed.RECORD,
            "handoff-intent.json",
            "handoff-completed.json",
            "native-stage-recipe.json",
            "retained-guard.json",
            "stopped-terminal-closure.json",
            "original-PAUSE",
        )
    }
    binding_path = Path(d["first_binding"]["path"])
    run = n.safe_path(j.checked(_ref(binding_path))["run_dir"])
    require(
        run.is_relative_to(n.safe_path(prior["adopted"][KEY]["paper"])),
        "own-completed-paper-run",
    )
    require(
        prior["checkpoints"][KEY]["mode"] == "completed-preserved",
        "first-binding-is-completed-preserved",
    )
    require(
        binding_path
        == final_root(run) / "parallel-native" / n.digest(recipe_ref) / "binding.json"
        and files[str(binding_path)] == d["first_binding"],
        "only-actual-first-completed-paper-binding",
    )
    require(
        type(d["frozen_source"]) is dict
        and set(d["frozen_source"]) == {"source_root", "source_pins"},
        "closed-f7-source-descriptor",
    )
    source = qualify_source(
        d["frozen_source"]["source_root"], d["frozen_source"]["source_pins"]
    )
    require(
        len(source["source_pins"]) == 289
        and _digest(source["source_pins"]) == F7
        and recipe["execution_source_pins"] == source["source_pins"],
        "physical-frozen-f7-required",
    )
    require(
        n.safe_path(args.resume_metadata_source) == n.safe_path(source["source_root"]),
        "actual-f7-cli-reader-root",
    )
    descriptors = d["historical_sources"]
    require(
        type(descriptors) is list
        and 1 <= len(descriptors) <= 16
        and source in descriptors,
        "real-f7-historical-reader-descriptor",
    )
    require(
        len({n.digest(descriptor) for descriptor in descriptors}) == len(descriptors),
        "unique-physical-reader-descriptors",
    )
    for descriptor in descriptors:
        require(
            type(descriptor) is dict
            and set(descriptor) == {"source_root", "source_pins"},
            "closed-reader-descriptor",
        )
        qualify_source(descriptor["source_root"], descriptor["source_pins"])
    old_facts = t._read(prior["terminal_recovery"]["closure"])
    require(
        descriptors[: len(old_facts["reader_descriptors"])]
        == old_facts["reader_descriptors"],
        "original-r7-and-science-readers-preserved",
    )
    witness = n.load(run / "07-retention-intent.json")["successor_witness"]
    with historical_sources(descriptors):
        binding, checked_record, checked_source = binding_metadata(
            _ref(binding_path), run, witness
        )
        require(
            checked_record == record
            and binding["recipe"] == recipe_ref
            and checked_source == source,
            "exact-materialized-binding-not-masked",
        )
        t.materialized_binding_plan(record, recipe, guard, source)
        from millefeuille.domain.ordinary_recipe_resume import _handoff

        _handoff(
            previous,
            _ref(record_path),
            {"fences": prior["fences"], "pause": record["original_pause"]},
            record["intent"],
        )
        stop_proof = _lineage(d, record, recipe, source, root, previous)
        from millefeuille.domain.ordinary_batch import adopted_custody

        custody, entered = adopted_custody(prior["adopted"])
        new_binding_dirs = {
            str(binding_path.parent),
            str(binding_path.parent.parent),
        } - set(prior["adopted"][KEY]["directories"])
        custody.inert_metadata[KEY] = {
            "binding": _ref(binding_path),
            "checkpoint": prior["checkpoints"][KEY],
            "files": {str(binding_path): d["first_binding"]},
            "directories": {path: directories[path] for path in new_binding_dirs},
        }
        custody.enable_parallel()
        verified_guard, wire = j.producer_input_preflight(
            files[str(previous / "retained-guard.json")],
            custody,
            entered,
            recipe_ref,
            source["source_root"],
            source["source_pins"],
            historical_binding_reference=_ref(binding_path),
        )
        require(
            verified_guard == guard and wire == guard_ref,
            "actual-native-cold-input-proof",
        )
        baseline = mixed.inherited_established_baseline(guard)
    with historical_sources(descriptors):
        for row in selection["candidates"]:
            key = row["item_key"]
            item = prior["adopted"].get(key)
            if item is None:
                require(
                    prior["partitions"][key] == "untouched"
                    and not (root / ("user-" + library + "-" + key)).exists(),
                    "untouched-no-paper-effects",
                )
                continue
            if "passive_checkpoint" in item:
                mixed.validate_passive(item, row, config)
            else:
                cp = item["final_checkpoint"]
                if cp["mode"] == "completed-preserved":
                    verified, current_files, current_dirs = mixed.completed_checkpoint(
                        cp["completed_reference"],
                        row,
                        config,
                        item,
                        producer_source=n.safe_path(args.resume_producer_source),
                    )
                else:
                    require(
                        cp["mode"] == "sealed-science-resume",
                        "only-sealed-science-or-completed",
                    )
                    verified, current_files, current_dirs = mixed.science_checkpoint(
                        cp["science_receipt"], row, config, args.resume_producer_source
                    )
                require(verified == cp, "actual-unchanged-paper-checkpoint")
                require(
                    current_files
                    == {
                        **item["files"],
                        **(
                            {str(binding_path): d["first_binding"]}
                            if key == KEY
                            else {}
                        ),
                    },
                    "exact-paper-files-only-own-real-binding",
                )
                require(
                    current_dirs
                    == {
                        **item["directories"],
                        **(
                            {path: directories[path] for path in new_binding_dirs}
                            if key == KEY
                            else {}
                        ),
                    },
                    "exact-paper-directory-custody",
                )
    # Original native closed-file custody, not a synthesized result/metadata repair.
    old_files = {}
    for adopted in prior["adopted"].values():
        old_files.update(adopted["files"])
    for full in guard["continuation_history"]:
        old_files[full["path"]] = full
    old_files.pop(str(previous / "original-PAUSE"), None)
    old_census = {
        str(root / value["path"]): value["sha256"] for value in prior["output_census"]
    }
    require(
        len(old_census) == 765 and str(root / "PAUSE") in old_census,
        "actual-original765-native-census",
    )
    preserved = set(old_census) - {str(root / "PAUSE")}
    require(
        set(files) == preserved | controls | {str(binding_path), str(root / "PAUSE")}
        and len(preserved) == 764,
        "exact-old764-plus-seven-controls-one-binding-and-current-stop",
    )
    for path in preserved:
        require(
            path in old_files
            and files[path] == old_files[path]
            and files[path]["sha256"] == old_census[path],
            "all-original-closed-files-physically-identical",
        )
    # Directories: only the new child and its two known mutated parents differ.
    before_dirs = d["before_directories"]
    require(
        before_dirs == prior["output_directories"], "actual-native-before-directory-map"
    )
    new_dirs = {
        str(previous),
        str(previous / "events"),
        str(previous / "held"),
    } | new_binding_dirs
    require(
        not new_dirs & set(before_dirs)
        and set(directories) == set(before_dirs) | new_dirs,
        "full-directory-accounting",
    )
    for path, full in before_dirs.items():
        if path not in (
            str(root),
            str(previous.parent),
            str(binding_path.parent.parent.parent),
        ):
            require(directories[path] == full, "old-directory-custody")
        else:
            for field in ("dev", "ino"):
                require(
                    directories[path][field] == full[field],
                    "mutated-parent-directory-identity",
                )
            require(
                directories[path]["custody"] == full["custody"],
                "mutated-parent-directory-owner-mode",
            )
    require(
        baseline == old_facts["original_baseline_full"],
        "original-baseline-not-reapproved",
    )
    facts = copy.deepcopy(old_facts)
    facts.pop("target_invocation", None)
    facts.pop("execution_source_pins", None)
    facts.pop("pre_handoff_denial", None)
    facts.update(
        schema=CLOSURE,
        previous=str(previous),
        guard=files[str(previous / "retained-guard.json")],
        recipe=files[str(previous / "native-stage-recipe.json")],
        record=files[str(record_path)],
        result=None,
        source_generations={"producer": t.R7, "current": _digest(source_pins())},
        reader_descriptors=copy.deepcopy(descriptors),
        original_baseline_full=baseline,
        original_file_census_count=773,
    )
    facts["post_binding_history"] = {
        "schema": MODE,
        "prior_terminal_closure": prior["terminal_recovery"]["closure"],
        "first_binding": d["first_binding"],
        "supported_stop": stop_proof,
        "historical_original765_only": True,
        "whole_r7_current773_qualification_claimed": False,
        "old_authority_restored": False,
        "execution_authority": False,
        "automatic_retry": False,
    }
    for path, full in files.items():
        # Only this native transition marker moves at begin; all773 stay observed.
        if path != str(root / "PAUSE") and not any(
            Path(path).is_relative_to(Path(value["paper"]))
            for value in prior["adopted"].values()
        ):
            facts["closed_metadata_fullrefs"][path] = full
            facts["metadata_roles"][path] = "post-first-binding:closed-native-control"
    facts["closed_metadata_fullrefs"][str(binding_path)] = d["first_binding"]
    facts["metadata_roles"][str(binding_path)] = "post-first-binding:completed-binding"
    report = copy.deepcopy(prior)
    report.update(
        previous_attempt=str(previous),
        result=None,
        pause=pause,
        retained_guard=guard_ref,
        retained_pins=guard["pins"],
        retained_dirs=guard["dirs"],
        output_census=c.census(root),
        output_directories=directories,
        execution_source_pins=source_pins(),
        execution_source_root=str(Path(__file__).resolve().parents[2]),
        execution_source_pins_sha256=_digest(source_pins()),
    )
    report["adopted"][KEY]["files"][str(binding_path)] = d["first_binding"]
    report["adopted"][KEY]["directories"].update(
        {path: directories[path] for path in new_binding_dirs}
    )
    report["terminal_recovery"] = {
        "schema": t.PLAN_SCHEMA,
        "frozen_reader": prior["terminal_recovery"]["frozen_reader"],
        "closure": None,
        "facts": facts,
        "execution_authority": False,
    }
    report["metadata_only_recovery"] = {
        "schema": MODE,
        "custody_input": _ref(args.resume_metadata_custody_input),
        "historical_source": source,
        "historical_sources": descriptors,
        "first_binding": d["first_binding"],
        "actual_previous_result_present": False,
        "observational_fields_grant_authority": False,
        "old_authority_restored": False,
        "automatic_retry": False,
    }
    # Opaque native observation is created only AFTER fresh real-fd proof.
    observation = t.TerminalObservation(
        t._SEAL, facts, report, root_owner_fd, root, files, directories
    )
    t.revalidate(observation)
    return observation


def plan(args, library, roots, *, root_owner_fd):
    return copy.deepcopy(
        observe(args, library, roots, root_owner_fd=root_owner_fd).plan
    )


def reconcile(report, args, library, roots, report_ref, *, root_owner_fd):
    from millefeuille.domain import ordinary_stopped_terminal as t

    observation = observe(args, library, roots, root_owner_fd=root_owner_fd)
    require(report == observation.plan, "fresh-current-source-pre-effect-json-equality")
    return t.as_mixed_context(observation, report_ref, args=args, library=library)


def normalize_stop(context):
    """Validation only: never create, replace, chmod, delete, or adopt a PAUSE."""
    from millefeuille.domain import ordinary_stopped_terminal as t

    observation = context.get("_native_terminal_observation")
    require(
        type(observation) is t.TerminalObservation
        and observation.plan["metadata_only_recovery"]["schema"] == MODE,
        "authentic-new-current-observation-required",
    )
    t.revalidate(observation)
    require(
        context["pause"] == observation.plan["pause"]
        and context["mixed_plan"] == observation.plan,
        "already-paused-exact-fresh-context",
    )


def validate_closure(
    value, rows, current_invocation, execution_pins, expected_pdf_plan=None
):
    """Typed current/historical data validation, never a source-generation alias."""
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.ordinary_stopped_terminal import _digest
    from millefeuille.domain.retained_native_metadata import qualify_source

    require(
        value["schema"] == CLOSURE and value["state"] == "NATIVE_CLOSED_DENIAL_ONLY",
        "typed-post-binding-closure",
    )
    require(
        all(
            value[field] is False
            for field in (
                "execution_authority",
                "old_authority_restored",
                "automatic_retry",
                "provider_zero_effects_claimed",
                "unrecorded_birth_custody_claimed",
            )
        ),
        "denial-only-post-binding-flags",
    )
    require(
        value["target_invocation"] == str(current_invocation)
        and value["execution_source_pins"] == execution_pins
        and value["source_generations"]
        == {"producer": t.R7, "current": _digest(execution_pins)},
        "real-post-binding-generation",
    )
    require(
        value["previous"] == str(Path(current_invocation).parent / PREVIOUS)
        and value["result"] is None,
        "actual-stopped-no-result-predecessor-not-faked-result",
    )
    history = value["post_binding_history"]
    require(
        history["schema"] == MODE
        and history["historical_original765_only"] is True
        and history["whole_r7_current773_qualification_claimed"] is False
        and history["old_authority_restored"]
        is history["execution_authority"]
        is history["automatic_retry"]
        is False,
        "historical765-not-new-whole-r7-pass",
    )
    old = history["prior_terminal_closure"]
    pin(old)
    old_value = t._read(old)
    require(
        old_value["schema"] == t.CLOSURE_SCHEMA
        and old_value["target_invocation"] == value["previous"]
        and _digest(old_value["execution_source_pins"]) == F7,
        "genuine-original-f7-materialized-parent",
    )
    ordered = [row["item_key"] for row in rows]
    require(
        value["ordered85"] == ordered
        and len(ordered) == len(set(ordered)) == 85
        and value["eligible_keys"] == [key for key in ordered if key not in t.UNKNOWN]
        and len(value["eligible_keys"]) == 77
        and set(value["passive_keys"]) == t.UNKNOWN
        and set(value["completed_final_keys"]) == t.FINALS
        and value["sealed_science_keys"] == [t.SCIENCE]
        and len(value["untouched_keys"]) == 70
        and set(value["untouched_keys"]) | t.FINALS | {t.SCIENCE}
        == set(value["eligible_keys"])
        and set(value["historical_admissions"]) == t.REQUIRED,
        "same-original85-denial-partition",
    )
    require(
        value["reader_descriptors"][: len(old_value["reader_descriptors"])]
        == old_value["reader_descriptors"],
        "original-r7-and-science-reader-order",
    )
    require(
        any(_digest(d["source_pins"]) == F7 for d in value["reader_descriptors"]),
        "actual-f7-descriptor-carried",
    )
    for d in value["reader_descriptors"]:
        qualify_source(d["source_root"], d["source_pins"])
    stop = history["supported_stop"]
    require(
        stop["old_authority_restored"] is stop["automatic_retry"] is False,
        "supported-stop-denial-only",
    )
    for name in (
        "launch_intent",
        "birth",
        "exit",
        "trace",
        "checkpoint",
        "qualified_launch_inputs",
    ):
        pin(stop[name])
    require(
        t._read(stop["birth"])["native"] == stop["native"]
        and t._read(stop["exit"])["nativeExitCode"] is None
        and t._read(stop["exit"])["nativeSignal"] == 2
        and t._read(stop["exit"])["requestedSignals"] == [],
        "recorded-native-supported-stop-not-replay",
    )
    from millefeuille.domain.retained_native_metadata import (
        historical_sources,
        binding_metadata,
    )
    from millefeuille.domain.postrun_reuse import _ref

    with historical_sources(value["reader_descriptors"]):
        raw = t._read(history["first_binding"])
        run = n.safe_path(raw["run_dir"])
        witness = n.load(run / "07-retention-intent.json")["successor_witness"]
        historical, _, physical = binding_metadata(
            _ref(history["first_binding"]["path"]), run, witness
        )
        recipe = t._read(historical["recipe"])
        require(
            Path(recipe["current_invocation"]["path"]).parent == Path(value["previous"])
            and _digest(recipe["execution_source_pins"]) == F7
            and physical["source_pins"] == recipe["execution_source_pins"],
            "actual-f7-first-binding-and-complete-historical-source",
        )

    for name, filename in [
        ("guard", "retained-guard.json"),
        ("recipe", "native-stage-recipe.json"),
        ("record", "mixed-wave-continuation.json"),
    ]:
        full = value[name]
        require(
            full["path"] == str(Path(value["previous"]) / filename),
            "exact-post-binding-control-role",
        )
        pin(full)
    for full in value["closed_metadata_fullrefs"].values():
        pin(full)
    pin(value["original_baseline_full"])
    pin(history["first_binding"])
    if expected_pdf_plan is not None:
        require(value["pdf_plan"] == expected_pdf_plan, "no-new-pdf-plan")
    return value


def projection(reference, *, rows, current_invocation, expected_pdf_plan=None):
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.deferred_final import source_pins

    require(
        n.safe_path(reference["path"])
        == n.safe_path(current_invocation) / "stopped-terminal-closure.json",
        "current-post-closure-canonical-target",
    )
    pin(reference)
    return validate_closure(
        t._read(reference), rows, current_invocation, source_pins(), expected_pdf_plan
    )
