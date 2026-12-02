"""Whole-member scientific projection for native multi-PDF item stages.

No scheduler, classifier, publisher or provider fallback is introduced. Native
final stages consume project()/review_materials()/scientific_note() and keep
existing exact-effect, independent-review and Decision API controls.
"""

from __future__ import annotations

from collections.abc import Mapping
import html
from pathlib import Path
from typing import Any

from millefeuille.clients.direct_generation import validate_response
from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.multi_pdf_intake import (
    MAX_EVIDENCE_BYTES,
    MAX_JOINED_BYTES,
    MultiPDFScope,
    _admit,
    _checked,
    _load,
    _need,
    _pin,
    _read,
    _save,
    load_scope,
    verify_ocr_join,
)

SCIENCE_SCHEMA = "millefeuille-native-multi-pdf-science/v1"
SEAL_SCHEMA = "millefeuille-native-multi-pdf-science-seal/v1"
REFERENCE_SCHEMA = "millefeuille-native-multi-pdf-science-reference/v1"


def _group_analysis(scope: MultiPDFScope, group: str) -> Path:
    return scope.run / "analysis" / "readings" / group


def _verify_group(scope: MultiPDFScope, reading: Mapping[str, Any]) -> dict[str, Any]:
    """Reconstruct the existing clean scientific-analysis request and response."""
    group = reading["reading_group"]
    root = _group_analysis(scope, group)
    request, response, science = (
        _load(root / name)
        for name in ("summary-request.json", "summary-response.json", "scientific.json")
    )
    validate_response(request, response)
    _need(
        request["request_id"]
        == n.digest({k: v for k, v in request.items() if k != "request_id"}),
        "scientific request ID drift",
    )
    transport = response.get("transport_evidence", {})
    _need(
        transport.get("kind") == "openclaw-native-sdk-process/v1"
        and transport.get("endpoint")
        == "https://chatgpt.com/backend-api/codex/responses"
        and request["auth_class"] == "subscription_oauth"
        and request["task"] == "summary"
        and "registry" not in request["input"],
        "scientific synthesis must be supported OpenClaw ChatGPT OAuth",
    )
    raw = _read(Path(reading["fulltext_path"]), MAX_JOINED_BYTES)
    _need(n.sha(raw) == reading["fulltext_sha256"], "reading text drift")
    _need(
        _read(root / "fulltext.txt", MAX_JOINED_BYTES) == raw, "analysis source differs"
    )
    lines = raw.decode().splitlines()
    spans = [
        {
            "locator": f"fulltext:L{i + 1}-L{min(i + 40, len(lines))}",
            "text": "\n".join(lines[i : i + 40]),
        }
        for i in range(0, len(lines), 40)
    ]
    summary = response["output"].get("summary")
    _need(
        set(response["output"]) == {"summary"}
        and isinstance(summary, str)
        and 1 <= len(summary) <= 50000,
        "invalid scientific summary",
    )
    _need(
        request["input"]["source_sha256"] == "sha256:" + n.sha(raw)
        and request["input"]["source_spans"] == spans
        and request["input"]["paper_id"] == scope.item_key + "." + group,
        "group scientific request drift",
    )
    expected = {
        "paper_id": scope.item_key + "." + group,
        "source_sha256": "sha256:" + n.sha(raw),
        "summary": summary,
        "source_spans": spans,
        "provenance": {
            "kind": "taxonomy-free-scientific-analysis",
            "response_sha256": n.digest(response),
        },
    }
    _need(science == expected, "group scientific output drift")
    return {
        "reading_group": group,
        "attachment_keys": reading["attachment_keys"],
        "fulltext_sha256": n.sha(raw),
        "scientific": science,
        "provider_request_id": response["provider_request_id"],
        "files": {
            name: _pin(root / name)
            for name in (
                "fulltext.txt",
                "scientific.json",
                "summary-request.json",
                "summary-response.json",
            )
        },
    }


def analyze_scope(scope: MultiPDFScope) -> dict[str, Any]:
    """Analyze each DISTINCT reading group, never collapse unrelated extracts.

    Calls the existing clean_evidence.analyze under the caller's active item
    capability. Its durable request reservations and unknown-effect refusal are
    unchanged. Complete groups are authenticated before reuse; partial effects
    are not retried through a new output directory.
    """
    from millefeuille.domain.clean_evidence import analyze
    from millefeuille.domain.deferred_execution import publishing
    from millefeuille.domain.multi_pdf_intake import _mkdir, _publish
    from millefeuille.domain.native_sdk_bridge import selected

    _admit(scope, "science")
    _need(selected(), "OpenClaw native OAuth profile required, no alternate executor")
    ocr = verify_ocr_join(scope)
    groups = []
    for reading in ocr["reading_groups"]:
        _admit(scope, "science")
        root = _group_analysis(scope, reading["reading_group"])
        if (root / "scientific.json").exists():
            groups.append(_verify_group(scope, reading))
            continue
        # A partial existing group is conservatively held. Existing C4 recovery
        # must reconcile it; a different root would duplicate an uncertain call.
        _need(
            not root.exists(), "partial group analysis requires native reconciliation"
        )
        _mkdir(root.parent)
        with publishing(root):
            analyze(
                reading["fulltext_path"],
                root,
                title=scope.selection["item"]["data"]["title"]
                + " [reading group "
                + reading["reading_group"]
                + "]",
                paper_id=scope.item_key + "." + reading["reading_group"],
            )
        groups.append(_verify_group(scope, reading))
    evidence = _projection(scope, ocr, groups)
    _publish(
        scope.run / "analysis" / "fulltext.txt",
        _read(scope.run / "multi-ocr" / "fulltext.md", MAX_JOINED_BYTES),
    )
    _save(scope.run / "analysis" / "multi-scientific.json", evidence)
    return evidence


def _projection(
    scope: MultiPDFScope, ocr: Mapping[str, Any], groups: list[dict[str, Any]]
) -> dict[str, Any]:
    _need(
        [g["reading_group"] for g in groups]
        == [g["reading_group"] for g in ocr["reading_groups"]],
        "scientific reading membership drift",
    )
    summary = "\n\n".join(
        "Reading group "
        + g["reading_group"]
        + " (attachments "
        + ", ".join(g["attachment_keys"])
        + ")\n"
        + g["scientific"]["summary"]
        for g in groups
    )
    _need(len(summary) <= 50000, "joined summary exceeds existing final-stage bound")
    return {
        "paper_id": scope.item_key,
        "source_sha256": ocr["source_hash"],
        "summary": summary,
        "source_spans": ocr["source_spans"],
        "provenance": {
            "kind": "taxonomy-free-multi-pdf-scientific-analysis",
            "schema": SCIENCE_SCHEMA,
            "ocr_evidence_sha256": n.digest(ocr),
            "reading_groups": groups,
            "source_scope": ocr["source_scope"],
            "automatic_retry": False,
            "independent_review": "required-not-claimed",
        },
    }


def project(run: Path, *, revision: int = 0) -> dict[str, Any]:
    """Read-only final-classifier evidence; classification remains Decision API."""
    _need(type(revision) is int and revision in (0, 1), "unsupported revision")
    if revision:
        return _corrected_projection(run, revision)
    scope = load_scope(run)
    ocr = verify_ocr_join(scope)
    actual = _projection(
        scope, ocr, [_verify_group(scope, g) for g in ocr["reading_groups"]]
    )
    _need(
        _load(scope.run / "analysis" / "multi-scientific.json") == actual,
        "multi-scientific projection drift",
    )
    _need(
        _read(scope.run / "analysis" / "fulltext.txt", MAX_JOINED_BYTES)
        == _read(scope.run / "multi-ocr" / "fulltext.md", MAX_JOINED_BYTES),
        "whole source text drift",
    )
    return actual


def _scientific_path(run: Path, revision: int) -> Path:
    if not revision:
        return run / "analysis" / "multi-scientific.json"
    from millefeuille.domain.scientific_revision import science_path

    return science_path(run, revision)


def _corrected_projection(run: Path, revision: int) -> dict[str, Any]:
    from millefeuille.domain.request_recovery import chosen_paths

    run = n.safe_path(run)
    parent = project(run, revision=revision - 1)
    source = _scientific_path(run, revision)
    request_path, response_path = chosen_paths(
        source.parent / "correction-request.json"
    )
    request, response = _load(request_path), _load(response_path)
    validate_response(request, response)
    _need(
        request["request_id"]
        == n.digest({k: v for k, v in request.items() if k != "request_id"})
        and request["task"] == "summary"
        and request["auth_class"] == "subscription_oauth"
        and response.get("transport_evidence", {}).get("kind")
        == "openclaw-native-sdk-process/v1",
        "corrected synthesis must remain supported OpenClaw OAuth",
    )
    packet = request["input"]
    parent_sha = n.sha(_read(_scientific_path(run, revision - 1)))
    _need(
        packet["revision"] == revision
        and packet["parent_revision"] == revision - 1
        and packet["scientific"] == parent
        and packet["parent_scientific_sha256"] == parent_sha,
        "corrected multi-scientific lineage drift",
    )
    actual = _load(source)
    summary = response["output"].get("summary")
    _need(isinstance(summary, str) and 1 <= len(summary) <= 50000, "invalid correction")
    expected = {
        **parent,
        "summary": summary,
        "provenance": {
            "kind": "corrected-scientific-analysis",
            "response_sha256": n.digest(response),
            "parent_sha256": parent_sha,
            "revision": revision,
        },
    }
    _need(actual == expected, "corrected member source or summary drift")
    return actual


def review_materials(run: Path, *, revision: int = 0) -> dict[str, Path]:
    """Exact path map for EXISTING independent_review.prepare_review_request.

    Parent replaces only its singleton source selection with this path map. Its
    instruction/verdict parsing, complete-source/note/payload reads, hashes,
    request reservation, correction limit and effect custody stay authoritative.
    No review verdict is minted by this module.
    """
    scope = load_scope(run)
    project(scope.run, revision=revision)
    evidence = project(scope.run)
    paths = {
        "fulltext": scope.run / "analysis" / "fulltext.txt",
        "scientific": _scientific_path(scope.run, revision),
        "ocr_multi": scope.run / "multi-ocr" / "evidence.json",
        "source_manifest": scope.pack / "manifest.json",
        "member_selection": scope.run / "multi-intake.json",
    }
    ocr = _load(paths["ocr_multi"])
    for member in ocr["members"]:
        key = member["attachment_key"]
        for name in ("provider-response.json", "evidence.json", "fulltext.md"):
            paths[f"attachment:{key}/{name}"] = Path(member["files"][name]["path"])
    for group in evidence["provenance"]["reading_groups"]:
        for name, ref in group["files"].items():
            paths[f"reading-group:{group['reading_group']}/{name}"] = Path(ref["path"])
    # Preserve the real existing review request budget; do not silently omit
    # evidence to fit it. The caller also budgets the exact note/payload/request.
    _need(
        sum(len(_read(p)) for p in paths.values()) <= 2 * 1024 * 1024,
        "complete evidence exceeds existing review budget",
    )
    return paths


def _source_descriptors(
    scope: MultiPDFScope, ocr: Mapping[str, Any]
) -> list[dict[str, Any]]:
    from millefeuille.domain.source_packs import source_ref_for_attachment_key

    sources = []
    for member, receipt in zip(scope.members, ocr["members"], strict=True):
        source = receipt["source"]
        candidates = [
            ("downloaded-original", scope.member_path(member)),
            (
                "source-pack-member",
                scope.pack / source_ref_for_attachment_key(member.attachment_key),
            ),
        ]
        # Existing chunk transport retains its immutable original; serialized
        # request chunks are memory-only, never invented as on-disk source.pdf.
        base = scope.ocr_root(member) / "direct-mistral"
        candidates.append(("ocr-original-copy", base / "original.pdf"))
        for kind, path in candidates:
            raw = _read(path, max(source["byte_size"], MAX_EVIDENCE_BYTES))
            _need(
                n.sha(raw) == source["sha256"] and len(raw) == source["byte_size"],
                "retention original identity drift",
            )
            sources.append(
                {
                    "attachment_key": member.attachment_key,
                    "reading_group": member.reading_group,
                    "kind": kind,
                    "path": str(path),
                    "sha256": n.sha(raw),
                    "byte_size": len(raw),
                    "original_md5": member.md5,
                    "original_sha256": source["sha256"],
                }
            )
    return sources


def _seal_payload(scope: MultiPDFScope) -> dict[str, Any]:
    scientific = project(scope.run)
    ocr = _load(scope.run / "multi-ocr" / "evidence.json")
    paths = review_materials(scope.run)
    for member in ocr["members"]:
        paths[f"download:{member['attachment_key']}"] = (
            scope.run / "member-downloads" / (member["attachment_key"] + ".json")
        )
        for name, reference in member["files"].items():
            paths[f"member:{member['attachment_key']}/{name}"] = Path(reference["path"])
        for effect in member["effects"]:
            for name, reference in effect["files"].items():
                paths[
                    f"effect:{member['attachment_key']}:{effect['chunk_index']}/{name}"
                ] = Path(reference["path"])
    value = {
        "schema": SEAL_SCHEMA,
        "run_dir": str(scope.run),
        "item_key": scope.item_key,
        "selection_sha256": n.digest(scope.selection),
        "source_hash": ocr["source_hash"],
        "source_scope": ocr["source_scope"],
        "scientific_sha256": n.digest(scientific),
        "files": {k: _pin(p) for k, p in sorted(paths.items())},
        "member_retention": _source_descriptors(scope, ocr),
        "member_count": len(scope.members),
        "reading_group_count": len(ocr["reading_groups"]),
        "classification": "existing-final-DecisionAPI-stage-not-claimed",
        "scientific_acceptance": "independent-review-required-not-claimed",
        "unknown_effects": "NONE",
    }
    return value


def seal_multi_science(run: Path) -> dict[str, Any]:
    """Seal a science-ready boundary, never scientific PASS or final acceptance."""
    scope = load_scope(run)
    _admit(scope, "science")
    value = _seal_payload(scope)
    path = scope.run / "multi-science-seal.json"
    _save(path, value)
    reference = {
        "schema": REFERENCE_SCHEMA,
        "run_dir": str(scope.run),
        "seal": _pin(path),
    }
    verify_multi_science(reference)
    return reference


def verify_multi_science(reference: Mapping[str, Any]) -> dict[str, Any]:
    """Independent exact-byte and semantic verification while originals exist.

    Missing/retired PDFs are NOT silently accepted. Parent must use the existing
    native authenticated retirement witness route after source retirement; that
    integration is deliberately not replaced by an untrusted callback here.
    """
    _need(reference.get("schema") == REFERENCE_SCHEMA, "unsupported science reference")
    run = n.safe_path(reference["run_dir"])
    _need(
        Path(reference["seal"]["path"]) == run / "multi-science-seal.json",
        "seal namespace drift",
    )
    seal = n.parse(_checked(reference["seal"]))
    _need(
        seal["schema"] == SEAL_SCHEMA and seal["run_dir"] == str(run),
        "seal identity drift",
    )
    scope = load_scope(run)
    science = project(run)
    _need(
        seal["item_key"] == scope.item_key
        and seal["selection_sha256"] == n.digest(scope.selection),
        "seal selection drift",
    )
    _need(
        seal["scientific_sha256"] == n.digest(science), "sealed scientific result drift"
    )
    ocr = _load(run / "multi-ocr" / "evidence.json")
    _need(
        seal["source_scope"] == ocr["source_scope"]
        and seal["source_hash"] == ocr["source_hash"],
        "sealed source membership drift",
    )
    _need(
        seal["member_count"] == len(scope.members)
        and seal["reading_group_count"] == len(ocr["reading_groups"]),
        "sealed source count drift",
    )
    _need(
        seal["unknown_effects"] == "NONE"
        and seal["scientific_acceptance"] == "independent-review-required-not-claimed",
        "seal acceptance drift",
    )
    for ref in seal["files"].values():
        _checked(ref)
    _need(
        seal["member_retention"] == _source_descriptors(scope, ocr),
        "sealed retention set drift",
    )
    _need(seal == _seal_payload(scope), "complete sealed artifact census drift")
    return seal


def retention_members(reference: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Full verified per-member local PDF census, not permission to remove it.

    Existing retention must fresh-verify EVERY original's remote MD5/size before
    deletion, pin the science seal, record all copies/derived chunks, and retain
    its normal no-last-recovery-path and retirement-custody protections.
    """
    seal = verify_multi_science(reference)
    return tuple(dict(s) for s in seal["member_retention"])


def scientific_note(
    run: Path, final: Mapping[str, Any], *, revision: int = 0
) -> tuple[str, str, list[dict[str, Any]]]:
    """Pure note recipe for existing note/review/writeback stages.

    No synthetic source.pdf hash, no false PASS, no guessed OCR/provider receipt.
    A final Decision API result is supplied and authenticated by the caller's
    existing final stage, not generated or relabeled here.
    """
    _need(type(revision) is int and revision in (0, 1), "unsupported revision")
    scope = load_scope(run)
    science = project(scope.run, revision=revision)
    original = project(scope.run)
    ocr = _load(scope.run / "multi-ocr" / "evidence.json")
    label = final["label"]
    _need(
        isinstance(label, str) and bool(label.strip()), "missing final classification"
    )
    library = scope.selection["item"]["library"]
    identity = "sha256:" + n.digest(
        {
            "operation": "clean-multi-pdf-science-summary-note/v1",
            "library_id": str(library["id"]),
            "item_key": scope.item_key,
            "run_id": scope.run.name,
            "scientific_sha256": n.digest(science),
            "final_sha256": n.digest(final),
        }
    )
    texts = [
        scope.selection["item"]["data"].get("title", ""),
        "Scientific summary (AI-assisted, source-backed, multiple PDFs)",
        science["summary"],
        "Final primary classification: " + label,
        "Classifier: existing Decision API stage. Scientific synthesis: "
        "supported OpenClaw ChatGPT subscription OAuth. Independent scientific "
        "review is a separate required stage; this note recipe does not claim PASS.",
        "Extraction: Mistral, requested mistral-ocr-latest. Aggregate source identity: "
        + ocr["source_hash"],
    ]
    for member, receipt in zip(scope.members, ocr["members"], strict=True):
        source = receipt["source"]
        texts.append(
            f"Reading group {member.reading_group}; "
            f"attachment {member.attachment_key}; "
            f"filename {member.canonical_filename}; MD5 {member.md5}; "
            f"SHA256 {source['sha256']}; bytes {source['byte_size']}; "
            f"pages {receipt['page_count']}; "
            f"returned OCR model {receipt['returned_model']}; "
            "all member uploads deleted."
        )
    for group in original["provenance"]["reading_groups"]:
        texts.append(
            f"Reading group {group['reading_group']}; scientific provider "
            f"request {group['provider_request_id']}; "
            f"response SHA256 {group['files']['summary-response.json']['sha256']}."
        )
    texts.append("Millefeuille writeback identity: " + identity)
    note = "".join("<p>" + html.escape(text) + "</p>" for text in texts if text)
    return (
        identity,
        note,
        [
            {
                "itemType": "note",
                "parentItem": scope.item_key,
                "note": note,
                "tags": [{"tag": "millefeuille-summary"}],
                "collections": [],
                "relations": {},
            }
        ],
    )
