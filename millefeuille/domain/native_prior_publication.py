"""Positive current-outcome reconciliation of genuinely accepted prior science.

No scientific receipt is minted, no provider/Decision request is sent, and no
note/tag/PDF is changed. Historical acceptance and current outcome are distinct
from a NEW campaign epoch. A changed outcome is held, never paid-replayed.
"""

from pathlib import Path

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.postrun_reuse import _ref


def _book(campaign, accepted, key):
    from millefeuille.domain.clean_retention import verify_witness
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.parallel_stage_receipts import checked

    facts = campaign.prior["terminal_recovery"]["facts"]
    baseline_ref = facts["original_baseline_full"]
    pin(baseline_ref)
    baseline = checked({k: baseline_ref[k] for k in ("path", "sha256")})
    reader = baseline["book_reader"]
    n.require(
        reader["schema"] == "millefeuille-qualified-standalone-publication-reader/v1"
    )
    terminal = checked(reader["completion"])
    n.require(accepted["nativeTerminalSha256"] == reader["completion"]["sha256"])
    n.require(
        terminal["item_key"] == key
        and terminal["library_id"] == campaign.scope["input"]["library_id"]
    )
    run = n.safe_path(terminal["run_dir"])
    witness = checked(reader["witness"])["successor_witness"]
    verify_witness(run, witness, completed_reader_pins=reader)
    chain = witness["chain"]
    n.require(chain["admissions_verified"] and chain["fresh_independent_readback"])
    n.require(
        chain["execution_authority"] is False
        and chain["note_key"] == accepted["noteKey"]
    )
    for path, digest in chain["refs"].items():
        n.require(_ref(path)["sha256"] == digest)
    return run, chain


def qualify(campaign, key, roots):
    """Validate genuine local success and its current catalog meaning, readonly."""
    from millefeuille.domain.clean_final import directory, prepare, verify
    from millefeuille.domain.clean_taxonomy import current
    from millefeuille.domain.parallel_stage_receipts import checked

    values = [(r, checked(r)) for r in campaign.refs]
    matches = [(r, v) for r, v in values if v.get("itemKey", v.get("parentKey")) == key]
    n.require(len(matches) == 1)
    accepted_ref, accepted = matches[0]
    if accepted.get("state") == "BOOK_FULL_CYCLE_INDEPENDENT_LIVE_READBACK_PASS":
        run, chain = _book(campaign, accepted, key)
    else:
        from millefeuille.domain.deferred_final import publication_chain

        n.require(
            accepted["status"]
            == "REAL_SINGLE_ITEM_NORMAL_CLI_ACCEPTED_WITH_INDEPENDENT_REMOTE_READBACK"
        )
        papers = [
            Path(root) / ("user-" + campaign.scope["input"]["library_id"] + "-" + key)
            for root in roots
        ]
        papers = [p for p in papers if p.exists()]
        n.require(len(papers) == 1)
        runs = list((papers[0] / "runs").iterdir())
        n.require(len(runs) == 1)
        run = runs[0]
        chain = publication_chain(
            run,
            n.load(papers[0] / "reservation.json"),
            max_revision_rounds=1,
            require_admissions=True,
        )
        n.require(chain["note_key"] == accepted["noteKey"])
    revision = chain["revision"]
    context = prepare(run, campaign.original_args.taxonomy_store, revision=revision)
    final = verify(context)
    registry = current(campaign.original_args.taxonomy_store)
    locked = n.load(directory(run, revision) / "taxonomy-lock.json")[
        "registry_snapshot"
    ]
    chosen = next(e for e in locked["entries"] if e["entry_id"] == final["chosen_id"])
    n.require(
        [e for e in registry["entries"] if e["entry_id"] == final["chosen_id"]]
        == [chosen]
    )
    note = n.load(run.parent.parent / "standalone-writeback-NOTE-result.json")["note"]
    from millefeuille.domain.scientific_revision import note_directory

    dest = note_directory(run, revision)
    publication = n.load(dest / "PUBLICATION.json")
    n.require(publication["note_key"] == chain["note_key"] == note["key"])
    fresh = n.load(dest / "FRESH-WRITEBACK.json")
    tag_intent = n.load(directory(run, revision) / "writeback/intent.json")
    return {
        "schema": "millefeuille-validated-historical-publication/v1",
        "item_key": key,
        "run_dir": str(run),
        "accepted": accepted_ref,
        "note_key": note["key"],
        "note": note,
        "historical_snapshot": fresh,
        "taxonomy_tags": tag_intent["tags"],
        "current_definition": chosen,
        "historical_chain": chain,
        "historical_success_validated": True,
        "current_final_epoch_complete": False,
        "execution_authority": False,
    }


async def reconcile(campaign, directory, roots, *, admit, sequence):
    """Independent current GETs only, inside the supported product command."""
    from millefeuille.domain.clean_writeback import fresh_snapshot, validate
    from millefeuille.domain.pipeline_receipts import save

    directory = Path(directory)
    results = {}
    for key, disposition in campaign.dispositions.items():
        if disposition["kind"] != "prior-publication-needs-native-readback":
            continue
        try:
            admit()
            historical = qualify(campaign, key, roots)
            actual = await fresh_snapshot(
                key, campaign.scope["input"]["library_id"], "user"
            )
            validate(
                historical["historical_snapshot"],
                actual,
                historical["taxonomy_tags"],
                key,
                campaign.scope["input"]["library_id"],
                "user",
            )
            notes = [
                c for c in actual["children"] if c["key"] == historical["note_key"]
            ]
            n.require(
                len(notes) == 1 and notes[0]["data"] == historical["note"]["data"]
            )
            admit()
            path = directory / (
                "prior-current-outcome-" + str(sequence).zfill(6) + "-" + key + ".json"
            )
            value = {
                "schema": "millefeuille-prior-current-outcome/v1",
                "item_key": key,
                "status": "historical-publication-current-outcome-verified",
                "accepted": historical["accepted"],
                "native_chain": historical["historical_chain"],
                "note_key": historical["note_key"],
                "current_snapshot": actual,
                "current_definition": historical["current_definition"],
                "historical_success_validated": True,
                "independent_current_readback": True,
                "current_final_epoch_complete": False,
                "science_replay": False,
                "provider_calls": 0,
                "writeback_calls": 0,
                "intent": campaign.intent_ref,
                "selection": campaign.selection_ref,
                "execution_authority": False,
            }
            save(path, value)
            results[key] = {
                "item_key": key,
                "status": value["status"],
                "outcome": "HISTORICAL_ACCEPTED_CURRENT_OUTCOME_VERIFIED",
                "current_outcome_receipt": _ref(path),
                "historical_success_validated": True,
                "independent_current_readback": True,
                "current_final_epoch_complete": False,
                "science_replay": False,
                "execution_authority": False,
            }
        except Exception as exc:
            results[key] = {
                "item_key": key,
                "status": "prior-current-outcome-held-no-replay",
                "outcome": "PRIOR_EFFECTS_PRESERVED_NOT_CURRENTLY_ACCEPTED",
                "exception_class": type(exc).__name__,
                "current_final_epoch_complete": False,
                "science_replay": False,
                "execution_authority": False,
            }
    return results


def verify_current_outcome(reference):
    from millefeuille.domain.clean_writeback import validate
    from millefeuille.domain.native_full_scope_campaign import _CAMPAIGNS
    from millefeuille.domain.parallel_stage_receipts import checked

    value = checked(reference)
    n.require(value["schema"] == "millefeuille-prior-current-outcome/v1")
    campaign = _CAMPAIGNS.get(value["intent"]["path"])
    n.require(campaign is not None and campaign.intent_ref == value["intent"])
    n.require(campaign.selection_ref == value["selection"])
    campaign.revalidate()
    roots = checked(campaign.intent_ref)["roots"]
    historical = qualify(campaign, value["item_key"], roots)
    n.require(value["native_chain"] == historical["historical_chain"])
    n.require(value["accepted"] == historical["accepted"])
    n.require(value["current_definition"] == historical["current_definition"])
    validate(
        historical["historical_snapshot"],
        value["current_snapshot"],
        historical["taxonomy_tags"],
        value["item_key"],
        campaign.scope["input"]["library_id"],
        "user",
    )
    n.require(
        value["historical_success_validated"] and value["independent_current_readback"]
    )
    n.require(
        value["current_final_epoch_complete"] is False
        and value["science_replay"] is False
    )
    n.require(value["provider_calls"] == value["writeback_calls"] == 0)
    return value
