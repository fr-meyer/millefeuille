"""Finite parallel ordinary science waves; serial shared native finalization.

Historical private permits are observation-only. No subprocess/private CLI,
qualification conversion, credential refresh, or alternate science backend.
"""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
import fcntl
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time
from types import SimpleNamespace

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.batch_reporting import cleanup_counts, publication_success
from millefeuille.domain.deferred_final import RECEIPT, finalize, source_pins, verify
from millefeuille.domain.postrun_reuse import _ref as state_ref
from millefeuille.domain.postrun_reuse import read_role as checked
from millefeuille.utils.progress import native_progress

SCHEMA = "millefeuille-ordinary-parallel-permit/v2"
LEGACY = "millefeuille-parallel-permit/v1"


def capacity(value):
    value = int(value)
    if not 2 <= value <= 5:
        raise argparse.ArgumentTypeError("total slots must be between 2 and 5")
    return value


def selection(permit):
    n.require(permit["library_type"] == "user")
    n.require(re.fullmatch(r"[1-9][0-9]{0,14}", permit["library_id"]))
    rows = permit["selected"]
    n.require(type(rows) is list and 1 <= len(rows) <= 24)
    keys = [row["item_key"] for row in rows]
    n.require(all(re.fullmatch(r"[A-Z0-9]{8}", key) for key in keys))
    n.require(len(set(keys)) == len(keys))
    return rows


def window(permit):
    n.require(permit["not_before"] <= time.time() <= permit["expires_at"])
    n.require(0 < permit["expires_at"] - permit["not_before"] <= 3600)
    n.require(permit["source_pins"] == source_pins())
    for name in ("authority", "queue_snapshot", "taxonomy_snapshot", "inventory"):
        checked(permit[name])
    for path, pin in permit["historical_sha256"].items():
        n.require(state_ref(path)["sha256"] == pin)


def revalidate_authority(permit):
    rows = selection(permit)
    authority = checked(permit["authority"])
    n.require(authority["schema"] == "millefeuille-ordinary-parallel-authority/v1")
    n.require(authority["approved"] is True and bool(authority["owner"]))
    n.require(authority["recurring"] is False and authority["automatic_retry"] is False)
    n.require(
        authority["scope_sha256"]
        == n.digest({k: v for k, v in permit.items() if k != "authority"})
    )
    n.require(authority["keys"] == [row["item_key"] for row in rows])
    for field in ("library_id", "output_dir", "taxonomy_store"):
        n.require(authority[field] == permit[field])
    effects = ["discovery", "ocr", "science", "classification"]
    if permit["writeback"]:
        effects += ["review", "note", "taxonomy-tag"]
    n.require(authority["allowed_stages"] == effects)
    approval = checked(authority["owner_approval"])
    n.require(approval["approved"] is True and approval["owner"] == authority["owner"])
    n.require(approval["scope_sha256"] == authority["scope_sha256"])


def invocation_check(permit_path, reference_bytes):
    reference = n.parse(reference_bytes)
    n.require(state_ref(permit_path) == reference)
    permit = checked(reference)
    window(permit)
    revalidate_authority(permit)
    inventory = checked(permit["inventory"])
    for role in (*inventory["roots"].values(), *inventory["stores"].values()):
        checked(role)
    for row in permit["selected"]:
        key = row["item_key"]
        for root in inventory["roots"]:
            if root != permit["output_dir"]:
                n.require(
                    not (
                        Path(root) / ("user-" + permit["library_id"] + "-" + key)
                    ).exists()
                )
        for store in inventory["stores"]:
            fence = (
                Path(store)
                / "paper-lifecycle-ownership"
                / (permit["library_id"] + "-" + key + ".json")
            )
            if fence.exists():
                value = n.load(fence)
                n.require(store == permit["taxonomy_store"])
                n.require(value["output_dir"] == permit["output_dir"])
                n.require(value["authority_sha256"] == permit["authority"]["sha256"])
    from millefeuille.domain.pipeline_guards import check_pause

    check_pause(Path(permit["shared_stop"]))


def admit(path, slots):
    """Read-only prospective ordinary admission, never a permit compiler."""
    permit = n.load(n.safe_path(path))
    n.require(type(permit["max_revision_rounds"]) is int)
    n.require(permit["schema_version"] == SCHEMA)
    rows = selection(permit)
    n.require(
        type(permit["max_total_slots"]) is int
        and 2 <= slots <= permit["max_total_slots"] <= 5
    )
    n.require(type(permit["writeback"]) is bool)
    n.require(permit["automatic_retry"] is False and permit["cleanup"] is False)
    n.require(permit["max_revision_rounds"] == 1)
    n.require(type(permit["tag"]) is str and 0 < len(permit["tag"]) <= 128)
    n.require(not any(ord(c) < 32 for c in permit["tag"]))
    window(permit)
    from millefeuille.domain.deferred_inventory import validate as validate_inventory

    revalidate_authority(permit)
    validate_inventory(permit)
    root, store = (
        n.safe_path(permit["output_dir"]),
        n.safe_path(permit["taxonomy_store"]),
    )
    n.require(root.is_dir() and store.is_dir())
    n.require(not root.is_relative_to(store) and not store.is_relative_to(root))
    n.require(
        not any((p / "RUN-AUTHORITY.json").exists() for p in (root, *root.parents))
    )
    n.require(not (root / "PARALLEL-ATTEMPT.json").exists())
    n.require(permit["shared_stop"] == str(root / "PAUSE"))
    from millefeuille.domain.pipeline_guards import check_pause, validate_pause_root

    validate_pause_root(root)
    check_pause(root / "PAUSE")
    n.require(
        type(permit["disk_floor_bytes"]) is int
        and permit["disk_floor_bytes"] >= 20 * 1024**3
    )
    # Same floor plus admitted worker/revision headroom, without creating PAUSE.
    workers = min(slots, 4)
    for target in (root, store):
        n.require(
            shutil.disk_usage(target).free
            >= permit["disk_floor_bytes"] + workers * 2 * 1024**3
        )
    from millefeuille.domain.clean_taxonomy import current

    n.require(current(store) == checked(permit["taxonomy_snapshot"]))
    n.require(set(permit["historical_taxonomy"]) == set(permit["historical_sha256"]))
    queue = checked(permit["queue_snapshot"])["items"]
    by_key = {row["key"]: row for row in queue}
    n.require(len(by_key) == len(queue))
    for row in rows:
        queued = by_key[row["item_key"]]
        n.require(row["status"] == queued["status"] == "PENDING")
        n.require(
            row["reserved"] is False and n.digest(queued) == row["queue_row_sha256"]
        )
        identity = row["identity"]
        n.require(
            set(identity)
            == {
                "attachment_key",
                "expected_item_version",
                "expected_attachment_version",
                "expected_pdf_size",
                "expected_pdf_md5",
            }
        )
        n.require(re.fullmatch(r"[A-Z0-9]{8}", identity["attachment_key"]))
        n.require(re.fullmatch(r"[0-9a-f]{32}", identity["expected_pdf_md5"]))
        for field in (
            "expected_item_version",
            "expected_attachment_version",
            "expected_pdf_size",
        ):
            n.require(type(identity[field]) is int and identity[field] > 0)
        from millefeuille.domain.pdf_chunks import ORIGINAL_MAX_BYTES

        n.require(identity["expected_pdf_size"] <= ORIGINAL_MAX_BYTES)
        n.require(
            not (
                root / ("user-" + permit["library_id"] + "-" + row["item_key"])
            ).exists()
        )
    if slots > 2:
        proof = checked(permit["two_lane_acceptance"])
        n.require(proof["schema"] == "millefeuille-ordinary-parallel-result/v2")
        n.require(proof["status"] == "all-completed" and proof["total_slots"] == 2)
        n.require(proof["observed_parallel_science"] is True)
        actual_observations = science_observations(proof["items"])
        n.require(proof["science_observations"] == actual_observations)
        n.require(observed_overlap(actual_observations))
        n.require(proof["overlap_kind"] == "actual-science-stage-intervals")
        n.require(proof["physical_sdk_request_overlap"] == "UNKNOWN")
        n.require(proof["source_pins"] == source_pins())
        n.require(proof["independent_remote_readback"] is True)
        n.require(len(proof["items"]) >= 2)
        for item in proof["items"]:
            from millefeuille.domain.deferred_final import verify_completed

            completed = verify_completed(item["final_receipt"])
            n.require(completed["science_receipt"] == item["science_receipt"])
            n.require(completed["binding"]["item_key"] == item["item_key"])
            n.require(publication_success(completed["status"]))
            n.require(completed["independent_remote_readback"] is True)
    return permit


def process_args(permit, row, *, deferred=True, keep_pdf=None):
    args = SimpleNamespace(
        max_items=1,
        item_key=row["item_key"],
        tag=permit["tag"],
        output_dir=permit["output_dir"],
        live=True,
        legacy_analysis_only=False,
        defer_final=deferred,
        writeback=False if deferred else permit["writeback"],
        library_type="user",
        taxonomy_store=permit["taxonomy_store"],
        taxonomy=None,
        final_taxonomy=None,
        executor_command=None,
        shared_stop=permit["shared_stop"],
        memory_dir=permit.get("memory_dir"),
        memory_project_comment=permit.get("memory_project_comment"),
        keep_pdf=permit.get("keep_pdf", False) if keep_pdf is None else keep_pdf,
        max_revision_rounds=permit.get("max_revision_rounds", 1),
        historical_taxonomy=[Path(p) for p in permit["historical_taxonomy"]],
    )
    for field, value in row["identity"].items():
        setattr(args, field, value)
    return args


def preserve_prior_final_membership(items, checkpoints):
    """Read-only historical cohort projection, never current scientific success.

    An untouched prior completion remains part of the original full selection
    even if STOP prevents its current-epoch native seed/admission. No executor,
    stage, old actor, OCR, science, publication or approval is replayed here.
    """
    import copy

    from millefeuille.domain.ordinary_mixed_resume import verify_completed_checkpoint

    result = copy.deepcopy(items)
    by_key = {item["item_key"]: item for item in result}
    n.require(len(by_key) == len(result))
    for key, checkpoint in (checkpoints or {}).items():
        if checkpoint["mode"] != "completed-preserved":
            continue
        n.require(key in by_key)
        completed = verify_completed_checkpoint(checkpoint)
        n.require(completed["science_receipt"] == checkpoint["science_receipt"])
        item = by_key[key]
        if "science_receipt" in item:
            n.require(item["science_receipt"] == checkpoint["science_receipt"])
        item.update(
            prior_final_published=True,
            prior_final_receipt=checkpoint["completed_reference"],
            prior_final_status=completed["status"],
        )
        if item["status"] == "not-admitted":
            item.update(
                status="prior-final-published-preserved",
                current_final_epoch_complete=False,
                current_epoch_admitted=False,
                science_replay=False,
                science_reused=True,
                science_receipt=checkpoint["science_receipt"],
            )
    return result


def science_observations(items, *, completed_checkpoints=None, preserved_items=None):
    from millefeuille.domain.deferred_final import read_sealed

    observations, seen_runs, seen_requests, seen_pairs = [], set(), set(), set()
    for item in items:
        if "science_receipt" not in item:
            continue
        checkpoint = (completed_checkpoints or {}).get(item["item_key"])
        preserved = (preserved_items or {}).get(item["item_key"])
        if preserved is not None:
            n.require(preserved.get("science_receipt") == item["science_receipt"])
        reused_science = checkpoint is not None or preserved is not None
        if checkpoint is not None and checkpoint["mode"] == "completed-preserved":
            from millefeuille.domain.ordinary_mixed_resume import (
                verify_completed_checkpoint,
            )

            completed = verify_completed_checkpoint(checkpoint)
            n.require(completed["science_receipt"] == item["science_receipt"])
            receipt = read_sealed(
                item["science_receipt"],
                completed_reader_pins=checkpoint.get("completed_reader"),
            )
        else:
            receipt = read_sealed(item["science_receipt"])
        run = Path(receipt["run_dir"])
        binding = receipt["binding"]
        n.require(binding["item_key"] == item["item_key"])
        if (run / "native-science-import.json").exists():
            from millefeuille.domain.native_science_import import prior

            descriptor, original_run = prior(run)
            original = descriptor["checkpoint"]
            old_item = {
                "item_key": item["item_key"],
                "science_receipt": original["science_receipt"],
            }
            inherited = science_observations(
                [old_item],
                completed_checkpoints={item["item_key"]: original}
                if original["mode"] == "completed-preserved"
                else {},
                preserved_items={item["item_key"]: old_item},
            )
            n.require(len(inherited) == 1 and inherited[0]["science_reused"] is True)
            observed = inherited[0]
            n.require(observed["request_id"] not in seen_requests)
            n.require(str(original_run) not in seen_runs)
            seen_requests.add(observed["request_id"])
            seen_runs.add(str(original_run))
            observations.append(
                {
                    **observed,
                    "current_run_dir": str(run),
                    "native_science_import": state_ref(
                        run / "native-science-import.json"
                    ),
                    "new_scientific_execution": False,
                    "current_paid_pair_count": 0,
                }
            )
            continue
        n.require(str(run) not in seen_runs)
        seen_runs.add(str(run))
        root = run.parent.parent / "pipeline-observations"
        starts, ends = {}, {}
        for path in root.glob("*.json"):
            value = n.load(path)
            if value.get("stage") != "science" or value.get("run_dir") != str(run):
                continue
            identity = value["observation_id"]
            n.require(isinstance(identity, str) and len(identity) == 32)
            n.require(all(char in "0123456789abcdef" for char in identity))
            n.require(path.name in (identity + "-start.json", identity + "-end.json"))
            target = starts if path.name.endswith("-start.json") else ends
            n.require(identity not in target)
            target[identity] = (path, value)
        n.require(starts and set(starts) == set(ends))
        basis = (
            _science_history_basis(run, binding)
            if (
                len(starts) > 1
                or Path(
                    str(run / "analysis/summary-request.json")
                    + ".native-pre-dispatch.json"
                ).exists()
            )
            else None
        )
        paid, history, raw = [], [], []
        for identity, (start_path, start) in sorted(starts.items()):
            end_path, end = ends[identity]
            for value in (start, end):
                n.require(
                    value["observation_id"] == identity and value["stage"] == "science"
                )
                n.require(
                    value["run_dir"] == str(run)
                    and value["item_key"] == binding["item_key"]
                )
                n.require(value["library_id"] == binding["library_id"])
                n.require(value["binding_sha256"] == n.digest(binding))
            request = run / "analysis/summary-request.json"
            n.require(end["request"] == state_ref(request))
            n.require(
                receipt["files"][str(request.relative_to(run.parent.parent))]
                == end["request"]["sha256"]
            )
            actual = checked(end["request"])
            record = {
                "item_key": item["item_key"],
                "run_dir": str(run),
                "request": end["request"],
                "request_id": actual["request_id"],
                "start": state_ref(start_path),
                "end": state_ref(end_path),
            }
            raw.append({**record, "raw_start": start, "raw_end": end})
            if basis is not None and _historical_science_pair(
                start_path, end_path, basis
            ):
                history.append(
                    {
                        **record,
                        "classification": "authenticated-pre-dispatch-history",
                        "basis": basis["evidence"],
                        "raw_start": start,
                        "raw_end": end,
                    }
                )
            else:
                # Never count a cache/reuse reference as a paid observation.
                n.require(
                    "reference_sha256" not in start and "reference_sha256" not in end
                )
                if basis is not None:
                    for path in (start_path, end_path):
                        from millefeuille.domain.ordinary_retained import pin

                        pin(basis["files"][str(path)])
                paid.append(record)
        n.require(len(paid) == 1)
        selected = paid[0]
        request_id = selected["request_id"]
        identity = checked(selected["start"])["observation_id"]
        n.require(request_id not in seen_requests and identity not in seen_pairs)
        seen_requests.add(request_id)
        seen_pairs.add(identity)
        observations.append(
            {
                **selected,
                "raw_observed_pair_count": len(raw),
                "historical_pre_dispatch_pair_count": len(history),
                # This invocation did not pay for a preserved completion's
                # original scientific observation. Retain evidence and label
                # its epoch explicitly; never invent a current paid request.
                "current_paid_pair_count": 0 if reused_science else 1,
                "original_science_pair_count": 1,
                "science_reused": reused_science,
                "historical_pre_dispatch_observations": history,
                "raw_observation_history": raw,
            }
        )
    return observations


def _science_history_basis(run, binding):
    from millefeuille.domain.deferred_final import r29_history_guard
    from millefeuille.domain.ordinary_ocr_continue import (
        PROOF_SUFFIX,
        causal_report,
        native_reference,
        validate_adoption,
    )
    from millefeuille.domain.ordinary_retained import pin

    request = run / "analysis/summary-request.json"
    proof_path = Path(str(request) + PROOF_SUFFIX)
    proof = n.load(proof_path)
    validate_adoption(request, proof)
    report = causal_report(proof["report"])
    href, handoff, guard_ref, guard = r29_history_guard(
        native_reference(report["intent"])
    )
    n.require(handoff["selection"] == native_reference(report["selection"]))
    prior = guard["reservation_continuations"][binding["item_key"]]
    n.require(prior["run"] == str(run))
    files = prior["files"]
    for path in (request, proof_path):
        pin(files[str(path)])
    n.require(files[str(request)]["sha256"] == proof["request"]["sha256"])
    n.require(files[str(proof_path)]["sha256"] == state_ref(proof_path)["sha256"])
    n.require(Path(guard["config"]["output_dir"]) == run.parent.parent.parent)
    rows = report["outputCensus"]
    n.require(len(rows) == 89)
    census = {row["path"]: row for row in rows}
    n.require(len(census) == len(rows))
    return {
        "root": Path(guard["config"]["output_dir"]),
        "census": census,
        "files": files,
        "evidence": {
            "adoption": state_ref(proof_path),
            "causal_report": proof["report"],
            "original_census_field": "outputCensus",
            "original_census_count": len(rows),
            "native_handoff": href,
            "native_guard": guard_ref,
            "guard_files_field": "reservation_continuations."
            + binding["item_key"]
            + ".files",
            "execution_authority": False,
            "automatic_retry": False,
        },
    }


def _historical_science_pair(start, end, basis):
    from millefeuille.domain.ordinary_retained import pin

    names = [str(path.relative_to(basis["root"])) for path in (start, end)]
    membership = [name in basis["census"] for name in names]
    n.require(membership[0] is membership[1])
    if not membership[0]:
        return False
    for path, name in zip((start, end), names, strict=True):
        expected = basis["files"][str(path)]
        pin(expected)
        census = basis["census"][name]
        n.require(census["sha256"] == expected["sha256"])
        n.require(census["bytes"] == int(expected["custody"]["size"]))
    return True


def observed_overlap(observations):
    intervals = []
    for observation in observations:
        start, end = checked(observation["start"]), checked(observation["end"])
        n.require(start["stage"] == end["stage"] == "science")
        n.require(start["item_key"] == end["item_key"] == observation["item_key"])
        n.require(start["run_dir"] == end["run_dir"] == observation["run_dir"])
        n.require(start["observation_id"] == end["observation_id"])
        n.require(end["request"] == observation["request"])
        n.require(end["elapsed_seconds"] >= 0)
        n.require(
            abs(end["ended_at"] - start["started_at"] - end["elapsed_seconds"]) < 1
        )
        intervals.append(
            (observation["item_key"], start["started_at"], end["ended_at"])
        )
    return any(
        a[0] != b[0] and max(a[1], b[1]) < min(a[2], b[2])
        for i, a in enumerate(intervals)
        for b in intervals[i + 1 :]
    )


def input_refusal(exc, permit, key):
    from millefeuille.clients.direct_mistral import DirectOCRDocumentError
    from millefeuille.domain.paper_intake import PaperIneligible

    if not isinstance(exc, (DirectOCRDocumentError, PaperIneligible)):
        return None
    paper = Path(permit["output_dir"]) / ("user-" + permit["library_id"] + "-" + key)
    for path in paper.rglob("*.json"):
        if (
            path.name
            in {"upload-started.json", "ocr-started.json", "mutation-started.json"}
            or path.name.endswith("request.json")
            or path.name.startswith("standalone-writeback-NOTE")
        ):
            return None
    row = {
        "item_key": key,
        "status": "ineligible-before-provider",
        "provider_dispatch": "NOT_STARTED",
    }
    if isinstance(exc, DirectOCRDocumentError):
        evidence_path = n.safe_path(exc.evidence_path)
        n.require(evidence_path.is_relative_to(paper))
        evidence = n.load(evidence_path)
        n.require(
            evidence["scope"] == "individual_document"
            and evidence["stage"] == "local-admission"
        )
        n.require(
            evidence["cleanup_settled"] is True and evidence["automatic_retry"] is False
        )
        n.require(
            evidence["source_sha256"] == state_ref(paper / "source.pdf")["sha256"]
        )
        row["document_failure"] = state_ref(evidence_path)
    return row


def terminal_schedule(rows, passive_items, final_checkpoints):
    """Pure immutable scheduling: passive histories are never pool candidates."""
    preserved = passive_items or {}
    n.require(set(preserved) <= {row["item_key"] for row in rows})
    n.require(not (set(preserved) & set(final_checkpoints or {})))
    n.require(all(item["item_key"] == key for key, item in preserved.items()))
    n.require(
        all(
            item["status"] == "ineligible-before-provider"
            or (item["status"] == "held-do-not-replay" and item["outcome"] == "UNKNOWN")
            for item in preserved.values()
        )
    )
    items = [preserved[row["item_key"]] for row in rows if row["item_key"] in preserved]
    scheduled = [row for row in rows if row["item_key"] not in preserved]
    return items, scheduled


def coordinator_membership(
    config,
    rows,
    historical,
    final_checkpoints=None,
    *,
    pdf_readmission_plan=None,
    terminal_closure=None,
    terminal_observation=None,
):
    """Read-only exact scheduling contract, NEVER a PDF admission/grant."""
    from millefeuille.domain.parallel_stage_receipts import checked

    n.require(type(historical) is dict)
    # Authenticate the COMPLETE original selection and historical passive rows.
    intent, selected = (
        checked(config["invocation_intent"]),
        checked(config["selection_ref"]),
    )
    n.require(intent["selection"] == config["selection_ref"])
    n.require(rows == selected["candidates"])
    n.require([row["item_key"] for row in rows] == intent["keys"])
    terminal_schedule(rows, historical, final_checkpoints)
    candidates = set()
    if terminal_observation is not None:
        from millefeuille.domain.ordinary_stopped_terminal import revalidate

        revalidate(terminal_observation)
        value = terminal_observation.facts
        n.require(set(historical) == set(value["passive_keys"]))
        n.require(
            set(value["eligible_keys"])
            == {r["item_key"] for r in rows} - set(historical)
        )
    elif terminal_closure is not None:
        from millefeuille.domain.ordinary_stopped_terminal import projection

        value = projection(
            terminal_closure,
            rows=rows,
            current_invocation=Path(terminal_closure["path"]).parent,
            expected_pdf_plan=pdf_readmission_plan,
        )
        n.require(set(historical) == set(value["passive_keys"]))
        n.require(
            all(
                v["status"] == "held-do-not-replay" and v["outcome"] == "UNKNOWN"
                for v in historical.values()
            )
        )
    elif pdf_readmission_plan is not None:
        from millefeuille.domain.pdf_refusal_readmission import plan

        proposed = checked(pdf_readmission_plan)
        n.require(
            proposed == plan(proposed["eligibility_ref"], proposed["qualification_ref"])
        )
        n.require(
            proposed["intent"] == config["invocation_intent"]
            and proposed["selection"] == config["selection_ref"]
        )
        keys = proposed["required_admission_keys"]
        n.require(type(keys) is list and all(type(key) is str for key in keys))
        n.require(len(keys) == len(set(keys)) and set(keys) <= set(historical))
        n.require(
            all(
                historical[key]["status"] == "ineligible-before-provider"
                and historical[key].get("outcome") != "UNKNOWN"
                for key in keys
            )
        )
        candidates = set(keys)
    preserved = {key: item for key, item in historical.items() if key not in candidates}
    _, scheduled = terminal_schedule(rows, preserved, final_checkpoints)
    return preserved, {
        "schema": "millefeuille-native-coordinator-membership/v1",
        "intent": config["invocation_intent"],
        "selection": config["selection_ref"],
        "historical_passive_sha256": n.digest(historical),
        "historical_passive_keys": sorted(historical),
        "pdf_readmission_plan": pdf_readmission_plan,
        "candidate_keys": sorted(candidates),
        "preserved_keys": sorted(preserved),
        "scheduled_keys": [row["item_key"] for row in scheduled],
        "candidate_state": "not-admitted; genuine native adjudication still required",
    }


def coordinate(
    config,
    rows,
    *,
    workers,
    wave_size,
    borrow,
    scope,
    admission,
    events,
    stopped,
    keep_pdf=None,
    keep_reason="explicit-keep",
    final_checkpoints=None,
    continuation_record=None,
    passive_items=None,
    pdf_readmission_plan=None,
    staged=None,
    review_workers=None,
):
    """The single shared bounded-wave engine; adapters supply intent/admission.

    No grants, selection, credentials or alternate processing are created here.
    Ordinary explicit CLI and strict existing permit adapters use this SAME path.
    """
    from millefeuille.cli.standalone import _operate
    from millefeuille.domain.batch_reporting import exception_locations
    from millefeuille.domain.evidence_reads import evidence_reads
    from millefeuille.domain.pipeline_guards import (
        Paused,
        check_pause,
        create_pause,
        stop_on,
    )

    root = n.safe_path(config["output_dir"])
    if config.get("stage_scheduler") == "parallel-eventual-taxonomy/v1":
        n.require(staged is not None)  # Never silently fall back to serial.
    if staged is not None:
        n.require(config.get("stage_scheduler") == "parallel-eventual-taxonomy/v1")
    preserved = passive_items or {}
    if (preserved or pdf_readmission_plan is not None) and config.get(
        "selection_mode"
    ) == "explicit-scope":
        from millefeuille.domain.native_full_scope_campaign import (
            validate_coordinator_passive,
        )

        n.require(pdf_readmission_plan is None)
        validate_coordinator_passive(config, rows, preserved)
    elif preserved or pdf_readmission_plan is not None:
        n.require(continuation_record is not None)
        from millefeuille.domain.ordinary_continue import json_reference

        handoff = json_reference(continuation_record)
        historical = handoff["mixed_plan"]["passive_items"]
        n.require(handoff["passive_items"] == historical)
        expected, _ = coordinator_membership(
            config,
            rows,
            historical,
            final_checkpoints,
            pdf_readmission_plan=pdf_readmission_plan,
            terminal_closure=handoff["mixed_plan"]
            .get("terminal_recovery", {})
            .get("closure"),
        )
        n.require(preserved == expected)
        n.require(handoff["intent"] == config["invocation_intent"])
        n.require(handoff["selection"] == config["selection_ref"])
    # Preserve exact historical rows even if a fresh stop precedes the first wave.
    items, scheduled_rows = terminal_schedule(rows, preserved, final_checkpoints)

    def not_admitted(key, stage, exc, reference=None):
        from millefeuille.domain.native_credential_epochs import (
            CredentialEpochBoundaryRequired,
        )

        if isinstance(exc, CredentialEpochBoundaryRequired):
            # The admission callback itself requested a cut before entering
            # the stage. Keep the original input; drain, renew, then admit it.
            return {
                "item_key": key,
                "status": "credential-epoch-boundary-required",
                "failed_stage": stage,
                "resume_input": reference,
                "stage_callback_entered": False,
                "new_provider_or_writeback_effects": "NOT_STARTED",
                "prior_effects": "not-reclassified",
            }
        stopped.set()
        create_pause(root / "PAUSE")
        native_progress(
            "admission",
            "not-started",
            stage=stage,
            item_key=key,
            status="not-admitted",
            reason=exc.reason,
        )
        return {
            "item_key": key,
            "status": "not-admitted",
            "failed_stage": stage,
            "resume_input": reference,
            "stage_callback_entered": False,
            "new_provider_or_writeback_effects": "NOT_STARTED",
            "prior_effects": "not-reclassified",
            "exception_class": type(exc).__name__,
            "reason": exc.reason,
        }

    def isolated_failure(exc, key, stage, phase):
        from millefeuille.domain.item_failure_boundary import isolate_exception

        try:
            return isolate_exception(
                exc, config, key, stage=stage, phase=phase, input_refusal=input_refusal
            )
        except Exception:
            # A malformed/incomplete proof is not a document-local failure.
            # Keep the original shared stop/UNKNOWN path, never a weaker grant.
            return None

    @evidence_reads
    def science(row):
        key = row["item_key"]
        n.require(key not in preserved)
        if stopped.is_set():
            return {"item_key": key, "status": "not-admitted"}
        start = time.monotonic()
        try:
            actor = {
                "monotonic": start,
                "item_key": key,
                "library_id": config["library_id"],
                "intent": config.get("invocation_intent"),
                "selection": config.get("selection_ref"),
            }
            if staged is not None:
                from millefeuille.domain.parallel_stage_receipts import (
                    _PDF_READMISSIONS,
                )

                # Only actually applied membership selects the new actor suffix.
                readmitted = (
                    str(events.parent / "retained-guard.json"),
                    key,
                ) in _PDF_READMISSIONS
                actor_stem = key + ("-readmission" if readmitted else "")
                staged["journal"](
                    row,
                    actor_stem + "-start.json",
                    {**actor, "event_kind": "science-start"},
                )
            else:
                actor_stem = key
                n.save_new(events / (actor_stem + "-start.json"), actor)
            try:
                check_pause(root / "PAUSE")
                admission()
            except Paused as exc:
                # No effect scope or transport has been entered yet. This says
                # nothing about earlier stages or any retained paper effects.
                return not_admitted(key, "science", exc)
            if staged is not None:
                # Actual native driver owns callback -> item proof -> scoped
                # credentials. No capless borrow or legacy scope is nested.
                with stop_on(stopped), staged["intake"](row):
                    result = _operate(process_args(config, row, keep_pdf=keep_pdf))
            else:
                with stop_on(stopped), scope(row), borrow():
                    result = _operate(process_args(config, row, keep_pdf=keep_pdf))
            n.require(result["status"] == "science-ready-not-final")
            from millefeuille.domain.native_readmission_paths import stage_path

            receipt = stage_path(Path(result["run_dir"]), RECEIPT)
            verify(receipt)
            return {
                "item_key": key,
                "status": result["status"],
                "science_receipt": state_ref(receipt),
            }
        except Exception as exc:
            refusal = isolated_failure(exc, key, "science", "provisional")
            if refusal is not None:
                return refusal
            stopped.set()
            create_pause(root / "PAUSE")
            held = {
                "item_key": key,
                "status": "held-do-not-replay",
                "outcome": "UNKNOWN",
                "exception_class": type(exc).__name__,
                "exception_locations": exception_locations(exc),
            }
            n.save_new(
                Path(config.get("held_output_dir", root)) / ("HELD-" + key + ".json"),
                held,
            )
            return held
        finally:
            if staged is not None:
                staged["journal"](
                    row,
                    actor_stem + "-end.json",
                    {
                        "event_kind": "science-end",
                        "started": start,
                        "ended": time.monotonic(),
                        "library_id": config["library_id"],
                        "intent": config.get("invocation_intent"),
                        "selection": config.get("selection_ref"),
                    },
                )
            else:
                n.save_new(
                    events / (key + "-end.json"),
                    {"started": start, "ended": time.monotonic()},
                )

    if staged is not None:
        # The same native coordinator owns one bounded executor and finite
        # active window. Callbacks are an integration dependency, not a second
        # service/queue, provider route, or authority to replay historical work.
        n.require(type(workers) is int and workers > 0)
        n.require(type(wave_size) is int and wave_size > 0)
        n.require(type(review_workers) is int and 0 < review_workers <= workers)
        n.require(
            set(staged)
            - {"credential_boundary", "credential_cut_due", "journal_offsets"}
            == {
                "seed",
                "verify",
                "steps",
                "close",
                "adjudications",
                "adjudicate",
                "freeze",
                "settled",
                "intake",
                "science_ready",
                "journal",
            }
        )
        n.require(
            all(
                callable(staged[name])
                for name in (
                    "seed",
                    "verify",
                    "close",
                    "adjudications",
                    "adjudicate",
                    "freeze",
                    "settled",
                    "intake",
                    "science_ready",
                    "journal",
                )
            )
        )
        steps = staged["steps"]
        credential_boundary = staged.get("credential_boundary", lambda: None)
        credential_cut_due = staged.get("credential_cut_due", lambda: False)
        stage_names = {
            "science",
            "classify_provisional",
            "review",
            "correction",
            "classify_reconciled",
            "publish",
            "readback",
            "retain",
        }
        n.require(
            set(steps) == stage_names - {"science"}
            and all(callable(f) for f in steps.values())
        )
        row_map = {row["item_key"]: row for row in rows}
        n.require(len(row_map) == len(rows))
        stage_execution_pins = source_pins()
        stage_items = {}
        offsets = staged.get("journal_offsets", {})
        n.require(set(offsets) <= set(row_map))
        n.require(all(type(v) is int and v >= 0 for v in offsets.values()))
        sequence = {key: offsets.get(key, 0) for key in row_map}

        def inspect(row, reference, phase):
            # The dependency's native reader MUST authenticate real immutable
            # journals, complete exact producer pins and next-stage non-replay.
            value = staged["verify"](row, reference, phase)
            n.require(value["item_key"] == row["item_key"])
            n.require(value["phase"] == phase)
            n.require(
                type(value["revision"]) is int
                and 0 <= value["revision"] <= config.get("max_revision_rounds", 1)
            )
            allowed = (
                {"science", "classify_provisional", "review", "correction"}
                if phase == "provisional"
                else {
                    "classify_reconciled",
                    "review",
                    "correction",
                    "publish",
                    "readback",
                    "retain",
                }
            )
            n.require(value["next_stage"] in allowed | {None})
            return value

        @evidence_reads
        def advance(row, reference, phase, stage_name, frozen):
            key = row["item_key"]
            sequence[key] += 1  # At most one future per key owns this counter.
            stem = key + "-stage-" + str(sequence[key]).zfill(6)
            started = time.monotonic()
            outcome = None
            failure = None
            staged["journal"](
                row,
                stem + "-start.json",
                {
                    "event_kind": "stage-start",
                    "sequence": sequence[key],
                    "item_key": key,
                    "stage": stage_name,
                    "phase": phase,
                    "intent": config.get("invocation_intent"),
                    "selection": config.get("selection_ref"),
                    "input": reference,
                    "started": started,
                    "execution_source_pins": stage_execution_pins,
                },
            )
            try:
                try:
                    check_pause(root / "PAUSE")
                    admission()
                except Paused as exc:
                    # Before callback/capability/provider intent, never classify
                    # this failed admission as an unknown newly started effect.
                    outcome = not_admitted(key, stage_name, exc, reference)
                    return outcome
                if stage_name == "science":
                    # Reuse the existing real science actor (including native
                    # actor journals/scope/borrow) on THIS same bounded pool.
                    outcome = science(row)
                    if outcome["status"] in {
                        "not-admitted",
                        "credential-epoch-boundary-required",
                    }:
                        outcome["resume_input"] = reference
                        return outcome
                    if outcome["status"] in {
                        "held-do-not-replay",
                        "ineligible-before-provider",
                    }:
                        return outcome
                    outcome = staged["science_ready"](row, outcome)
                else:
                    with stop_on(stopped):
                        before = inspect(row, reference, phase)
                        n.require(before["next_stage"] == stage_name)
                        outcome = steps[stage_name](row, reference, frozen)
                # Always capture a genuinely returned descriptor, even when a
                # sibling has set PAUSE meanwhile. No new provider admission.
                inspect(row, outcome, phase)
                return outcome
            except BaseException as error:
                failure = type(error).__name__
                outcome = isolated_failure(error, key, stage_name, phase)
                if outcome is not None:
                    return outcome
                stopped.set()
                create_pause(root / "PAUSE")
                raise
            finally:
                staged["journal"](
                    row,
                    stem + "-end.json",
                    {
                        "event_kind": "stage-end",
                        "sequence": sequence[key],
                        "item_key": key,
                        "stage": stage_name,
                        "phase": phase,
                        "input": reference,
                        "output": outcome,
                        "intent": config.get("invocation_intent"),
                        "selection": config.get("selection_ref"),
                        "execution_source_pins": stage_execution_pins,
                        "started": started,
                        "ended": time.monotonic(),
                        "exception_class": failure,
                    },
                )

        def drive(pool, wave, phase, frozen):
            pending = {}
            states = {}
            for row in wave:
                credential_boundary()
                key = row["item_key"]
                prior = stage_items.get(key)
                checkpoint = (final_checkpoints or {}).get(key)
                native_progress(phase, "started", stage="checkpoint-seed", item_key=key)
                reference = staged["seed"](
                    row, phase, prior, checkpoint, continuation_record, frozen
                )
                native_progress(
                    phase, "completed", stage="checkpoint-seed", item_key=key
                )
                states[key] = reference
                inspect(row, reference, phase)
            while states or pending:
                if not pending and not stopped.is_set():
                    credential_boundary()
                # No extra review pool. All active callbacks share C=workers.
                # Selected-order refill is deterministic; provider completions
                # may overlap and provisional taxonomy callbacks own merging.
                if not stopped.is_set() and not credential_cut_due():
                    active_review = sum(
                        stage_name in {"review", "correction"}
                        for _, stage_name in pending.values()
                    )
                    for row in wave:
                        key = row["item_key"]
                        if key not in states or len(pending) >= workers:
                            continue
                        if credential_cut_due():
                            break
                        reference = states[key]
                        stage_name = inspect(row, reference, phase)["next_stage"]
                        if stage_name is None:
                            stage_items[key] = reference
                            del states[key]
                            continue
                        if (
                            stage_name in {"review", "correction"}
                            and active_review >= review_workers
                        ):
                            continue
                        future = pool.submit(
                            advance, row, reference, phase, stage_name, frozen
                        )
                        pending[future] = (key, stage_name)
                        del states[key]
                        if stage_name in {"review", "correction"}:
                            active_review += 1
                if not pending:
                    if states and not stopped.is_set() and credential_cut_due():
                        credential_boundary()
                        continue
                    n.require(stopped.is_set() or not states)
                    break
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                # Drain all owned futures on stop. No cancel(), resubmit or
                # stage retry. Keep returned real descriptors for reconciliation.
                for future in done:
                    key, stage_name = pending.pop(future)
                    try:
                        reference = future.result()
                        stage_items[key] = reference
                        if (
                            reference.get("status")
                            == "credential-epoch-boundary-required"
                        ):
                            n.require(reference["stage_callback_entered"] is False)
                            states[key] = reference["resume_input"]
                            continue
                        if reference.get("status") == "ineligible-before-provider":
                            # explicit finite local refusal, never seed/classify
                            continue
                        if reference.get("status") in {
                            "held-do-not-replay",
                            "not-admitted",
                        }:
                            stopped.set()
                            create_pause(root / "PAUSE")
                        if not stopped.is_set():
                            states[key] = reference
                    except Exception as error:
                        refusal = isolated_failure(error, key, stage_name, phase)
                        if refusal is not None:
                            stage_items[key] = refusal
                            continue
                        stopped.set()
                        create_pause(root / "PAUSE")
                        stage_items[key] = {
                            "item_key": key,
                            "status": "held-do-not-replay",
                            "outcome": "UNKNOWN",
                            "exception_class": type(error).__name__,
                            "exception_locations": exception_locations(error),
                            "failed_stage": stage_name,
                            "phase": phase,
                        }
                        n.save_new(
                            Path(config.get("held_output_dir", root))
                            / ("FINAL-HELD-" + key + ".json"),
                            stage_items[key],
                        )

        # Initial seeding adopts existing native science or selects the real
        # science actor on this SAME executor. It may NOT infer
        # missing history or grant old held/completed rows a new provider run.
        # The classifier dependency also owns an explicit final-pass membership
        # manifest; passive UNKNOWN and historical completed rows stay excluded
        # unless separately, explicitly admitted to the NEW classification pass.
        with ThreadPoolExecutor(max_workers=workers) as pool:
            try:
                for offset in range(0, len(scheduled_rows), wave_size):
                    if stopped.is_set():
                        break
                    drive(
                        pool,
                        scheduled_rows[offset : offset + wave_size],
                        "provisional",
                        None,
                    )
                if not stopped.is_set():
                    check_pause(root / "PAUSE")
                    admission()
                    closed = staged["close"](
                        tuple(stage_items[row["item_key"]] for row in scheduled_rows)
                    )
                    while True:
                        tasks = iter(staged["adjudications"](closed))
                        active = {}
                        adjudications = {}
                        exhausted = False
                        sequence_number = 0
                        while active or not exhausted:
                            if not active and not stopped.is_set():
                                credential_boundary()
                            while (
                                not exhausted
                                and not credential_cut_due()
                                and not stopped.is_set()
                                and len(active) < workers
                            ):
                                try:
                                    task = next(tasks)
                                except StopIteration:
                                    exhausted = True
                                    break
                                # Real finite native adjudication callback owns its
                                # versioned epoch-worker scope/borrow and exact request
                                # journal. It executes on THIS same C-bounded pool.
                                future = pool.submit(staged["adjudicate"], task)
                                active[future] = sequence_number
                                sequence_number += 1
                            if not active:
                                break
                            done, _ = wait(active, return_when=FIRST_COMPLETED)
                            for future in done:
                                number = active.pop(future)
                                try:
                                    adjudications[number] = future.result()
                                except Exception:
                                    stopped.set()
                                    create_pause(root / "PAUSE")
                            if stopped.is_set():
                                exhausted = True
                        if stopped.is_set():
                            raise RuntimeError(
                                "native epoch adjudication held; no reconcile/retry"
                            )
                        # freeze is now short, deterministic custody/CAS only. All
                        # category/model calls completed outside the shared lock.
                        frozen = staged["freeze"](
                            closed,
                            tuple(adjudications[i] for i in sorted(adjudications)),
                        )
                        if frozen.get("state") != "RECONCILIATION_COLLECTION_PENDING":
                            break
                        closed = frozen
                    final_rows = [
                        row
                        for row in scheduled_rows
                        if stage_items[row["item_key"]].get("status")
                        != "ineligible-before-provider"
                    ]
                    for offset in range(0, len(final_rows), wave_size):
                        if stopped.is_set():
                            break
                        drive(
                            pool,
                            final_rows[offset : offset + wave_size],
                            "reconciled",
                            frozen,
                        )
            except BaseException:
                stopped.set()
                create_pause(root / "PAUSE")
                raise
        # settled() is a read-only native terminal verifier/report projection,
        # not a callback allowed to finish effects after the executor closes.
        for row in scheduled_rows:
            key = row["item_key"]
            if key in stage_items:
                item = stage_items[key]
                if item.get("status") == "credential-epoch-boundary-required":
                    item = {
                        **item,
                        "status": "not-admitted",
                        "reason": "CREDENTIAL_GENERATION_EXPIRED",
                    }
                if item.get("status") not in {
                    "held-do-not-replay",
                    "ineligible-before-provider",
                    "not-admitted",
                }:
                    item = staged["settled"](row, item, stopped.is_set())
                items.append(item)
            else:
                items.append({"item_key": key, "status": "not-admitted"})
        return items

    for offset in range(0, len(scheduled_rows), wave_size):
        if stopped.is_set():
            break
        try:
            check_pause(root / "PAUSE")
            admission()
        except Exception as error:
            stopped.set()
            create_pause(root / "PAUSE")
            n.save_new(
                events / ("wave-" + str(offset) + "-not-admitted.json"),
                {
                    "status": "not-admitted-no-retry",
                    "exception_class": type(error).__name__,
                    "exception_locations": exception_locations(error),
                },
            )
            break
        wave = scheduled_rows[offset : offset + wave_size]
        # At most one finite wave is submitted. Exiting this
        # owner drains every running future before credentials close.
        if final_checkpoints is not None:
            n.require(set(final_checkpoints) <= {row["item_key"] for row in rows})
            n.require(continuation_record is not None)
            ready = [
                {
                    "item_key": row["item_key"],
                    "status": "science-ready-not-final",
                    "run_dir": final_checkpoints[row["item_key"]]["run_dir"],
                    "science_receipt": final_checkpoints[row["item_key"]][
                        "science_receipt"
                    ],
                    "science_reused": True,
                }
                for row in wave
                if row["item_key"] in final_checkpoints
            ]
            for item in ready:
                checkpoint = final_checkpoints[item["item_key"]]
                if checkpoint["mode"] == "completed-preserved":
                    from millefeuille.domain.ordinary_mixed_resume import (
                        verify_completed_checkpoint,
                    )

                    completed = verify_completed_checkpoint(checkpoint)
                    n.require(completed["science_receipt"] == item["science_receipt"])
                    item.update(
                        status=completed["status"],
                        final_receipt=checkpoint["completed_reference"],
                        completion_reused=True,
                    )
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(science, row)
                    for row in wave
                    if row["item_key"] not in final_checkpoints
                ]
                try:
                    ready.extend(future.result() for future in as_completed(futures))
                except BaseException:
                    stopped.set()
                    create_pause(root / "PAUSE")
                    raise
        else:
            n.require(continuation_record is None)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(science, row) for row in wave]
                try:
                    ready = [future.result() for future in as_completed(futures)]
                except BaseException:
                    stopped.set()
                    create_pause(root / "PAUSE")
                    raise
        items.extend(ready)
        if stopped.is_set():
            break
        for item in sorted(ready, key=lambda r: r["item_key"]):
            if item["status"] != "science-ready-not-final":
                continue
            if final_checkpoints is not None and item["item_key"] in final_checkpoints:
                checkpoint = final_checkpoints[item["item_key"]]
                if checkpoint["mode"] == "completed-preserved":
                    from millefeuille.domain.deferred_final import verify_completed

                    # Read-only reuse, before scope/borrow/final actor creation.
                    # No classification, finalization, receipt write or PDF action.
                    completion = checkpoint["completed_reference"]
                    try:
                        verified = verify_completed(completion)
                        n.require(
                            verified["science_receipt"] == item["science_receipt"]
                        )
                        n.require(
                            verified["status"]
                            == "scientific-publication-verified-no-local-pdf"
                        )
                    except BaseException:
                        stopped.set()
                        create_pause(root / "PAUSE")
                        raise
                    item.update(
                        status=verified["status"],
                        final_receipt=completion,
                        completion_reused=True,
                    )
                    continue
            final_actor_started = None
            try:
                check_pause(root / "PAUSE")
                admission()
                if (
                    final_checkpoints is not None
                    and item["item_key"] in final_checkpoints
                ):
                    n.require(continuation_record is not None)
                    final_actor_started = time.monotonic()
                    n.save_new(
                        events / (item["item_key"] + "-start.json"),
                        {
                            "item_key": item["item_key"],
                            "library_id": config["library_id"],
                            "intent": config.get("invocation_intent"),
                            "selection": config.get("selection_ref"),
                            "phase": "final-only",
                            "science_reused": True,
                            "science_receipt": item["science_receipt"],
                            "checkpoint": final_checkpoints[item["item_key"]],
                            "continuation_record": continuation_record,
                            "started": final_actor_started,
                        },
                    )
                with scope(
                    next(row for row in rows if row["item_key"] == item["item_key"])
                ):
                    result = finalize(
                        item["science_receipt"]["path"],
                        config["taxonomy_store"],
                        writeback=config["writeback"],
                        keep_pdf=(
                            config.get("keep_pdf", False)
                            if keep_pdf is None
                            else keep_pdf
                        ),
                        keep_reason=keep_reason,
                        memory_dir=config.get("memory_dir"),
                        max_revision_rounds=config.get("max_revision_rounds", 1),
                        historical=[Path(p) for p in config["historical_taxonomy"]],
                        **(
                            {"mixed_continuation": continuation_record}
                            if final_checkpoints is not None
                            and item["item_key"] in final_checkpoints
                            and final_checkpoints[item["item_key"]]["mode"]
                            == "sealed-science-resume"
                            else {}
                        ),
                        **(
                            {
                                "final_checkpoint": final_checkpoints[item["item_key"]],
                                "continuation_record": continuation_record,
                            }
                            if final_checkpoints is not None
                            and item["item_key"] in final_checkpoints
                            and final_checkpoints[item["item_key"]]["mode"]
                            != "sealed-science-resume"
                            else {}
                        ),
                    )
                item["status"] = result["status"]
                final = (
                    Path(item["science_receipt"]["path"]).parent
                    / "deferred-final-completed.json"
                )
                item["final_receipt"] = state_ref(final)
                if publication_success(item["status"]):
                    from millefeuille.domain.deferred_final import verify_completed

                    verified = verify_completed(item["final_receipt"])
                    n.require(verified["status"] == item["status"])
            except Exception as exc:
                stopped.set()
                create_pause(root / "PAUSE")
                item.update(
                    status="held-do-not-replay",
                    outcome="UNKNOWN",
                    exception_class=type(exc).__name__,
                    exception_locations=exception_locations(exc),
                )
                n.save_new(
                    Path(config.get("held_output_dir", root))
                    / ("FINAL-HELD-" + item["item_key"] + ".json"),
                    item,
                )
                break
            finally:
                if final_actor_started is not None:
                    n.save_new(
                        events / (item["item_key"] + "-end.json"),
                        {
                            "item_key": item["item_key"],
                            "library_id": config["library_id"],
                            "phase": "final-only",
                            "science_reused": True,
                            "started": final_actor_started,
                            "ended": time.monotonic(),
                            "status": item["status"],
                        },
                    )
    present = {item["item_key"] for item in items}
    for key, checkpoint in (final_checkpoints or {}).items():
        if key not in present:
            retained = {
                "item_key": key,
                "status": "science-ready-not-final",
                "science_receipt": checkpoint["science_receipt"],
                "science_reused": True,
            }
            if checkpoint["mode"] == "completed-preserved":
                from millefeuille.domain.ordinary_mixed_resume import (
                    verify_completed_checkpoint,
                )

                completed = verify_completed_checkpoint(checkpoint)
                retained.update(
                    status=completed["status"],
                    final_receipt=checkpoint["completed_reference"],
                    completion_reused=True,
                )
            items.append(retained)
            present.add(key)
    items.extend(
        {"item_key": row["item_key"], "status": "not-admitted"}
        for row in rows
        if row["item_key"] not in present
    )
    return items


def execute(permit, slots, permit_path):
    from millefeuille.cli.standalone import writeback_preflight
    from millefeuille.credentials import (
        command_credential_scope,
        credential_source,
        credential_value,
        worker_credential_scopes,
    )
    from millefeuille.domain import native_sdk_bridge as bridge
    from millefeuille.domain.pipeline_guards import (
        fence,
    )

    root = n.safe_path(permit["output_dir"])
    n.require(os.environ.get("ZOTERO_LIBRARY_ID") == permit["library_id"])
    n.require(credential_source() == "gcp-runtime")
    n.require(os.environ.get(bridge.ENV, bridge.PROFILE) == bridge.PROFILE)
    from functools import partial

    from millefeuille.domain.deferred_execution import admitted_scope

    reference_bytes = n.canonical(state_ref(permit_path))
    callback = partial(invocation_check, permit_path, reference_bytes)
    roots = tuple(checked(permit["inventory"])["roots"])
    workers = min(slots, 4)
    with (root / "parallel-stage-owner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        n.require(admit(permit_path, slots) == permit)
        n.save_new(
            root / "PARALLEL-ATTEMPT.json",
            {
                "permit": state_ref(permit_path),
                "automatic_retry": False,
                "science_workers": workers,
                "final_workers": 1,
            },
        )
        policy = {
            "concurrency": workers,
            "max_revision_rounds": 1,
            "selected_keys": [r["item_key"] for r in permit["selected"]],
            "max_papers": len(permit["selected"]),
        }
        n.save_new(root / "PIPELINE-POLICY.json", policy)
        fence(
            n.safe_path(permit["taxonomy_store"]),
            permit["authority"]["path"],
            policy["selected_keys"],
            policy,
        )
        events = root / "science-observations"
        events.mkdir(mode=0o700)
        stopped = threading.Event()
        previous = os.environ.get(bridge.ENV)
        level = logging.getLogger("httpx").level
        os.environ[bridge.ENV] = bridge.PROFILE
        logging.getLogger("httpx").setLevel(logging.WARNING)
        items = []
        try:
            with command_credential_scope(
                process_args(
                    permit, permit["selected"][0], deferred=False, keep_pdf=True
                ),
                "process",
            ) as owner:
                # Pin one current generation and preflight every final write key
                # before any provider spend. No worker session reopens it.
                n.require(bool(credential_value("ZOTERO_READ_KEY", stage="discovery")))
                n.require(bool(credential_value("MISTRAL_API_KEY", stage="ocr")))
                n.require(bool(credential_value("OPENAI_API_KEY", stage="decisions")))
                if permit["writeback"]:
                    for row in permit["selected"]:
                        writeback_preflight(
                            process_args(permit, row, deferred=False, keep_pdf=True)
                        )
                with worker_credential_scopes(owner) as borrow:
                    items = coordinate(
                        permit,
                        permit["selected"],
                        workers=workers,
                        wave_size=workers,
                        borrow=borrow,
                        scope=lambda row: admitted_scope(
                            callback, permit, row["item_key"], roots, reference_bytes
                        ),
                        admission=lambda: window(permit),
                        events=events,
                        stopped=stopped,
                        keep_pdf=True,
                        keep_reason="legacy-strict-managed",
                    )
            observations = science_observations(items)
            overlap = observed_overlap(observations)
            completed = len(items) == len(permit["selected"]) and all(
                publication_success(i["status"])
                if permit["writeback"]
                else i["status"] == "local-processing-complete"
                for i in items
            )
            report = {
                "schema": "millefeuille-ordinary-parallel-result/v2",
                "status": "all-completed"
                if completed
                else "stopped-with-retained-work",
                "total_slots": slots,
                "science_workers": workers,
                "final_workers": 1,
                "observed_parallel_science": overlap,
                "overlap_kind": "actual-science-stage-intervals",
                "physical_sdk_request_overlap": "UNKNOWN",
                "science_observations": observations,
                "independent_remote_readback": completed and permit["writeback"],
                "source_pins": source_pins(),
                "items": items,
                "automatic_retry": False,
                "cleanup": bool(cleanup_counts(items)["source_pdf_retired_items"]),
                **cleanup_counts(items),
                "retention_policy": "legacy-strict-managed-keeps-originals",
            }
            n.save_new(root / "PARALLEL-RESULT.json", report)
            return report
        finally:
            logging.getLogger("httpx").setLevel(level)
            if previous is None:
                os.environ.pop(bridge.ENV, None)
            else:
                os.environ[bridge.ENV] = previous


def execute_ordinary(args):
    """Public full-batch adapter; owns one real command credential scope."""
    try:
        from millefeuille.domain.ordinary_batch import execute as ordinary_execute

        report = ordinary_execute(args)
        print(json.dumps(report))
        return report["exit_code"]
    except Exception as exc:
        from millefeuille.utils.progress import native_progress

        native_progress(
            "result", "failed", exception_class=type(exc).__name__, exit_code=2
        )
        from millefeuille.credential_provisioning import public_failure

        print(
            json.dumps(
                {
                    "status": "blocked-no-retry",
                    "exception_class": type(exc).__name__,
                    "runtime_acceptance": "not-claimed",
                    **public_failure(exc),
                }
            ),
            file=sys.stderr,
        )
        return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--permit", type=Path, required=True)
    parser.add_argument("--total-slots", type=capacity, default=2)
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args(argv)
    try:
        value = n.load(n.safe_path(args.permit))
        if args.plan and value["schema_version"] == LEGACY:
            selection(value)
            print(
                json.dumps(
                    {
                        "status": "historical-permit-observation-only",
                        "provider_calls": 0,
                        "files_written": 0,
                        "execution_authority": False,
                    }
                )
            )
            return 0
        permit = admit(args.permit, args.total_slots)
        if args.plan:
            print(
                json.dumps(
                    {
                        "status": "validated-plan-no-reservations",
                        "provider_calls": 0,
                        "files_written": 0,
                        "science_workers": min(args.total_slots, 4),
                        "final_workers": 1,
                        "runtime_acceptance": "not-claimed",
                    }
                )
            )
            return 0
        result = execute(permit, args.total_slots, args.permit)
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "automatic_retry": False,
                    "observed_parallel_science": result["observed_parallel_science"],
                }
            )
        )
        return 0 if result["status"] == "all-completed" else 2
    except Exception as exc:
        print(
            json.dumps(
                {"status": "blocked-no-retry", "exception_class": type(exc).__name__}
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
