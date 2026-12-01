"""Readonly native wire/full-custody boundary; never an authority mint.

Old pins come only from the authenticated guard or actual invocation Custody.
New epoch outputs retain their actual full-custody birth references.
"""

import copy
import inspect
from pathlib import Path

from millefeuille.domain import standalone_writeback as n

_FULL = frozenset({"path", "sha256", "dev", "ino", "custody"})


def pinned_wire(reference):
    """Strict full pin FIRST; canonical native pair projection SECOND."""
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.parallel_stage_receipts import guard_wire_reference

    wire = guard_wire_reference(reference)
    pin(reference)
    return wire


def retained_full(wire, guard, custody=None, *, key=None):
    """Select an existing authenticated pin; never stat/adopt an old path."""
    from millefeuille.domain.ordinary_retained import Custody
    from millefeuille.domain.parallel_stage_receipts import checked

    n.require(type(wire) is dict and set(wire) == {"path", "sha256"})
    n.require(
        type(guard) is dict
        and guard["schema"] == "millefeuille-retained-deny-snapshot/v1"
    )
    candidates = list(guard["pins"]) + list(guard.get("continuation_history", []))

    def matches(record):
        return (
            type(record) is dict
            and set(record) == _FULL
            and {field: record[field] for field in ("path", "sha256")} == wire
        )

    if custody is not None:
        n.require(type(custody) is Custody)
    if custody is not None and not any(matches(record) for record in candidates):
        with custody.lock:
            n.require(not custody.failed)
            for item in tuple(custody) if key is None else (key,):
                n.require(
                    item not in custody.metadata_pending
                    and item not in custody.initializing
                )
                candidates.extend(copy.deepcopy(list(custody.get(item, {}).values())))
                candidates.extend(
                    copy.deepcopy(
                        list(custody.metadata_committed.get(item, {}).values())
                    )
                )
    found = [record for record in candidates if matches(record)]
    n.require(found and all(record == found[0] for record in found))
    result = copy.deepcopy(found[0])
    n.require(pinned_wire(result) == wire)
    checked(wire)
    return result


def api_preflight():
    """Inspect the actual live APIs, without fabricating an owner/capability."""
    from millefeuille.credentials import _borrow_worker_credentials
    from millefeuille.domain import final_classification as c
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.parallel_native_stages import (
        NativeStageDriver,
        NativeTransports,
    )

    cap = inspect.signature(_borrow_worker_credentials).parameters.get(
        "item_capability"
    )
    n.require(cap is not None and cap.kind is inspect.Parameter.KEYWORD_ONLY)
    n.require("capability" in inspect.signature(require_current).parameters)
    for function in (c.epoch_snapshot, c.epoch_final_snapshot):
        n.require("guard_ref" in inspect.signature(function).parameters)
    n.require(inspect.iscoroutinefunction(NativeTransports.decision))
    n.require(inspect.iscoroutinefunction(NativeTransports.category))
    n.require("borrow" in inspect.signature(NativeStageDriver).parameters)
    return {
        "schema": "millefeuille-native-epoch-api-preflight/v1",
        "capability_keyword": "item_capability",
        "epoch_guard": "existing-full-custody",
        "actual_transports_async": True,
        "authority_minted": False,
    }


def preflight_epoch_contracts(guard_custody_reference, custody, recipe_reference):
    """Real readonly paths; same helper before handoff and in live coordinator.

    Future intake reservations and actual epoch birth remain runtime obligations.
    A serialized report can neither reconstruct Custody nor grant authority.
    """
    from millefeuille.domain.ordinary_retained import Custody
    from millefeuille.domain.parallel_stage_receipts import (
        checked,
        guard_reference_contract,
        metadata_reference_contract,
    )

    n.require(type(custody) is Custody)
    guard_wire, guard = guard_reference_contract(guard_custody_reference)
    recipe = metadata_reference_contract(guard_wire, guard, recipe_reference)
    intent = retained_full(recipe["original_intent"], guard, custody)
    selection = retained_full(recipe["selection"], guard, custody)
    n.require(checked(pinned_wire(intent))["selection"] == pinned_wire(selection))
    reservations = {}
    with custody.lock:
        available = tuple(custody)
    rows = {row["item_key"] for row in guard["rows"]}
    for key in available:
        n.require(key in rows)
        path = str(
            Path(guard["config"]["output_dir"])
            / ("user-" + guard["config"]["library_id"] + "-" + key)
            / "reservation.json"
        )
        with custody.lock:
            record = copy.deepcopy(custody[key].get(path))
        if record is None:
            # Passive pre-provider refusals may have no reservation at all.
            # No existence adoption: report only references actually retained.
            continue
        reference = retained_full(pinned_wire(record), guard, custody, key=key)
        reservation = checked(pinned_wire(reference))
        n.require(
            reservation["item_key"] == key
            and str(reservation["library_id"]) == guard["config"]["library_id"]
        )
        reservations[key] = reference
    return {
        "schema": "millefeuille-native-epoch-input-preflight/v1",
        "guard": copy.deepcopy(guard_custody_reference),
        "intent": intent,
        "selection": selection,
        "available_reservations": reservations,
        "api": api_preflight(),
        "execution_authority": False,
        "future_epoch_birth_verified": False,
    }


def epoch_binding_document(reference, binding):
    """Full epoch reader plus exact unchanged native outer-item ancestry."""
    from millefeuille.domain.final_classification import _epoch_document

    epoch = _epoch_document(reference)
    n.require(pinned_wire(epoch["invocation_ref"]) == binding["original_intent"])
    n.require(pinned_wire(epoch["selection_ref"]) == binding["selection"])
    n.require(epoch["source_pins"] == binding["execution_source_pins"])
    members = [m for m in epoch["members"] if m["item_key"] == binding["item_key"]]
    n.require(
        len(members) == 1 and members[0]["science_ref"] == binding["science_receipt"]
    )
    n.require(
        pinned_wire(members[0]["provider_reservation_ref"]) == binding["reservation"]
    )
    return epoch
