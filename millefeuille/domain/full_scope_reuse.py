"""Read-only, source-bound prior provenance for a NEW explicit campaign.

No projection flag, filename, local completion or absence of request files is
acceptance. Native terminal/publication verifiers are explicit code adapters,
not dataset-selected plugins. This module mints no execution/write authority.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat

from millefeuille.domain.full_scope_selection import (
    ScopeError,
    _scope,
    checked,
    read_evidence,
    read_reference,
    reference,
    require,
    seal,
)

PLAN_SCHEMA = "millefeuille-explicit-prior-provenance/v1"


@dataclass(frozen=True)
class VerifiedPriorOutcome:
    """Positive result from a PRODUCT-INTERNAL native verifier, never input JSON.

    evidence references must be the actual independently qualified publication,
    science or terminal-adjudication receipts. The callback must check their
    native seals, original writer/reader source provenance and current custody.
    Return None if that native qualification is not available. This object is
    deliberately not a runnable capability; execution must reverify adoption.
    """

    kind: str
    library_id: str
    item_key: str
    member_md5s: tuple[tuple[str, str], ...]
    evidence: tuple[dict, ...]


NativeVerifier = Callable[[dict, dict, list[dict]], VerifiedPriorOutcome | None]


def _directory_files(root, maximum=5000):
    root = Path(root)
    require(root.is_absolute() and not root.is_symlink(), "Unsafe retained directory")
    files, pending = [], [root]
    while pending:
        path = pending.pop()
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME)
        try:
            require(os.fstat(fd).st_uid == os.getuid(), "Unowned retained directory")
            for name in sorted(os.listdir(fd)):
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                child = path / name
                require(not stat.S_ISLNK(info.st_mode), "Retained symlink forbidden")
                if stat.S_ISDIR(info.st_mode):
                    pending.append(child)
                elif stat.S_ISREG(info.st_mode):
                    files.append(child)
                else:
                    raise ScopeError("Special retained file forbidden")
                require(
                    len(files) + len(pending) <= maximum,
                    "Retained inventory bound exceeded",
                )
        finally:
            os.close(fd)
    return sorted(files)


def _json(path):
    return json.loads(read_evidence(Path(path).absolute()))


def _pin(ref):
    require(
        reference(ref["path"]) == {"path": ref["path"], "sha256": ref["sha256"]},
        "Prior evidence changed",
    )
    return {"path": ref["path"], "sha256": ref["sha256"]}


def legacy_partial_checkpoint(item, *, library_id=None, item_key=None):
    """Authenticate retained legacy proposals/effects, NOT clean science.

    Original PDF may have been retired. Hash-bound OCR/known response metrics
    remain provenance, not scientific adequacy or present publication acceptance.
    """
    root = Path(item).absolute()
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        return None
    manifest = _json(manifest_path)
    binding = manifest.get("binding", manifest)
    if library_id is not None:
        require(str(binding.get("library_id")) == library_id, "Legacy library mismatch")
    if item_key is not None:
        require(binding.get("item_key") == item_key, "Legacy item mismatch")
    source = manifest.get("source", {})
    source_hash = source.get("sha256")
    require(
        type(source_hash) is str and len(source_hash) == 64,
        "Legacy source identity missing",
    )
    files = _directory_files(root)
    runs = []
    for summary in (
        p for p in files if p.name == "summary.json" and p.parent.name == "analysis"
    ):
        run = summary.parent.parent
        evidence = summary.parent / "evidence.json"
        if not evidence.exists():
            continue
        analysis = _json(evidence)
        if analysis.get("schema_version") != "millefeuille-direct-analysis-evidence/v1":
            continue
        pins = [reference(summary), reference(evidence)]
        known = []
        for stage in ("summary", "classification"):
            req = summary.parent / (stage + "-request.json")
            resp = summary.parent / (stage + "-response.json")
            if req.exists() and resp.exists():
                request, response = _json(req), _json(resp)
                same = bool(request.get("request_id")) and request.get(
                    "request_id"
                ) == response.get("request_id")
                known.append(
                    {
                        "stage": stage,
                        "matching_request_response_id": same,
                        "auth_class": response.get("auth_class"),
                        "model": response.get("model"),
                    }
                )
                pins.extend((reference(req), reference(resp)))
        ocr = run / "ocr" / "direct-mistral"
        metrics = {"qualified": False}
        if (ocr / "evidence.json").exists():
            ev = _json(ocr / "evidence.json")
            raw, text = ocr / "provider-response.json", ocr / "fulltext.md"
            if raw.exists() and text.exists():
                raw_ref, text_ref = reference(raw), reference(text)
                metrics = {
                    "qualified": False,
                    "requested_model": ev.get("requested_model"),
                    "page_count": ev.get("page_count"),
                    "fulltext_bytes": text.stat().st_size,
                    "raw_response_hash_matches": raw_ref["sha256"]
                    == ev.get("raw_response_sha256"),
                    "fulltext_hash_matches": text_ref["sha256"]
                    == ev.get("fulltext_sha256"),
                }
                pins.extend((reference(ocr / "evidence.json"), raw_ref, text_ref))
        # A later current native seal is qualified only by the native callback,
        # never by inferring acceptance from these legacy proposal filenames.
        runs.append(
            {
                "run": str(run),
                "analysis_status": analysis.get("status"),
                "source_quality": "legacy-unqualified",
                "ocr": metrics,
                "known_response_observations": known,
                "evidence": pins,
            }
        )
    if not runs:
        return None
    effects = []
    for name in (
        "standalone-writeback-NOTE-result.json",
        "standalone-taxonomy-tags-result.json",
    ):
        path = root / name
        if path.exists():
            value = _json(path)
            note = value.get("note", {})
            effects.append(
                {
                    "ref": reference(path),
                    "status_claim": value.get("status"),
                    "canonical_acceptance_claim": value.get(
                        "canonical_stage_acceptance"
                    ),
                    "post_attempts": value.get("post_attempts"),
                    "note_key": note.get("key"),
                    "note_version": note.get("version"),
                }
            )
    return {
        "kind": "legacy-partial-unqualified",
        "manifest": reference(manifest_path),
        "source_sha256": source_hash,
        "source_bytes": source.get("byte_size"),
        "source_pdf_present": (root / "source.pdf").exists(),
        "runs": runs,
        "known_effect_observations": effects,
        "accepted": False,
        "replay_permission": "none",
    }


def classify_retained_boundary(item):
    """Bounded inventory classification. Absence is only a candidate, not proof."""
    root = Path(item).absolute()
    if not root.exists():
        return {
            "root": str(root),
            "kind": "namespace-absent-unqualified",
            "execution_authority": "none",
        }
    files = _directory_files(root)
    relative = [str(p.relative_to(root)) for p in files]
    intents = [
        p
        for p in files
        if p.name
        in {"upload-started.json", "ocr-started.json", "mutation-started.json"}
        or p.name.endswith("-request.json")
    ]
    seals = [
        p
        for p in files
        if p.name
        in {
            "SCIENCE-READY.json",
            "05-science-ready-not-final.json",
            "deferred-final-completed.json",
        }
    ]
    return {
        "root": str(root),
        "kind": "known-or-unknown-effects-unqualified"
        if intents
        else "predispatch-candidate-needs-native-adjudication",
        "files": relative,
        "provider_intent_refs": [reference(p) for p in intents],
        "science_candidate_refs": [reference(p) for p in seals],
        "manifest_ref": reference(root / "manifest.json")
        if (root / "manifest.json").exists()
        else None,
        "execution_authority": "none",
    }


def _identities(value):
    found = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ("item_key", "parent_key", "parentItem") and isinstance(
                child, str
            ):
                found.add(child)
            found.update(_identities(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_identities(child))
    return found


def _positive(result, item, library):
    require(
        type(result) is VerifiedPriorOutcome, "Native typed verifier result required"
    )
    require(
        result.kind
        in ("accepted-publication", "qualified-science", "verified-initial-admission")
        and result.item_key == item["item_key"]
        and result.library_id == library,
        "Verifier identity or result kind mismatch",
    )
    expected = {
        (m["attachment_key"], m["expected_pdf_md5"]) for m in item["attachments"]
    }
    require(
        len(result.member_md5s) == len(expected)
        and set(result.member_md5s) == expected,
        "Verifier did not bind complete selected source membership",
    )
    require(result.evidence, "Positive result without evidence")
    return {
        "kind": result.kind,
        "item_key": result.item_key,
        "library_id": result.library_id,
        "member_md5s": [list(m) for m in sorted(result.member_md5s)],
        "evidence": [_pin(ref) for ref in result.evidence],
    }


def inspect_prior_outcomes(
    scope,
    refs=None,
    roots=(),
    *,
    verifier: NativeVerifier | None = None,
    boundary_adapter: NativeVerifier | None = None,
):
    """Separate input claims, real observations, and native positive qualification.

    verifier(item, observed, matching_refs) handles accepted publication/science;
    boundary_adapter has the same signature for the terminal author's native
    positive no-dispatch adjudication. Neither is loaded from dataset/config.
    """
    value = _scope(scope)
    refs = value.get("prior_outcome_refs", []) if refs is None else refs
    documents = []
    for ref in refs:
        pinned = _pin(ref)
        document = read_reference(pinned)
        documents.append((pinned, _identities(document)))
    safe_roots = sorted({str(Path(p).absolute()) for p in roots})
    require(all(not Path(p).is_symlink() for p in safe_roots), "Retained root symlink")
    outcomes = []
    for item in value["parents"]:
        key = item["item_key"]
        matching = [ref for ref, identities in documents if key in identities]
        observed = {
            "item_key": key,
            "boundaries": [],
            "legacy_partials": [],
            "preserve_publication_claim": key
            in value.get("preserve_no_replay_item_keys", []),
            "preserve_science_claim": key
            in value.get("preserve_science_item_keys", []),
        }
        errors = []
        for root in safe_roots:
            path = Path(root) / ("user-" + value["library_id"] + "-" + key)
            try:
                observed["boundaries"].append(classify_retained_boundary(path))
                if path.exists():
                    partial = legacy_partial_checkpoint(
                        path, library_id=value["library_id"], item_key=key
                    )
                    if partial is not None:
                        observed["legacy_partials"].append(partial)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append({"root": str(path), "error_type": type(exc).__name__})
        outcome = {
            "item_key": key,
            "kind": "legacy-partial-unqualified"
            if observed["legacy_partials"]
            else "prior-outcome-unqualified",
            "matching_ref_claims": matching,
            "observed": observed,
            "inspection_errors": errors,
            "positive": None,
        }
        # Never turn an inaccessible retained root into permission for new spend.
        if not errors:
            for adapter in (verifier, boundary_adapter):
                if adapter is None:
                    continue
                try:
                    positive = adapter(
                        copy.deepcopy(item),
                        copy.deepcopy(observed),
                        copy.deepcopy(matching),
                    )
                    if positive is not None:
                        qualified = _positive(positive, item, value["library_id"])
                        if adapter is boundary_adapter:
                            require(
                                qualified["kind"] == "verified-initial-admission",
                                "Boundary adapter cannot qualify science/publication",
                            )
                        outcome["positive"] = qualified
                        outcome["kind"] = qualified["kind"]
                        break
                except Exception as exc:
                    # Invalid item-local evidence cannot authorize fallback or
                    # suppress independently valid campaign members.
                    errors.append(
                        {
                            "adapter": "boundary"
                            if adapter is boundary_adapter
                            else "outcome",
                            "error_type": type(exc).__name__,
                        }
                    )
                    break
        outcomes.append(outcome)
    return seal(
        {
            "schema": PLAN_SCHEMA,
            "scope": copy.deepcopy(scope),
            "refs": [r for r, _ in documents],
            "roots": safe_roots,
            "outcomes": outcomes,
            "provider_calls": 0,
            "write_calls": 0,
            "execution_authority": "none",
        },
        "provenance_sha256",
    )


def verify_prior_adoption(
    plan,
    *,
    verifier: NativeVerifier | None = None,
    boundary_adapter: NativeVerifier | None = None,
):
    """Reinspect bytes and rerun native adapters. No positive result by digest alone."""
    checked(plan, "provenance_sha256")
    require(
        plan["schema"] == PLAN_SCHEMA and plan["execution_authority"] == "none",
        "Wrong prior-provenance kind",
    )
    fresh = inspect_prior_outcomes(
        plan["scope"],
        plan["refs"],
        plan["roots"],
        verifier=verifier,
        boundary_adapter=boundary_adapter,
    )
    require(fresh == plan, "Prior evidence, custody or native qualification changed")
    return copy.deepcopy(fresh)
