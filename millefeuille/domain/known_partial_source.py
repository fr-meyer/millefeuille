"""Positive legacy-effect reconciliation and one claimed derived-source attempt.

Read-only assessments are opaque observations, NOT execution capabilities. New
work additionally requires the real current native campaign/item/credential
scope. Historical science is never imported or represented as a new PASS.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import os
from pathlib import Path
import re
import stat
import threading
import uuid
from weakref import WeakKeyDictionary

from millefeuille.domain import standalone_writeback as n

NAME = "known-partial-source.json"
SCHEMA = "millefeuille-known-partial-source/v1"
MANIFEST = "millefeuille-native-known-partial-source-pack/v1"
KIND = "known-partial-source"
_FIELDS = (
    "st_dev",
    "st_ino",
    "st_mode",
    "st_uid",
    "st_gid",
    "st_nlink",
    "st_size",
    "st_atime_ns",
    "st_mtime_ns",
    "st_ctime_ns",
)
_MINT = object()
_LOCK = threading.RLock()
_OBSERVED = WeakKeyDictionary()
_ROOT_FILES = {
    "manifest.json",
    "reservation.json",
    "standalone-writeback-NOTE.json",
    "standalone-writeback-NOTE-ack.json",
    "standalone-writeback-NOTE-result.json",
    "standalone-taxonomy-tags-intent.json",
    "standalone-taxonomy-tags-ack.json",
    "standalone-taxonomy-tags-result.json",
    "standalone-taxonomy-tags-approval.json",
}
_RUN_FILES = {
    "00-selected.json",
    "01-download-started.json",
    "02-ocr-started.json",
    "03-ocr-completed.json",
    "04-analysis-started.json",
    "05-analysis-completed.json",
    "06-completed.json",
    "07-retention-intent.json",
    "08-retention-completed.json",
    "taxonomy.json",
    "analysis/reservation.json",
    "analysis/source-map.json",
    "analysis/taxonomy-lock.json",
    "analysis/evidence.json",
    "analysis/summary.json",
    "analysis/classification.json",
    "analysis/summary-request.json",
    "analysis/summary-response.json",
    "analysis/classification-request.json",
    "analysis/classification-response.json",
    "ocr/direct-mistral/reservation.json",
    "ocr/direct-mistral/upload-started.json",
    "ocr/direct-mistral/upload.json",
    "ocr/direct-mistral/ocr-started.json",
    "ocr/direct-mistral/provider-response.json",
    "ocr/direct-mistral/fulltext.md",
    "ocr/direct-mistral/evidence.json",
    "ocr/direct-mistral/cleanup.json",
}
_OCR_NAMES = {
    "fulltext_path": "fulltext.md",
    "evidence_path": "evidence.json",
    "raw_response_path": "provider-response.json",
}


class KnownPartialAssessment:
    """Uncopyable/unserializable observation minted only by positive inspection."""

    __slots__ = ("__weakref__",)

    def __new__(cls, mint=None):
        n.require(mint is _MINT)
        return super().__new__(cls)

    def __repr__(self):
        return "<known-partial read-only assessment>"

    def __copy__(self):
        raise TypeError("assessment cannot be copied")

    def __deepcopy__(self, memo):
        raise TypeError("assessment cannot be copied")

    def __reduce__(self):
        raise TypeError("assessment cannot be serialized")


def _metadata(path):
    status = Path(path).lstat()
    return {field: getattr(status, field) for field in _FIELDS}


def _pdf_bytes(path, cap):
    # Diagnostics may use an owner-owned 0644 original; do not chmod it. This
    # existing bounded NOATIME reader authenticates full10 metadata unchanged.
    from millefeuille.domain.decisions_classification import read_bytes

    return read_bytes(path, cap)


def _inventory(root):
    """Closed bounded census, including directory atimes, with no symlinks."""
    root = n.safe_path(root)
    files, directories, todo = {}, {}, [root]
    while todo:
        path = todo.pop()
        before = _metadata(path)
        n.require(len(files) + len(directories) < 128)
        if stat.S_ISDIR(before["st_mode"]):
            fd = os.open(
                path,
                os.O_RDONLY
                | os.O_DIRECTORY
                | os.O_NOFOLLOW
                | os.O_NOATIME
                | os.O_CLOEXEC,
            )
            try:
                names = sorted(os.listdir(fd))
            finally:
                os.close(fd)
            directories[str(path)] = before
            todo.extend(path / name for name in names)
        else:
            n.require(
                stat.S_ISREG(before["st_mode"])
                and before["st_nlink"] == 1
                and before["st_size"] <= 64 * 1024**2
            )
            raw = n.read_bytes(path, 64 * 1024**2)
            files[str(path)] = {"metadata": before, "sha256": n.sha(raw)}
        n.require(_metadata(path) == before)
    for path, before in directories.items():
        n.require(_metadata(path) == before)
    return {"files": files, "directories": directories}


def _children(values):
    n.require(type(values) is list and len({v["key"] for v in values}) == len(values))
    return {v["key"]: v["data"] for v in values}


def _legacy(paper):
    """Authenticate effects, not the adequacy of old OCR/science/taxonomy."""
    from millefeuille.clients.direct_generation import validate_response
    from millefeuille.domain.completed_ocr import resolve
    from millefeuille.domain.manifest_lineage import validate
    from millefeuille.domain.standalone_retention import validate_completed_retention
    from millefeuille.domain.standalone_taxonomy_tags import _verify

    paper = n.safe_path(paper)
    manifest = n.load(paper / "manifest.json")
    n.require(re.fullmatch(r"[a-f0-9]{32}", manifest["run_id"]))
    run = paper / "runs" / manifest["run_id"]
    before = _inventory(paper)
    expected = {str(paper / f) for f in _ROOT_FILES}
    expected.update(str(run / f) for f in _RUN_FILES)
    expected.add(str(run / (paper.name + ".paper-card.md")))
    n.require(set(before["files"]) == expected)
    directories = {
        str(paper),
        str(run / "analysis/summary-attempt"),
        str(run / "analysis/classification-attempt"),
    }
    for path in expected:
        directories.update(
            str(p) for p in Path(path).parents if p.is_relative_to(paper)
        )
    n.require(set(before["directories"]) == directories)
    authenticated, selected, _ = validate(run, require_pdf=False)
    n.require(authenticated == manifest and manifest["library_type"] == "user")
    retained = validate_completed_retention(run)
    resolve(run)
    base = run / "ocr/direct-mistral"
    upload, cleanup = n.load(base / "upload.json"), n.load(base / "cleanup.json")
    n.require(
        upload["file_id"] == cleanup["file_id"] and cleanup["status"] == "deleted"
    )
    for name in ("upload-started.json", "ocr-started.json"):
        n.require(n.load(base / name) == {"outcome": "unknown_until_response"})
    science = n.load(run / "analysis/evidence.json")
    n.require(science["identity_evidence"] == "adapter-attested-not-provider-verified")
    n.require(science["auth_class"] == "subscription_oauth")
    n.require(
        science["model"] == "openai/gpt-6-astra" and science["reasoning"] == "xhigh"
    )
    n.require(
        science["source_sha256"]
        == "sha256:" + n.sha(n.read_bytes(base / "fulltext.md"))
    )
    reservation = n.load(run / "analysis/reservation.json")
    n.require(reservation["max_calls"] == 2)
    n.require(reservation["status"] == "reserved-no-automatic-retry")
    n.require(reservation["source_sha256"] == science["source_sha256"])
    calls = []
    for task in ("summary", "classification"):
        request_path = run / "analysis" / (task + "-request.json")
        response_path = run / "analysis" / (task + "-response.json")
        request, response = n.load(request_path), n.load(response_path)
        unsigned = {k: v for k, v in request.items() if k != "request_id"}
        n.require(request["request_id"] == "sha256:" + n.digest(unsigned))
        n.require(request["task"] == task and request["model"] == science["model"])
        n.require(request["auth_class"] == science["auth_class"])
        n.require(request["reasoning"] == science["reasoning"])
        validate_response(request, response)
        artifact = n.load(run / "analysis" / (task + ".json"))
        n.require(response["output"] == artifact)
        n.require(science[task + "_sha256"] == "sha256:" + n.digest(artifact))
        calls.append(
            {
                "task": task,
                "provider_request_id": response["provider_request_id"],
                "request_sha256": "sha256:" + n.sha(n.read_bytes(request_path)),
                "response_sha256": "sha256:" + n.sha(n.read_bytes(response_path)),
            }
        )
    n.require(science["calls"] == calls)
    note_intent = n.load(paper / "standalone-writeback-NOTE.json")
    result = n.load(paper / "standalone-writeback-NOTE-result.json")
    ack = n.load(paper / "standalone-writeback-NOTE-ack.json")
    approval = note_intent["approval"]
    n.require(note_intent["schema"] == "millefeuille-standalone-note-journal/v1")
    n.require(note_intent["status"] == "mutation-intent")
    n.require(result["binding"] == note_intent["binding"] == n.digest(approval))
    n.require(approval["run_dir"] == str(run) and approval["run_id"] == run.name)
    n.require(approval["item_key"] == manifest["item_key"])
    n.require(approval["attachment_key"] == manifest["attachment_key"])
    n.require(
        approval["manifest_sha256"] == n.sha(n.read_bytes(paper / "manifest.json"))
    )
    n.require(approval["source_sha256"] == manifest["source"]["sha256"])
    for relative, digest in approval["run_files"].items():
        n.require(
            str(run / relative) in expected
            and n.sha(n.read_bytes(run / relative)) == digest
        )
    for field, value in (
        ("parent", selected["item"]),
        ("attachment", selected["attachment"]),
    ):
        n.require(note_intent[field + "_before"]["data"] == value["data"])
        n.require(approval[field + "_data_sha256"] == n.digest(value["data"]))
        n.require(approval[field + "_version"] == value["version"])
        n.require(n.semantic(result[field + "_after"]) == n.semantic(value))
    payload = note_intent["payload"]
    n.require(type(payload) is list and len(payload) == 1)
    n.require(payload[0]["parentItem"] == manifest["item_key"])
    n.require(n.sha(payload[0]["note"].encode()) == approval["note_html_sha256"])
    marker = "Millefeuille writeback identity: " + approval["identity"]
    n.require(payload[0]["note"].count(marker) == 1)
    note = result["note"]
    n.verify_note(note, {"library": manifest["library_id"], "payload": payload})
    n.require(result["status"] == "written-verified" and result["post_attempts"] == 1)
    n.require(
        result["note_key"] == note["key"] and result["note_version"] == note["version"]
    )
    n.require(
        set(ack["successful"]) == {"0"} and not ack["failed"] and not ack["unchanged"]
    )
    n.require(ack["successful"]["0"]["key"] == note["key"])
    n.require(ack["successful"]["0"]["version"] == note["version"])
    after_children = _children(result["children_after"])
    n.require(after_children.pop(note["key"]) == note["data"])
    n.require(after_children == _children(note_intent["children_before"]))
    tags = n.load(paper / "standalone-taxonomy-tags-intent.json")
    tagged = n.load(paper / "standalone-taxonomy-tags-result.json")
    tag_ack = n.load(paper / "standalone-taxonomy-tags-ack.json")
    tag_approval = n.load(paper / "standalone-taxonomy-tags-approval.json")
    n.require(tags["schema"] == "millefeuille-standalone-taxonomy-tags/v1")
    n.require(
        tags["status"] == "mutation-intent"
        and tags["explicit_live_tag_operation"] is True
    )
    n.require(tagged["status"] == "tagged-verified")
    n.require(
        tagged["intent_digest"]
        == n.sha(n.read_bytes(paper / "standalone-taxonomy-tags-intent.json"))
    )
    n.require(tags["binding"] == tagged["binding"] == tag_ack["binding"])
    n.require(tag_ack["status_code"] == 204 and tag_ack["patch_attempts"] == 1)
    n.require(tag_ack["item_key"] == manifest["item_key"])
    n.require(tag_ack["last_modified_version"] == tagged["version"])
    n.require(tag_approval["artifact_binding"] == note_intent["binding"])
    n.require(
        tag_approval["note_key"] == note["key"]
        and tag_approval["note_version"] == note["version"]
    )
    n.require(
        tag_approval["note_receipt_sha256"]
        == n.sha(n.read_bytes(paper / "standalone-writeback-NOTE-result.json"))
    )
    n.require(tags["before"]["note"]["data"] == note["data"])
    n.require(tags["before"]["attachment"]["data"] == selected["attachment"]["data"])
    n.require(n.semantic(tags["before"]["parent"]) == n.semantic(selected["item"]))
    n.require(
        _children(tags["before"]["children"]) == _children(result["children_after"])
    )
    _verify(tagged["after"], tags["before"], tags["tags"], tagged["version"])
    n.require(_inventory(paper) == before)
    return {
        "paper": str(paper),
        "run": str(run),
        "manifest": manifest,
        "selected": selected,
        "retained": retained,
        "note": note,
        "legacy_inventory": before,
        "science_calls": calls,
        "historical_science_attestation": science["identity_evidence"],
    }


def assess(legacy_paper, original_reference):
    """Positive read-only local qualification; no cloud/provider/auth access."""
    state = _legacy(legacy_paper)
    n.require(
        type(original_reference) is dict
        and set(original_reference) == {"path", "sha256", "md5", "bytes"}
    )
    source = deepcopy(original_reference)
    source["path"] = str(n.safe_path(source["path"]))
    raw = _pdf_bytes(source["path"], 16 * 1024**2)
    manifest = state["manifest"]
    n.require(
        raw.startswith(b"%PDF-")
        and n.sha(raw) == source["sha256"] == manifest["source"]["sha256"]
    )
    n.require(len(raw) == source["bytes"] == manifest["source"]["byte_size"])
    n.require(
        hashlib.md5(raw, usedforsecurity=False).hexdigest()
        == source["md5"]
        == state["selected"]["attachment"]["data"]["md5"]
    )
    state.update(
        source=source, original_metadata=_metadata(source["path"]), consumed=False
    )
    handle = KnownPartialAssessment(_MINT)
    with _LOCK:
        _OBSERVED[handle] = state
    return handle


def _state(handle, *, consume=False):
    with _LOCK:
        n.require(type(handle) is KnownPartialAssessment and handle in _OBSERVED)
        value = _OBSERVED[handle]
        if consume:
            n.require(not value["consumed"])
            value["consumed"] = True  # A failure never refunds a source attempt.
        state = deepcopy(value)
    n.require(_inventory(state["paper"]) == state["legacy_inventory"])
    n.require(_metadata(state["source"]["path"]) == state["original_metadata"])
    return state


def describe(assessment):
    state = _state(assessment)
    manifest = state["manifest"]
    return {
        "schema": SCHEMA,
        "kind": KIND,
        "item_key": manifest["item_key"],
        "library_id": manifest["library_id"],
        "attachment_key": manifest["attachment_key"],
        "legacy_paper": state["paper"],
        "original_source": deepcopy(state["source"]),
        "note_key": state["note"]["key"],
        "note_version": state["note"]["version"],
        "known_upload_and_ocr": True,
        "known_oauth_science_calls": len(state["science_calls"]),
        "science_identity_evidence": state["historical_science_attestation"],
        "provider_usage_verified": False,
        "known_note_post_count": 1,
        "unknown_effects": "NONE_IN_CLOSED_LEGACY_CENSUS",
        "legacy_files": len(state["legacy_inventory"]["files"]),
        "legacy_metadata_unchanged": True,
        "live_cloud_reconciled": False,
        "current_epoch_accepted": False,
        "execution_authority": False,
    }


def _claim(paper, row, campaign, capability, *, role, credential_stage):
    from millefeuille.domain.native_full_scope_campaign import current_campaign
    from millefeuille.domain.parallel_item_scope import require_current

    facts = require_current(
        paper, role=role, credential_stage=credential_stage, capability=capability
    )
    n.require(facts["stage"] == "intake" and facts["item_key"] == row["item_key"])
    n.require(current_campaign(facts) is campaign)
    n.require(campaign.dispositions[row["item_key"]]["kind"] == KIND)
    return facts


async def _cloud(args, row, state, campaign, capability, paper):
    from millefeuille.credentials import credential_value
    from millefeuille.domain.paper_intake import _discover_explicit, _get

    library = state["manifest"]["library_id"]
    _claim(
        paper, row, campaign, capability, role="discovery", credential_stage="discovery"
    )
    selected = await _discover_explicit(args, row, library)
    n.require(selected["attachment"]["key"] == state["manifest"]["attachment_key"])
    n.require(selected["attachment"]["data"]["md5"] == state["source"]["md5"])
    children = n.parse(selected["children_raw_utf8"].encode())
    found = [child for child in children if child["key"] == state["note"]["key"]]
    n.require(len(found) == 1 and found[0]["data"] == state["note"]["data"])
    n.require(found[0]["version"] == state["note"]["version"])
    _claim(
        paper, row, campaign, capability, role="discovery", credential_stage="discovery"
    )
    pdf = await _get(
        "https://api.zotero.org/users/"
        + library
        + "/items/"
        + row["attachment_key"]
        + "/file",
        credential_value("ZOTERO_READ_KEY", stage="discovery"),
        cap=16 * 1024**2,
        pdf=True,
    )
    n.require(pdf.startswith(b"%PDF-") and n.sha(pdf) == state["source"]["sha256"])
    n.require(len(pdf) == state["source"]["bytes"])
    n.require(
        hashlib.md5(pdf, usedforsecurity=False).hexdigest() == state["source"]["md5"]
    )
    _claim(
        paper, row, campaign, capability, role="discovery", credential_stage="discovery"
    )
    return selected, pdf


def execute(args, row, campaign, assessment):
    """Same NativeStageDriver intake; no fallback, standalone worker or grant."""
    import asyncio

    from millefeuille.clients.direct_mistral import _extract_single
    from millefeuille.credentials import credential_value
    from millefeuille.domain.clean_evidence import analyze
    from millefeuille.domain.clean_final import generation_preflight
    from millefeuille.domain.clean_taxonomy import current
    from millefeuille.domain.deferred_execution import publishing, retention_preflight
    from millefeuille.domain.deferred_final import seal
    from millefeuille.domain.full_scope_selection import (
        bindings_for_row,
        read_reference,
    )
    from millefeuille.domain.oversized_pdf_ocr import materialize
    from millefeuille.domain.paper_intake import _artifact, _save
    from millefeuille.domain.parallel_item_scope import current_capability
    from millefeuille.domain.pipeline_guards import stage
    from millefeuille.domain.pipeline_resources import admit, check
    from millefeuille.domain.postrun_reuse import _ref

    n.require(args.live is True and args.defer_final is True and args.max_items == 1)
    n.require(not args.legacy_analysis_only and not args.executor_command)
    n.require(not args.taxonomy and not args.final_taxonomy and args.tag is None)
    library = campaign.scope["input"]["library_id"]
    paper = n.safe_path(
        Path(args.output_dir) / ("user-" + library + "-" + row["item_key"])
    )
    capability = current_capability()
    facts = _claim(
        paper, row, campaign, capability, role="discovery", credential_stage="discovery"
    )
    selection = read_reference(dict(facts["selection"]))
    n.require(
        [r for r in selection["candidates"] if r["item_key"] == row["item_key"]]
        == [row]
    )
    n.require(args.item_key == row["item_key"] and row["source_kind"] == "single")
    bindings_for_row(row, library)
    state = _state(assessment)
    n.require(
        state["manifest"]["item_key"] == row["item_key"]
        and state["manifest"]["library_id"] == library
    )
    n.require(state["manifest"]["attachment_key"] == row["attachment_key"])
    n.require(state["source"]["md5"] == row["expected_pdf_md5"])
    n.require(paper.parent != Path(state["paper"]).parent and not paper.exists())
    retention_preflight(args.keep_pdf)
    from millefeuille.domain.native_sdk_bridge import selected as sdk_selected

    n.require(sdk_selected())  # No legacy token/HTTP/API-key science route.
    generation_preflight()  # Packaged selected OpenClaw OAuth SDK, no executor.
    registry = current(args.taxonomy_store)
    if registry["entries"]:
        n.require(bool(credential_value("OPENAI_API_KEY", stage="decisions").strip()))
    n.require(bool(credential_value("MISTRAL_API_KEY", stage="ocr").strip()))
    check(paper.parent, args.taxonomy_store, 4, 1)
    selected, pdf = asyncio.run(_cloud(args, row, state, campaign, capability, paper))
    # Atomic in-process consumption plus exclusive persistent paper reservation.
    state = _state(assessment, consume=True)
    _claim(
        paper, row, campaign, capability, role="discovery", credential_stage="discovery"
    )
    run = paper / "runs" / uuid.uuid4().hex
    binding = {
        "run_id": run.name,
        "library_type": "user",
        "library_id": library,
        "item_key": row["item_key"],
        "attachment_key": row["attachment_key"],
        "item_version": selected["item"]["version"],
        "attachment_version": selected["attachment"]["version"],
        "tag": None,
        "selection_mode": "explicit-scope",
        "source_kind": "single",
        "max_items": 1,
        "zotero_writeback": "none",
    }
    with publishing(paper):
        paper.mkdir(mode=0o700)
        run.parent.mkdir(mode=0o700)
        run.mkdir(mode=0o700)
        _save(paper / "reservation.json", binding)
        _save(run / "00-selected.json", selected)
        _save(run / "01-download-started.json", binding)
    original = paper / "source.pdf"
    with publishing(original), original.open("xb") as stream:
        os.chmod(original, 0o600)
        stream.write(pdf)
        stream.flush()
        os.fsync(stream.fileno())
    del pdf
    source = {**state["source"], "path": str(original)}
    _claim(paper, row, campaign, capability, role="ocr", credential_stage="ocr")
    admit(run, args.taxonomy_store)
    with publishing(run / "ocr-input"):
        transformed = materialize(source, run / "ocr-input")
    n.require(transformed["ocr_request_count"] == 1)
    n.require(transformed["derivative_sha256"] != source["sha256"])
    n.require(transformed["derivative_pages"] > len(transformed["source_pages"]))
    derivative = Path(transformed["derivative_path"])
    _verify_transform(
        transformed,
        source,
        {
            "path": str(derivative),
            "sha256": transformed["derivative_sha256"],
            "bytes": transformed["derivative_bytes"],
            "pages": transformed["derivative_pages"],
        },
        run / "ocr-input",
    )
    data = _pdf_bytes(derivative, 32 * 1024**2)
    n.require(n.sha(data) == transformed["derivative_sha256"])
    descriptor = {
        "schema": SCHEMA,
        "run_dir": str(run),
        "library_id": library,
        "item_key": row["item_key"],
        "attachment_key": row["attachment_key"],
        "legacy_paper": state["paper"],
        "legacy_run": state["run"],
        "legacy_inventory": state["legacy_inventory"],
        "original_source": source,
        "original_note": state["note"],
        "transform": _ref(run / "ocr-input/transform.json"),
        "derivative": {
            "path": str(derivative),
            "sha256": n.sha(data),
            "bytes": len(data),
            "pages": transformed["derivative_pages"],
        },
        "intent": dict(facts["intent"]),
        "selection": dict(facts["selection"]),
        "intake_ownership": dict(facts["ownership"]),
        "intake_effect_proof": dict(facts["proof"]),
        "live_original_cloud_readback": {
            "sha256": source["sha256"],
            "bytes": source["bytes"],
            "md5": source["md5"],
        },
        "max_new_ocr_requests": 1,
        "same_weak_source_replayed": False,
        "historical_science_reused": False,
        "new_scientific_execution": True,
        "note_creation_permitted": False,
        "prior_note_update": "current-epoch-exact-CAS-only",
        "current_epoch_accepted": False,
        "execution_authority": False,
    }
    _save(run / NAME, descriptor)
    _save(
        paper / "manifest.json",
        {
            **binding,
            "schema_version": MANIFEST,
            "title": selected["item"]["data"].get("title", ""),
            "source": {
                "ref": "source.pdf",
                "sha256": source["sha256"],
                "byte_size": source["bytes"],
            },
            "source_provenance": "authenticated-original-zotero-attachment",
            "derived_ocr_input": descriptor["derivative"],
            "known_partial_source": _ref(run / NAME),
        },
    )
    _save(
        run / "02-ocr-started.json",
        {
            **binding,
            "model": "mistral-ocr-latest",
            "source_sha256": source["sha256"],
            "ocr_input_sha256": n.sha(data),
            "transform": descriptor["transform"],
            "max_ocr_requests": 1,
        },
    )
    dispatches = 0

    def before_wire():
        nonlocal dispatches
        _state(assessment)
        _claim(paper, row, campaign, capability, role="ocr", credential_stage="ocr")
        admit(run, args.taxonomy_store)
        n.require(dispatches < 2)  # Exactly one upload followed by one OCR.
        dispatches += 1

    with stage(run, "ocr"):
        ocr = _extract_single(
            derivative,
            run / "ocr",
            model="mistral-ocr-latest",
            timeout_seconds=180.0,
            max_pages=64,
            max_input_bytes=32 * 1024**2,
            admission=before_wire,
            _prepared=(data, transformed["derivative_pages"]),
        )
    n.require(dispatches == 2)
    files = {name: _artifact(ocr, name, run) for name in _OCR_NAMES}
    _save(run / "03-ocr-completed.json", {"files": files, "result": ocr})
    _save(
        run / "ocr-input/source-map.json",
        _page_map(descriptor, transformed, n.load(ocr["raw_response_path"])),
    )
    resolve_ocr(run)
    _state(assessment)
    _claim(paper, row, campaign, capability, role="science", credential_stage="science")
    admit(run, args.taxonomy_store)
    _save(
        run / "04-analysis-started.json",
        {**binding, "model": "openai/gpt-6-astra", "reasoning": "xhigh"},
    )
    with stage(run, "science"):
        result = analyze(
            ocr["fulltext_path"],
            run / "analysis",
            title=selected["item"]["data"].get("title", ""),
            paper_id="zotero-" + row["item_key"],
            executor_argv=None,
        )
    files = {
        name: _artifact(result, name, run) for name in ("summary_path", "evidence_path")
    }
    _save(run / "05-analysis-completed.json", {"files": files, "result": result})
    _state(assessment)
    _claim(paper, row, campaign, capability, role="science", credential_stage="science")
    sealed = seal(run)
    return {
        "schema_version": "millefeuille-process-result/v1",
        "status": "science-ready-not-final",
        "run_id": run.name,
        "run_dir": str(run),
        "paper_dir": str(paper),
        "science_receipt": _ref(run / "05-science-ready-not-final.json"),
        "source_sha256": source["sha256"],
        "science_reused_without_replay": False,
        "new_scientific_execution": True,
        "current_epoch_accepted": False,
        "receipt": sealed,
    }


def _descriptor(run):
    from millefeuille.domain.parallel_stage_receipts import checked
    from millefeuille.domain.postrun_reuse import _ref

    run = n.safe_path(run)
    descriptor = n.load(run / NAME)
    manifest = n.load(run.parent.parent / "manifest.json")
    n.require(descriptor["schema"] == SCHEMA and descriptor["run_dir"] == str(run))
    n.require(manifest["schema_version"] == MANIFEST)
    n.require(manifest["known_partial_source"] == _ref(run / NAME))
    n.require(
        descriptor["execution_authority"] is False
        and descriptor["note_creation_permitted"] is False
    )
    n.require(
        descriptor["new_scientific_execution"] is True
        and descriptor["historical_science_reused"] is False
    )
    n.require(
        descriptor["max_new_ocr_requests"] == 1
        and descriptor["same_weak_source_replayed"] is False
    )
    n.require(descriptor["prior_note_update"] == "current-epoch-exact-CAS-only")
    n.require(descriptor["current_epoch_accepted"] is False)
    n.require(_inventory(descriptor["legacy_paper"]) == descriptor["legacy_inventory"])
    legacy = _legacy(descriptor["legacy_paper"])
    n.require(
        legacy["run"] == descriptor["legacy_run"]
        and legacy["note"] == descriptor["original_note"]
    )
    for field in ("item_key", "attachment_key", "library_id"):
        n.require(manifest[field] == descriptor[field] == legacy["manifest"][field])
    source = descriptor["original_source"]
    n.require(source["path"] == str(run.parent.parent / "source.pdf"))
    n.require(source["sha256"] == legacy["manifest"]["source"]["sha256"])
    n.require(source["bytes"] == legacy["manifest"]["source"]["byte_size"])
    n.require(source["md5"] == legacy["selected"]["attachment"]["data"]["md5"])
    n.require(
        manifest["source"]
        == {
            "ref": "source.pdf",
            "sha256": source["sha256"],
            "byte_size": source["bytes"],
        }
    )
    n.require(
        descriptor["live_original_cloud_readback"]
        == {k: source[k] for k in ("sha256", "md5", "bytes")}
    )
    n.require(manifest["derived_ocr_input"] == descriptor["derivative"])
    intent, selection = checked(descriptor["intent"]), checked(descriptor["selection"])
    n.require(intent["selection"] == descriptor["selection"])
    rows = [
        r for r in selection["candidates"] if r["item_key"] == descriptor["item_key"]
    ]
    n.require(len(rows) == 1 and rows[0]["source_kind"] == "single")
    selected = n.load(run / "00-selected.json")
    from millefeuille.domain.paper_intake import compare_explicit_selected

    compare_explicit_selected(
        rows[0]["selected"], selected, library=descriptor["library_id"]
    )
    note = next(
        c
        for c in n.parse(selected["children_raw_utf8"].encode())
        if c["key"] == legacy["note"]["key"]
    )
    n.require(
        note["data"] == legacy["note"]["data"]
        and note["version"] == legacy["note"]["version"]
    )
    checked(descriptor["intake_ownership"])
    checked(descriptor["intake_effect_proof"])
    return descriptor


def validate_manifest(run, *, require_pdf=True):
    """Original attachment provenance, never the derived upload identity."""
    from millefeuille.domain.postrun_reuse import _ref

    run = n.safe_path(run)
    descriptor = _descriptor(run)
    manifest = n.load(run.parent.parent / "manifest.json")
    selected = n.load(run / "00-selected.json")
    binding = n.load(run.parent.parent / "reservation.json")
    n.require(run.parent.name == "runs" and run.name == binding["run_id"])
    n.require(binding == n.load(run / "01-download-started.json"))
    n.require(all(manifest[k] == v for k, v in binding.items()))
    n.require(
        run.parent.parent.name
        == "user-" + binding["library_id"] + "-" + binding["item_key"]
    )
    for name, field in (("item", "item"), ("attachment", "attachment")):
        n.item_identity(selected[name], binding[field + "_key"], binding["library_id"])
        n.require(selected[name]["version"] == binding[field + "_version"])
    source = descriptor["original_source"]
    path = Path(source["path"])
    if require_pdf or path.exists():
        raw = _pdf_bytes(path, 16 * 1024**2)
        n.require(n.sha(raw) == source["sha256"] and len(raw) == source["bytes"])
        n.require(hashlib.md5(raw, usedforsecurity=False).hexdigest() == source["md5"])
    else:
        from millefeuille.domain.parallel_stage_receipts import (
            verify_native_epoch_retired_source,
        )

        n.require(
            verify_native_epoch_retired_source(str(run))["source"] == manifest["source"]
        )
    return (
        manifest,
        selected,
        {
            "manifest_sha256": _ref(run.parent.parent / "manifest.json")["sha256"],
            "known_partial_source": _ref(run / NAME),
            "run_id": run.name,
        },
    )


def _transform(descriptor):
    from millefeuille.domain.parallel_stage_receipts import checked

    directory = Path(descriptor["run_dir"]) / "ocr-input"
    n.require(descriptor["transform"]["path"] == str(directory / "transform.json"))
    transformed = checked(descriptor["transform"])
    return _verify_transform(
        transformed, descriptor["original_source"], descriptor["derivative"], directory
    )


def _verify_transform(transformed, source, derivative, directory):
    """Verify genuine isolated transform evidence; never grants OCR admission."""
    from millefeuille.domain.oversized_pdf_ocr import SCHEMA as TRANSFORM
    from millefeuille.domain.oversized_pdf_ocr import _coverage
    from millefeuille.domain.pdf_chunks import encode, validate_plan

    n.require(
        transformed["schema"] == TRANSFORM
        and transformed["outcome"] == "derivative-verified"
    )
    for key in ("sha256", "bytes", "md5"):
        n.require(transformed["source_" + key] == source[key])
    n.require(
        derivative["path"]
        == transformed["derivative_path"]
        == str(Path(directory) / "ocr-tiles.pdf")
    )
    for key in ("sha256", "bytes", "pages"):
        n.require(transformed["derivative_" + key] == derivative[key])
    n.require(
        derivative["sha256"] != source["sha256"]
        and derivative["pages"] > len(transformed["source_pages"])
    )
    n.require(
        transformed["ocr_request_count"] == 1 and transformed["text_extracted"] is False
    )
    n.require(transformed["provider_admission"] is False)
    n.require(transformed["encoded_content_and_resources_preserved"] is True)
    n.require(transformed["coverage"] == "exact-visible-box-partition")
    _coverage(transformed["source_pages"], transformed["tiles"])
    n.require(
        transformed["pdf_to_source_mapping_sha256"]
        == n.sha(encode(transformed["tiles"]))
    )
    n.require(
        [t["derivative_page"] for t in transformed["tiles"]]
        == list(range(derivative["pages"]))
    )
    boundary = transformed["boundary"]
    n.require(boundary["resource_setup_receipt"] == "seccomp-zero-io-mapped/v1")
    n.require(
        boundary["input_cap_bytes"] == 16777216
        and boundary["post_filter_fd_io_bytes"] == 0
    )
    n.require(boundary["child_reaped"] is True and boundary["exit_code"] == 0)
    n.require(transformed["limits_enforced"] is True)
    validate_plan(transformed["chunk_plan"])
    plan = transformed["chunk_plan"]
    n.require(
        len(plan["chunks"]) == 1 and plan["input_page_count"] == derivative["pages"]
    )
    n.require(plan["input_bytes"] == derivative["bytes"])
    n.require(
        plan["source_sha256"] == plan["chunks"][0]["sha256"] == derivative["sha256"]
    )
    n.require(
        plan["request_budget"]["ocr"] == 1 and plan["request_budget"]["retry"] == 0
    )
    return transformed


def _page_map(descriptor, transformed, response):
    """Explicit tile-to-original provenance, no invented word boxes/citations."""
    pages = response["pages"]
    n.require(len(pages) == len(transformed["tiles"]))
    mapped, offset = [], 0
    for i, (page, tile) in enumerate(zip(pages, transformed["tiles"], strict=True)):
        marker = "<!-- page " + str(i + 1) + " -->"
        block = (marker + "\n" + page["markdown"]).encode()
        mapped.append(
            {
                **tile,
                "fulltext_marker": marker,
                "fulltext_utf8_range": [offset, offset + len(block)],
                "markdown_sha256": n.sha(page["markdown"].encode()),
            }
        )
        offset += len(block) + 2  # Exact double-LF separator from native OCR.
    return {
        "schema": "millefeuille-derived-ocr-original-page-map/v1",
        "attachment_key": descriptor["attachment_key"],
        "original_sha256": descriptor["original_source"]["sha256"],
        "ocr_input_sha256": descriptor["derivative"]["sha256"],
        "transform": descriptor["transform"],
        "fulltext_marker_kind": "derivative-page-not-original-page",
        "pages": mapped,
    }


def resolve_ocr(run, *, record=None):
    """Authenticate one completed derived OCR and unchanged original identity."""
    run = n.safe_path(run)
    descriptor = _descriptor(run)
    validate_manifest(run, require_pdf=False)
    transformed = _transform(descriptor)
    record = n.load(run / "03-ocr-completed.json") if record is None else record
    n.require(
        set(record) == {"files", "result"} and set(record["files"]) == set(_OCR_NAMES)
    )
    base = run / "ocr/direct-mistral"
    paths = {}
    for key, name in _OCR_NAMES.items():
        path = base / name
        n.require(
            record["files"][key]
            == {
                "ref": str(path.relative_to(run)),
                "sha256": n.sha(n.read_bytes(path, 64 * 1024**2)),
            }
        )
        n.require(record["result"][key] == str(path))
        paths[key] = path
    evidence = n.parse(n.read_bytes(paths["evidence_path"], 64 * 1024**2))
    response = n.parse(n.read_bytes(paths["raw_response_path"], 64 * 1024**2))
    journal = n.load(base / "reservation.json")
    n.require(not (base / "failure.json").exists())
    n.require(not (base / "DOCUMENT-FAILURE.json").exists())
    n.require(journal["canonical_filename"] == "ocr-tiles.pdf")
    n.require(all(evidence[k] == v for k, v in journal.items()))
    n.require(evidence["pages"] == response["pages"])
    n.require(
        evidence["schema_version"] == "millefeuille-direct-ocr/v1"
        and evidence["provider"] == "mistral"
    )
    n.require(
        evidence["requested_model"]
        == record["result"]["requested_model"]
        == "mistral-ocr-latest"
    )
    n.require(
        evidence["returned_model"]
        == response["model"]
        == record["result"]["returned_model"]
        and bool(response["model"])
    )
    derivative = descriptor["derivative"]
    n.require(
        evidence["source_sha256"] == derivative["sha256"]
        and evidence["input_bytes"] == derivative["bytes"]
    )
    n.require(
        evidence["page_count"]
        == evidence["input_page_count"]
        == record["result"]["page_count"]
        == derivative["pages"]
        == len(response["pages"])
    )
    n.require(
        all(
            type(p["index"]) is int and p["index"] == i and type(p["markdown"]) is str
            for i, p in enumerate(response["pages"])
        )
    )
    text = "\n\n".join(
        f"<!-- page {i + 1} -->\n{p['markdown']}"
        for i, p in enumerate(response["pages"])
    ).encode()
    n.require(any(p["markdown"].strip() for p in response["pages"]))
    n.require(text == n.read_bytes(paths["fulltext_path"], 64 * 1024**2))
    n.require(
        evidence["fulltext_sha256"] == n.sha(text)
        and evidence["raw_response_sha256"]
        == n.sha(n.read_bytes(paths["raw_response_path"], 64 * 1024**2))
    )
    upload, cleanup = n.load(base / "upload.json"), n.load(base / "cleanup.json")
    n.require(
        cleanup
        == {"file_id": upload["file_id"], "status": "deleted", "automatic_retry": False}
    )
    n.require(
        evidence["cleanup"] == "deleted"
        and evidence["original_pdf_path"] == str(base / "original.pdf")
    )
    for name in ("upload-started.json", "ocr-started.json"):
        n.require(n.load(base / name) == {"outcome": "unknown_until_response"})
    started = n.load(run / "02-ocr-started.json")
    n.require(started["source_sha256"] == descriptor["original_source"]["sha256"])
    n.require(
        started["ocr_input_sha256"] == derivative["sha256"]
        and started["max_ocr_requests"] == 1
    )
    n.require(started["transform"] == descriptor["transform"])
    n.require(
        n.load(run / "ocr-input/source-map.json")
        == _page_map(descriptor, transformed, response)
    )
    for path in (Path(derivative["path"]), base / "original.pdf"):
        if path.exists():
            raw = _pdf_bytes(path, 32 * 1024**2)
            n.require(
                n.sha(raw) == derivative["sha256"] and len(raw) == derivative["bytes"]
            )
        else:
            # Native retention owns absence/custody of ALL physical sources.
            from millefeuille.domain.parallel_stage_receipts import (
                verify_native_epoch_retired_source,
            )

            verify_native_epoch_retired_source(str(run))
    return paths


def original_note(run):
    """Only existing-note CAS may consume this immutable historical identity."""
    return deepcopy(_descriptor(run)["original_note"])


def review_paths(run):
    paths = resolve_ocr(run)
    return {
        "ocr_evidence": paths["evidence_path"],
        "ocr_response": paths["raw_response_path"],
        "original_transform": Path(run) / "ocr-input/transform.json",
        "original_page_map": Path(run) / "ocr-input/source-map.json",
    }


def physical_sources(run):
    """Exact 3-copy physical census, NOT one identity for all PDF copies."""
    descriptor = _descriptor(run)
    original, derivative = descriptor["original_source"], descriptor["derivative"]
    return [
        {
            "path": original["path"],
            "sha256": original["sha256"],
            "byte_size": original["bytes"],
            "original_md5": original["md5"],
            "original_sha256": original["sha256"],
            "attachment_key": descriptor["attachment_key"],
            "role": "original-attachment",
        },
        *[
            {
                "path": str(path),
                "sha256": derivative["sha256"],
                "byte_size": derivative["bytes"],
                "original_md5": original["md5"],
                "original_sha256": original["sha256"],
                "attachment_key": descriptor["attachment_key"],
                "role": "derived-ocr-input",
            }
            for path in (
                Path(derivative["path"]),
                Path(run) / "ocr/direct-mistral/original.pdf",
            )
        ],
    ]
