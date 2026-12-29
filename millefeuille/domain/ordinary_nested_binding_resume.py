"""Native closed-first-binding recovery, deriving inputs from genuine retained data.

The legacy-launch input names an EXISTING immutable launch receipt or original
PREPARED/spec/argv evidence. It is read-only provenance, never executable
orchestration or a generated descriptor.
No UUID, source-generation digest or output-count whitelist selects a safe cut.
"""

import copy
import os
from pathlib import Path

from millefeuille.domain import standalone_writeback as n

MODE = "millefeuille-native-nested-first-binding-recovery/v1"
CLOSURE = "millefeuille-native-nested-first-binding-closure/v1"


def require(value, reason):
    if not value:
        raise n.WritebackError("native-stopped-binding:" + reason)


def candidate(args):
    return getattr(args, "recover_stopped_launch", None) is not None


def _source(args, record):
    from millefeuille.domain.retained_native_metadata import qualify_source

    pins = record["execution_source_pins"]
    roots = [
        record["mixed_plan"]["execution_source_root"],
        *map(str, getattr(args, "recover_source", ()) or ()),
    ]
    matches = []
    for root in dict.fromkeys(roots):
        path = n.safe_path(root)
        if not path.is_dir():
            continue
        try:
            value = qualify_source(path, pins)
        except n.WritebackError:
            continue
        matches.append(value)
    require(matches, "complete-historical-source-unavailable-use-recover-source")
    # Equivalent immutable copies do not change the generation. Prefer the
    # recorded installed root when it still physically matches every byte.
    return matches[0]


def _legacy_inputs(args, record, source):
    from millefeuille.domain import ordinary_pre_handoff_prefix as p
    from millefeuille.domain.ordinary_retained import ref

    d = {"qualified_launch_inputs": ref(args.recover_stopped_launch)}
    launch = p._json(d["qualified_launch_inputs"])
    d["runner_ref"] = ref(launch["runnerPath"])
    d["spec_ref"] = ref(launch["specPath"])
    require(d["spec_ref"]["sha256"] == launch["specSha256"], "original-spec-changed")
    spec = p._json(d["spec_ref"])
    logs = n.safe_path(spec["private_log_directory"])
    observer = p._json(spec["observer_argv_ref"])
    for key, name in [
        ("launch_intent_ref", "EXECUTION-INTENT.json"),
        ("birth_ref", "EXECUTION-PROCESS.json"),
        ("exit_ref", "EXECUTION-EXIT.json"),
    ]:
        d[key] = ref(logs / name)
    d["checkpoint_ref"] = ref(p._flag(observer, "--metadata-checkpoint"))
    d["trace_ref"] = ref(p._flag(observer, "--trace-output"))
    require(
        Path(d["checkpoint_ref"]["path"]).parent == logs
        and Path(d["trace_ref"]["path"]).parent == logs,
        "legacy-evidence-canonical-log-root",
    )
    require(
        launch["sourcePinsSha256"] == n.digest(source["source_pins"]),
        "launch-generation",
    )
    return d


def _prepared_receipt(d, record, source):
    """In-memory compatibility view, not a claimed historical receipt file."""
    from millefeuille.domain import ordinary_pre_handoff_prefix as p

    prepared_ref = d["prepared_ref"]
    parent = Path(prepared_ref["path"]).parent
    require(
        prepared_ref == d["qualified_launch_inputs"]
        and prepared_ref["path"] == str(parent / "PREPARED.json")
        and d["spec_ref"]["path"] == str(parent / "RUNNER-SPEC.json")
        and d["launch_argv_ref"]["path"] == str(parent / "LAUNCH-ARGV.json"),
        "original-prepared-canonical-siblings",
    )
    prepared = p._json(prepared_ref)
    require(
        type(prepared) is dict
        and not {
            "runnerPath",
            "runnerSha256",
            "specPath",
            "observerSha256",
            "sourcePinsSha256",
            "nativeArgvSha256",
        }.intersection(prepared)
        and prepared.get("checkpointRequired") is True
        and prepared.get("oldActorsNotReplayed") is True
        and prepared.get("newNativeActorStarted") is False
        and prepared.get("noNewCredentialRoute") is True
        and prepared.get("noNewWriterCapability") is True
        and prepared.get("sourceDigest") == n.digest(source["source_pins"])
        and prepared.get("specSha256") == d["spec_ref"]["sha256"]
        and prepared.get("installedPlanSha256") == record["diagnosis"]["sha256"],
        "original-prepared-source-spec-plan-links",
    )
    spec = p._json(d["spec_ref"])
    require(type(spec) is dict, "original-spec-object")
    native = p._json(spec["native_argv_ref"])
    argv = p._json(d["launch_argv_ref"])
    require(
        type(native) is list
        and native
        and all(type(value) is str for value in native)
        and type(argv) is list
        and argv
        == [
            native[0],
            "-I",
            "-B",
            d["runner_ref"]["path"],
            "--spec",
            d["spec_ref"]["path"],
            "--spec-sha256",
            d["spec_ref"]["sha256"],
        ],
        "original-launch-argv-spec-and-runner-crosslinks",
    )
    # The common lineage verifier still checks qualified runner/observer bytes,
    # every physical source pin, real checkpoint/exit/birth and both dead actors.
    return {
        "runnerPath": d["runner_ref"]["path"],
        "runnerSha256": d["runner_ref"]["sha256"],
        "specPath": d["spec_ref"]["path"],
        "specSha256": d["spec_ref"]["sha256"],
        "observerSha256": spec["observer_ref"]["sha256"],
        "sourcePinsSha256": prepared["sourceDigest"],
        "nativeArgvSha256": spec["native_argv_ref"]["sha256"],
    }


def _launch_inputs(args, record, source):
    """Select an existing original form, never search for or write a receipt."""
    from millefeuille.domain import ordinary_pre_handoff_prefix as p
    from millefeuille.domain.ordinary_retained import ref

    original = ref(args.recover_stopped_launch)
    if Path(original["path"]).name != "PREPARED.json":
        return _legacy_inputs(args, record, source)
    prepared = p._json(original)
    require(type(prepared) is dict, "original-prepared-object")
    # A complete older receipt retains its existing path and verification.
    if {
        "runnerPath",
        "runnerSha256",
        "specPath",
        "specSha256",
        "observerSha256",
        "sourcePinsSha256",
    } <= set(prepared):
        return _legacy_inputs(args, record, source)
    parent = Path(original["path"]).parent
    d = {
        "qualified_launch_inputs": original,
        "prepared_ref": original,
        "spec_ref": ref(parent / "RUNNER-SPEC.json"),
        "launch_argv_ref": ref(parent / "LAUNCH-ARGV.json"),
    }
    argv = p._json(d["launch_argv_ref"])
    require(
        type(argv) is list
        and len(argv) == 8
        and all(type(value) is str for value in argv),
        "original-launch-argv-shape",
    )
    d["runner_ref"] = ref(argv[3])
    _prepared_receipt(d, record, source)
    spec = p._json(d["spec_ref"])
    observer = p._json(spec["observer_argv_ref"])
    logs = n.safe_path(spec["private_log_directory"])
    for key, name in [
        ("launch_intent_ref", "EXECUTION-INTENT.json"),
        ("birth_ref", "EXECUTION-PROCESS.json"),
        ("exit_ref", "EXECUTION-EXIT.json"),
    ]:
        d[key] = ref(logs / name)
    d["checkpoint_ref"] = ref(p._flag(observer, "--metadata-checkpoint"))
    d["trace_ref"] = ref(p._flag(observer, "--trace-output"))
    require(
        Path(d["checkpoint_ref"]["path"]).parent == logs
        and Path(d["trace_ref"]["path"]).parent == logs,
        "legacy-evidence-canonical-log-root",
    )
    return d


def prepare_inputs(args):
    """In native root ownership only; never accepts caller-generated pin maps."""
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.postrun_reuse import _ref

    root = n.safe_path(args.output_dir)
    j._root_owned(root)
    previous = n.safe_path(args.continue_invocation)
    record = j.checked(_ref(previous / "mixed-wave-continuation.json"))
    recipe = j.checked(_ref(previous / "native-stage-recipe.json"))
    require(
        record["schema"] == "millefeuille-native-mixed-wave-continuation/v1"
        and recipe["current_invocation"]
        == _ref(previous / "mixed-wave-continuation.json"),
        "retained-record-recipe-link",
    )
    original = Path(record["intent"]["path"]).parent
    require(
        previous.parent == original / "continuations"
        and original.parent == root / "ordinary-invocations",
        "original-invocation-output-ancestry",
    )
    source = _source(args, record)
    args.resume_source_sha256 = n.digest(source_pins())
    args.resume_producer_source = n.safe_path(recipe["producer_source"])
    return source


def _lineage(d, record, recipe, source, root, previous):
    """Actual immutable launcher records + exact qualified source and actor birth."""
    import ast

    from millefeuille.domain import ordinary_post_binding_resume as old
    from millefeuille.domain import ordinary_pre_handoff_prefix as p
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.ordinary_retained import ref
    from millefeuille.domain.ordinary_stopped_terminal import _actor_gone, _digest

    launch = (
        _prepared_receipt(d, record, source)
        if "prepared_ref" in d
        else p._json(d["qualified_launch_inputs"])
    )
    require(
        d["runner_ref"]["sha256"] == old.RUNNER == launch["runnerSha256"],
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
        and launch["sourcePinsSha256"] == _digest(source["source_pins"])
        and source["source_pins"]
        == record["execution_source_pins"]
        == record["mixed_plan"]["execution_source_pins"]
        == recipe["execution_source_pins"]
        and launch["nativeArgvSha256"] == spec["native_argv_ref"]["sha256"],
        "original-stopped-generation-not-future-installed-root",
    )
    package = p._json(spec["package_manifest_ref"])
    require(
        type(package) is dict and set(package) == set(source["source_pins"]),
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
        and trace["executionSourcePinsSha256"]
        == launch["sourcePinsSha256"]
        == _digest(source["source_pins"])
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
    _actor_gone(
        {
            "pid": intent["launcher"]["pid"],
            "start_ticks": str(intent["launcher"]["startTicks"]),
            "boot_id": intent["launcher"]["bootId"],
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
    from importlib import import_module

    from millefeuille.domain import ordinary_continue as c
    from millefeuille.domain import ordinary_mixed_resume as mixed
    from millefeuille.domain import ordinary_pre_handoff_prefix as p
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain import parallel_stage_receipts as j

    import_module("millefeuille.domain.ordinary_retained")
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.native_readmission_paths import final_root
    from millefeuille.domain.ordinary_batch import (
        adopted_custody,
        operator_config,
        selection_bounds,
    )
    from millefeuille.domain.pipeline_guards import marker_identity
    from millefeuille.domain.postrun_reuse import _ref
    from millefeuille.domain.retained_native_metadata import (
        binding_metadata,
        historical_sources,
    )
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    require(candidate(args), "explicit-native-stopped-recovery-required")
    root = n.safe_path(args.output_dir)
    j._root_owned(root)
    t._lock(root_owner_fd, root)
    source = prepare_inputs(args)
    previous = n.safe_path(args.continue_invocation)
    record_path = previous / mixed.RECORD
    record = j.checked(_ref(record_path))
    prior = record["mixed_plan"]
    require(
        record["outcome"] == mixed.STATE
        and prior["terminal_recovery"]["closure"] is not None,
        "materialized-nested-terminal-record-required",
    )
    if os.path.lexists(previous / "result.json"):
        # A native terminal result is a distinct cut, not an exception to the
        # first-binding grammar. Its closed graph never readmits UNKNOWNs.
        from millefeuille.domain.ordinary_terminal_result_resume import (
            observe as terminal_result_observe,
        )

        return terminal_result_observe(
            args, library, roots, root_owner_fd=root_owner_fd
        )
    require(
        not os.path.lexists(previous / "result.json"),
        "result-bearing-cut-not-first-binding",
    )
    files, directories = t._scan(root)
    before_atimes = {
        path: str(os.stat(path, follow_symlinks=False).st_atime_ns) for path in files
    }
    pause = marker_identity(root / "PAUSE")
    require(pause is not None, "genuine-native-stop-required")
    guard_ref = _ref(previous / "retained-guard.json")
    recipe_ref = _ref(previous / "native-stage-recipe.json")
    guard = j.checked(guard_ref)
    recipe = j.checked(recipe_ref)
    intent = j.checked(record["intent"])
    selection = j.checked(record["selection"])
    require(
        record["intent"]
        == prior["intent"]
        == _ref(previous.parent.parent / "intent.json")
        and record["selection"]
        == prior["selection"]
        == _ref(previous.parent.parent / "selection.json"),
        "unchanged-original-intent-selection",
    )
    config = operator_config(args, library)
    require(
        intent["library_id"] == library
        and intent["roots"] == list(roots)
        and intent["output_dir"] == str(root)
        and intent["operation"] == "process-full"
        and intent["live"] is True
        and intent["writeback"] is True,
        "same-original-intent",
    )
    require(
        [r["item_key"] for r in selection["candidates"]] == intent["keys"],
        "same-original-order",
    )
    _validate_frozen_selection(
        selection, **selection_bounds(args, library, selection["retained_scope"])
    )
    for field in ("max_items", "batch_size", "concurrency"):
        require(intent[field] == getattr(args, field), "original-bound:" + field)
    require(
        args.batch_size == args.concurrency == 4 and args.max_revision_rounds == 1,
        "unchanged-parallel-native-policy",
    )
    require(
        {key: guard["config"][key] for key in config} == config,
        "original-operator-config",
    )
    require(
        recipe["execution_source_pins"] == source["source_pins"],
        "historical-recipe-generation",
    )
    d = _launch_inputs(args, record, source)
    stop = _lineage(d, record, recipe, source, root, previous)
    native = stop["native"]
    epochs = t.closed_epoch_inventory(
        files,
        recipe=recipe_ref,
        guard=guard_ref,
        intent=record["intent"],
        selection=record["selection"],
        producer_actor={
            "pid": native["pid"],
            "start_ticks": str(native["startTicks"]),
            "boot_id": native["bootId"],
        },
    )
    checkpoint = p._json(d["checkpoint_ref"])
    require(
        checkpoint["kind"] == "bind"
        and checkpoint["factsSha256"] == n.digest(checkpoint["facts"])
        and len(checkpoint["physicalOutputs"]) == 1,
        "exact-one-committed-binding",
    )
    key = checkpoint["itemKey"]
    require(
        key
        == next(
            k
            for k in intent["keys"]
            if prior["checkpoints"].get(k, {}).get("mode") == "completed-preserved"
        )
        and prior["checkpoints"][key]["mode"] == "completed-preserved",
        "first-completed-preserved-only",
    )
    physical = checkpoint["physicalOutputs"][0]
    binding_path = n.safe_path(physical["path"])
    require(str(binding_path) in files, "observed-binding-still-present")
    full_binding = files[str(binding_path)]
    require(
        full_binding["sha256"] == physical["sha256"]
        and all(
            physical["custody"]["st_" + k] == v
            for k, v in full_binding["custody"].items()
        )
        and physical["custody"]["st_atime_ns"] == str(binding_path.lstat().st_atime_ns),
        "committed-binding-full-identity-and-atime-unchanged",
    )
    raw_binding = j.checked(_ref(binding_path))
    committed = checkpoint["facts"]
    require(
        committed["schema"] == "millefeuille-native-metadata-transaction/v1"
        and committed["producer_authenticated"] is True
        and committed["metadata_only"] is True
        and committed["allowed_roles"] == []
        and committed["kind"] == "bind"
        and committed["item_key"] == key
        and committed["guard"] == guard_ref
        and committed["recipe_ref"] == recipe_ref
        and committed["current_invocation"] == _ref(record_path)
        and committed["intent"] == record["intent"]
        and committed["selection"] == record["selection"]
        and committed["source_pins"] == source["source_pins"]
        and committed["paper"] == prior["adopted"][key]["paper"]
        and committed["run"] == raw_binding["run_dir"]
        and committed["stage_root"] == raw_binding["root"],
        "exact-committed-native-facts-current-invocation",
    )
    require(
        n.digest(raw_binding) == physical["payloadDigest"]
        and checkpoint["recordsSha256"] == n.digest({str(binding_path): raw_binding}),
        "original-committed-literal-payload",
    )
    run = n.safe_path(raw_binding["run_dir"])
    require(
        run.is_relative_to(n.safe_path(prior["adopted"][key]["paper"]))
        and binding_path
        == final_root(run) / "parallel-native" / n.digest(recipe_ref) / "binding.json",
        "derived-native-binding-path",
    )
    require(
        checkpoint["custodyMetadataCommitted"]
        and any(
            item.get("path") == str(binding_path) and item == full_binding
            for item in checkpoint["custodyMetadataCommitted"].values()
        ),
        "committed-native-custody",
    )
    old_facts = t._read(prior["terminal_recovery"]["closure"])
    descriptors = copy.deepcopy(old_facts["reader_descriptors"])
    if source not in descriptors:
        descriptors.append(source)
    require(len(descriptors) <= 16, "bounded-authentic-reader-chain")
    witness = n.load(run / "07-retention-intent.json")["successor_witness"]
    with historical_sources(descriptors):
        binding, checked_record, checked_source = binding_metadata(
            _ref(binding_path), run, witness
        )
        require(
            checked_record == record
            and binding["recipe"] == recipe_ref
            and checked_source == source,
            "native-historical-binding-cold-readback",
        )
        t.materialized_binding_plan(record, recipe, guard, source)
        from millefeuille.domain.ordinary_recipe_resume import _handoff

        _handoff(
            previous,
            _ref(record_path),
            {"fences": prior["fences"], "pause": record["original_pause"]},
            record["intent"],
        )
        custody, entered = adopted_custody(prior["adopted"])
        new_binding_dirs = {
            str(binding_path.parent),
            str(binding_path.parent.parent),
        } - set(prior["adopted"][key]["directories"])
        custody.inert_metadata[key] = {
            "binding": _ref(binding_path),
            "checkpoint": prior["checkpoints"][key],
            "files": {str(binding_path): full_binding},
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
            verified_guard == guard and wire == guard_ref, "native-cold-input-preflight"
        )
        baseline = mixed.inherited_established_baseline(guard)
        for row in selection["candidates"]:
            item_key = row["item_key"]
            item = prior["adopted"].get(item_key)
            if item is None:
                require(
                    prior["partitions"][item_key] == "untouched"
                    and not os.path.lexists(
                        root / ("user-" + library + "-" + item_key)
                    ),
                    "untouched-no-new-effects",
                )
                continue
            if "passive_checkpoint" in item:
                mixed.validate_passive(item, row, config)
                continue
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
                    cp["mode"] == "sealed-science-resume", "no-unknown-stage-replay"
                )
                verified, current_files, current_dirs = mixed.science_checkpoint(
                    cp["science_receipt"], row, config, args.resume_producer_source
                )
            require(verified == cp, "original-paper-checkpoint")
            extra = {str(binding_path): full_binding} if item_key == key else {}
            extra_dirs = (
                {path: directories[path] for path in new_binding_dirs}
                if item_key == key
                else {}
            )
            require(
                current_files == {**item["files"], **extra}
                and current_dirs == {**item["directories"], **extra_dirs},
                "exact-paper-custody",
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
    require(not set(epochs["roles"]) & controls, "distinct-sealed-epoch-controls")
    controls.update(epochs["roles"])
    old_files = {}
    for item in prior["adopted"].values():
        old_files.update(item["files"])
    for full in guard["continuation_history"]:
        old_files[full["path"]] = full
    old_files.pop(str(previous / "original-PAUSE"), None)
    old_census = {
        str(root / value["path"]): value["sha256"] for value in prior["output_census"]
    }
    require(str(root / "PAUSE") in old_census, "prior-stop-present")
    preserved = set(old_census) - {str(root / "PAUSE")}
    require(
        not (controls | {str(binding_path)}) & preserved
        and set(files)
        == preserved | controls | {str(binding_path), str(root / "PAUSE")},
        "no-unaccounted-file-or-stage-effect",
    )
    for path in preserved:
        require(
            path in old_files
            and files[path] == old_files[path]
            and files[path]["sha256"] == old_census[path],
            "original-full-file-custody",
        )
    before_dirs = prior["output_directories"]
    new_dirs = {
        str(previous),
        str(previous / "events"),
        str(previous / "held"),
    } | new_binding_dirs
    require(
        not new_dirs & set(before_dirs)
        and set(directories) == set(before_dirs) | new_dirs,
        "exact-native-directory-prefix",
    )
    for path, full in before_dirs.items():
        require(directories[path] == full, "original-directory-identity-owner-mode")
    require(baseline == old_facts["original_baseline_full"], "no-baseline-readoption")
    for path, atime in before_atimes.items():
        require(
            str(os.stat(path, follow_symlinks=False).st_atime_ns) == atime,
            "read-only-atime-preserved",
        )
    facts = copy.deepcopy(old_facts)
    for name in ("target_invocation", "execution_source_pins", "pre_handoff_denial"):
        facts.pop(name, None)
    facts.update(
        schema=CLOSURE,
        previous=str(previous),
        guard=files[str(previous / "retained-guard.json")],
        recipe=files[str(previous / "native-stage-recipe.json")],
        record=files[str(record_path)],
        result=None,
        source_generations={"producer": t.R7, "current": n.digest(source_pins())},
        reader_descriptors=descriptors,
        original_baseline_full=baseline,
        original_file_census_count=len(files),
    )
    facts["nested_binding_history"] = {
        "schema": MODE,
        "prior_terminal_closure": prior["terminal_recovery"]["closure"],
        "first_binding": full_binding,
        "item_key": key,
        "historical_source": source,
        "legacy_inputs": d,
        "supported_stop": stop,
        **({"credential_epochs": epochs} if epochs["tip"] is not None else {}),
        "old_authority_restored": False,
        "execution_authority": False,
        "automatic_retry": False,
    }
    for path, full in files.items():
        if path != str(root / "PAUSE") and not any(
            Path(path).is_relative_to(Path(item["paper"]))
            for item in prior["adopted"].values()
        ):
            facts["closed_metadata_fullrefs"][path] = full
            facts["metadata_roles"][path] = "nested-first-binding:closed-control"
    facts["metadata_roles"].update(epochs["roles"])
    facts["closed_metadata_fullrefs"][str(binding_path)] = full_binding
    facts["metadata_roles"][str(binding_path)] = (
        "nested-first-binding:completed-preserved"
    )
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
        execution_source_pins_sha256=n.digest(source_pins()),
    )
    report["adopted"][key]["files"][str(binding_path)] = full_binding
    report["adopted"][key]["directories"].update(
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
        "historical_source": source,
        "historical_sources": descriptors,
        "first_binding": full_binding,
        "legacy_inputs": d,
        "actual_previous_result_present": False,
        "observational_fields_grant_authority": False,
        "old_authority_restored": False,
        "automatic_retry": False,
    }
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
    require(report == observation.plan, "fresh-live-plan-equality")
    return t.as_mixed_context(observation, report_ref, args=args, library=library)


def normalize_stop(context):
    from millefeuille.domain import ordinary_stopped_terminal as t

    observation = context.get("_native_terminal_observation")
    require(
        type(observation) is t.TerminalObservation
        and observation.plan["metadata_only_recovery"]["schema"] == MODE
        and context["pause"] == observation.plan["pause"]
        and context["mixed_plan"] == observation.plan,
        "real-native-existing-stop-observation",
    )
    t.revalidate(observation)


def validate_closure(
    value, rows, current_invocation, execution_pins, expected_pdf_plan=None
):
    if "terminal_result_history" in value:
        from millefeuille.domain.ordinary_terminal_result_resume import (
            validate_closure as validate_terminal_result_closure,
        )

        return validate_terminal_result_closure(
            value, rows, current_invocation, execution_pins, expected_pdf_plan
        )
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.postrun_reuse import _ref
    from millefeuille.domain.retained_native_metadata import (
        binding_metadata,
        historical_sources,
    )

    require(
        value["schema"] == CLOSURE
        and value["state"] == "NATIVE_CLOSED_DENIAL_ONLY"
        and value["target_invocation"] == str(current_invocation)
        and value["execution_source_pins"] == execution_pins
        and value["source_generations"]
        == {"producer": t.R7, "current": n.digest(execution_pins)},
        "typed-current-closure",
    )
    require(
        all(
            value[k] is False
            for k in (
                "execution_authority",
                "old_authority_restored",
                "automatic_retry",
                "provider_zero_effects_claimed",
                "unrecorded_birth_custody_claimed",
            )
        ),
        "denial-only-closure",
    )
    h = value["nested_binding_history"]
    previous = n.safe_path(value["previous"])
    require(
        previous != Path(current_invocation)
        and previous.parent == Path(current_invocation).parent
        and h["schema"] == MODE
        and all(
            h[k] is False
            for k in (
                "execution_authority",
                "old_authority_restored",
                "automatic_retry",
            )
        ),
        "same-intent-previous-no-authority",
    )
    for name, filename in [
        ("guard", "retained-guard.json"),
        ("recipe", "native-stage-recipe.json"),
        ("record", "mixed-wave-continuation.json"),
    ]:
        require(
            value[name]["path"] == str(previous / filename), "exact-native-control-role"
        )
        pin(value[name])
    record = t._read(value["record"])
    recipe = t._read(value["recipe"])
    guard = t._read(value["guard"])
    require(
        record["mixed_plan"]["terminal_recovery"]["closure"]
        == h["prior_terminal_closure"],
        "nested-prior-closure",
    )
    pin(h["prior_terminal_closure"])
    old = t._read(h["prior_terminal_closure"])
    require(
        value["reader_descriptors"][: len(old["reader_descriptors"])]
        == old["reader_descriptors"]
        and h["historical_source"] in value["reader_descriptors"],
        "complete-unchanged-historical-readers",
    )
    for name in (
        "intent",
        "selection",
        "ordered85",
        "eligible_keys",
        "passive_keys",
        "completed_final_keys",
        "sealed_science_keys",
        "untouched_keys",
        "historical_admissions",
        "pdf_plan",
        "original_baseline_full",
    ):
        require(value[name] == old[name], "unchanged-original-partition:" + name)
    require(
        j.checked(value["selection"])["candidates"] == rows, "actual-original-selection"
    )
    require(
        h["supported_stop"]
        == _lineage(
            h["legacy_inputs"],
            record,
            recipe,
            h["historical_source"],
            n.safe_path(j.checked(value["intent"])["output_dir"]),
            previous,
        ),
        "authentic-supported-stop",
    )
    native = h["supported_stop"]["native"]
    epochs = t.closed_epoch_inventory(
        value["closed_metadata_fullrefs"],
        recipe=_ref(value["recipe"]["path"]),
        guard=_ref(value["guard"]["path"]),
        intent=value["intent"],
        selection=value["selection"],
        producer_actor={
            "pid": native["pid"],
            "start_ticks": str(native["startTicks"]),
            "boot_id": native["bootId"],
        },
    )
    require(
        h.get("credential_epochs") == (epochs if epochs["tip"] is not None else None)
        and all(
            value["metadata_roles"][path] == role
            for path, role in epochs["roles"].items()
        ),
        "cold-sealed-epoch-chain-roles-no-authority",
    )
    with historical_sources(value["reader_descriptors"]):
        binding = t._read(h["first_binding"])
        run = n.safe_path(binding["run_dir"])
        checked, checked_record, source = binding_metadata(
            _ref(h["first_binding"]["path"]),
            run,
            n.load(run / "07-retention-intent.json")["successor_witness"],
        )
        require(
            checked == binding
            and checked_record == record
            and source == h["historical_source"]
            and binding["item_key"] == h["item_key"]
            and binding["completed_checkpoint"]["mode"] == "completed-preserved",
            "historical-binding-still-authentic",
        )
        t.materialized_binding_plan(record, recipe, guard, source)
    for full in value["closed_metadata_fullrefs"].values():
        pin(full)
    pin(value["original_baseline_full"])
    pin(h["first_binding"])
    if expected_pdf_plan is not None:
        require(value["pdf_plan"] == expected_pdf_plan, "unchanged-pdf-denials")
    return value


def projection(reference, *, rows, current_invocation, expected_pdf_plan=None):
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.ordinary_stopped_terminal import _read

    require(
        n.safe_path(reference["path"])
        == n.safe_path(current_invocation) / "stopped-terminal-closure.json",
        "canonical-native-current-closure",
    )
    pin(reference)
    return validate_closure(
        _read(reference), rows, current_invocation, source_pins(), expected_pdf_plan
    )


def prepare_live_plan(args, library, roots, *, root_owner_fd):
    """One native plan/write/readback; no external checkpoint or retry loop."""
    import stat
    import uuid

    from millefeuille.domain.ordinary_mixed_resume import plan as write_native_plan
    from millefeuille.domain.parallel_stage_receipts import _root_owned
    from millefeuille.utils.progress import native_progress

    root = n.safe_path(args.output_dir)
    from millefeuille.domain.ordinary_stopped_terminal import _lock

    _root_owned(root)
    _lock(root_owner_fd, root)
    directory = n.safe_path(args.recovery_plan_dir)
    s = directory.lstat()
    require(
        stat.S_ISDIR(s.st_mode)
        and s.st_uid == os.geteuid()
        and not s.st_mode & 0o022
        and not directory.is_relative_to(root),
        "owned-existing-outside-output-plan-directory",
    )
    require(
        args.resume_plan is None
        and args.pre_effect_reconciliation is None
        and args.live
        and args.writeback,
        "one-native-live-plan",
    )
    destination = directory / ("recovery-" + uuid.uuid4().hex + ".json")
    native_progress("startup", "started", stage="native-recovery-plan")
    args.resume_plan = destination
    try:
        result = write_native_plan(args, library, roots, root_owner_fd=root_owner_fd)
        require(
            result["status"] == "mixed-wave-plan-written-not-executed"
            and result["plan"]["path"] == str(destination),
            "native-plan-written",
        )
    finally:
        args.resume_plan = None
    # The live ordinary reconcile subsequently compares a fresh locked
    # observation, never trusts this status or a count as execution authority.
    args.pre_effect_reconciliation = destination
    native_progress("startup", "completed", stage="native-recovery-plan")
