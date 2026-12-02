"""Owned drained NEW-campaign checkpoints and same-command cold continuation.

A checkpoint is provenance, never a worker capability. Cold restoration requires
the current native root owner, unchanged physical source, both original/current
campaign owners, exact closed-world files, native metadata seals and custody.
No serialized plan, new selection, paid replay or assistant continue decision.
"""

from __future__ import annotations

import copy
from pathlib import Path
import re

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.postrun_reuse import _ref

SCHEMA = "millefeuille-native-campaign-checkpoint/v1"
COMMIT = "millefeuille-native-campaign-checkpoint-commit/v1"
_FIELDS = (
    "initializing",
    "failed",
    "retired",
    "frozen",
    "taxonomy",
    "retirements",
    "retirement_intents",
    "producers",
    "metadata_pending",
    "metadata_committed",
    "inert_metadata",
    "metadata_used",
    "completed_anchors",
    "readmissions",
    "admission_bootstraps",
)
_SETS = {"initializing", "failed", "retired", "frozen", "metadata_used"}
_COLD = {}


def _path(guard, sequence, seal=False):
    return Path(n.load(guard["path"])["events"]) / (
        "campaign-checkpoint-"
        + str(sequence).zfill(6)
        + (".commit" if seal else "")
        + ".json"
    )


def _inventory(root):
    from millefeuille.domain.ordinary_mixed_resume import inventory

    files, dirs = inventory(root)
    # Directory membership is closed below. Native checkpoint append changes
    # directory times, not file custody; never recapture a file after drift.
    directory_ids = dirs
    return files, directory_ids


def _state(custody):
    with custody.lock:
        n.require(custody.parallel and not custody.metadata_pending)
        return {
            "items": copy.deepcopy(dict(custody)),
            **{
                name: sorted(getattr(custody, name))
                if name in _SETS
                else copy.deepcopy(getattr(custody, name))
                for name in _FIELDS
            },
        }


def _restore(value):
    from millefeuille.domain.ordinary_retained import Custody

    n.require(set(value) == {"items", *_FIELDS})
    custody = Custody()
    custody.update(copy.deepcopy(value["items"]))
    for name in _FIELDS:
        setattr(
            custody,
            name,
            set(value[name]) if name in _SETS else copy.deepcopy(value[name]),
        )
    n.require(not custody.initializing and not custody.metadata_pending)
    n.require(not custody.failed)  # Failed integrity cannot be converted to resume.
    custody.enable_parallel()
    return custody


def emit(factory, epochs):
    """Fixed literal producer, called only after its shared executor has drained."""
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.ordinary_retained import ref
    from millefeuille.domain.pipeline_receipts import save

    producer = factory.producer
    if producer.value["config"].get("selection_mode") != "explicit-scope":
        return None
    j._live_producer(producer)
    with j._PRODUCER_LOCK:
        n.require(not any(c["producer"] is producer for c in j._CLAIMS.values()))
    n.require(epochs.workers == 0)
    # Do not seal an unclosed mutation or compromised custody as accepted state.
    state = _state(producer.custody)
    n.require(not state["failed"] and not state["initializing"])
    events = Path(producer.value["events"])
    tips = sorted(events.glob("campaign-checkpoint-*.commit.json"))
    sequence = len(tips)
    n.require(
        [p.name for p in tips]
        == [_path(producer.guard, i, True).name for i in range(sequence)]
    )
    files, directories = _inventory(Path(producer.value["config"]["output_dir"]))
    value = {
        "schema": SCHEMA,
        "sequence": sequence,
        "previous": None if not tips else _ref(tips[-1]),
        "guard": producer.guard,
        "guard_custody": producer.guard_custody,
        "recipe": producer.recipe,
        "actor": producer.actor,
        "intent": producer.value["config"]["invocation_intent"],
        "selection": producer.value["config"]["selection_ref"],
        "source_pins": j.checked(producer.recipe)["execution_source_pins"],
        "custody": state,
        "entered": sorted(producer.entered),
        "coordinator": factory.cold_state(),
        "credential_epoch": epochs.reference,
        "files": files,
        "directories": directories,
        "workers": 0,
        "effect_claims": 0,
        "execution_authority": False,
        "unknown_effects_replayed": False,
    }
    key = j.checked(producer.recipe)["admitted_keys"][0]
    path = _path(producer.guard, sequence)
    with j._metadata_transaction(producer, "claim", key, {path: value}) as authority:
        save(path, value)
    seal = {
        "schema": COMMIT,
        "checkpoint": _ref(path),
        "sequence": sequence,
        "previous": value["previous"],
        "actor": producer.actor,
        "native_commit": j.native_metadata_commit_receipt(authority),
    }
    sealpath = _path(producer.guard, sequence, True)
    with j._metadata_transaction(producer, "claim", key, {sealpath: seal}):
        save(sealpath, seal)
    # The immutable checkpoint precedes these two metadata writes. Their native
    # exact custody must be independently included when reconstructing state.
    return {
        "seal": _ref(sealpath),
        "checkpoint_custody": ref(path),
        "seal_custody": ref(sealpath),
    }


def payload_path(producer, kind, key, path, payload):
    """Only the literal native checkpoint producer's finite path grammar."""
    from millefeuille.domain import parallel_stage_receipts as j

    n.require(kind == "claim" and key in j.checked(producer.recipe)["admitted_keys"])
    n.require(type(payload["sequence"]) is int and payload["sequence"] >= 0)
    if payload["schema"] == SCHEMA:
        n.require(payload["guard"] == producer.guard)
        n.require(payload["recipe"] == producer.recipe)
        n.require(payload["actor"] == producer.actor)
        n.require(payload["workers"] == payload["effect_claims"] == 0)
        target = _path(producer.guard, payload["sequence"])
    else:
        value = j.checked(payload["checkpoint"])
        verify_seal(payload, value)
        n.require(
            value["guard"] == producer.guard and payload["actor"] == producer.actor
        )
        target = _path(producer.guard, payload["sequence"], True)
    n.require(Path(path) == target)


def verify_seal(seal, value):
    from millefeuille.domain import parallel_stage_receipts as j

    n.require(value["schema"] == SCHEMA and seal["schema"] == COMMIT)
    n.require(seal["checkpoint"] == _ref(_path(value["guard"], value["sequence"])))
    n.require(seal["sequence"] == value["sequence"])
    n.require(seal["previous"] == value["previous"] and seal["actor"] == value["actor"])
    receipt = seal["native_commit"]
    n.require(receipt["schema"] == "millefeuille-native-metadata-commit/v1")
    facts = receipt["facts"]
    n.require(facts["schema"] == "millefeuille-native-metadata-transaction/v1")
    n.require(
        facts["producer_authenticated"] is True and facts["metadata_only"] is True
    )
    n.require(facts["allowed_roles"] == [] and facts["kind"] == "claim")
    n.require(re.fullmatch("[0-9a-f]{64}", facts["transaction_id"]) is not None)
    n.require(receipt["actor"] == value["actor"])
    n.require(receipt["subject"] == {"stage_root": facts["stage_root"]})
    for name, expected in (
        ("guard", value["guard"]),
        ("recipe_ref", value["recipe"]),
        ("intent", value["intent"]),
        ("selection", value["selection"]),
        ("source_pins", value["source_pins"]),
    ):
        n.require(facts[name] == expected)
    recipe = j.checked(value["recipe"])
    n.require(facts["current_invocation"] == recipe["current_invocation"])
    n.require(facts["item_key"] in recipe["admitted_keys"])
    path = seal["checkpoint"]["path"]
    n.require(facts["new_paths"] == [{"path": path, "kind": "json"}])
    n.require(
        receipt["outputs"]
        == [{"path": path, "kind": "json", "sha256": seal["checkpoint"]["sha256"]}]
    )
    n.require(receipt["records_sha256"] == n.digest({path: value}))
    n.require(value["workers"] == value["effect_claims"] == 0)
    n.require(
        value["execution_authority"] is False and not value["unknown_effects_replayed"]
    )
    return value


def locate(root, *, root_owner_fd):
    """Same supported argv resumes its sole owned campaign, never fresh-replays.

    Discovery selects no scientific checkpoint. observe() still authenticates
    the native drained tip, every custody/source pin and the departed actor.
    Ambiguous/orphan/foreign namespaces fail before any paper/provider action.
    """
    import os

    from millefeuille.domain.ordinary_batch import native_root_lock_identity

    root = n.safe_path(root)
    native_root_lock_identity(root_owner_fd, root)
    namespace = root / "ordinary-invocations"
    if not os.path.lexists(namespace):
        return None
    n.require(namespace.is_dir() and not namespace.is_symlink())
    with os.scandir(namespace) as entries:
        candidates = []
        for entry in entries:
            n.require(len(candidates) < 128)
            n.require(entry.is_dir(follow_symlinks=False))
            candidates.append(Path(entry.path))
    n.require(len(candidates) <= 1)
    if not candidates:
        return None
    invocation = candidates[0]
    n.require(re.fullmatch("[0-9a-f]{32}", invocation.name) is not None)
    intent = n.load(invocation / "intent.json")
    n.require(intent.get("selection_mode") == "explicit-scope")
    n.require(intent["output_dir"] == str(root))
    return invocation


def observe(invocation, *, root_owner_fd):
    """Cold authenticated read. No credentials, PAUSE release or producer mint."""
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_batch import native_root_lock_identity
    from millefeuille.domain.ordinary_retained import pin, ref, validate

    invocation = n.safe_path(invocation)
    guard = _ref(invocation / "retained-guard.json")
    g = j.checked(guard)
    root = Path(g["config"]["output_dir"])
    native_root_lock_identity(root_owner_fd, root)
    n.require(invocation.parent == root / "ordinary-invocations")
    n.require(g["config"].get("selection_mode") == "explicit-scope")
    tips = sorted((invocation / "events").glob("campaign-checkpoint-*.commit.json"))
    if not tips:
        raise n.WritebackError(
            "No drained native checkpoint; reconcile effects, never fresh replay"
        )
    previous = None
    for i, path in enumerate(tips):
        n.require(path == _path(guard, i, True))
        seal = j.checked(_ref(path))
        value = verify_seal(seal, j.checked(seal["checkpoint"]))
        n.require(value["previous"] == previous and value["guard"] == guard)
        previous = _ref(path)
    from millefeuille.domain.ordinary_stopped_terminal import _actor_gone

    _actor_gone(value["actor"])
    n.require(value["source_pins"] == source_pins())
    n.require(value["recipe"] == _ref(invocation / "native-stage-recipe.json"))
    j.guard_reference_contract(value["guard_custody"])
    j.metadata_reference_contract(guard, g, value["recipe"])
    actual, dirs = _inventory(root)
    extra = {seal["checkpoint"]["path"], str(tips[-1])}
    result = invocation / "result.json"
    if result.exists() and str(result) not in value["files"]:
        report = j.checked(_ref(result))
        n.require(
            report["intent"] == value["intent"]
            and report["selection"] == value["selection"]
        )
        n.require(
            {r["item_key"] for r in report["items"]}
            == set(j.checked(value["intent"])["keys"])
        )
        extra.add(str(result))
    n.require(set(actual) == set(value["files"]) | extra)
    n.require(dirs == value["directories"])
    for p, expected in value["files"].items():
        pin(expected)
        n.require(actual[p] == expected)
    custody = _restore(value["custody"])
    key = j.checked(value["recipe"])["admitted_keys"][0]
    custody.metadata_committed.setdefault(key, {}).update({p: ref(p) for p in extra})
    entered = set(value["entered"])
    n.require(entered <= set(j.checked(value["recipe"])["admitted_keys"]))
    identity = n.digest(g)
    n.require(identity not in _COLD)
    stops = [
        p
        for p in value["files"]
        if Path(p).parent == root
        and Path(p).name.startswith(("HELD-", "FINAL-HELD-", "UNRESOLVED-"))
    ]
    _COLD[identity] = (root_owner_fd, root, [value["files"][p] for p in stops])
    try:
        validate(g, custody, entered=entered)
    finally:
        _COLD.pop(identity, None)
    from millefeuille.domain.native_credential_epochs import verify_epoch_inventory

    verify_epoch_inventory(
        actual,
        recipe=value["recipe"],
        guard=guard,
        intent=value["intent"],
        selection=value["selection"],
        tip=value["credential_epoch"],
        expected_actor=value["actor"],
    )
    return {
        "value": value,
        "seal": previous,
        "custody": custody,
        "entered": entered,
        "guard": g,
        "guard_ref": value["guard_custody"],
        "invocation": invocation,
    }


def restore_campaign(cold, campaign):
    from millefeuille.domain import native_full_scope_campaign as c
    from millefeuille.domain.ordinary_held_boundary import verify_held_boundary_adoption
    from millefeuille.domain.parallel_stage_receipts import checked

    original = checked(_ref(cold["invocation"] / "prior-provenance.json"))
    campaign.intent_ref = cold["value"]["intent"]
    campaign.selection_ref = cold["value"]["selection"]
    campaign.adoption = original["held_adoption"]
    campaign.consumed = True
    n.require(campaign.prior_payload() == original)
    if campaign.adoption is not None:
        verify_held_boundary_adoption(
            campaign.adoption,
            campaign.observation,
            successor_intent=campaign.intent_ref,
            successor_selection=campaign.selection_ref,
            successor_root_owner_fd=campaign.successor_owner_fd,
        )
    campaign.revalidate()
    n.require(campaign.intent_ref["path"] not in c._CAMPAIGNS)
    c._CAMPAIGNS[campaign.intent_ref["path"]] = campaign


def begin(cold, campaign):
    """Archive only a verified successor stop, never a predecessor/user stop."""
    import os

    from millefeuille.domain.ordinary_batch import native_root_lock_identity
    from millefeuille.domain.ordinary_retained import pin, ref
    from millefeuille.domain.pipeline_guards import check_pause
    from millefeuille.domain.pipeline_resources import check

    value, guard = cold["value"], cold["guard"]
    config = guard["config"]
    root, events = Path(config["output_dir"]), Path(guard["events"])
    native_root_lock_identity(campaign.successor_owner_fd, root)
    campaign.revalidate()
    check(root, config["taxonomy_store"], config["concurrency"], 1, ignore_pause=True)
    # A consumed stage with no authenticated returned descriptor is UNKNOWN.
    # Retain its stop and require actual reconciliation, never invoke it again.
    for path in events.glob("*-stage-*-start.json"):
        end = path.with_name(path.name.replace("-start.json", "-end.json"))
        if not end.exists():
            raise n.WritebackError("Unclosed native stage: " + path.name)
        ended = n.load(end)
        if ended.get("exception_class") is not None:
            output = ended.get("output") or {}
            if output.get("stage_callback_entered") is not False:
                raise n.WritebackError("Unknown native stage preserved: " + path.name)
    shared = Path(config["shared_stop"])
    if shared != root / "PAUSE":
        check_pause(shared)
    paths = [
        root / "PAUSE",
        *(root / ("HELD-" + key + ".json") for key in value["entered"]),
    ]
    key = n.load(value["recipe"]["path"])["admitted_keys"][0]
    for path in paths:
        if not path.exists():
            continue
        n.require(str(path) in value["files"])
        pin(value["files"][str(path)])
        target = events / (
            "cold-resume-" + str(value["sequence"] + 1).zfill(6) + "-" + path.name
        )
        n.require(not target.exists() and not target.is_symlink())
        os.rename(path, target)
        n.require(n.sha(n.read_bytes(target)) == value["files"][str(path)]["sha256"])
        cold["custody"].metadata_committed.setdefault(key, {})[str(target)] = ref(
            target
        )
    from millefeuille.domain.clean_writeback import sync_directory

    sync_directory(events)
    sync_directory(root)
    check_pause(root / "PAUSE")
    _COLD.pop(n.digest(guard), None)
    campaign.revalidate()


def reconciled_stops(guard):
    """Only a live owner-qualified cold read can recognize its SEALED stops.

    This denial-only interval permits read validation before exact archival;
    it grants no worker/effect capability and never applies to the original85.
    """
    if guard["config"].get("selection_mode") != "explicit-scope":
        return ()
    context = _COLD.get(n.digest(guard))
    if context is None:
        return ()
    from millefeuille.domain.ordinary_batch import native_root_lock_identity
    from millefeuille.domain.ordinary_retained import pin

    fd, root, refs = context
    native_root_lock_identity(fd, root)
    for reference in refs:
        pin(reference)
    return tuple(refs)
