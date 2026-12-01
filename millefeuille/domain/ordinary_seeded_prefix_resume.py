"""Exact R19 six preserved seeds + sealed-science binding, DENIAL ONLY.

A fresh native root lock reobserves the closed physical prefix. Historical
metadata never recreates an actor, claim, scientific result or publication.
"""

import copy
import os
from pathlib import Path

from millefeuille.domain import standalone_writeback as n

INPUT = "millefeuille-native-stopped-six-seed-custody/v1"
MODE = "millefeuille-native-stopped-six-seed-recovery/v1"
CLOSURE = "millefeuille-native-stopped-six-seed-closure/v1"
PREVIOUS = "8c01b9f20c5742598a3db47729174c53"
SOURCE = "8047fd8ecff3fdcf64b060e7bd2ff68b5cfc4dad80dbe8fd6a1c6bb20ab11883"
SPEC_SHA = "7ea8d663ee2d4943329d6ea961f1b94084264199bfbd7f2a1dccbf7fe8e57b3c"
RECIPE = "817c8d722a99077eaef827d66176a989efb653163b63d9f211cd31fba5f2ac80"
NAMESPACE = "bd2e1b4a5def8e2d134262ca5ac3ca60fa8cdb33a9622f927b2f19c0dd41412c"
SCIENCE_BINDING = "c3b7bfc93831000a47d7c5a7dd41b5d9912e93a40a3eeb3bef61e6af3b3de40d"
FIRST = "2BKNPQGD"
SCIENCE = "66J6J2U9"
FINALS = frozenset(
    ("2BKNPQGD", "2EEMBGUW", "2IAQ3CP8", "2N7XXYLS", "4H39FBCP", "65B47VLM")
)
CONTROLS = frozenset(
    (
        "mixed-wave-continuation.json",
        "handoff-intent.json",
        "handoff-completed.json",
        "native-stage-recipe.json",
        "retained-guard.json",
        "stopped-terminal-closure.json",
        "original-PAUSE",
    )
)
FIELDS = {
    "schema",
    "root",
    "previous",
    "controls",
    "bindings",
    "seeds",
    "frozen_source",
    "historical_sources",
    "launch",
    "first_checkpoint_files",
    "first_checkpoint_directories",
    "preserved_files",
    "preserved_directories",
    "output_atime_ns",
    "pause_ref",
}
LAUNCH_FIELDS = {
    "prepared_ref",
    "launch_argv_ref",
    "runner_ref",
    "spec_ref",
    "launch_intent_ref",
    "birth_ref",
    "exit_ref",
    "trace_ref",
    "checkpoint_ref",
}


def require(value, reason):
    if not value:
        raise n.WritebackError("stopped-six-seed:" + reason)


def _input(args):
    from millefeuille.domain.postrun_reuse import _ref

    path = getattr(args, "resume_metadata_custody_input", None)
    digest = getattr(args, "resume_metadata_custody_sha256", None)
    require(bool(path) == bool(digest), "custody-input-pair")
    if path is None:
        return None
    require(_ref(path)["sha256"] == digest, "custody-input-sha256")
    value = n.load(path)
    require(type(value) is dict, "custody-object")
    if value.get("schema") != INPUT:
        return None
    require(set(value) == FIELDS, "closed-input-schema")
    return value


def candidate(args):
    return _input(args) is not None


def _literal(actual, expected, reason):
    require(
        type(actual) is dict and n.canonical(actual) == n.canonical(expected), reason
    )


def _wire(reference):
    return {key: reference[key] for key in ("path", "sha256")}


def _full(reference):
    from millefeuille.domain.ordinary_retained import pin

    require(
        type(reference) is dict
        and set(reference) == {"path", "sha256", "dev", "ino", "custody"},
        "full-file-reference",
    )
    pin(reference)
    return _wire(reference)


def _json(reference):
    from millefeuille.domain.parallel_stage_receipts import checked

    return checked(_full(reference))


def _source(descriptor):
    from millefeuille.domain.retained_native_metadata import qualify_source

    require(
        type(descriptor) is dict and set(descriptor) == {"source_root", "source_pins"},
        "closed-source-descriptor",
    )
    return qualify_source(descriptor["source_root"], descriptor["source_pins"])


def sealed_binding_metadata(reference):
    """One fixed historical NON-completed binding. Never invoke retirement APIs."""
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain.retained_native_metadata import _source as physical_source
    from millefeuille.domain.postrun_reuse import _ref

    value = j.checked(reference)
    require(
        reference["sha256"] == SCIENCE_BINDING and value["item_key"] == SCIENCE,
        "exact-historical-science-binding",
    )
    require(
        len(n.read_bytes(n.safe_path(reference["path"]))) == 63984,
        "historical-science-binding-bytes",
    )
    recipe = j.checked(value["recipe"])
    require(
        value["recipe"]["sha256"] == RECIPE and n.digest(value["recipe"]) == NAMESPACE,
        "exact-r19-recipe-and-namespace",
    )
    previous = Path(value["recipe"]["path"]).parent
    require(
        previous.name == PREVIOUS
        and value["recipe"]["path"] == str(previous / "native-stage-recipe.json"),
        "exact-r19-predecessor",
    )
    record = j.checked(recipe["current_invocation"])
    require(
        recipe["current_invocation"] == _ref(previous / "mixed-wave-continuation.json"),
        "actual-materialized-record",
    )
    guard = j.checked(_ref(previous / "retained-guard.json"))
    source = physical_source(recipe["execution_source_pins"], (record,))
    require(
        len(source["source_pins"]) == 290 and n.digest(source["source_pins"]) == SOURCE,
        "complete-r19-source-not-current-alias",
    )
    prior = t.materialized_binding_plan(record, recipe, guard, source)
    checkpoint = prior["checkpoints"][SCIENCE]
    require(
        checkpoint["mode"] == "sealed-science-resume"
        and checkpoint
        == record["final_checkpoint"][SCIENCE]
        == guard["reservation_continuations"][SCIENCE]["final_checkpoint"],
        "original-sealed-checkpoint-not-completed",
    )
    # This is historical immutable-science authentication, not a fresh seal.
    # Exact cold 24+1 census is enforced by stopped_science_read/observe below;
    # this metadata reader must also remain usable after native NEW metadata.
    science, _ = j.science_binding_source(
        checkpoint["science_receipt"],
        {"item_key": SCIENCE},
        recipe["producer_source"],
        initial=False,
    )
    run = n.safe_path(science["run_dir"])
    require(
        checkpoint["run_dir"] == str(run) and len(science["source_pins"]) == 275,
        "original-science-generation",
    )
    reservation = _ref(run.parent.parent / "reservation.json")
    require(j.checked(reservation) == science["binding"], "original-reservation")
    expected = {
        "schema": "millefeuille-parallel-native-binding/v1",
        "item_key": SCIENCE,
        "run_dir": str(run),
        "science_receipt": checkpoint["science_receipt"],
        "recipe": value["recipe"],
        "original_intent": record["intent"],
        "selection": record["selection"],
        "reservation": reservation,
        "source_producer_pins": science["source_pins"],
        "execution_source_pins": source["source_pins"],
        "root": str(run / "parallel-native" / NAMESPACE),
    }
    require(
        value == expected
        and reference["path"] == str(Path(expected["root"]) / "binding.json"),
        "literal-sealed-binding-no-completed-field",
    )
    return value, record, source


def stopped_science_read(reference, row, producer_source):
    """One exact pre-new-binding 24-file seal + authenticated R19 suffix.

    No global science verifier or post-finalization reader is changed. Returning
    None retains the normal fresh verifier for every other science input.
    """
    from millefeuille.domain import deferred_final as final
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.postrun_reuse import _ref

    science = j.checked(reference)
    run = n.safe_path(science["run_dir"])
    binding_path = run / "parallel-native" / NAMESPACE / "binding.json"
    if (
        row["item_key"] != SCIENCE
        or run.name != "95323e6f329f49b2b4ddcbea376662d7"
        or not os.path.lexists(binding_path)
    ):
        return None
    # This calls the established source-qualified immutable reader (initial=False),
    # not this fresh-input hook; there is no recursive initial=True path.
    binding, record, _ = sealed_binding_metadata(_ref(binding_path))
    require(
        binding["science_receipt"] == reference
        and record["final_checkpoint"][SCIENCE]["science_receipt"] == reference,
        "same-exact-original-science-reference",
    )
    require(
        science["schema_version"]
        in {"millefeuille-deferred-science/v1", "millefeuille-deferred-science/v2"}
        and science["status"] == "science-ready-not-final"
        and science["final_classification"] == "not-started"
        and science["zotero_writeback"] == "none"
        and type(science["files"]) is dict
        and len(science["files"]) == 24,
        "original-24-file-science-seal-not-rewritten",
    )
    j.checked_source(
        science["source_pins"], producer_source
    )  # original275, never current alias
    relative = binding_path.relative_to(run.parent.parent).as_posix()
    require(
        relative not in science["files"]
        and _ref(binding_path)["sha256"] == SCIENCE_BINDING,
        "one-independent-authenticated-metadata-suffix",
    )
    # _snapshot retains all original strict science/artifact/PDF/ledger checks
    # and no-prior-final/decision predicates. Compare a literal finite census;
    # no filtering, generic subset acceptance, exclusions or context union.
    expected = {
        "binding": science["binding"],
        "files": {**science["files"], relative: SCIENCE_BINDING},
    }
    _literal(
        final._snapshot(run),
        expected,
        "exact-original24-plus-one-known-binding-no-other-delta",
    )
    return science


def science_metadata(reference, row, config, producer_source):
    """Exact extra binding for the ORIGINAL strict science-checkpoint reader.

    None preserves its existing generic native-stage path. No extra stage,
    claim, epoch, provider artifact or empty namespace is accepted here.
    """
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain import ordinary_mixed_resume as m
    from millefeuille.domain.postrun_reuse import _ref

    science = j.checked(reference)
    path = Path(science["run_dir"]) / "parallel-native" / NAMESPACE / "binding.json"
    if row["item_key"] != SCIENCE or not os.path.lexists(path):
        return None
    binding, record, _ = sealed_binding_metadata(_ref(path))
    require(
        binding["science_receipt"] == reference
        and record["mixed_plan"]["checkpoints"][SCIENCE]["science_receipt"]
        == reference,
        "same-original-sealed-science",
    )
    require(
        {name for name, _ in m.entries(path.parent)} == {"binding.json"}
        and {name for name, _ in m.entries(path.parent.parent)} == {NAMESPACE},
        "sealed-binding-only-namespace",
    )
    # The caller's unchanged science/provider-ledger checks still run in full.
    j.science_binding_source(reference, row, producer_source, initial=True)
    return {str(path): _ref(path)["sha256"]}


def validate_inert_science_metadata(value, custody, key):
    """Denial-only old-guard suffix, separate from completed/retired validators."""
    from millefeuille.domain import ordinary_mixed_resume as m
    from millefeuille.domain.ordinary_retained import _historical_adoption, pin

    require(
        key == SCIENCE
        and key not in custody.retired
        and key not in custody.metadata_pending,
        "sealed-science-is-not-retirement",
    )
    inert = custody.inert_metadata[key]
    require(
        set(inert) == {"binding", "checkpoint", "files", "directories"},
        "closed-inert-science-schema",
    )
    adopted = _historical_adoption(value, custody, key)
    cp = adopted["final_checkpoint"]
    require(
        cp["mode"] == "sealed-science-resume" and inert["checkpoint"] == cp,
        "unchanged-original-science-checkpoint",
    )
    binding, _, _ = sealed_binding_metadata(inert["binding"])
    root = Path(binding["root"])
    extra_dirs = {str(root.parent), str(root)} - set(adopted["directories"])
    require(
        set(inert["files"]) == {str(root / "binding.json")}
        and set(inert["directories"]) == extra_dirs,
        "exact-science-binding-suffix",
    )
    for full in (*inert["files"].values(), *inert["directories"].values()):
        pin(full)
    row = next(row for row in value["rows"] if row["item_key"] == key)
    verified, files, dirs = m.science_checkpoint(
        cp["science_receipt"], row, value["config"], cp["producer_source_root"]
    )
    require(
        verified == cp
        and files == {**adopted["files"], **inert["files"]}
        and dirs == {**adopted["directories"], **inert["directories"]},
        "complete-inert-science-custody",
    )
    return {"execution_authority": False, "binding": inert["binding"]}


def _lineage(d, record, recipe, source, root, previous):
    from millefeuille.domain import ordinary_pre_handoff_prefix as p
    from millefeuille.domain.ordinary_stopped_terminal import _actor_gone
    from millefeuille.domain.ordinary_retained import ref
    from millefeuille.domain.postrun_reuse import _ref
    import ast

    launch = d["launch"]
    require(
        type(launch) is dict and set(launch) == LAUNCH_FIELDS, "closed-launch-role-map"
    )
    values = {key: p._json(full) for key, full in launch.items() if key != "runner_ref"}
    prepared, launch_argv, spec = (
        values["prepared_ref"],
        values["launch_argv_ref"],
        values["spec_ref"],
    )
    _full(launch["runner_ref"])
    p._raw(launch["runner_ref"])
    require(
        Path(launch["prepared_ref"]["path"]).name == "PREPARED.json"
        and Path(launch["launch_argv_ref"]["path"]).name == "LAUNCH-ARGV.json"
        and Path(launch["spec_ref"]["path"]).name == "RUNNER-SPEC.json"
        and launch["runner_ref"]["sha256"] == p.ANCHORS["runner"]
        and launch["spec_ref"]["sha256"] == SPEC_SHA == prepared["specSha256"]
        and prepared["sourceDigest"] == SOURCE
        and prepared["checkpointRequired"] is True
        and prepared["original773Full10HashesAnd226NoFurtherDriftVerifiedBeforeLaunch"]
        is True
        and prepared["oldActorsNotReplayed"] is True
        and prepared["newNativeActorStarted"] is False
        and prepared["noNewCredentialRoute"] is True,
        "genuine-prelaunch-preparation-and-frozen-runner",
    )
    require(
        spec["schema"] == "millefeuille-parent-owned-native-launch/v1"
        and spec["checkpoint_mode"] == "required",
        "genuine-checkpoint-launch-spec",
    )
    native, observer = (
        p._json(spec["native_argv_ref"]),
        p._json(spec["observer_argv_ref"]),
    )
    p._raw(spec["observer_ref"])
    require(
        spec["observer_ref"]["sha256"] == p.ANCHORS["observer_ref"],
        "unchanged-frozen-observer",
    )
    require(
        type(launch_argv) is list
        and launch_argv
        == [
            native[0],
            "-I",
            "-B",
            launch["runner_ref"]["path"],
            "--spec",
            launch["spec_ref"]["path"],
            "--spec-sha256",
            SPEC_SHA,
        ],
        "actual-launch-argv-spec-and-runner-crosslinks",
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
        "real-native-cli-not-observer-authority",
    )
    for flag, expected in {
        "--output-dir": str(root),
        "--batch-size": "4",
        "--concurrency": "4",
        "--max-items": "85",
        "--max-revision-rounds": "1",
        "--continue-invocation": record["previous_attempt"],
        "--pre-effect-reconciliation": record["diagnosis"]["path"],
    }.items():
        require(p._flag(native, flag) == expected, "same-native-argv:" + flag)
    require(
        prepared["installedPlanSha256"] == record["diagnosis"]["sha256"]
        and _ref(p._flag(native, "--pre-effect-reconciliation")) == record["diagnosis"],
        "genuine-installed-plan-digest-and-native-reconciliation-crosslink",
    )
    require(
        _wire(spec["original_intent_ref"]) == record["intent"]
        and _wire(spec["selection_ref"]) == record["selection"]
        and spec["site_packages"] == record["mixed_plan"]["execution_source_root"],
        "original-inputs-and-installed-source-root",
    )
    package = p._json(spec["package_manifest_ref"])
    require(
        set(package) == set(source["source_pins"]) and len(package) == 290,
        "complete-original-package-manifest",
    )
    for rel, digest in source["source_pins"].items():
        full = ref(Path(source["source_root"]) / rel)
        require(
            package[rel] == {"bytes": int(full["custody"]["size"]), "sha256": digest}
            and full["sha256"] == digest,
            "physical-original-package:" + rel,
        )
    tree = ast.parse(
        p._raw(
            ref(
                Path(source["source_root"])
                / "millefeuille/domain/parallel_stage_receipts.py"
            )
        )
    )
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_metadata_enter"
    ]
    require(len(functions) == 1, "unique-source-metadata-boundary")
    matches = []
    for node in ast.walk(functions[0]):
        if not isinstance(node, ast.Try) or not node.finalbody:
            continue
        committed = [
            entry
            for statement in node.body
            for entry in ast.walk(statement)
            if isinstance(entry, ast.Assign)
            and isinstance(entry.value, ast.Constant)
            and entry.value.value == "COMMITTED"
            and any(
                isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Name)
                and target.value.id == "record"
                and isinstance(target.slice, ast.Constant)
                and target.slice.value == "state"
                for target in entry.targets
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
    require(len(matches) == 1, "unique-source-committed-finally-boundary")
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
    intent, birth, ended, trace, checkpoint = (
        values[key]
        for key in (
            "launch_intent_ref",
            "birth_ref",
            "exit_ref",
            "trace_ref",
            "checkpoint_ref",
        )
    )
    logs = n.safe_path(spec["private_log_directory"])
    for key, name in [
        ("launch_intent_ref", "EXECUTION-INTENT.json"),
        ("birth_ref", "EXECUTION-PROCESS.json"),
        ("exit_ref", "EXECUTION-EXIT.json"),
    ]:
        require(launch[key]["path"] == str(logs / name), "actual-launch-ledger-role")
    require(
        intent["argvRef"] == spec["native_argv_ref"]
        and intent["specSha256"] == launch["spec_ref"]["sha256"]
        and intent["automaticRetry"] is False
        and intent["checkpointMode"] == "required",
        "one-genuine-native-launch",
    )
    require(
        ended["state"] == "NATIVE_EXIT_REQUIRES_INDEPENDENT_PRODUCT_READBACK"
        and type(ended["nativeExitCode"]) is int
        and ended["nativeExitCode"] == 2
        and ended["nativeSignal"] is None
        and ended["requestedSignals"] == []
        and ended["automaticRetry"] is False,
        "natural-exit2-not-signal-or-retry",
    )
    require(
        launch["trace_ref"]["path"]
        == p._flag(observer, "--trace-output")
        == ended["observerExceptionReport"]
        and launch["trace_ref"]["sha256"] == ended["observerExceptionSha256"]
        and launch["checkpoint_ref"]["path"]
        == p._flag(observer, "--metadata-checkpoint"),
        "genuine-trace-and-checkpoint-roles",
    )
    require(
        trace["schema"] == "millefeuille-observational-native-exceptions/v2"
        and trace["metadataCheckpointReached"] is True
        and trace["nativeLive"] is True
        and trace["sourceRoot"] == spec["site_packages"]
        and trace["executionSourcePinsSha256"] == SOURCE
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
        "genuine-clean-first-checkpoint",
    )
    require(
        type(birth["native"]["pid"]) is int
        and type(birth["native"]["startTicks"]) is str
        and birth["native"]["startTicks"].isdigit()
        and birth["startedUnix"] <= ended["endedUnix"],
        "actual-native-birth-and-exit",
    )
    _actor_gone(
        {
            "pid": birth["native"]["pid"],
            "start_ticks": birth["native"]["startTicks"],
            "boot_id": birth["native"]["bootId"],
        }
    )
    return {
        "native": birth["native"],
        "roles": copy.deepcopy(launch),
        "old_authority_restored": False,
        "automatic_retry": False,
    }


def _partition(facts, rows):
    from millefeuille.domain import ordinary_stopped_terminal as t

    ordered = [row["item_key"] for row in rows]
    require(
        facts["ordered85"] == ordered
        and len(ordered) == len(set(ordered)) == 85
        and facts["eligible_keys"] == [key for key in ordered if key not in t.UNKNOWN]
        and set(facts["passive_keys"]) == t.UNKNOWN
        and len(facts["passive_keys"]) == 8
        and len(facts["eligible_keys"]) == 77
        and set(facts["completed_final_keys"]) == FINALS
        and len(facts["completed_final_keys"]) == 6
        and facts["sealed_science_keys"] == [SCIENCE]
        and len(facts["untouched_keys"]) == 70
        and set(facts["untouched_keys"]) | FINALS | {SCIENCE}
        == set(facts["eligible_keys"])
        and set(facts["historical_admissions"]) == t.REQUIRED,
        "F6-C1-U70-H8-no-pdf-readmission",
    )


def observe(args, library, roots, *, root_owner_fd):
    from millefeuille.utils.progress import native_progress

    native_progress("startup", "started", stage="recovery-input")
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain import ordinary_post_binding_resume as old
    from millefeuille.domain import ordinary_mixed_resume as m
    from millefeuille.domain import ordinary_continue as c
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.ordinary_batch import (
        operator_config,
        runtime_config,
        selection_bounds,
        adopted_custody,
    )
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.postrun_reuse import _ref
    from millefeuille.domain.retained_native_metadata import (
        historical_sources,
        binding_metadata,
    )
    from millefeuille.domain.pipeline_guards import marker_identity
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    old._flags(args)
    d = _input(args)
    require(d is not None, "typed-input-required")
    root, previous = n.safe_path(args.output_dir), n.safe_path(args.continue_invocation)
    require(
        str(root) == d["root"]
        and str(previous) == d["previous"]
        and previous.name == PREVIOUS
        and previous.parent.name == "continuations"
        and previous.parent.parent.parent == root / "ordinary-invocations",
        "exact-same-intent-stopped-r19-child",
    )
    require(
        not any(
            n.safe_path(args.resume_metadata_custody_input).is_relative_to(
                n.safe_path(value)
            )
            for value in roots
        ),
        "descriptor-outside-retained-roots",
    )
    t._lock(root_owner_fd, root)
    native_progress("startup", "completed", stage="recovery-input")
    native_progress("startup", "started", stage="recovery-inventory")
    files, dirs = t._scan(root)
    native_progress("startup", "completed", stage="recovery-inventory")
    require(
        len(files) == 793
        and len(dirs) == 238
        and files == d["preserved_files"]
        and dirs == d["preserved_directories"],
        "exact-current-full-census-not-count-only",
    )
    require(set(d["output_atime_ns"]) == set(files), "complete-atime-map")
    for path in files:
        require(
            type(d["output_atime_ns"][path]) is str
            and str(os.stat(path, follow_symlinks=False).st_atime_ns)
            == d["output_atime_ns"][path],
            "unchanged-file-atime",
        )
    require(
        set(d["controls"]) == CONTROLS
        and {name for name, _ in m.entries(previous)} == CONTROLS | {"events", "held"},
        "only-seven-native-controls-no-result-epoch-closure-repair",
    )
    require(
        not m.entries(previous / "held")
        and {name for name, _ in m.entries(previous / "events")}
        == {key + "-preserved-science-seed.json" for key in FINALS},
        "six-events-zero-held-no-claims",
    )
    for name, full in d["controls"].items():
        require(full == files[str(previous / name)], "actual-control-custody-role")
        _full(full)
    require(
        files[str(root / "PAUSE")] == d["pause_ref"]
        and d["pause_ref"]["sha256"] == n.sha(b"")
        and d["pause_ref"]["custody"]["size"] == "0",
        "actual-empty-current-protective-stop",
    )
    record = _json(d["controls"][m.RECORD])
    guard = _json(d["controls"]["retained-guard.json"])
    recipe_ref = _full(d["controls"]["native-stage-recipe.json"])
    recipe = j.checked(recipe_ref)
    for flag, name in [
        ("resume_metadata_guard_sha256", "retained-guard.json"),
        ("resume_metadata_record_sha256", m.RECORD),
        ("resume_metadata_recipe_sha256", "native-stage-recipe.json"),
    ]:
        require(
            getattr(args, flag, None) == d["controls"][name]["sha256"],
            "explicit-control-pin:" + flag,
        )
    require(
        recipe_ref["sha256"] == RECIPE and n.digest(recipe_ref) == NAMESPACE,
        "fixed-r19-recipe-identity",
    )
    native_progress("startup", "started", stage="recovery-history")
    source = _source(d["frozen_source"])
    require(
        len(source["source_pins"]) == 290
        and n.digest(source["source_pins"]) == SOURCE
        and n.safe_path(args.resume_metadata_source)
        == n.safe_path(source["source_root"]),
        "complete-frozen-r19-cli-reader",
    )
    prior = record["mixed_plan"]
    old_closure = prior["terminal_recovery"]["closure"]
    old_facts = t._read(old_closure)
    require(
        old_facts["schema"] == old.CLOSURE
        and old_facts["target_invocation"] == str(previous),
        "genuine-materialized-post-first-binding-parent",
    )
    descriptors = d["historical_sources"]
    require(
        type(descriptors) is list
        and 1 <= len(descriptors) <= 16
        and descriptors == [*old_facts["reader_descriptors"], source]
        and len({n.digest(value) for value in descriptors}) == len(descriptors),
        "flat-original-reader-chain-plus-r19",
    )
    for descriptor in descriptors:
        _source(descriptor)
    native_progress("startup", "completed", stage="recovery-history")
    intent, selection = j.checked(record["intent"]), j.checked(record["selection"])
    require(
        record["intent"] == _ref(previous.parent.parent / "intent.json")
        and record["selection"] == _ref(previous.parent.parent / "selection.json")
        and intent["library_id"] == library
        and intent["roots"] == list(roots)
        and intent["output_dir"] == str(root)
        and intent["operation"] == "process-full"
        and intent["live"] is True
        and intent["writeback"] is True,
        "original-native-intent-and-selection",
    )
    rows = selection["candidates"]
    require(
        intent["keys"] == [row["item_key"] for row in rows],
        "unchanged-original-selection-order",
    )
    _partition(old_facts, rows)
    _validate_frozen_selection(
        selection, **selection_bounds(args, library, selection["retained_scope"])
    )
    for field in ("max_items", "batch_size", "concurrency"):
        require(intent[field] == getattr(args, field), "same-original-bound:" + field)
    require(
        args.max_items == 85
        and args.batch_size == args.concurrency == 4
        and args.max_revision_rounds == 1,
        "same85-B4-C4-revision1",
    )
    config = operator_config(args, library)
    require(
        guard["config"]
        == {
            **runtime_config(args, library, intent=intent),
            "held_output_dir": str(previous / "held"),
            "invocation_intent": record["intent"],
            "selection_ref": record["selection"],
        },
        "same-runtime-config",
    )
    require(
        recipe["readmission_candidate_keys"] == []
        and recipe["pdf_readmission_plan"] == old_facts["pdf_plan"]
        and recipe["admitted_keys"] == old_facts["eligible_keys"],
        "no-unknown-or-pdf-readmission",
    )
    require(
        getattr(args, "resume_source_sha256", None) == n.digest(source_pins()),
        "explicit-new-current-source-gate",
    )
    require(
        guard["reservation_continuations"]
        == {
            key: {**item, "active_continuation": str(previous)}
            for key, item in prior["adopted"].items()
        },
        "unchanged-old-guard-adoptions",
    )
    with historical_sources(descriptors):
        require(
            t.materialized_binding_plan(record, recipe, guard, source) == prior,
            "actual-r19-materialization",
        )
        lineage = _lineage(d, record, recipe, source, root, previous)
        require(
            set(d["bindings"]) == FINALS | {SCIENCE} and set(d["seeds"]) == FINALS,
            "exact-seven-bindings-six-seeds",
        )
        infos = {}
        for key in sorted(FINALS | {SCIENCE}):
            native_progress(
                "startup", "started", stage="recovery-binding", item_key=key
            )
            cp = prior["checkpoints"][key]
            run = Path(cp["run_dir"])
            path = run / "parallel-native" / NAMESPACE / "binding.json"
            full = d["bindings"][key]
            require(full == files[str(path)], "actual-binding-custody-role")
            reference = _full(full)
            require(
                {name for name, _ in m.entries(path.parent)} == {"binding.json"},
                "binding-only-no-stage-or-epoch-task",
            )
            if key == SCIENCE:
                binding, bound, qualified = sealed_binding_metadata(reference)
                require(cp["mode"] == "sealed-science-resume", "science-not-completed")
            else:
                require(
                    cp["mode"] == "completed-preserved", "six-completed-checkpoints"
                )
                witness = n.load(run / "07-retention-intent.json")["successor_witness"]
                binding, bound, qualified = binding_metadata(reference, run, witness)
                seed_full = d["seeds"][key]
                seed_path = previous / "events" / (key + "-preserved-science-seed.json")
                require(seed_full == files[str(seed_path)], "actual-seed-custody-role")
                _literal(
                    _json(seed_full),
                    {
                        "schema": "millefeuille-native-preserved-science-seed/v1",
                        "recipe": recipe_ref,
                        "binding": reference,
                        "item_key": key,
                        "phase": "provisional",
                        "revision": 0,
                        "next_stage": None,
                        "completed_checkpoint": cp,
                        "science_replay": False,
                    },
                    "literal-preserved-seed-links",
                )
            require(
                bound == record
                and qualified == source
                and binding["recipe"] == recipe_ref,
                "same-r19-binding-source-and-record",
            )
            native_progress(
                "startup", "completed", stage="recovery-binding", item_key=key
            )
            old_dirs = prior["adopted"][key]["directories"]
            new_dirs = {str(path.parent.parent), str(path.parent)} - set(old_dirs)
            expected_siblings = {
                Path(value).name
                for value in old_dirs
                if Path(value).parent == path.parent.parent
            } | {NAMESPACE}
            require(
                {name for name, _ in m.entries(path.parent.parent)}
                == expected_siblings,
                "no-extra-native-recipe-namespace",
            )
            infos[key] = {
                "binding": reference,
                "checkpoint": cp,
                "files": {str(path): full},
                "directories": {value: dirs[value] for value in new_dirs},
            }
        # The prior census is native data; every old FULL ref is still checked.
        old_files = {}
        for item in prior["adopted"].values():
            old_files.update(item["files"])
        for full in guard["continuation_history"]:
            old_files[full["path"]] = full
        old_census = {
            str(root / item["path"]): item["sha256"] for item in prior["output_census"]
        }
        require(
            len(old_census) == 773 and str(root / "PAUSE") in old_census,
            "genuine-prior773-census",
        )
        preserved = set(old_census) - {str(root / "PAUSE")}
        for path in preserved:
            require(
                path in old_files
                and files[path] == old_files[path]
                and files[path]["sha256"] == old_census[path],
                "all-original772-fullrefs-unchanged",
            )
        controls = {str(previous / name) for name in CONTROLS}
        bindings = {full["path"] for full in d["bindings"].values()}
        seeds = {full["path"] for full in d["seeds"].values()}
        first_paths = preserved | controls | {d["bindings"][FIRST]["path"]}
        require(
            len(first_paths) == 780
            and set(d["first_checkpoint_files"]) == first_paths
            and all(
                files[path] == full
                for path, full in d["first_checkpoint_files"].items()
            ),
            "all780-checkpoint-files-fullrefs-unchanged",
        )
        require(
            set(files)
            == first_paths
            | (bindings - {d["bindings"][FIRST]["path"]})
            | seeds
            | {str(root / "PAUSE")}
            and len(set(files) - first_paths) == 13,
            "exact-thirteen-post-checkpoint-additions",
        )
        new_dirs = {str(previous), str(previous / "events"), str(previous / "held")}
        for info in infos.values():
            new_dirs.update(info["directories"])
        require(
            not new_dirs & set(prior["output_directories"])
            and dirs
            == {
                **prior["output_directories"],
                **{path: dirs[path] for path in new_dirs},
            },
            "exact-directory-custody-closure",
        )
        first_dirs = {
            str(previous),
            str(previous / "events"),
            str(previous / "held"),
            *infos[FIRST]["directories"],
        }
        require(
            d["first_checkpoint_directories"]
            == {
                **prior["output_directories"],
                **{path: dirs[path] for path in first_dirs},
            },
            "exact-first-checkpoint-directory-closure",
        )
        adopted = copy.deepcopy(prior["adopted"])
        for row in rows:
            key = row["item_key"]
            item = prior["adopted"].get(key)
            if item is None:
                require(
                    prior["partitions"][key] == "untouched"
                    and not os.path.lexists(root / ("user-" + library + "-" + key)),
                    "untouched-no-paper-effect",
                )
                continue
            if "passive_checkpoint" in item:
                m.validate_passive(item, row, config)
                continue
            native_progress(
                "startup", "started", stage="recovery-checkpoint", item_key=key
            )
            cp = item["final_checkpoint"]
            if cp["mode"] == "completed-preserved":
                verified, current_files, current_dirs = m.completed_checkpoint(
                    cp["completed_reference"],
                    row,
                    config,
                    item,
                    producer_source=n.safe_path(args.resume_producer_source),
                )
            else:
                require(
                    key == SCIENCE and cp["mode"] == "sealed-science-resume",
                    "only-original-sealed-science",
                )
                verified, current_files, current_dirs = m.science_checkpoint(
                    cp["science_receipt"], row, config, args.resume_producer_source
                )
            require(
                verified == cp
                and current_files == {**item["files"], **infos[key]["files"]}
                and current_dirs
                == {**item["directories"], **infos[key]["directories"]},
                "original-checkpoint-and-exact-binding-suffix",
            )
            adopted[key]["files"], adopted[key]["directories"] = (
                current_files,
                current_dirs,
            )
            native_progress(
                "startup", "completed", stage="recovery-checkpoint", item_key=key
            )
        custody, entered = adopted_custody(prior["adopted"])
        custody.inert_metadata.update(copy.deepcopy(infos))
        custody.enable_parallel()
        native_progress("startup", "started", stage="recovery-producer-preflight")
        checked_guard, wire = j.producer_input_preflight(
            d["controls"]["retained-guard.json"],
            custody,
            entered,
            recipe_ref,
            source["source_root"],
            source["source_pins"],
            historical_binding_reference=infos[FIRST]["binding"],
        )
        require(
            checked_guard == guard
            and wire == _wire(d["controls"]["retained-guard.json"]),
            "real-cold-native-producer-inputs-no-mint",
        )
        require(
            m.inherited_established_baseline(guard)
            == old_facts["original_baseline_full"],
            "same-baseline-no-reapproval",
        )
        require(
            set(
                j.historical_binding_preflight(
                    rows, prior["checkpoints"], args.resume_producer_source
                )
            )
            == FINALS | {SCIENCE},
            "all-seven-original-science-producers",
        )
        native_progress("startup", "completed", stage="recovery-producer-preflight")
    facts = copy.deepcopy(old_facts)
    facts.pop("target_invocation", None)
    facts.pop("execution_source_pins", None)
    facts.pop("post_binding_history", None)
    facts.pop("pre_handoff_denial", None)
    facts.update(
        schema=CLOSURE,
        previous=str(previous),
        guard=d["controls"]["retained-guard.json"],
        recipe=d["controls"]["native-stage-recipe.json"],
        record=d["controls"][m.RECORD],
        result=None,
        source_generations={"producer": t.R7, "current": n.digest(source_pins())},
        reader_descriptors=copy.deepcopy(descriptors),
        original_file_census_count=793,
    )
    facts["seeded_prefix_history"] = {
        "schema": MODE,
        "prior_terminal_closure": old_closure,
        "bindings": copy.deepcopy(d["bindings"]),
        "seeds": copy.deepcopy(d["seeds"]),
        "historical_source": source,
        "supported_stop": lineage,
        "old_authority_restored": False,
        "execution_authority": False,
        "automatic_retry": False,
    }
    for path, full in files.items():
        if path != str(root / "PAUSE") and (
            path not in preserved
            or not any(
                Path(path).is_relative_to(Path(item["paper"]))
                for item in prior["adopted"].values()
            )
        ):
            facts["closed_metadata_fullrefs"][path] = full
            facts["metadata_roles"][path] = "stopped-six-seed:closed-native-metadata"
    report = copy.deepcopy(prior)
    report.update(
        previous_attempt=str(previous),
        result=None,
        pause=marker_identity(root / "PAUSE"),
        retained_guard=_wire(d["controls"]["retained-guard.json"]),
        retained_pins=guard["pins"],
        retained_dirs=guard["dirs"],
        adopted=adopted,
        output_census=c.census(root),
        output_directories=dirs,
        execution_source_pins=source_pins(),
        execution_source_root=str(Path(__file__).resolve().parents[2]),
        execution_source_pins_sha256=n.digest(source_pins()),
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
        "historical_sources": copy.deepcopy(descriptors),
        "bindings": copy.deepcopy(d["bindings"]),
        "seeds": copy.deepcopy(d["seeds"]),
        "observational_fields_grant_authority": False,
        "old_authority_restored": False,
        "automatic_retry": False,
    }
    observation = t.TerminalObservation(
        t._SEAL, facts, report, root_owner_fd, root, files, dirs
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
    require(report == observation.plan, "fresh-source-pre-effect-plan-equality")
    return t.as_mixed_context(observation, report_ref, args=args, library=library)


def normalize_stop(context):
    from millefeuille.domain import ordinary_stopped_terminal as t

    observation = context.get("_native_terminal_observation")
    require(
        type(observation) is t.TerminalObservation
        and observation.plan["metadata_only_recovery"]["schema"] == MODE,
        "current-native-observation-required",
    )
    t.revalidate(observation)
    require(
        context["pause"] == observation.plan["pause"]
        and context["mixed_plan"] == observation.plan,
        "already-protected-exact-context",
    )


def validate_closure(
    value, rows, current_invocation, execution_pins, expected_pdf_plan=None
):
    """Historical validation takes explicit own-generation pins, never aliases."""
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain import ordinary_post_binding_resume as old
    from millefeuille.domain.retained_native_metadata import (
        historical_sources,
        binding_metadata,
    )
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.postrun_reuse import _ref

    require(
        value["schema"] == CLOSURE and value["state"] == "NATIVE_CLOSED_DENIAL_ONLY",
        "typed-denial-only-closure",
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
        "no-restored-authority-or-effect-claim",
    )
    require(
        value["target_invocation"] == str(current_invocation)
        and value["execution_source_pins"] == execution_pins
        and value["source_generations"]
        == {"producer": t.R7, "current": n.digest(execution_pins)}
        and value["previous"] == str(Path(current_invocation).parent / PREVIOUS)
        and value["result"] is None,
        "own-generation-and-stopped-predecessor",
    )
    _partition(value, rows)
    history = value["seeded_prefix_history"]
    require(
        history["schema"] == MODE
        and all(
            history[field] is False
            for field in (
                "old_authority_restored",
                "execution_authority",
                "automatic_retry",
            )
        ),
        "historical-prefix-is-data-only",
    )
    source = _source(history["historical_source"])
    require(
        n.digest(source["source_pins"]) == SOURCE and len(source["source_pins"]) == 290,
        "physical-r19-generation",
    )
    pin(history["prior_terminal_closure"])
    prior = t._read(history["prior_terminal_closure"])
    require(
        prior["schema"] == old.CLOSURE
        and prior["target_invocation"] == value["previous"]
        and prior["execution_source_pins"] == source["source_pins"],
        "genuine-r19-ancestor-closure",
    )
    old.validate_closure(
        prior, rows, Path(value["previous"]), source["source_pins"], value["pdf_plan"]
    )
    require(
        value["reader_descriptors"] == [*prior["reader_descriptors"], source],
        "flat-unaltered-reader-chain",
    )
    for descriptor in value["reader_descriptors"]:
        _source(descriptor)
    require(
        set(history["bindings"]) == FINALS | {SCIENCE}
        and set(history["seeds"]) == FINALS,
        "unique-seven-plus-six-role-sets",
    )
    stop = history["supported_stop"]
    require(
        stop["old_authority_restored"] is stop["automatic_retry"] is False
        and set(stop["roles"]) == LAUNCH_FIELDS,
        "no-old-native-actor-restoration",
    )
    for full in stop["roles"].values():
        _full(full)
    ended, birth = _json(stop["roles"]["exit_ref"]), _json(stop["roles"]["birth_ref"])
    require(
        birth["native"] == stop["native"]
        and type(ended["nativeExitCode"]) is int
        and ended["nativeExitCode"] == 2
        and ended["nativeSignal"] is None
        and ended["requestedSignals"] == []
        and ended["automaticRetry"] is False,
        "actual-natural-stop",
    )
    with historical_sources(value["reader_descriptors"]):
        record = t._read(value["record"])
        recipe = t._read(value["recipe"])
        guard = t._read(value["guard"])
        require(
            value["recipe"]["sha256"] == RECIPE
            and n.digest(_wire(value["recipe"])) == NAMESPACE,
            "actual-historical-r19-recipe",
        )
        t.materialized_binding_plan(record, recipe, guard, source)
        for key, full in history["bindings"].items():
            reference = _full(full)
            if key == SCIENCE:
                binding, bound, qualified = sealed_binding_metadata(reference)
            else:
                raw = t._read(full)
                run = Path(raw["run_dir"])
                binding, bound, qualified = binding_metadata(
                    reference,
                    run,
                    n.load(run / "07-retention-intent.json")["successor_witness"],
                )
                seed = _json(history["seeds"][key])
                _literal(
                    seed,
                    {
                        "schema": "millefeuille-native-preserved-science-seed/v1",
                        "recipe": _wire(value["recipe"]),
                        "binding": reference,
                        "item_key": key,
                        "phase": "provisional",
                        "revision": 0,
                        "next_stage": None,
                        "completed_checkpoint": bound["final_checkpoint"][key],
                        "science_replay": False,
                    },
                    "unchanged-native-seed-links",
                )
                require(
                    history["seeds"][key]["path"]
                    == str(
                        Path(value["previous"])
                        / "events"
                        / (key + "-preserved-science-seed.json")
                    ),
                    "canonical-historical-seed-role",
                )
            require(
                bound == record
                and qualified == source
                and binding["recipe"] == _wire(value["recipe"]),
                "unchanged-r19-binding-generation",
            )
    for name, filename in [
        ("guard", "retained-guard.json"),
        ("recipe", "native-stage-recipe.json"),
        ("record", "mixed-wave-continuation.json"),
    ]:
        require(
            value[name]["path"] == str(Path(value["previous"]) / filename),
            "canonical-historical-control-role",
        )
        pin(value[name])
    for full in value["closed_metadata_fullrefs"].values():
        pin(full)
    pin(value["original_baseline_full"])
    if expected_pdf_plan is not None:
        require(value["pdf_plan"] == expected_pdf_plan, "same-pdf-plan-no-admission")
    return value


def projection(reference, *, rows, current_invocation, expected_pdf_plan=None):
    from millefeuille.domain import ordinary_stopped_terminal as t
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.deferred_final import source_pins

    require(
        n.safe_path(reference["path"])
        == n.safe_path(current_invocation) / "stopped-terminal-closure.json",
        "current-canonical-closure-target",
    )
    pin(reference)
    return validate_closure(
        t._read(reference), rows, current_invocation, source_pins(), expected_pdf_plan
    )
