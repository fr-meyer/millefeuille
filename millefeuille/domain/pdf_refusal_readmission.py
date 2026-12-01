"""Explicit first-provider admission after a proved local PDF false refusal.

Planning/eligibility are read-only diagnostics, never permission to replay. Native
apply requires the fixed authenticated producer context and held native locks.
Historical receipts, source bytes, original selection and outcomes are immutable.
"""

import os
from pathlib import Path
import re
import stat

from millefeuille.domain import standalone_writeback as n

_PROOF = "millefeuille-pdf-refusal-readmission-eligibility-proof/v1"
_PLAN = "millefeuille-pdf-refusal-readmission-plan/v1"
_CONTEXT = "millefeuille-native-pdf-readmission-context/v1"
_JOURNAL = "millefeuille-native-pdf-refusal-adjudication/v1"
_START = "millefeuille-native-pdf-readmission-started/v1"
_REASON = "corrupt-or-unsupported-pdf-structure"
_LIMIT = 8 * 1024 * 1024


def _raw(path):
    path = n.safe_path(path)
    n.require(path.suffix.lower() != ".pdf")  # Never read/rechunk source PDFs.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME)
    try:
        before = os.fstat(fd)
        n.require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
        n.require(before.st_size <= _LIMIT)
        parts, total = [], 0
        while True:
            part = os.read(fd, min(65536, _LIMIT + 1 - total))
            if not part:
                break
            parts.append(part)
            total += len(part)
            n.require(total <= _LIMIT)
        after = os.fstat(fd)
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_nlink",
            "st_uid",
            "st_gid",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
            "st_atime_ns",
        )
        n.require(all(getattr(before, f) == getattr(after, f) for f in fields))
        named = path.lstat()
        n.require(all(getattr(after, f) == getattr(named, f) for f in fields))
        return b"".join(parts)
    finally:
        os.close(fd)


def _load(reference):
    n.require(type(reference) is dict and {"path", "sha256"} <= set(reference))
    raw = _raw(reference["path"])
    n.require(n.sha(raw) == reference["sha256"])
    return n.parse(raw)


def _ref(path):
    path = n.safe_path(path)
    return {"path": str(path), "sha256": n.sha(_raw(path))}


def _same_ref(a, b):
    return all(a.get(k) == b.get(k) for k in ("path", "sha256"))


def _hex(value, size):
    return type(value) is str and re.fullmatch("[a-f0-9]{" + str(size) + "}", value)


def _closed_children(entry):
    inventory = entry["sealedInventory"]
    paths = (
        set(inventory["directories"])
        | {f["path"] for f in inventory["files"]}
        | {entry["source"]["path"]}
    )
    return {
        directory: sorted(
            Path(p).name for p in paths if str(Path(p).parent) == directory
        )
        for directory in inventory["directories"]
    }


def eligibility(entry):
    """Strict pure predicate; a positive result is NOT effect authority."""
    try:
        n.require(type(entry) is dict)
        outcome = entry.get("oldOutcome", entry)
        # Held/UNKNOWN is rejected before any saved science/evidence.
        n.require(outcome.get("status") == "ineligible-before-provider")
        n.require(outcome.get("provider_dispatch") == "NOT_STARTED")
        n.require(outcome.get("isolated_document_refusal") is True)
        n.require(entry["newAdmissionNotPerformed"] is True)
        n.require(entry["noPaidProviderScienceAttemptBeforeRefusal"] is True)
        key, run = entry["item_key"], Path(entry["old_run"])
        n.require(outcome["item_key"] == key and run.parent.name == "runs")
        n.require(re.fullmatch("[a-f0-9]{32}", run.name))
        paper = run.parent.parent
        n.require(paper.name.endswith("-" + key))
        refusal, source, q = entry["refusal"], entry["source"], entry["qualification"]
        failure = str(run / "ocr" / "direct-mistral" / "DOCUMENT-FAILURE.json")
        n.require(outcome["document_failure"]["path"] == failure)
        n.require(refusal["schema"] == "millefeuille-individual-document-failure/v1")
        n.require(
            refusal["stage"] == "local-admission" and refusal["reason"] == _REASON
        )
        n.require(refusal["scope"] == "individual_document")
        n.require(
            refusal["automatic_retry"] is False and refusal["cleanup_settled"] is True
        )
        n.require(entry["download"]["path"] == str(run / "01-download-verified.json"))
        n.require(source["path"] == str(paper / "source.pdf"))
        n.require(
            source["sourceBytesNotRead"] is True
            and source["currentMetadataUnchanged"] is True
        )
        n.require(source["sha256"] == refusal["source_sha256"] == q["source_sha256"])
        n.require(_hex(source["sha256"], 64) and _hex(source["md5"], 32))
        n.require(source["md5"] == q["source_md5"])
        n.require(type(source["bytes"]) is int and source["bytes"] > 0)
        n.require(source["bytes"] == q["byte_size"] and q["item_key"] == key)
        for field in (
            "strict_parser",
            "original_ten_fields_unchanged",
            "single_request_wire_bytes_unchanged",
        ):
            n.require(q[field] is True)
        n.require(q["native_default_plan"] == "PASS")
        n.require(q["all_page_annotations_preserved"] == "PASS")
        n.require(q["page_stream_geometry_checks"] == "PASS (native planner)")
        n.require(q["provider_calls"] == 0)
        n.require(type(q["pages"]) is int and q["pages"] > 0)
        n.require(
            type(q["actual_two_page_structural_chunks"]) is int
            and q["actual_two_page_structural_chunks"] > 0
        )
        inventory = entry["sealedInventory"]
        n.require(inventory["noOtherFiles"] is True)
        expected = {
            str(paper / "manifest.json"),
            str(paper / "reservation.json"),
            str(run / "00-selected.json"),
            str(run / "01-download-started.json"),
            str(run / "01-download-verified.json"),
            str(run / "02-ocr-started.json"),
            failure,
        }
        files = inventory["files"]
        paths = {f["path"] for f in files}
        observers = paths - expected
        n.require(len(observers) == 2 and len(files) == len(expected) + 2)
        stems = set()
        for path in observers:
            n.require(Path(path).parent == paper / "pipeline-observations")
            match = re.fullmatch("([a-f0-9]{32})-(start|end)[.]json", Path(path).name)
            n.require(match is not None)
            stems.add(match.group(1))
        n.require(len(stems) == 1 and expected <= paths)
        n.require(all(_hex(f["sha256"], 64) for f in files))
        by_path = {f["path"]: f for f in files}
        n.require(_same_ref(outcome["document_failure"], by_path[failure]))
        n.require(_same_ref(entry["download"], by_path[entry["download"]["path"]]))
        for phase in ("start", "end"):
            actor = entry["priorActor"][phase]
            n.require(Path(actor["path"]).name == key + "-" + phase + ".json")
            n.require(_hex(actor["sha256"], 64) and "custody" in actor)
        expected_dirs = {
            str(paper),
            str(paper / "pipeline-observations"),
            str(paper / "runs"),
            str(run),
            str(run / "ocr"),
            str(run / "ocr" / "direct-mistral"),
        }
        n.require(set(inventory["directories"]) == expected_dirs)
        for path, reference in inventory["directories"].items():
            n.require(reference["path"] == path and reference["kind"] == "directory")
            n.require(set(reference["custody"]) == {"dev", "ino", "mode", "uid", "gid"})
        n.require(
            set(inventory["pdfMetadata"])
            == {
                "st_dev",
                "st_ino",
                "st_mode",
                "st_nlink",
                "st_uid",
                "st_gid",
                "st_size",
                "st_atime_ns",
                "st_mtime_ns",
                "st_ctime_ns",
            }
        )
        n.require(str(inventory["pdfMetadata"]["st_size"]) == str(source["bytes"]))
        n.require(str(inventory["pdfMetadata"]["st_nlink"]) == "1")
        return {
            "eligible": True,
            "reason": "PROVED_LOCAL_REFUSAL_NO_PROVIDER_DISPATCH",
            "item_key": key,
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        return {
            "eligible": False,
            "reason": "HELD_AMBIGUOUS_OR_UNPROVED_NO_READMISSION",
            "item_key": entry.get("item_key") if isinstance(entry, dict) else None,
        }


def plan(eligibility_ref, qualification_ref):
    """Read only sealed reports, never product artifacts or PDF bytes."""
    proof, diagnosis = _load(eligibility_ref), _load(qualification_ref)
    n.require(proof["schema"] == _PROOF)
    n.require(proof["noPdfBytesReadCopiedOrRechunked"] is True)
    n.require(proof["noNetworkProviderCredentialSciencePaidLiveCalls"] is True)
    entries = proof["eligible"]
    n.require(entries and len({e["item_key"] for e in entries}) == len(entries))
    n.require(all(eligibility(e)["eligible"] for e in entries))
    n.require(all(not eligibility(e)["eligible"] for e in proof["excludedUnknown"]))
    planner = next(
        e
        for e in diagnosis["changedfiles"]
        if e["path"] == "millefeuille/domain/pdf_chunks.py"
    )
    actual = {e["item_key"]: e for e in diagnosis["actual_pdfs"]}
    for entry in entries:
        original = actual[entry["item_key"]]
        n.require(original["download_and_failure_identity_matches"] is True)
        n.require(original["original_ten_fields_unchanged"] is True)
        n.require(original["attachment_key"] == entry["attachment_key"])
        for field, source_field in (
            ("bytes", "bytes"),
            ("sha256", "sha256"),
            ("md5", "md5"),
        ):
            n.require(original[field] == entry["source"][source_field])
    return {
        "schema": _PLAN,
        "status": "PROPOSED_NO_EFFECTS_NOT_ADMITTED",
        "eligibility_ref": eligibility_ref,
        "qualification_ref": qualification_ref,
        "intent": proof["intent"],
        "selection": proof["selection"],
        "fixed_planner": {"path": planner["path"], "sha256": planner["new_sha256"]},
        "entries": entries,
        "excluded_unknown": proof["excludedUnknown"],
        "required_admission_keys": sorted(e["item_key"] for e in entries),
        "counts_unchanged": proof["countsBeforeAnyNewAdmission"],
        "provider_calls": 0,
        "execution_authority": False,
    }


def _context(reference, proposed, item_key):
    from millefeuille.domain.parallel_stage_receipts import (
        verify_pdf_readmission_context,
    )
    from millefeuille.domain.deferred_final import source_pins

    n.require(
        verify_pdf_readmission_context.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    _load(reference)
    facts = verify_pdf_readmission_context(reference["path"], reference["sha256"])
    n.require(facts["schema"] == _CONTEXT and facts["producer_authenticated"] is True)
    n.require(facts["native_root_and_taxonomy_locks_held"] is True)
    n.require(
        facts["item_key"] == item_key and facts["prior_unknown_effects"] == "NONE"
    )
    n.require(facts["final_epoch_state"] == "ADMISSION_OPEN")
    n.require(
        facts["intent"] == proposed["intent"]
        and facts["selection"] == proposed["selection"]
    )
    n.require(facts["eligibility_ref"] == proposed["eligibility_ref"])
    n.require(facts["qualification_ref"] == proposed["qualification_ref"])
    pins = source_pins()
    n.require(facts["execution_source_pins"] == pins)
    planner = proposed["fixed_planner"]
    n.require(pins[planner["path"]] == planner["sha256"])
    for field in (
        "authority",
        "predecessor_guard",
        "predecessor_result",
        "established_baseline",
        "current_invocation",
        "item_ownership",
        "admission_barrier",
    ):
        _load(facts[field])
    for record in facts["taxonomy_custody"]:
        _load(record)
    return facts


def _names(path):
    path = n.safe_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME)
    try:
        return sorted(os.listdir(fd))
    finally:
        os.close(fd)


def _verify_closed(entry, namespace=None):
    """Native apply only: original JSON/custody + PDF METADATA, never bytes."""
    inventory = entry["sealedInventory"]
    run, expected_names = Path(entry["old_run"]), _closed_children(entry)
    for path, reference in inventory["directories"].items():
        actual = n.safe_path(path).lstat()
        n.require(stat.S_ISDIR(actual.st_mode))
        for name, value in reference["custody"].items():
            n.require(str(getattr(actual, "st_" + name)) == value)
        names = _names(path)
        if namespace is not None and Path(path) == run:
            n.require("document-readmissions" in names)
            names.remove("document-readmissions")
            n.require(_names(run / "document-readmissions") == [Path(namespace).name])
        n.require(names == expected_names[path])
    actual = n.safe_path(entry["source"]["path"]).lstat()
    n.require(stat.S_ISREG(actual.st_mode) and actual.st_nlink == 1)
    n.require(
        all(
            str(getattr(actual, name)) == str(value)
            for name, value in inventory["pdfMetadata"].items()
        )
    )
    for reference in inventory["files"]:
        value = _load(reference)
        if reference["path"] == entry["oldOutcome"]["document_failure"]["path"]:
            n.require(value == entry["refusal"])
    for reference in entry["priorActor"].values():
        _load(reference)
        actual = n.safe_path(reference["path"]).lstat()
        for name, value in reference["custody"].items():
            n.require(str(getattr(actual, "st_" + name)) == value)


def admission_report_inputs(proposed):
    """Authenticate PUBLIC sealed reports in their original typed report role.

    Not a private0600 reader or authority mint. _load keeps the existing
    O_NOATIME/O_NOFOLLOW/full identity/hash/ownership stability semantics.
    """
    n.require(type(proposed) is dict and proposed["schema"] == _PLAN)
    proof = _load(proposed["eligibility_ref"])
    diagnosis = _load(proposed["qualification_ref"])
    n.require(type(proof) is dict and proof.get("schema") == _PROOF)
    n.require(
        type(diagnosis) is dict
        and type(diagnosis.get("changedfiles")) is list
        and "actual_pdfs" in diagnosis
    )
    n.require(
        proposed == plan(proposed["eligibility_ref"], proposed["qualification_ref"])
    )
    n.require(
        proof["intent"] == proposed["intent"]
        and proof["selection"] == proposed["selection"]
    )
    predecessor = proof["latestResult"]
    n.require(type(predecessor) is dict and set(predecessor) == {"path", "sha256"})
    n.require(
        str(n.safe_path(predecessor["path"])) == predecessor["path"]
        and Path(predecessor["path"]).name == "result.json"
        and _hex(predecessor["sha256"], 64)
    )
    return {
        "eligibility": proof,
        "qualification": diagnosis,
        "predecessor_result": predecessor,
    }


def _entry(proposed, item_key):
    n.require(proposed["schema"] == _PLAN and proposed["execution_authority"] is False)
    entry = next(e for e in proposed["entries"] if e["item_key"] == item_key)
    n.require(eligibility(entry)["eligible"])
    return entry


def begin_admission(plan_ref, context_ref, item_key):
    """Parent native apply. No provider call, no old stage/receipt mutation."""
    proposed = _load(plan_ref)
    entry = _entry(proposed, item_key)
    facts = _context(context_ref, proposed, item_key)
    n.require(
        proposed == plan(proposed["eligibility_ref"], proposed["qualification_ref"])
    )
    run = n.safe_path(entry["old_run"])
    n.require(run.parent.parent.parent == n.safe_path(facts["output_root"]))
    identity = n.digest(
        {
            "plan": n.digest(proposed),
            "item_key": item_key,
            "refusal": entry["refusal"],
            "invocation": facts["current_invocation"],
        }
    )
    parent, namespace = (
        run / "document-readmissions",
        run / "document-readmissions" / identity,
    )
    n.require(
        facts["admission_identity"] == identity
        and facts["stage_root"] == str(namespace)
    )
    if os.path.lexists(parent):
        n.require(_names(parent) == [identity])  # Never another attempt/epoch retry.
        started = namespace / "ADMISSION-STARTED.json"
        # STARTED is created only after the ancestor sync below succeeds.
        # Failed/partial reservation stays held: no resync, recreate or retry.
        n.require(os.path.lexists(started))
        observation = observe_admission(_ref(started))
        n.require(observation["plan_identity"] == n.digest(proposed))
        return {**observation, "state": "ALREADY_RESERVED_READONLY_NO_REPLAY"}
    _verify_closed(entry)
    parent.mkdir(mode=0o700)
    namespace.mkdir(mode=0o700)  # Exclusive; any partial orphan is held.
    # Establish both directory entries durably BEFORE any native admission
    # marker can exist. A failed fsync propagates with no cleanup or retry.
    _sync_admission_namespace(namespace, parent, run)
    journal = {
        "schema": _JOURNAL,
        "item_key": item_key,
        "admission_identity": identity,
        "plan": plan_ref,
        "plan_identity": n.digest(proposed),
        "context": context_ref,
        "intent": facts["intent"],
        "selection": facts["selection"],
        "authority": facts["authority"],
        "predecessor_guard": facts["predecessor_guard"],
        "predecessor_result": facts["predecessor_result"],
        "established_baseline": facts["established_baseline"],
        "taxonomy_custody": facts["taxonomy_custody"],
        "current_invocation": facts["current_invocation"],
        "execution_source_pins": facts["execution_source_pins"],
        "old_refusal": entry["oldOutcome"]["document_failure"],
        "old_download": entry["download"],
        "old_actor": entry["priorActor"],
        "original_run": str(run),
        "original_source": entry["source"],
        "closed_inventory": entry["sealedInventory"],
        "eligibility_proof": proposed["eligibility_ref"],
        "qualification_proof": proposed["qualification_ref"],
        "fixed_planner": proposed["fixed_planner"],
        "stage_root": str(namespace),
        "historical_outcome_unchanged": True,
        "kind": "FIRST_PROVIDER_ADMISSION_AFTER_FALSE_LOCAL_REFUSAL",
        "provider_dispatch": "NOT_STARTED",
        "automatic_retry": False,
    }
    n.save_new(namespace / "ADJUDICATION.json", journal)
    started = {
        "schema": _START,
        "adjudication": _ref(namespace / "ADJUDICATION.json"),
        "item_key": item_key,
        "admission_identity": identity,
        "state": "ADMITTED_AWAITING_FIRST_NATIVE_STAGE",
        "automatic_retry": False,
    }
    n.save_new(namespace / "ADMISSION-STARTED.json", started)
    _verify_closed(entry, namespace)
    return observe_admission(_ref(namespace / "ADMISSION-STARTED.json"))


def observe_admission(admission_ref):
    """Typed read-only observation, never a provider replay instruction."""
    from millefeuille.domain.parallel_stage_receipts import (
        verify_pdf_readmission_adjudication,
    )

    n.require(
        verify_pdf_readmission_adjudication.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    started = _load(admission_ref)
    n.require(
        verify_pdf_readmission_adjudication(
            admission_ref["path"], admission_ref["sha256"]
        )
        is True
    )
    n.require(started["schema"] == _START and started["automatic_retry"] is False)
    journal = _load(started["adjudication"])
    n.require(journal["schema"] == _JOURNAL and journal["automatic_retry"] is False)
    n.require(journal["historical_outcome_unchanged"] is True)
    n.require(started["item_key"] == journal["item_key"])
    n.require(started["admission_identity"] == journal["admission_identity"])
    root = n.safe_path(journal["stage_root"])
    n.require(
        root
        == Path(journal["original_run"])
        / "document-readmissions"
        / journal["admission_identity"]
    )
    n.require(Path(admission_ref["path"]) == root / "ADMISSION-STARTED.json")
    n.require(Path(started["adjudication"]["path"]) == root / "ADJUDICATION.json")
    names = _names(root)
    n.require({"ADJUDICATION.json", "ADMISSION-STARTED.json"} <= set(names))
    # Native coordinator holds/intake exist OUTSIDE the PDF namespace. Always
    # consult the genuine typed observer, even when only the two admission
    # files exist locally. That minimal namespace never clears outer UNKNOWN.
    from millefeuille.domain.parallel_stage_receipts import (
        observe_pdf_readmission_effects,
    )

    n.require(
        observe_pdf_readmission_effects.__module__
        == "millefeuille.domain.parallel_stage_receipts"
    )
    effect = observe_pdf_readmission_effects(
        admission_ref["path"], admission_ref["sha256"]
    )
    n.require(
        effect["producer_authenticated"] is True
        and effect["item_key"] == journal["item_key"]
    )
    n.require(
        effect["state"]
        in {
            "NATIVE_STAGE_ACTIVE_NO_REPLAY",
            "HELD_UNKNOWN_NO_REPLAY",
            "SCIENCE_READY_NOT_FINAL",
            "FINAL_REVIEW_PENDING",
            "SCIENTIFIC_PUBLICATION_VERIFIED_NO_LOCAL_PDF",
        }
    )
    state = "ADMITTED_AWAITING_FIRST_NATIVE_STAGE"
    namespace_only = (
        set(names) == {"ADJUDICATION.json", "ADMISSION-STARTED.json"}
        and not effect["intake_marker_present"]
        and not effect["coordinator_held"]
    )
    if not namespace_only:
        state = effect["state"]
    return {
        "schema": "millefeuille-native-pdf-readmission-observation/v1",
        "state": state,
        "item_key": journal["item_key"],
        "admission": admission_ref,
        "adjudication": started["adjudication"],
        "plan_identity": journal["plan_identity"],
        "stage_root": str(root),
        "execution_authority": False,
        "automatic_retry": False,
        "readiness_scope": "NAMESPACE_ONLY"
        if namespace_only
        else "NATIVE_COORDINATOR_AND_NAMESPACE_READONLY",
        "outer_coordinator_execution_authority": False,
        "coordinator_held": effect["coordinator_held"],
        "namespace_readiness_never_overrides_terminal_unknown": True,
    }


def fresh_intake_refs(admission_ref, context_ref):
    observation = observe_admission(admission_ref)
    n.require(observation["state"] == "ADMITTED_AWAITING_FIRST_NATIVE_STAGE")
    started = _load(admission_ref)
    journal = _load(started["adjudication"])
    proposed = _load(journal["plan"])
    entry = _entry(proposed, journal["item_key"])
    facts = _context(context_ref, proposed, journal["item_key"])
    n.require(facts["current_invocation"] == journal["current_invocation"])
    n.require(_same_ref(facts["admission"], admission_ref))
    _verify_closed(entry, journal["stage_root"])
    root = Path(journal["stage_root"])
    return {
        "schema": "millefeuille-native-pdf-readmission-intake-refs/v1",
        "item_key": journal["item_key"],
        "admission": admission_ref,
        "adjudication": started["adjudication"],
        "original_run": journal["original_run"],
        "original_source": journal["original_source"],
        "original_download": journal["old_download"],
        "original_refusal": journal["old_refusal"],
        "stage_root": str(root),
        "ocr_root": str(root / "ocr"),
        "science_root": str(root / "science"),
        "final_root": str(root / "final"),
        "pipeline": "CURRENT_SINGLE_NATIVE_PARALLEL_PIPELINE",
        "chunk_resume": False,
        "completed_ocr": None,
        "redownload": False,
        "automatic_retry": False,
        "requires_native_item_effect_scope": True,
    }


def admission_barrier(proposed, applied_admissions, epoch_state):
    """Gate ONLY final T* freeze; do not block unrelated parallel intake."""
    n.require(proposed["schema"] == _PLAN)
    admitted = set()
    for reference in applied_admissions:
        observation = observe_admission(reference)
        n.require(observation["plan_identity"] == n.digest(proposed))
        n.require(observation["item_key"] not in admitted)
        n.require(observation["item_key"] in proposed["required_admission_keys"])
        admitted.add(observation["item_key"])
    pending = sorted(set(proposed["required_admission_keys"]) - admitted)
    return {
        "schema": "millefeuille-pdf-readmission-final-admission-barrier/v1",
        "admitted_keys": sorted(admitted),
        "pending_keys": pending,
        "may_freeze_final_epoch": not pending and epoch_state == "ADMISSION_OPEN",
        "state": "FINAL_ADMISSION_PENDING"
        if pending
        else "FINAL_ADMISSION_COHORT_READY",
        "execution_authority": False,
        "historical_outcomes_unchanged": True,
    }


def observe_transition(plan_ref, context_ref, item_key):
    """Native read-only crash observer, including incomplete adjudication."""
    proposed = _load(plan_ref)
    entry = _entry(proposed, item_key)
    facts = _context(context_ref, proposed, item_key)
    identity = n.digest(
        {
            "plan": n.digest(proposed),
            "item_key": item_key,
            "refusal": entry["refusal"],
            "invocation": facts["current_invocation"],
        }
    )
    parent = Path(entry["old_run"]) / "document-readmissions"
    state = "NOT_ADMITTED"
    if os.path.lexists(parent):
        if _names(parent) != [identity]:
            state = "HELD_PREVIOUS_READMISSION_NO_REPLAY"
        elif not os.path.lexists(parent / identity / "ADMISSION-STARTED.json"):
            state = "HELD_INCOMPLETE_ADJUDICATION_NO_REPLAY"
        else:
            return observe_admission(_ref(parent / identity / "ADMISSION-STARTED.json"))
    return {
        "schema": "millefeuille-native-pdf-readmission-observation/v1",
        "item_key": item_key,
        "state": state,
        "execution_authority": False,
        "automatic_retry": False,
        "historical_outcomes_unchanged": True,
    }


def _sync_admission_namespace(namespace, parent, run):
    """Durably establish exclusive suffix and both containing entries."""
    namespace, parent, run = map(n.safe_path, (namespace, parent, run))
    n.require(namespace.parent == parent and parent.parent == run)
    for path in (namespace, parent, run):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
