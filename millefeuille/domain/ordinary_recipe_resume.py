"""Exact 7e70-source 05bc guard-shape failure, before producer mint/metadata.

A DISTINCT bounded diagnosis, not recursion or an arbitrary bootstrap retry.
Authenticate all physical facts anew under the actual native root lock.
The unchanged native reconcile/begin may create one new child only.
"""

from millefeuille.domain.protected_recovery import protected_value
from pathlib import Path
import copy
from collections import Counter
import stat

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain import ordinary_mixed_resume as mixed
from millefeuille.domain import ordinary_bootstrap_resume as boot
from millefeuille.domain.ordinary_continue import (
    census,
    json_reference,
    _native_entries,
)
from millefeuille.domain.ordinary_retained import ref, pin, pin_directory
from millefeuille.domain.postrun_reuse import _ref as state_ref
from millefeuille.domain.parallel_stage_receipts import checked, _root_owned

# The exact failed7e70 source passes a wire pair to a FULL-custody pin reader
# before producer mint. Recipe presence alone is never sufficient:
# authentic61de, fixed13e6/C0ef/C219 ancestry, complete custody/census and empty
# namespaces
# are mandatory. A second recipe-recovery report is expressly forbidden.
FAILED_RECIPE_SOURCE = (
    "7e70151548d691c66e6bf8c1ded5f7265ccf5acb3010000673bb6801db17366d"
)
C0EF_FAILED_SOURCE = "c35dc5483af899302e4f2912f6ea5dafc7719ee24c7228136f6c87be7396dec4"
C0EF_PRIOR_PLAN = "067a4611047ee3f66460ff56fac48a0a414c26d86c42b9eea5c8e35386838c9a"
C0EF_RECIPE = "0d41b506d3006fd5e01b4f4833fdd9825f31f8a1d7e16d3d92a9dd69112ce7ce"
C0EF_SCHEMA = "millefeuille-native-handoff-recipe-before-metadata/v1"
PRIOR_PLAN = "61de59d7bd897ad77310ded6389f8f38ccff394b0279fcf51279bc693c1193e7"
CURRENT_ATTEMPT = "05bc00f05d594a5084b6845db3c671a3"
INTERRUPTED_GUARD = "c06e6843cb51738be5f1ee727e49b1a425b5fbc28d71e9d0b8266dc651308c50"
INTERRUPTED_RECORD = "ace5e788a34b633fd8ff86e484f0e2e762e8032947bcb69fcce2d59389ab6af5"
INTERRUPTED_RECIPE = "079aa40037da27bae2ea90cf21aee229d5fedf92cde728f830348cd33d94339a"
INTERRUPTED_HANDOFF_INTENT = (
    "5d8fa7a8757ed0c278a8aa6536cc2dd2c59d30c2d4116408a783b7ffeabbe659"
)
INTERRUPTED_HANDOFF = "3da46fdfa655c520e0af867b1be0a5ad0923d2c9e9c8f699f787dccfc23197df"
STAGE = "millefeuille-native-handoff-guard-shape-before-producer/v1"
NAMES = {
    "events",
    "held",
    "handoff-intent.json",
    "handoff-completed.json",
    mixed.RECORD,
    "original-PAUSE",
    "retained-guard.json",
    "native-stage-recipe.json",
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


C0EF_BOUNDARY = {
    "recovery_key": "recipe_recovery",
    "attempt": "c0efc11ee20444388439e29d01488da0",
    "schema": "millefeuille-native-handoff-recipe-before-metadata/v1",
    "guard_sha256": "ffe31375f4f5b6bfc8d6dafc5e9f3bf2fa93b758899581cbdcfdb520405448bd",
    "record_sha256": "81e804e816507ef7ad61e26ef50f5960af4977561e8128e27109731bf56a1a40",
    "recipe_sha256": "0d41b506d3006fd5e01b4f4833fdd9825f31f8a1d7e16d3d92a9dd69112ce7ce",
    "prior_plan_sha256": (
        "067a4611047ee3f66460ff56fac48a0a414c26d86c42b9eea5c8e35386838c9a"
    ),
    "failed_source_sha256": (
        "c35dc5483af899302e4f2912f6ea5dafc7719ee24c7228136f6c87be7396dec4"
    ),
    "handoff_intent_sha256": (
        "b1a6b832b0d7a935f37e9039563d18fdfb859ae55ea56c1e99ea28eacc0cb1b4"
    ),
    "handoff_completed_sha256": (
        "d1db4a967835bb36b7826ad9cbf7f5368cf8bc717c656d04f275800f13d0d5d0"
    ),
    "forbidden": [
        "recipe_recovery",
        "first_binding_recovery",
        "producer_guard_recovery",
    ],
}
THIRTEEN_BOUNDARY = {
    "recovery_key": "first_binding_recovery",
    "attempt": "13e6ecc80ad64d6a9dda2be80143c407",
    "schema": "millefeuille-native-handoff-first-binding-before-metadata/v1",
    "guard_sha256": "421fa36bdbfb008ea14cfa398f119a4de363cb04ee16623fa98a42ead9736a44",
    "record_sha256": "16859a1fa2d5b2b09d8d01f4564eadd7653c020b8bf91a3f70b89b01d8d9b807",
    "recipe_sha256": "ff5fadbf604cd279238e68e144b498844c0ca62f30ebe053e52b16c3e1e663d7",
    "prior_plan_sha256": (
        "1857d9ea23c25b0b7d5b7889d8335d7a09832ba7208854bf7088f4afd289571b"
    ),
    "failed_source_sha256": (
        "574891d3ce212d600bfc67ca326cc103229680b6038dd77812f2dd2412a5dcfe"
    ),
    "handoff_intent_sha256": (
        "b020dd6ae457b22078a82eb4e22c90434eeaf40c269f059a30da6f89eccc0402"
    ),
    "handoff_completed_sha256": (
        "29016d1e3d01c2f230b337cd4941b761d1e771ed1f6676044280e9f1596acedd"
    ),
    "forbidden": ["first_binding_recovery", "producer_guard_recovery"],
}
# Private historical data is supplied only by the native protected-input scope.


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


def _physical_source(source, pins, expected):
    from millefeuille.domain import deferred_final as final

    n.require(type(pins) is dict and n.digest(pins) == expected)
    source = n.safe_path(source)
    physical = {
        path.relative_to(source).as_posix(): final._sha(path)
        for path in sorted(
            final._checkpoint_entries(source / "millefeuille", recursive=True)
        )
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }
    n.require(physical == pins)  # complete physical package, never a subset
    mixed.producer_check(pins, source)
    return {"source_root": str(source), "source_pins_sha256": expected}


def _handoff(previous, record_ref, prior, intent_ref):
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
    return handoff_intent_ref, handoff_ref


def _record(record, prior, intent_ref, selection_ref):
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


def _c219_ancestry(prior, original, root, config, intent_ref, selection_ref, roots):
    recovery = prior["bootstrap_recovery"]
    n.require(recovery["schema"] == boot.STAGE)
    previous = n.safe_path(prior["previous_attempt"])
    n.require(
        previous == original / "continuations" / "c21916234e4d43a4934186b488c3fd80"
    )
    boot._prefix(previous)  # exact unchanged no-recipe historical prefix
    guard_ref, record_ref = (
        recovery["interrupted_guard"],
        recovery["interrupted_record"],
    )
    n.require(Path(guard_ref["path"]) == previous / "retained-guard.json")
    n.require(Path(record_ref["path"]) == previous / mixed.RECORD)
    n.require(prior["retained_guard"] == guard_ref)
    guard, record = checked(guard_ref), checked(record_ref)
    n.require(set(guard) == GUARD_FIELDS)
    n.require(guard["schema"] == "millefeuille-retained-deny-snapshot/v1")
    older = checked(recovery["prior_native_plan"])
    n.require(record["diagnosis"] == recovery["prior_native_plan"])
    n.require(record["mixed_plan"] == older)
    n.require(older["schema"] == mixed.SCHEMA and older["state"] == mixed.STATE)
    n.require("bootstrap_recovery" not in older and "recipe_recovery" not in older)
    n.require("prospective_baseline" not in older)
    _record(record, older, intent_ref, selection_ref)
    n.require(older["intent"] == prior["intent"] == intent_ref)
    n.require(older["selection"] == prior["selection"] == selection_ref)
    n.require(
        older["result"] == prior["historical_result"] == recovery["historical_result"]
    )
    json_reference(older["result"])
    physical = _physical_source(
        recovery["failed_source"]["source_root"],
        record["execution_source_pins"],
        boot.FAILED_BOOTSTRAP_SOURCE,
    )
    n.require(physical == recovery["failed_source"])
    n.require(guard["rows"] == json_reference(selection_ref)["candidates"])
    n.require(
        guard["config"]
        == {
            **config,
            "held_output_dir": str(previous / "held"),
            "invocation_intent": intent_ref,
            "selection_ref": selection_ref,
        }
    )
    n.require(
        guard["roots"] == list(roots)
        and guard["stores"] == checked(older["retained_guard"])["stores"]
    )
    n.require(guard["continuation_record"] == ref(previous / mixed.RECORD))
    n.require(guard["events"] == str(previous / "events"))
    n.require(guard["reconciled_holds"] == older["holds"])
    adopted = {
        key: {**value, "active_continuation": str(previous)}
        for key, value in older["adopted"].items()
    }
    n.require(guard["reservation_continuations"] == adopted)
    history = [
        ref(root / entry["path"])
        for entry in older["output_census"]
        if entry["path"] != "PAUSE"
        and not any(
            (root / entry["path"]).is_relative_to(Path(value["paper"]))
            for value in adopted.values()
        )
    ]
    history += [ref(record["diagnosis"]["path"]), ref(previous / "original-PAUSE")]
    n.require(guard["continuation_history"] == history)
    for value in (*guard["pins"], *guard["continuation_history"], *older["holds"]):
        pin(value)
    for value in guard["dirs"]:
        pin_directory(value)
    handoff_intent, handoff = _handoff(previous, record_ref, older, intent_ref)
    n.require(
        handoff_intent == recovery["handoff_intent"]
        and handoff == recovery["handoff_completed"]
    )
    boot._prefix(previous)
    n.require(checked(guard_ref) == guard and checked(record_ref) == record)
    return {
        "guard": guard_ref,
        "record": record_ref,
        "handoff_intent": handoff_intent,
        "handoff_completed": handoff,
        "prior_native_plan": recovery["prior_native_plan"],
        "failed_source": physical,
    }


def _recipe(
    previous,
    digest,
    prior,
    record_ref,
    projection,
    rows,
    intent_ref,
    selection_ref,
    pdf_plan,
    candidates,
    *,
    expected_sha=INTERRUPTED_RECIPE,
    expected_producer_source,
):
    reference = {
        "path": str(previous / "native-stage-recipe.json"),
        "sha256": _digest(digest),
    }
    n.require(reference["sha256"] == expected_sha)
    recipe = checked(reference)
    # producer_source is the historical installed LOCATION bound by authentic067.
    # Its failed bytes are independently qualified at the frozen source root;
    # a later ordinary install must not relabel that historical location as c35.
    expected = {
        "schema": "millefeuille-parallel-native-recipe/v1",
        "scheduler": "parallel-eventual-taxonomy/v1",
        "original_intent": intent_ref,
        "selection": selection_ref,
        "admitted_keys": [
            row["item_key"]
            for row in rows
            if row["item_key"] not in (set(prior["passive_items"]) - candidates)
        ],
        "original_keys": json_reference(intent_ref)["keys"],
        "aggregate_concurrency": projection["concurrency"],
        "review_concurrency": projection["review_concurrency"],
        "batch_size": projection["batch_size"],
        "max_revision_rounds": projection["max_revision_rounds"],
        "producer_source": expected_producer_source,
        "execution_source_pins": prior["execution_source_pins"],
        "publication_policy": "only-frozen-final-exact-reviewed-candidate",
        "completed_membership": "science-preserved-final-only-reclassification",
        "current_invocation": record_ref,
        "pdf_readmission_plan": pdf_plan,
        "readmission_candidate_keys": checked(pdf_plan)["required_admission_keys"],
        "unknown_policy": "excluded-never-retry",
    }
    n.require(recipe == expected)
    return reference


def _fixed_recipe_ancestor(
    prior,
    original,
    root,
    config,
    projection,
    intent_ref,
    selection_ref,
    roots,
    args,
    spec,
):
    """Only the TWO source-fixed literal records below; NO ancestor recursion."""
    n.require(spec is C0EF_BOUNDARY or spec is THIRTEEN_BOUNDARY)
    recovery = prior[spec["recovery_key"]]
    n.require(recovery["schema"] == spec["schema"])
    previous = n.safe_path(prior["previous_attempt"])
    n.require(previous == original / "continuations" / spec["attempt"])
    _prefix(previous)
    guard_ref, record_ref = (
        recovery["interrupted_guard"],
        recovery["interrupted_record"],
    )
    n.require(
        Path(guard_ref["path"]) == previous / "retained-guard.json"
        and Path(record_ref["path"]) == previous / mixed.RECORD
    )
    n.require(
        guard_ref["sha256"] == spec["guard_sha256"]
        and record_ref["sha256"] == spec["record_sha256"]
    )
    n.require(prior["retained_guard"] == guard_ref)
    guard, record = checked(guard_ref), checked(record_ref)
    n.require(
        set(guard) == GUARD_FIELDS
        and guard["schema"] == "millefeuille-retained-deny-snapshot/v1"
    )
    prior_ref = recovery["prior_native_plan"]
    n.require(prior_ref["sha256"] == spec["prior_plan_sha256"])
    older = checked(prior_ref)
    n.require(record["diagnosis"] == prior_ref and record["mixed_plan"] == older)
    n.require(older["schema"] == mixed.SCHEMA and older["state"] == mixed.STATE)
    n.require(
        older["result"] is None
        and "prospective_baseline" not in older
        and all(key not in older for key in spec["forbidden"])
    )
    _record(record, older, intent_ref, selection_ref)
    n.require(
        older["intent"] == prior["intent"] == intent_ref
        and older["selection"] == prior["selection"] == selection_ref
    )
    n.require(older["historical_result"] == prior["historical_result"])
    physical = _physical_source(
        recovery["failed_source"]["source_root"],
        record["execution_source_pins"],
        spec["failed_source_sha256"],
    )
    n.require(physical == recovery["failed_source"])
    rows = json_reference(selection_ref)["candidates"]
    n.require(guard["rows"] == rows)
    n.require(
        guard["config"]
        == {
            **projection,
            "held_output_dir": str(previous / "held"),
            "invocation_intent": intent_ref,
            "selection_ref": selection_ref,
        }
    )
    n.require(
        guard["roots"] == list(roots)
        and guard["stores"] == checked(older["retained_guard"])["stores"]
    )
    n.require(
        guard["continuation_record"] == ref(previous / mixed.RECORD)
        and guard["events"] == str(previous / "events")
    )
    n.require(guard["reconciled_holds"] == older["holds"])
    adopted = {
        key: {**value, "active_continuation": str(previous)}
        for key, value in older["adopted"].items()
    }
    n.require(guard["reservation_continuations"] == adopted)
    history = [
        ref(root / entry["path"])
        for entry in older["output_census"]
        if entry["path"] != "PAUSE"
        and not any(
            (root / entry["path"]).is_relative_to(Path(value["paper"]))
            for value in adopted.values()
        )
    ]
    history += [ref(prior_ref["path"]), ref(previous / "original-PAUSE")]
    n.require(guard["continuation_history"] == history)
    for value in (*guard["pins"], *guard["continuation_history"], *older["holds"]):
        pin(value)
    for value in guard["dirs"]:
        pin_directory(value)
    hi, hc = _handoff(previous, record_ref, older, intent_ref)
    n.require(hi == recovery["handoff_intent"] and hc == recovery["handoff_completed"])
    n.require(
        hi["sha256"] == spec["handoff_intent_sha256"]
        and hc["sha256"] == spec["handoff_completed_sha256"]
    )
    from millefeuille.domain.ordinary_batch import native_pdf_inputs

    pdf, candidates = native_pdf_inputs(
        args, intent_ref, selection_ref, older["passive_items"]
    )
    recipe = _recipe(
        previous,
        spec["recipe_sha256"],
        older,
        record_ref,
        projection,
        rows,
        intent_ref,
        selection_ref,
        pdf,
        candidates,
        expected_sha=spec["recipe_sha256"],
        expected_producer_source=older["execution_source_root"],
    )
    n.require(recipe == recovery["recipe"])
    _prefix(previous)
    n.require(checked(guard_ref) == guard and checked(record_ref) == record)
    return older, {
        "guard": guard_ref,
        "record": record_ref,
        "handoff_intent": hi,
        "handoff_completed": hc,
        "recipe": recipe,
        "prior_native_plan": prior_ref,
        "failed_source": physical,
    }


def _c0ef_ancestry(
    prior, original, root, config, projection, intent_ref, selection_ref, roots, args
):
    older, own = _fixed_recipe_ancestor(
        prior,
        original,
        root,
        config,
        projection,
        intent_ref,
        selection_ref,
        roots,
        args,
        C0EF_BOUNDARY,
    )
    c219 = _c219_ancestry(
        older, original, root, config, intent_ref, selection_ref, roots
    )
    n.require(c219 == prior["recipe_recovery"]["authenticated_ancestry"])
    return {"c0ef": own, "c219": c219}


def _13e6_ancestry(
    prior, original, root, config, projection, intent_ref, selection_ref, roots, args
):
    older, own = _fixed_recipe_ancestor(
        prior,
        original,
        root,
        config,
        projection,
        intent_ref,
        selection_ref,
        roots,
        args,
        THIRTEEN_BOUNDARY,
    )
    lower = _c0ef_ancestry(
        older,
        original,
        root,
        config,
        projection,
        intent_ref,
        selection_ref,
        roots,
        args,
    )
    n.require(lower == prior["first_binding_recovery"]["authenticated_ancestry"])
    return {"13e6": own, **lower}


def observe(args, library, roots):
    """Must be called by the REAL ordinary CLI under its kernel root lock."""
    from millefeuille.domain.ordinary_batch import (
        operator_config,
        runtime_config,
        selection_bounds,
        native_pdf_inputs,
    )
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.tag_selection import _validate_frozen_selection
    from millefeuille.domain.pipeline_guards import marker_identity, check_pause

    n.require(getattr(args, "resume_recipe_before_metadata", None) is True)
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
    n.require(previous != original and previous.name == CURRENT_ATTEMPT)
    _prefix(previous)
    guard_ref = {
        "path": str(previous / "retained-guard.json"),
        "sha256": _digest(getattr(args, "resume_recipe_guard_sha256", None)),
    }
    record_ref = {
        "path": str(previous / mixed.RECORD),
        "sha256": _digest(getattr(args, "resume_recipe_record_sha256", None)),
    }
    n.require(
        guard_ref["sha256"] == INTERRUPTED_GUARD
        and record_ref["sha256"] == INTERRUPTED_RECORD
    )
    guard, record = checked(guard_ref), checked(record_ref)
    n.require(set(guard) == GUARD_FIELDS)
    n.require(guard["schema"] == "millefeuille-retained-deny-snapshot/v1")
    n.require(record["schema"] == "millefeuille-native-mixed-wave-continuation/v1")
    n.require(record["outcome"] == mixed.STATE)
    n.require(getattr(args, "resume_producer_source", None) is not None)
    n.require(getattr(args, "resume_recipe_source", None) is not None)
    failed_source = _physical_source(
        args.resume_recipe_source, record["execution_source_pins"], FAILED_RECIPE_SOURCE
    )
    prior = record["mixed_plan"]
    n.require(prior["schema"] == mixed.SCHEMA and prior["state"] == mixed.STATE)
    n.require("prospective_baseline" not in prior)
    n.require(
        "producer_guard_recovery" not in prior
        and prior["first_binding_recovery"]["schema"]
        == "millefeuille-native-handoff-first-binding-before-metadata/v1"
    )  # FIXED finite ancestry
    n.require(record["diagnosis"]["sha256"] == PRIOR_PLAN and prior["result"] is None)
    n.require(prior["execution_source_pins_sha256"] == FAILED_RECIPE_SOURCE)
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
            **projection,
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
    handoff_intent_ref, handoff_ref = _handoff(previous, record_ref, prior, intent_ref)
    n.require(
        handoff_intent_ref["sha256"] == INTERRUPTED_HANDOFF_INTENT
        and handoff_ref["sha256"] == INTERRUPTED_HANDOFF
    )
    ancestry = _13e6_ancestry(
        prior,
        original,
        root,
        config,
        projection,
        intent_ref,
        selection_ref,
        roots,
        args,
    )
    # The old expiry/drained facts are historical only. Actual current root
    # ownership and the source-qualified EXACT recipe-only boundary are required.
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
    n.require(pdf_plan == prior["bootstrap_recovery"]["pdf_readmission_plan"])
    recipe_ref = _recipe(
        previous,
        getattr(args, "resume_recipe_sha256", None),
        prior,
        record_ref,
        projection,
        rows,
        intent_ref,
        selection_ref,
        pdf_plan,
        candidates,
        expected_producer_source=prior["producer_source"],
    )
    from millefeuille.cli.deferred_batch import coordinator_membership

    preserved, membership = coordinator_membership(
        {**projection, "invocation_intent": intent_ref, "selection_ref": selection_ref},
        rows,
        prior["passive_items"],
        prior["checkpoints"],
        pdf_readmission_plan=pdf_plan,
    )
    n.require(set(membership["candidate_keys"]) == candidates)
    n.require(
        len(preserved) == 5
        and all(item.get("outcome") == "UNKNOWN" for item in preserved.values())
    )
    from millefeuille.domain.parallel_stage_receipts import historical_binding_preflight

    binding_sources = historical_binding_preflight(
        rows, prior["checkpoints"], args.resume_producer_source
    )
    n.require(len(binding_sources) == 7)
    n.require(
        sum(
            value["kind"] == "authenticated-completed-retirement-chain"
            for value in binding_sources.values()
        )
        == 6
    )
    n.require(
        sum(
            value["kind"] == "explicit-frozen-science-producer"
            for value in binding_sources.values()
        )
        == 1
    )
    # The actual full current guard tuple was independently observed at this
    # exact failure; do NOT ref()/repin any consumed historical baseline here.
    from millefeuille.domain.parallel_stage_receipts import producer_input_preflight
    from millefeuille.domain.ordinary_batch import adopted_custody

    custody, entered = adopted_custody(adopted)
    custody.enable_parallel()  # stable-snapshot reads only, not an effect capability
    n.require(
        {k: protected_value("CURRENT_GUARD_CUSTODY")[k] for k in ("path", "sha256")}
        == guard_ref
    )
    producer_guard, producer_wire = producer_input_preflight(
        protected_value("CURRENT_GUARD_CUSTODY"),
        custody,
        entered,
        recipe_ref,
        args.resume_recipe_source,
        record["execution_source_pins"],
    )
    n.require(producer_guard == guard and producer_wire == guard_ref)
    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    _prefix(previous)
    n.require(checked(guard_ref) == guard and checked(record_ref) == record)
    report = copy.deepcopy(prior)
    report.update(
        previous_attempt=str(previous),
        result=None,
        historical_result=prior["historical_result"],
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
    report["producer_input_preflight"] = {
        "guard_wire": producer_wire,
        "guard_custody": copy.deepcopy(protected_value("CURRENT_GUARD_CUSTODY")),
        "recipe": recipe_ref,
        "current_invocation": checked(recipe_ref)["current_invocation"],
        "execution_source_root": str(n.safe_path(args.resume_recipe_source)),
        "execution_source_pins_sha256": n.digest(record["execution_source_pins"]),
        "entered_keys": sorted(entered),
        "opaque_producer_minted": False,
        "contract": (
            "same exact live producer_input_preflight; actual kernel ro"
            "ot/custody/wire/recipe membership"
        ),
    }
    report["binding_source_preflight"] = binding_sources
    report["coordinator_membership"] = membership
    report["producer_guard_recovery"] = {
        "schema": STAGE,
        "interrupted_guard": guard_ref,
        "interrupted_record": record_ref,
        "handoff_intent": handoff_intent_ref,
        "handoff_completed": handoff_ref,
        "failed_source": failed_source,
        "prior_native_plan": record["diagnosis"],
        "historical_result": prior["historical_result"],
        "exact_prefix": sorted(NAMES),
        "recipe": recipe_ref,
        "authenticated_ancestry": ancestry,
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
            "exact-7e70-guard-shape/no-producer-mint/no-events-held-met"
            "adata-claims-stages-provider"
        ),
        "journal_resume": (
            "ordinary_mixed_resume.reconcile -> ordinary_continue.begin; new child only"
        ),
        "old_guard_result_baseline": (
            "immutable; no new result, repin, adoption or consumed-baseline renewal"
        ),
    }
    return report
