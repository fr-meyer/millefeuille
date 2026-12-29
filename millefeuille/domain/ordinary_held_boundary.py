"""Positive historical held cuts, never a blanket UNKNOWN retry permission.

Inspection is data-only. Adoption requires the opaque current terminal observation
and both native root owners, and appends only to the NEW invocation. Original
holds, reservations, provider receipts and science are never modified here.
"""

import ast
import copy
import hashlib
import os
from pathlib import Path

from millefeuille.domain import ordinary_stopped_terminal as terminal
from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.ordinary_retained import pin, ref
from millefeuille.domain.parallel_stage_receipts import checked

SCHEMA = "millefeuille-native-held-boundary-assessment/v1"
ADOPTION = "millefeuille-native-held-boundary-adoption/v1"
FIRST_OCR = "FIRST_PROVIDER_ADMISSION_FROM_DOWNLOADED_SOURCE"
DOWNLOAD = "RESERVED_DOWNLOAD_CONTINUATION"
FINAL_ONLY = "SEALED_SCIENCE_CLASSIFICATION_ONLY"
INITIAL = "POSITIVE_PRE_ADMISSION_PAUSE"
REVIEW_GATE = "EXISTING_SCIENTIFIC_REVISION_BOUND"
UNKNOWN = "UNPROVEN_HELD_BOUNDARY"


def require(value, reason):
    if not value:
        raise n.WritebackError("held-boundary:" + reason)


def _read(reference):
    if "custody" in reference:
        pin(reference)
    return checked({k: reference[k] for k in ("path", "sha256")})


def _locations(item):
    return [
        row
        for group in item.get("exception_locations", [])
        for row in group.get("locations", [])
    ]


def _has_location(item, file, function):
    return any(
        row.get("file") == file and row.get("function") == function
        for row in _locations(item)
    )


def _source_file(plan, record, relative):
    """Find exact original bytes, never substitute today's line numbering."""
    pins = record["execution_source_pins"]
    roots = [record.get("mixed_plan", {}).get("execution_source_root")]
    roots += [
        d["source_root"]
        for d in plan["terminal_recovery"]["facts"]["reader_descriptors"]
    ]
    for root in dict.fromkeys(roots):
        if root is None:
            continue
        path = n.safe_path(Path(root) / relative)
        if not path.is_file():
            continue
        from millefeuille.domain.evidence_reads import read_bytes

        reference = ref(path)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME)
        with os.fdopen(fd, "rb") as stream:
            status = os.fstat(stream.fileno())
            require(not status.st_mode & 0o022, "nonpublic-writable-original-source")
            raw = read_bytes(stream, status)
        pin(reference)
        require(n.sha(raw) == reference["sha256"], "source-read-custody")
        if n.sha(raw) == pins[relative]:
            return reference, ast.parse(raw)
    raise n.WritebackError(
        "held-boundary:original-producer-bytes-unavailable:" + relative
    )


def _call(node, name):
    return isinstance(node, ast.Call) and ast.unparse(node.func) == name


def _provider_ordering(plan, record):
    """Mandatory durable intent BEFORE each actual request in original producer."""
    reference, tree = _source_file(
        plan, record, "millefeuille/clients/direct_mistral.py"
    )
    pairs = (
        ("upload-started.json", "client.files.upload"),
        ("ocr-started.json", "client.ocr.process"),
    )
    for marker, provider in pairs:
        require(
            sum(_call(node, provider) for node in ast.walk(tree)) == 1,
            "single-original-provider-callsite",
        )
        matched = False
        for block in ast.walk(tree):
            body = getattr(block, "body", None)
            if not isinstance(body, list):
                continue
            for index, statement in enumerate(body):
                if not isinstance(statement, ast.Expr) or not _call(
                    statement.value, "_json"
                ):
                    continue
                call = statement.value
                if not call.args or marker not in ast.unparse(call.args[0]):
                    continue
                matched |= any(
                    any(_call(node, provider) for node in ast.walk(following))
                    for following in body[index + 1 :]
                )
        require(matched, "original-durable-intent-precedes-provider")
    return reference


def _paused_stage(plan, record, item):
    require(item.get("exception_class") == "Paused", "positive-paused-stage")
    require(
        _has_location(item, "pipeline_guards.py", "stage")
        and _has_location(item, "deferred_execution.py", "admitted_stage")
        and _has_location(item, "pipeline_guards.py", "check_pause"),
        "actual-pre-yield-admission-trace",
    )
    reference, tree = _source_file(
        plan, record, "millefeuille/domain/deferred_execution.py"
    )
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "admitted_stage"
    )
    calls = [node for node in ast.walk(function) if _call(node, "admit_path")]
    yields = [node for node in ast.walk(function) if isinstance(node, ast.Yield)]
    lines = [
        row["line"]
        for row in _locations(item)
        if row.get("file") == "deferred_execution.py"
        and row.get("function") == "admitted_stage"
    ]
    require(
        len(calls) == 1
        and yields
        and calls[0].lineno in lines
        and calls[0].lineno < min(node.lineno for node in yields),
        "pause-inside-original-stage-entry-before-yield",
    )
    return reference


def _old_worker(plan, adoption, key):
    start_ref, end_ref = adoption["previous_start"], adoption["previous_end"]
    start, end = _read(start_ref), _read(end_ref)
    require(
        start["item_key"] == key
        and start["intent"] == plan["intent"]
        and start["selection"] == plan["selection"]
        and end["started"] == start["monotonic"] <= end["ended"],
        "genuine-closed-original-worker-events",
    )
    path = Path(start_ref["path"]).parent.parent / "mixed-wave-continuation.json"
    reference = plan["terminal_recovery"]["facts"]["closed_metadata_fullrefs"][
        str(path)
    ]
    record = _read(reference)
    require(
        record["intent"] == plan["intent"] and record["selection"] == plan["selection"],
        "original-worker-source-generation",
    )
    return record, [start_ref, end_ref, reference]


def _source(plan, adoption, row):
    """Rehash only the authentic retained source; preserve all access metadata."""
    paper, run = Path(adoption["paper"]), Path(adoption["run"])
    binding = _read(adoption["files"][str(paper / "reservation.json")])
    require(
        binding["item_key"] == row["item_key"]
        and binding["attachment_key"] == row["attachment_key"]
        and run == paper / "runs" / binding["run_id"],
        "original-selected-reservation-and-run",
    )
    selected = _read(adoption["files"][str(run / "00-selected.json")])
    require(
        selected["item"]["key"] == row["item_key"]
        and selected["attachment"]["key"] == row["attachment_key"]
        and selected["attachment"]["data"]["parentItem"] == row["item_key"]
        and selected["attachment"]["data"]["md5"] == row["expected_pdf_md5"],
        "positive-selected-parent-attachment-md5",
    )
    path = paper / "source.pdf"
    if str(path) not in adoption["files"]:
        return binding, None
    reference = adoption["files"][str(path)]
    pin(reference)
    data = n.read_bytes(path)
    manifest = _read(adoption["files"][str(paper / "manifest.json")])
    require(
        n.sha(data) == reference["sha256"] == manifest["source"]["sha256"]
        and len(data) == row["expected_pdf_size"] == manifest["source"]["byte_size"]
        and hashlib.md5(data, usedforsecurity=False).hexdigest()
        == row["expected_pdf_md5"],
        "retained-bytes-original-selection-and-manifest",
    )
    return binding, reference


def _cold_admission(plan, adjudication, adjudication_ref, started_ref):
    # Only the exact admission already sealed by the terminal reader. The
    # current effect verifier must NOT be made to accept an old source epoch.
    from millefeuille.domain.retained_native_metadata import qualify_source

    key = adjudication["item_key"]
    sealed = plan["terminal_recovery"]["facts"]["historical_admissions"][key]
    require(
        sealed == {k: started_ref[k] for k in ("path", "sha256")},
        "sealed-historical-admission",
    )
    started = _read(started_ref)
    context = _read(adjudication["context"])
    recipe = _read(context["recipe"])
    require(
        started["schema"] == "millefeuille-native-pdf-readmission-started/v1"
        and adjudication["schema"] == "millefeuille-native-pdf-refusal-adjudication/v1"
        and started["adjudication"]
        == {k: adjudication_ref[k] for k in ("path", "sha256")}
        and started["item_key"] == context["item_key"] == key
        and started["admission_identity"]
        == context["admission_identity"]
        == adjudication["admission_identity"]
        and started["automatic_retry"] is False
        and started["state"] == "ADMITTED_AWAITING_FIRST_NATIVE_STAGE"
        and recipe["original_intent"] == plan["intent"]
        and recipe["selection"] == plan["selection"]
        and recipe["execution_source_pins"] == adjudication["execution_source_pins"]
        and recipe["current_invocation"] == adjudication["current_invocation"]
        and context["stage_root"] == adjudication["stage_root"]
        and adjudication["original_run"] == plan["adopted"][key]["run"]
        and adjudication["old_actor"]
        == {
            "start": plan["adopted"][key]["previous_start"],
            "end": plan["adopted"][key]["previous_end"],
        }
        and Path(adjudication["stage_root"])
        == Path(adjudication["original_run"])
        / "document-readmissions"
        / adjudication["admission_identity"]
        and Path(started_ref["path"])
        == Path(adjudication["stage_root"]) / "ADMISSION-STARTED.json",
        "cold-original-adjudication-recipe-context-crosslinks",
    )
    sources = [
        d
        for d in plan["terminal_recovery"]["facts"]["reader_descriptors"]
        if d["source_pins"] == recipe["execution_source_pins"]
    ]
    require(sources, "complete-original-adjudication-source-present")
    qualify_source(sources[0]["source_root"], sources[0]["source_pins"])


def _pre_admission_ordering(plan, item):
    record = _read(plan["terminal_recovery"]["facts"]["record"])
    reference, tree = _source_file(plan, record, "millefeuille/cli/deferred_batch.py")
    locations = [
        row for row in _locations(item) if row.get("file") == "deferred_batch.py"
    ]
    matches = []
    for frame in locations:
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.FunctionDef)
                and node.name == frame["function"]
                and any(
                    _call(call, "check_pause") and call.lineno == frame["line"]
                    for call in ast.walk(node)
                )
            ):
                matches.append((frame, node))
    require(len(matches) == 1, "exact-original-pre-admission-dispatch-frame")
    frame, function = matches[0]
    pauses = [
        node
        for node in ast.walk(function)
        if _call(node, "check_pause") and node.lineno == frame["line"]
    ]
    effects = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and ast.unparse(node.func)
        in {"science", "callback_scope", "self.engine.callback_scope"}
    ]
    require(
        len(pauses) == 1
        and effects
        and all(node.lineno > pauses[0].lineno for node in effects),
        "original-pause-before-science-or-callback",
    )
    return reference


def _terminal_event(plan, key, stage):
    facts = plan["terminal_recovery"]["facts"]
    previous = Path(facts["previous"])
    refs = [
        facts["closed_metadata_fullrefs"][str(previous / "events" / (key + suffix))]
        for suffix in ("-stage-000001-start.json", "-stage-000001-end.json")
    ]
    start, end = map(_read, refs)
    require(
        start["item_key"] == end["item_key"] == key
        and start["stage"] == end["stage"] == stage
        and start["input"] == end["input"]
        and start["intent"] == end["intent"] == plan["intent"]
        and start["selection"] == end["selection"] == plan["selection"]
        and start["event_kind"] == "stage-start"
        and end["event_kind"] == "stage-end"
        and start["started"] == end["started"] <= end["ended"]
        and end["exception_class"] == "Paused"
        and end["output"] is None,
        "actual-terminal-pre-dispatch-paired-events",
    )
    return start, refs


def inspect_held_boundaries(plan):
    """Read-only assessment from an authenticated native terminal plan.

    A serialized plan is diagnostic input, NOT a capability. Live adoption below
    rederives it from the opaque current observation under BOTH native locks.
    """
    from millefeuille.domain import ordinary_mixed_resume as mixed
    from millefeuille.domain.ordinary_continue import census, check_download
    from millefeuille.domain.ordinary_terminal_result_resume import KIND

    require(plan["metadata_only_recovery"]["kind"] == KIND, "typed-current-result-cut")
    facts = plan["terminal_recovery"]["facts"]
    require(
        facts["execution_authority"] is False and facts["automatic_retry"] is False,
        "historical-denial-not-authority",
    )
    intent, selection, result = map(
        _read, (plan["intent"], plan["selection"], facts["result"])
    )
    require(
        result["intent"] == plan["intent"] and result["selection"] == plan["selection"],
        "original-result-lineage",
    )
    require(
        intent["keys"] == [row["item_key"] for row in selection["candidates"]],
        "original-exact-selection",
    )
    rows = {row["item_key"]: row for row in selection["candidates"]}
    items = {item["item_key"]: item for item in result["items"]}
    require(
        all(
            items[key] == item and item["outcome"] == "UNKNOWN"
            for key, item in plan["passive_items"].items()
        ),
        "old-unknown-records-stay-exact",
    )
    for actor in facts["closed_actors"]:
        terminal._actor_gone(actor)
    # Full historical root closure is checked, including unrelated control files.
    files, directories = terminal._scan(Path(intent["output_dir"]))
    require(
        {
            path: full
            for path, full in files.items()
            if Path(path) != Path(intent["output_dir"]) / "PAUSE"
        }
        == facts["closed_metadata_fullrefs"],
        "complete-root-file-custody-before-assessment",
    )
    require(
        directories == plan["output_directories"], "complete-root-directory-custody"
    )
    assessments = []
    for key, item in plan["passive_items"].items():
        row, adoption = rows[key], plan["adopted"].get(key)
        kind, evidence, source, next_stage = UNKNOWN, [], None, None
        review_gate = None
        hold = (adoption or {}).get("passive_checkpoint", {}).get("hold")
        if hold is None:
            hold = facts["closed_metadata_fullrefs"][
                str(Path(facts["previous"]) / "held" / ("FINAL-HELD-" + key + ".json"))
            ]
        require(_read(hold) == item, "immutable-original-unknown-hold")
        evidence.append(hold)
        if item.get("exception_class") == "ScientificUnresolved":
            # Revision/review outcomes never become a new scientific round here.
            kind = REVIEW_GATE
            require(adoption is not None, "retained-unresolved-science")
            reviews = [
                full
                for path, full in adoption["files"].items()
                if Path(path).name == "review-outcome.json"
            ]
            decisions = [_read(full)["decision"] for full in reviews]
            revisions = sorted(
                {
                    int(
                        Path(path)
                        .relative_to(Path(adoption["run"]) / "revisions")
                        .parts[0]
                    )
                    for path in adoption["files"]
                    if Path(path).is_relative_to(Path(adoption["run"]) / "revisions")
                }
            )
            require(
                reviews
                and decisions[-1] != "PASS"
                and revisions
                and max(revisions) >= intent["max_revision_rounds"],
                "genuine-exhausted-review-revision-bound",
            )
            review_gate = {
                "retained_revisions": revisions,
                "review_decisions": decisions,
                "max_revision_rounds": intent["max_revision_rounds"],
                "new_revision_round": False,
            }
            evidence += reviews
            if item.get("science_receipt"):
                _read(item["science_receipt"])
                evidence.append(item["science_receipt"])
        elif adoption is not None:
            binding, source = _source(plan, adoption, row)
            record, worker_refs = _old_worker(plan, adoption, key)
            evidence += worker_refs
            paper, run = Path(adoption["paper"]), Path(adoption["run"])
            relative = {
                str(Path(path).relative_to(paper)) for path in adoption["files"]
            }
            prefix = "runs/" + run.name + "/"
            base = {
                "reservation.json",
                prefix + "00-selected.json",
                prefix + "01-download-started.json",
            }
            adjudications = [
                full
                for path, full in adoption["files"].items()
                if Path(path).name == "ADJUDICATION.json"
            ]
            if (
                adoption.get("final_checkpoint")
                and item.get("failed_stage") == "classify_provisional"
            ):
                mixed.validate_passive(adoption, row, plan["operator_config"])
                event, event_refs = _terminal_event(plan, key, "classify_provisional")
                checkpoint = adoption["final_checkpoint"]
                _read(checkpoint["science_receipt"])
                evidence += event_refs + [event["input"], checkpoint["science_receipt"]]
                kind, next_stage = FINAL_ONLY, "classify_provisional"
            elif adjudications:
                require(
                    len(adjudications) == 1 and source is not None,
                    "one-real-first-admission",
                )
                adjudication = _read(adjudications[0])
                started_ref = adoption["files"][
                    str(
                        Path(adjudications[0]["path"]).parent / "ADMISSION-STARTED.json"
                    )
                ]
                _cold_admission(plan, adjudication, adjudications[0], started_ref)
                require(
                    adjudication["kind"]
                    == "FIRST_PROVIDER_ADMISSION_AFTER_FALSE_LOCAL_REFUSAL"
                    and adjudication["provider_dispatch"] == "NOT_STARTED"
                    and adjudication["historical_outcome_unchanged"] is True
                    and adjudication["intent"] == plan["intent"]
                    and adjudication["selection"] == plan["selection"]
                    and adjudication["original_source"]["sha256"] == source["sha256"],
                    "positive-existing-source-bound-adjudication",
                )
                # No arbitrary suffix and no actual request-intent may hide here.
                extra = {
                    "manifest.json",
                    "source.pdf",
                    prefix + "01-download-verified.json",
                    prefix + "02-ocr-started.json",
                    prefix + "ocr/direct-mistral/DOCUMENT-FAILURE.json",
                    str(Path(adjudications[0]["path"]).relative_to(paper)),
                    str(Path(started_ref["path"]).relative_to(paper)),
                }
                observations = {
                    path
                    for path in relative
                    if path.startswith("pipeline-observations/")
                }
                require(
                    relative == base | extra | observations,
                    "closed-first-admission-tree",
                )
                evidence += [
                    adjudications[0],
                    started_ref,
                    _provider_ordering(plan, record),
                ]
                kind, next_stage = FIRST_OCR, "ocr"
            elif source is not None and relative == base | {
                "manifest.json",
                "source.pdf",
                prefix + "01-download-verified.json",
                prefix + "02-ocr-started.json",
            }:
                ordering = _paused_stage(plan, record, item)
                marker = _read(adoption["files"][str(run / "02-ocr-started.json")])
                require(
                    marker["source_sha256"] == source["sha256"]
                    and marker["run_id"] == run.name,
                    "non-provider-stage-marker-source",
                )
                evidence += [ordering, _provider_ordering(plan, record)]
                kind, next_stage = FIRST_OCR, "ocr"
            elif source is None and relative == base:
                require(
                    item.get("exception_class") == "TimeoutError"
                    and _has_location(item, "paper_intake.py", "_get"),
                    "positive-raw-download-timeout",
                )
                value = {
                    **adoption,
                    "run_id": run.name,
                    "census": census(paper),
                    "binding": binding,
                }
                check_download(value)
                evidence.append(_provider_ordering(plan, record))
                kind, next_stage = DOWNLOAD, "download"
        elif (
            item.get("failed_stage") == "science"
            and item.get("exception_class") == "Paused"
        ):
            event, event_refs = _terminal_event(plan, key, "science")
            seed = _read(event["input"])
            require(
                seed["schema"] == "millefeuille-native-intake-seed/v1"
                and seed["row"] == row
                and seed["execution_authority"] is False
                and seed["next_stage"] == "science"
                and not os.path.lexists(
                    Path(intent["output_dir"])
                    / ("user-" + intent["library_id"] + "-" + key)
                )
                and _has_location(item, "pipeline_guards.py", "check_pause")
                and not _has_location(item, "deferred_execution.py", "callback_scope"),
                "positive-seed-pause-before-callback-not-namespace-absence",
            )
            evidence += event_refs + [
                event["input"],
                seed["recipe"],
                seed["guard"],
                _pre_admission_ordering(plan, item),
            ]
            kind, next_stage = INITIAL, "science"
        assessments.append(
            {
                "item_key": key,
                "kind": kind,
                "next_stage": next_stage,
                "selected_source": {
                    name: row[name]
                    for name in (
                        "attachment_key",
                        "expected_pdf_md5",
                        "expected_pdf_size",
                    )
                },
                "source": source,
                "original_adoption": copy.deepcopy(adoption),
                "scientific_review_gate": review_gate,
                "historical_hold": hold,
                "historical_item": copy.deepcopy(item),
                "evidence": evidence,
                "historical_outcome_unchanged": True,
                "ocr_replay": False,
                "summary_replay": False,
                "new_revision_round": False,
                "execution_authority": False,
            }
        )
    return {
        "schema": SCHEMA,
        "intent": plan["intent"],
        "selection": plan["selection"],
        "result": facts["result"],
        "previous": facts["previous"],
        "assessments": assessments,
        "old_unknown_records_unchanged": True,
        "execution_authority": False,
        "automatic_retry": False,
    }


def _prepare_adoption(
    observation, *, successor_intent, successor_selection, successor_root_owner_fd
):
    """Recompute under both owners; no caller-supplied assessment is accepted."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_batch import native_root_lock_identity

    terminal.revalidate(observation)
    assessment = inspect_held_boundaries(observation.plan)
    intent, selected = _read(successor_intent), _read(successor_selection)
    root = n.safe_path(intent["output_dir"])
    native_root_lock_identity(successor_root_owner_fd, root)
    require(
        root != observation.root,
        "new-campaign-not-reinterpretation-of-original-selection",
    )
    invocation = n.safe_path(successor_intent["path"]).parent
    require(
        invocation.parent == root / "ordinary-invocations"
        and Path(successor_intent["path"]).name == "intent.json"
        and Path(successor_selection["path"]) == invocation / "selection.json"
        and intent["library_id"] == _read(observation.plan["intent"])["library_id"],
        "owned-new-intent-selection-and-library",
    )
    rows = {row["item_key"]: row for row in selected["candidates"]}
    require(
        len(rows) == len(selected["candidates"])
        and intent["keys"] == [row["item_key"] for row in selected["candidates"]],
        "unique-exact-new-campaign-membership",
    )
    imported = []
    for item in assessment["assessments"]:
        if item["item_key"] not in rows:
            continue
        row = rows[item["item_key"]]
        require(
            all(row[name] == value for name, value in item["selected_source"].items()),
            "fresh-selected-source-identities-unchanged",
        )
        imported.append(item)
    payload = {
        "schema": ADOPTION,
        "predecessor": assessment,
        "successor_intent": successor_intent,
        "successor_selection": successor_selection,
        "execution_source_pins": source_pins(),
        "imported": imported,
        "historical_outcomes_unchanged": True,
        "execution_authority": False,
        "automatic_retry": False,
        "new_revision_round": False,
    }
    terminal.revalidate(observation)
    native_root_lock_identity(successor_root_owner_fd, root)
    path = invocation / ("held-boundary-adoption-" + n.digest(payload) + ".json")
    return path, payload


def adopt_held_boundaries(observation, **successor):
    """Append a linked assessment to the NEW campaign, never release old holds.

    Keyword arguments: successor_intent, successor_selection (pinned refs),
    successor_root_owner_fd. Both native owners must remain held by the caller.
    A receipt is provenance, NOT a worker capability. Ordinary current per-item
    admission/effect scopes must enforce the returned next_stage constraints.
    """
    path, payload = _prepare_adoption(observation, **successor)
    if os.path.lexists(path):
        reference = ref(path)
        require(_read(reference) == payload, "existing-adoption-exact-readback")
        return reference
    # O_EXCL + fsync. Never overwrite or repair a partial/existing receipt.
    n.save_new(path, payload)
    reference = ref(path)
    require(_read(reference) == payload, "new-adoption-exact-readback")
    return reference


def verify_held_boundary_adoption(reference, observation, **successor):
    """Cold readback with fresh custody, exact source and both native owners."""
    path, payload = _prepare_adoption(observation, **successor)
    require(
        Path(reference["path"]) == path and _read(reference) == payload,
        "linked-successor-adoption-readback",
    )
    return copy.deepcopy(payload)


def verified_prior_outcome_adapter(observation, adoption_reference=None, **successor):
    """Code-owned full_scope_reuse callback, only after opaque/readback proof.

    Without adoption_reference, original receipts are independently rederived
    and read back for read-only NEW campaign planning. With a reference, the NEW
    adoption is read back too. Both forms require the real opaque observation;
    neither is a worker capability. Caller owns root locking and actual adoption.
    No orchestration/write occurs here. Pass as verifier=... for all nine kinds;
    boundary_adapter=... alone cannot qualify the classification-only science.
    """
    from millefeuille.domain.full_scope_reuse import VerifiedPriorOutcome

    terminal.revalidate(observation)  # Reject serialized plan/receipt authority.
    frozen_reference = copy.deepcopy(adoption_reference)
    frozen_successor = copy.deepcopy(successor)
    if frozen_reference is None:
        require(not successor, "readonly-adapter-has-no-successor-effect-context")
        original = inspect_held_boundaries(observation.plan)
        _read(original["result"])
        _read(observation.facts["terminal_result_history"]["prior_terminal_closure"])
        entries = original["assessments"]
        library = _read(original["intent"])["library_id"]

        def readback():
            terminal.revalidate(observation)
            fresh = inspect_held_boundaries(observation.plan)
            require(fresh == original, "readonly-opaque-original-receipt-readback")
            return fresh["assessments"]
    else:
        payload = verify_held_boundary_adoption(
            frozen_reference, observation, **frozen_successor
        )
        entries = payload["imported"]
        library = _read(payload["successor_intent"])["library_id"]

        def readback():
            return verify_held_boundary_adoption(
                frozen_reference, observation, **frozen_successor
            )["imported"]

    eligible = {
        entry["item_key"]: entry
        for entry in entries
        if entry["kind"] in {FIRST_OCR, DOWNLOAD, INITIAL, FINAL_ONLY}
    }

    def adapter(item, observed, matching_refs):
        # These three values come from the scope inspector, not native authority.
        # Only key/source equality selects a proof for independent readback.
        key = item.get("item_key")
        if key not in eligible:
            return None  # Includes the unchanged exhausted-review owner limit.
        entry = eligible[key]
        expected = (
            (
                entry["selected_source"]["attachment_key"],
                entry["selected_source"]["expected_pdf_md5"],
            ),
        )
        members = tuple(
            sorted(
                (member["attachment_key"], member["expected_pdf_md5"])
                for member in item.get("attachments", [])
            )
        )
        if members != expected:
            return None  # Never turn an old singleton into a multi-source proof.
        fresh = readback()
        actual = next(value for value in fresh if value["item_key"] == key)
        require(actual == entry, "adapter-current-opaque-adoption-readback")
        refs = [entry["historical_hold"], *entry["evidence"]]
        if frozen_reference is not None:
            refs.insert(0, frozen_reference)
        # Verify every payload-bearing ref again. Full custody and science are
        # independently rederived by the readback above, not by matching_refs.
        for reference in refs:
            require(
                ref(reference["path"])["sha256"] == reference["sha256"],
                "adapter-evidence-current-bytes",
            )
            if "custody" in reference:
                pin(reference)
            if Path(reference["path"]).suffix == ".json":
                _read(reference)
        evidence = tuple(
            {name: reference[name] for name in ("path", "sha256")} for reference in refs
        )
        return VerifiedPriorOutcome(
            kind="qualified-science"
            if entry["kind"] == FINAL_ONLY
            else "verified-initial-admission",
            library_id=library,
            item_key=key,
            member_md5s=members,
            evidence=evidence,
        )

    return adapter
