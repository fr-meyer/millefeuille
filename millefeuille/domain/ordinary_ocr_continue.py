"""Exact native OCR-complete / positively pre-dispatch summary continuation.

This is not UNKNOWN recovery. Original paid OCR and failed admission remain
immutable; the matched historical one-call worker boundary is proved first.
"""

import os
from pathlib import Path
import zipfile

from millefeuille.domain import standalone_writeback as n

SCHEMA = "millefeuille-actual-summary-pre-dispatch-reconciliation/v1"
STATE = "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED"
FAILED_WHEEL = "2dc9f87580d5c6310e2bf65e96f813167f9f53f7298d9ac5396fe4ea2c974c78"
FAILED_SOURCES = {
    "millefeuille/clients/native_sdk_worker.mjs": (
        "af1c2d430d0e370e5d5d256c4f7b460c5e8bf4e850d82bc934f781c8c852159e"
    ),
    "millefeuille/clients/sdk_science.mjs": (
        "545ea0470262ba39c97724ec2648cfe41c9fd2631e40b347e15b05b24b00f820"
    ),
    "millefeuille/clients/native_profile.mjs": (
        "908e1659195e4a23127d38b61e1273c9c13ec2d92310459f7be6728fe5785ec4"
    ),
    "millefeuille/clients/direct_generation.py": (
        "d5423a76296240ab933dba51083391a328b45d6d2f4b9cd8b909ea25a1e838e1"
    ),
    "millefeuille/domain/native_sdk_bridge.py": (
        "883b03773d2fa456354d4c09ea2453a71afdae813e1ca1802e486c9051a1e96d"
    ),
    "millefeuille/domain/clean_evidence.py": (
        "4620fea82ddf60bf859c6e9405df52edb7506d1013dbd42ccc645b09194afe22"
    ),
    "millefeuille/domain/pipeline_receipts.py": (
        "be4b726f9a9f8eec55f0f974555637d9b18f0adf2fddd92391220e64206923fe"
    ),
}
DIAGNOSTIC = {
    "layer": "node-request",
    "rule": "unknown-rule",
    "stage": "sdk-request-validation",
    "wrappers": ["python-outer"],
}
PROOF_SUFFIX = ".native-pre-dispatch.json"


def reference(record):
    from millefeuille.domain.ordinary_continue import read_reference

    return read_reference(record)


def native_reference(record):
    """Authenticate observation bytes, then project the native path/SHA ABI.

    Report-only byte lengths are still checked, not copied into native intent,
    config or handoff bindings. Custody refs must additionally be pinned by the
    caller; projection never substitutes for their inode/metadata checks.
    """
    reference(record)
    return {"path": str(n.safe_path(record["path"])), "sha256": record["sha256"]}


def document(record):
    return n.parse(reference(record))


def causal_report(report_ref):
    """Authenticate bytes and historical source semantics, not flags/counters."""
    from millefeuille.clients.direct_generation import MODEL, canonical, digest
    from millefeuille.clients.direct_generation import SCHEMA as WIRE

    report = document(report_ref)
    n.require(report["schema"] == SCHEMA and report["state"] == STATE)
    for field in (
        "rootLockFree",
        "workersDrained",
        "originalUnknownRecordsUnchanged",
        "priorOcrWasReal",
    ):
        n.require(report[field] is True)
    n.require(report["summaryProviderCompletionReached"] is False)
    n.require(report["retryPerformed"] is False)
    n.require(report["earliestGuardFailure"] == "NOT_UNIQUELY_PROVEN")
    n.require(report["nativeProfile"] == "native-sdk-bridge/v1")
    wheel_ref = report["failedWheel"]
    n.require(wheel_ref["sha256"] == FAILED_WHEEL)
    from millefeuille.domain.ordinary_retained import attributes, pin, ref

    wheel_custody = ref(wheel_ref["path"])
    n.require(wheel_custody["sha256"] == wheel_ref["sha256"])
    n.require(int(wheel_custody["custody"]["size"]) == wheel_ref["bytes"])
    witnesses = report["workerSources"]
    n.require({row["wheelMember"] for row in witnesses} == set(FAILED_SOURCES))
    n.require(len(witnesses) == len(FAILED_SOURCES))
    noatime = getattr(os, "O_NOATIME", 0)
    n.require(type(noatime) is int and noatime > 0)
    wheel_path = n.safe_path(wheel_ref["path"])
    wheel_before = wheel_path.lstat()
    fd = os.open(
        wheel_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC | noatime
    )
    try:
        with os.fdopen(fd, "rb", closefd=False) as wheel_stream:
            n.require(attributes(os.fstat(fd)) == attributes(wheel_before))
            n.require(os.fstat(fd).st_atime_ns == wheel_before.st_atime_ns)
            with zipfile.ZipFile(wheel_stream) as archive:
                for row in witnesses:
                    name = row["wheelMember"]
                    expected = FAILED_SOURCES[name]
                    n.require(row["statBeforeScience"] is True)
                    witness = row["witness"]
                    n.require(witness["sha256"] == expected)
                    raw = reference(witness)
                    n.require(archive.namelist().count(name) == 1)
                    n.require(archive.read(name) == raw)
            n.require(attributes(os.fstat(fd)) == attributes(wheel_before))
            n.require(os.fstat(fd).st_atime_ns == wheel_before.st_atime_ns)
    finally:
        os.close(fd)
    n.require(wheel_path.lstat().st_atime_ns == wheel_before.st_atime_ns)
    # These exact seven historical bytes establish the diagnostic's
    # ordered pre-prepare/pre-completion boundary, not the new build.
    pin(wheel_custody)
    for name in (
        "intent",
        "selection",
        "nativeLog",
        "result",
        "retainedGuard",
        "originalObservation",
    ):
        reference(report[name])
    keys = []
    for paper in report["papers"]:
        keys.append(paper["item_key"])
        run = n.safe_path(paper["run"])
        n.require(run == n.safe_path(paper["paper"]) / "runs" / paper["run_id"])
        request_ref, failure_ref, admission_ref = (
            paper["request"],
            paper["failure"],
            paper["admission"],
        )
        request_path = run / "analysis" / "summary-request.json"
        n.require(Path(request_ref["path"]) == request_path)
        n.require(
            Path(failure_ref["path"]) == Path(str(request_path) + ".failure.json")
        )
        n.require(
            Path(admission_ref["path"])
            == Path(str(request_path) + ".admission") / "000001.json"
        )
        request, failure, admission = map(
            document, (request_ref, failure_ref, admission_ref)
        )
        identity = {k: v for k, v in request.items() if k != "request_id"}
        n.require(
            set(request)
            == {
                "auth_class",
                "input",
                "model",
                "reasoning",
                "request_id",
                "schema_version",
                "task",
            }
        )
        n.require(request["request_id"] == digest(canonical(identity)))
        n.require(request["schema_version"] == WIRE and request["model"] == MODEL)
        n.require(
            request["reasoning"] == "xhigh"
            and request["auth_class"] == "subscription_oauth"
        )
        n.require(request["task"] == "summary" and isinstance(request["input"], dict))
        n.require(failure["diagnostic"] == DIAGNOSTIC)
        n.require(
            failure["stage"] == "summary" and failure["provider_outcome"] == "unknown"
        )
        n.require(failure["schema"] == "millefeuille-generation-failure-observation/v1")
        n.require(
            failure["observation_only"] is True
            and failure["retry"] == "never-automatically"
        )
        n.require(failure["request_sha256"] == request_ref["sha256"])
        n.require(
            failure["native_admission"]
            == {
                "sequence": 1,
                "state": "DISPATCH_RESERVED",
                "receipt_sha256": admission_ref["sha256"],
            }
        )
        n.require(
            admission
            == {
                "schema": "millefeuille-transport-admission/v1",
                "sequence": 1,
                "request_sha256": request_ref["sha256"],
                "state": "DISPATCH_RESERVED",
                "reason": "admitted",
            }
        )
        # Original UNKNOWN is never rewritten. No response is allowed at live
        # reconciliation; offline proof remains valid after canonical success.
    n.require(len(keys) == len(set(keys)))
    return report


def check_checkpoint(value):
    from millefeuille.domain.completed_ocr import resolve
    from millefeuille.domain.manifest_lineage import validate
    from millefeuille.domain.ordinary_continue import exact_census
    from millefeuille.domain.ordinary_retained import pin

    paper, run = Path(value["paper"]), Path(value["run"])
    n.require(run == paper / "runs" / value["run_id"])
    exact_census(paper, value["census"])
    for record in (*value["files"].values(), *value["directories"].values()):
        pin(record)
    manifest, _, _ = validate(run)
    n.require(manifest == value["manifest"])
    n.require(n.load(paper / "reservation.json") == value["binding"])
    n.require(n.load(run / "01-download-started.json") == value["binding"])
    resolve(run)
    n.require((paper / "source.pdf").is_file())
    n.require((run / "ocr" / "direct-mistral" / "original.pdf").is_file())
    root = run / "analysis"
    n.require(not (root / "summary-response.json").exists())
    n.require(not (root / "scientific.json").exists())
    n.require(not (run / "05-direct-analysis-completed.json").exists())
    from millefeuille.domain.pipeline_receipts import admission_records

    n.require(len(admission_records(root / "summary-request.json")) == 1)
    n.require(not Path(str(root / "summary-request.json") + PROOF_SUFFIX).exists())


def reconcile(args, library, roots, report, report_ref):
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.ordinary_continue import (
        compare_selected,
        exact_census,
        json_reference,
        state_ref,
    )
    from millefeuille.domain.ordinary_retained import directory_ref, pin, ref
    from millefeuille.domain.pipeline_guards import check_pause, marker_identity
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    n.require(causal_report(report_ref) == report)
    root, previous = n.safe_path(args.output_dir), n.safe_path(args.continue_invocation)
    n.require(Path(report["previousContinuation"]) == previous)
    intent_ref, selection_ref = map(
        native_reference, (report["intent"], report["selection"])
    )
    original = Path(intent_ref["path"]).parent
    n.require(Path(report["originalInvocation"]) == original)
    n.require(original.parent == root / "ordinary-invocations")
    n.require(previous.parent == original / "continuations")
    n.require(intent_ref == state_ref(original / "intent.json"))
    n.require(selection_ref == state_ref(original / "selection.json"))
    intent, snapshot = json_reference(intent_ref), json_reference(selection_ref)
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["selection"] == selection_ref and intent["roots"] == list(roots))
    n.require(intent["library_id"] == library and intent["output_dir"] == str(root))
    for field in ("max_items", "batch_size", "concurrency"):
        n.require(intent[field] == getattr(args, field))
    config = operator_config(args, library)
    n.require(Path(report["retainedGuard"]["path"]) == previous / "retained-guard.json")
    guard = document(report["retainedGuard"])
    n.require({key: guard["config"][key] for key in config} == config)
    n.require(guard["config"]["invocation_intent"] == intent_ref)
    n.require(guard["config"]["selection_ref"] == selection_ref)
    bounds = selection_bounds(args, library, snapshot["retained_scope"])
    _validate_frozen_selection(snapshot, **bounds)
    keys = intent["keys"]
    n.require([row["item_key"] for row in snapshot["candidates"]] == keys)
    n.require(sorted(row["item_key"] for row in report["papers"]) == sorted(keys))
    n.require(Path(report["result"]["path"]) == previous / "result.json")
    result = document(report["result"])
    n.require(result["intent"] == intent_ref and result["selection"] == selection_ref)
    n.require(result["status"] == "stopped-with-unresolved")
    n.require(sorted(row["item_key"] for row in result["items"]) == sorted(keys))
    completed = n.load(previous / "handoff-completed.json")
    n.require(completed["same_invocation"] == intent_ref)
    pin(completed["archived_pause"])
    current_observation = document(report["originalObservation"])
    n.require(
        current_observation["state"]
        == "OCR_COMPLETE_SCIENCE_REQUEST_VALIDATION_FAILURE"
    )
    n.require(current_observation["continuation"] == previous.name)
    n.require(current_observation["outputCensus"] == report["outputCensus"])
    # The current OCR observation is not the earlier reservation diagnosis.
    # Follow the actual native handoff and its already-custodied record instead
    # of assuming report observations and native reference shapes are identical.
    continuation_ref = guard["continuation_record"]
    n.require(Path(continuation_ref["path"]) == previous / "download-continuation.json")
    pin(continuation_ref)
    n.require(completed["download_continuation"] == native_reference(continuation_ref))
    continuation = document(continuation_ref)
    n.require(continuation["schema"] == "millefeuille-native-download-continuation/v1")
    n.require(continuation["outcome"] == "RESERVED_NO_PROVIDER_ARTIFACTS_OBSERVED")
    n.require(
        continuation["intent"] == intent_ref
        and continuation["selection"] == selection_ref
    )
    old_ref = continuation["diagnosis"]
    old = document(old_ref)
    n.require(old["state"] == "RESERVED_NO_PROVIDER_ARTIFACTS_OBSERVED")
    n.require(
        native_reference(old["intent"]) == intent_ref
        and native_reference(old["selection"]) == selection_ref
    )
    earlier = n.safe_path(continuation["previous_attempt"])
    n.require(earlier.parent == original / "continuations" and earlier != previous)
    n.require(Path(old["continuation"]) == earlier)
    n.require(continuation["original_census"] == old["output_census"])
    pin(continuation_ref)
    holds = {entry["path"]: entry for entry in guard["reconciled_holds"]}
    n.require(report["reconciledHoldRefsPinned"] == len(holds))
    for entry in holds.values():
        pin(entry)
    downloads, fences = {}, {}
    for row in snapshot["candidates"]:
        key = row["item_key"]
        observation = next(p for p in report["papers"] if p["item_key"] == key)
        paper = root / ("user-" + library + "-" + key)
        run = paper / "runs" / observation["run_id"]
        n.require(str(paper) == observation["paper"] and str(run) == observation["run"])
        n.require(
            len(run.name) == 32 and all(c in "0123456789abcdef" for c in run.name)
        )
        n.require(sorted(p.name for p in (paper / "runs").iterdir()) == [run.name])
        from millefeuille.domain.completed_ocr import resolve
        from millefeuille.domain.manifest_lineage import validate

        manifest, _, _ = validate(run)
        selected = n.load(run / "00-selected.json")
        compare_selected(selected, row["selected"], tag=config["tag"], library=library)
        n.require(manifest["run_id"] == run.name)
        paths = resolve(run)
        n.require(
            Path(observation["ocrReceipt"]["path"]) == run / "03-ocr-completed.json"
        )
        document(observation["ocrReceipt"])
        artifacts = observation["ocrArtifacts"]
        n.require(len({a["path"] for a in artifacts}) == len(artifacts))
        n.require({str(p) for p in paths.values()} <= {a["path"] for a in artifacts})
        for artifact in artifacts:
            n.require(Path(artifact["path"]).is_relative_to(run / "ocr"))
            reference(artifact)
        actor = previous / "events" / (key + "-start.json")
        ended = previous / "events" / (key + "-end.json")
        start, end = n.load(actor), n.load(ended)
        n.require(start["intent"] == intent_ref and start["selection"] == selection_ref)
        n.require(start["item_key"] == key and start["library_id"] == library)
        n.require(
            end["started"] == start["monotonic"] and end["ended"] >= end["started"]
        )
        latest_held = previous / "held" / ("HELD-" + key + ".json")
        held = n.load(latest_held)
        n.require(held["item_key"] == key and held["outcome"] == "UNKNOWN")
        n.require(held["status"] == "held-do-not-replay")
        n.require(next(i for i in result["items"] if i["item_key"] == key) == held)
        holds[str(latest_held)] = ref(latest_held)
        root_held = root / ("HELD-" + key + ".json")
        n.require(str(root_held) in holds)
        fence = (
            Path(config["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (library + "-" + key + ".json")
        )
        owner = n.load(fence)
        n.require(
            owner["authority_sha256"] == intent_ref["sha256"]
            and owner["output_dir"] == str(root)
        )
        fences[key] = state_ref(fence)
        n.require(completed["fences"][key] == fences[key])
        files = {
            str(paper / rec["path"]): ref(paper / rec["path"])
            for rec in observation["paperCensus"]
        }
        dirs = [paper, *(p for p in paper.rglob("*") if p.is_dir())]
        value = {
            "checkpoint": STATE,
            "paper": str(paper),
            "run": str(run),
            "run_id": run.name,
            "binding": n.load(paper / "reservation.json"),
            "manifest": manifest,
            "census": observation["paperCensus"],
            "files": files,
            "directories": {str(p): directory_ref(p) for p in dirs},
            "previous_start": ref(actor),
            "previous_end": ref(ended),
            "causal_report": report_ref,
            "summary_request": observation["request"],
            "summary_failure": observation["failure"],
            "summary_admission": observation["admission"],
        }
        check_checkpoint(value)
        downloads[key] = value
        for other in roots:
            if Path(other) != root:
                n.require(not (Path(other) / paper.name).exists())
    exact_census(root, report["outputCensus"])
    # Every earlier physical file remains byte-identical. PAUSE is the one
    # renamed native marker; its archived inode is pinned above, never ignored.
    current = {rec["path"]: rec for rec in report["outputCensus"]}
    for rec in old["output_census"]:
        if rec["path"] != "PAUSE":
            n.require(current[rec["path"]] == rec)
    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    papers = [Path(value["paper"]) for value in downloads.values()]
    history = [
        ref(root / rec["path"])
        for rec in report["outputCensus"]
        if rec["path"] != "PAUSE"
        and not any((root / rec["path"]).is_relative_to(p) for p in papers)
    ]
    external = [
        report_ref,
        continuation_ref,
        old_ref,
        *(
            report[name]
            for name in (
                "intent",
                "selection",
                "nativeLog",
                "result",
                "retainedGuard",
                "originalObservation",
                "failedWheel",
            )
        ),
        *(row["witness"] for row in report["workerSources"]),
    ]
    external.extend(
        value[name]
        for value in downloads.values()
        for name in ("previous_start", "previous_end")
    )
    external.extend(holds.values())
    for record in external:
        if any(Path(record["path"]).is_relative_to(p) for p in papers):
            continue
        if "custody" in record:
            pin(record)
            observed = record  # Preserve the original custody, never freshen it.
        else:
            observed = ref(record["path"])
            n.require(observed["sha256"] == record["sha256"])
            if "bytes" in record:
                n.require(int(observed["custody"]["size"]) == record["bytes"])
        history.append(observed)
    history = list({record["path"]: record for record in history}.values())
    return {
        "invocation": original,
        "root": root,
        "intent": intent,
        "intent_ref": intent_ref,
        "selection_ref": selection_ref,
        "snapshot": snapshot,
        "bounds": bounds,
        "report_ref": report_ref,
        "census": report["outputCensus"],
        "holds": list(holds.values()),
        "fences": fences,
        "pause": marker_identity(root / "PAUSE"),
        "config": config,
        "downloads": downloads,
        "history": history,
        "record_name": "ocr-continuation.json",
        "previous_attempt": str(previous),
        "checkpoint": STATE,
    }


def proof_path(request_path):
    return Path(str(request_path) + PROOF_SUFFIX)


def validate_adoption(request_path, proof):
    """Offline downstream authentication; never authorizes a new dispatch."""
    request_path = n.safe_path(request_path)
    n.require(proof["schema"] == "millefeuille-native-summary-pre-dispatch-adoption/v1")
    report = causal_report(proof["report"])
    paper = next(
        p for p in report["papers"] if p["request"]["path"] == str(request_path)
    )
    n.require(proof["request"] == paper["request"])
    n.require(
        proof["failure"] == paper["failure"]
        and proof["admission"] == paper["admission"]
    )
    n.require(document(proof["request"]) == n.load(request_path))
    continuation_path = n.safe_path(proof["continuation"]["path"])
    original = Path(report["intent"]["path"]).parent
    n.require(continuation_path.name == "ocr-continuation.json")
    n.require(continuation_path.parent.parent == original / "continuations")
    handoff = n.load(continuation_path.parent / "handoff-completed.json")
    intent_ref, selection_ref = map(
        native_reference, (report["intent"], report["selection"])
    )
    n.require(handoff["same_invocation"] == intent_ref)
    n.require(handoff["ocr_continuation"] == proof["continuation"])
    continuation = document(proof["continuation"])
    n.require(continuation["schema"] == "millefeuille-native-ocr-continuation/v1")
    n.require(
        continuation["outcome"] == STATE
        and continuation["diagnosis"] == proof["report"]
    )
    n.require(
        continuation["intent"] == intent_ref
        and continuation["selection"] == selection_ref
    )
    checkpoint = continuation["ocr_checkpoint"][paper["item_key"]]
    n.require(
        checkpoint["summary_request"] == paper["request"]
        and checkpoint["run"] == paper["run"]
    )
    return proof


def adopt_request(path, request):
    """Narrow live native context only; append proof, never edit old UNKNOWN."""
    from millefeuille.domain.deferred_execution import continuing_download
    from millefeuille.domain.ordinary_continue import state_ref
    from millefeuille.domain.pipeline_receipts import admission_records, save

    value = continuing_download()
    if value is None or value.get("checkpoint") != STATE:
        return False
    path = n.safe_path(path)
    if str(path) != value["summary_request"]["path"]:
        return False
    n.require(not value.get("summary_adopted", False))
    n.require(not path.with_name("summary-response.json").exists())
    n.require(document(value["summary_request"]) == request == n.load(path))
    records = admission_records(path)
    n.require(records == [document(value["summary_admission"])])
    parent = n.safe_path(value["active_continuation"])
    proof = {
        "schema": "millefeuille-native-summary-pre-dispatch-adoption/v1",
        "report": value["causal_report"],
        "request": value["summary_request"],
        "failure": value["summary_failure"],
        "admission": value["summary_admission"],
        "continuation": state_ref(parent / "ocr-continuation.json"),
    }
    validate_adoption(path, proof)
    n.require(not proof_path(path).exists())
    save(proof_path(path), proof)
    save(
        Path(str(path) + ".admission") / "000002.json",
        {
            "schema": "millefeuille-transport-admission/v1",
            "sequence": 2,
            "request_sha256": value["summary_request"]["sha256"],
            "state": "PRE_DISPATCH_RECONCILED",
            "reason": "matched-native-sdk-request-validation",
        },
    )
    value["summary_adopted"] = True
    return True


def active_adoption(path):
    from millefeuille.domain.deferred_execution import continuing_download

    value = continuing_download()
    return (
        value is not None
        and value.get("checkpoint") == STATE
        and value.get("summary_adopted") is True
        and str(path) == value["summary_request"]["path"]
    )


def allow_existing_analysis(root):
    from millefeuille.domain.deferred_execution import continuing_download

    value = continuing_download()
    if value is None or value.get("checkpoint") != STATE:
        return False
    n.require(Path(root) == Path(value["run"]) / "analysis")
    n.require(not (Path(root) / "summary-response.json").exists())
    n.require(not (Path(root) / "scientific.json").exists())
    return True
