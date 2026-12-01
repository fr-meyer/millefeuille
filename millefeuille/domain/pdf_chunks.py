"""Native, page-preserving Mistral request planning. Never local text extraction.

The original is immutable. PyPDF2 only serializes contiguous complete pages.
Provider limits are decimal bytes, independent of the general Files API limit.
"""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import stat

OCR_MAX_BYTES = 50_000_000
OCR_MAX_PAGES = 1000
ORIGINAL_MAX_BYTES = 128_000_000
ORIGINAL_MAX_PAGES = 4000
MAX_CHUNKS = 64
MAX_CHUNK_TOTAL_BYTES = 272_000_000
RESPONSE_MAX_BYTES = 64 * 1024**2
NL = chr(10)


class PDFChunkError(ValueError):
    """Safe local document/planning refusal, not a provider outcome."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def read_original(path, cap=ORIGINAL_MAX_BYTES):
    path = Path(path)
    before = path.lstat()
    fields = (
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
    )
    identity = lambda s: tuple(getattr(s, f) for f in fields)
    if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= cap:
        raise PDFChunkError("original-pdf-byte-limit-or-nonregular")
    fd = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_NOATIME", 0)
    )
    with os.fdopen(fd, "rb") as stream:
        if identity(os.fstat(stream.fileno())) != identity(before):
            raise PDFChunkError("original-pdf-identity-changed")
        data = stream.read(cap + 1)
        if (
            identity(os.fstat(stream.fileno())) != identity(before)
            or identity(path.lstat()) != identity(before)
            or len(data) != before.st_size
            or not data.startswith(b"%PDF-")
        ):
            raise PDFChunkError("invalid-or-changing-original-pdf")
    return data


def plan_pdf(
    data,
    *,
    max_pages=250,
    max_bytes=OCR_MAX_BYTES,
    original_max_pages=ORIGINAL_MAX_PAGES,
    max_chunks=MAX_CHUNKS,
):
    """Deterministic balanced subdivision, no dropped/duplicated/sliced pages.

    A single page that cannot serialize below the request ceiling is refused.
    Serialized total is bounded because shared PDF resources can amplify splits.
    """
    if (
        type(max_pages) is not int
        or not 1 <= max_pages <= OCR_MAX_PAGES
        or type(max_bytes) is not int
        or not 1 <= max_bytes <= OCR_MAX_BYTES
        or not 1 <= len(data) <= ORIGINAL_MAX_BYTES
        or type(original_max_pages) is not int
        or not 1 <= original_max_pages <= ORIGINAL_MAX_PAGES
        or type(max_chunks) is not int
        or not 1 <= max_chunks <= MAX_CHUNKS
    ):
        raise PDFChunkError("invalid-pdf-chunk-bounds")
    try:
        import PyPDF2
        from PyPDF2 import PdfReader, PdfWriter
        from PyPDF2.generic import ArrayObject
    except ImportError:
        raise PDFChunkError("millefeuille-native-PyPDF2-required") from None
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise PDFChunkError("encrypted-pdf")
        count = len(reader.pages)
        if not 1 <= count <= original_max_pages:
            raise PDFChunkError("original-pdf-page-limit-or-empty")
        source_hash = sha(data)
        pages = [
            {
                "index": i,
                "source_sha256": source_hash,
                "media_box": [str(v) for v in page.mediabox],
                "crop_box": [str(v) for v in page.cropbox],
                "rotation": int(page.get("/Rotate", 0)),
            }
            for i, page in enumerate(reader.pages)
        ]

        def annotation_count(page):
            annotations = page.get("/Annots")
            if annotations is None:
                return 0
            # /Annots may legally be an indirect reference to an array.
            # Resolve it, but keep malformed/non-array entries fail-closed.
            annotations = annotations.get_object()
            if not isinstance(annotations, ArrayObject):
                raise PDFChunkError("invalid-pdf-annotation-array")
            return len(annotations)

        chunks = []
        total = 0

        def split(start, end):
            nonlocal total
            if len(chunks) >= max_chunks:
                raise PDFChunkError("pdf-chunk-request-count-limit")
            if end - start > max_pages:
                mid = (start + end) // 2
                split(start, mid)
                split(mid, end)
                return
            if start == 0 and end == count and len(data) <= max_bytes:
                serialized = data  # Preserve the qualified small-PDF wire bytes.
            else:
                writer = PdfWriter()
                for i in range(start, end):
                    writer.add_page(reader.pages[i])
                out = io.BytesIO()
                writer.write(out)
                serialized = out.getvalue()
            if len(serialized) > max_bytes:
                if end - start == 1:
                    raise PDFChunkError("single-pdf-page-exceeds-ocr-byte-limit")
                mid = (start + end) // 2
                split(start, mid)
                split(mid, end)
                return
            total += len(serialized)
            if total > MAX_CHUNK_TOTAL_BYTES:
                raise PDFChunkError("pdf-shared-resource-amplification-limit")
            # Independently parse actual serialized bytes, not estimated sizes.
            check = PdfReader(io.BytesIO(serialized), strict=True)
            if check.is_encrypted or len(check.pages) != end - start:
                raise PDFChunkError("serialized-pdf-page-count-mismatch")

            def streams(page):
                content = page.get_contents()
                if content is None:
                    return []
                items = content if isinstance(content, list) else [content]
                # Compare encoded content, never inflate untrusted PDF streams.
                return [bytes(item.get_object()._data) for item in items]

            for local, page in enumerate(check.pages):
                original = reader.pages[start + local]
                if (
                    streams(page) != streams(original)
                    or list(page.mediabox) != list(original.mediabox)
                    or list(page.cropbox) != list(original.cropbox)
                    or int(page.get("/Rotate", 0)) != int(original.get("/Rotate", 0))
                    or annotation_count(page) != annotation_count(original)
                ):
                    raise PDFChunkError(
                        "serialized-pdf-page-content-or-geometry-mismatch"
                    )
            row = {
                "index": len(chunks),
                "page_offset": start,
                "page_count": end - start,
                "byte_size": len(serialized),
                "sha256": sha(serialized),
                "source_sha256": source_hash,
                "page_indices": list(range(start, end)),
            }
            row["request_identity"] = sha(
                encode({**row, "model": "mistral-ocr-latest"})
            )
            chunks.append((row, serialized))

        split(0, count)
    except PDFChunkError:
        raise
    except Exception:
        raise PDFChunkError("corrupt-or-unsupported-pdf-structure") from None
    manifest = {
        "schema": "millefeuille-pdf-chunk-plan/v1",
        "source_sha256": source_hash,
        "input_bytes": len(data),
        "input_page_count": count,
        "pages": pages,
        "planner": "PyPDF2/" + PyPDF2.__version__,
        "requested_model": "mistral-ocr-latest",
        "limits": {
            "request_bytes": max_bytes,
            "request_pages": max_pages,
            "original_bytes": ORIGINAL_MAX_BYTES,
            "original_pages": original_max_pages,
            "chunks": max_chunks,
            "total_chunk_bytes": MAX_CHUNK_TOTAL_BYTES,
        },
        "chunks": [r for r, _ in chunks],
        "request_budget": {
            "ocr": len(chunks),
            "upload": len(chunks),
            "delete": len(chunks),
            "total": 3 * len(chunks),
            "paid_pages": count,
            "retry": 0,
            "monetary_cost": "UNKNOWN; use existing operator budget",
        },
    }
    return manifest, chunks


def validate_plan(plan):
    """Validate all request/page budgets and identities, not just plan hashes."""
    if (
        plan.get("schema") != "millefeuille-pdf-chunk-plan/v1"
        or not 1 <= plan["input_bytes"] <= ORIGINAL_MAX_BYTES
        or not 1 <= plan["input_page_count"] <= ORIGINAL_MAX_PAGES
        or not 1 <= len(plan["chunks"]) <= MAX_CHUNKS
        or not 1 <= plan["limits"]["request_bytes"] <= OCR_MAX_BYTES
        or not 1 <= plan["limits"]["request_pages"] <= OCR_MAX_PAGES
        or plan["requested_model"] != "mistral-ocr-latest"
    ):
        raise PDFChunkError("invalid-chunk-plan-envelope")
    offset = 0
    total = 0
    for i, row in enumerate(plan["chunks"]):
        identity = {k: v for k, v in row.items() if k != "request_identity"}
        if (
            row["index"] != i
            or row["page_offset"] != offset
            or not 1 <= row["byte_size"] <= plan["limits"]["request_bytes"]
            or not 1 <= row["page_count"] <= plan["limits"]["request_pages"]
            or row["source_sha256"] != plan["source_sha256"]
            or row["page_indices"] != list(range(offset, offset + row["page_count"]))
            or row["request_identity"]
            != sha(encode({**identity, "model": "mistral-ocr-latest"}))
        ):
            raise PDFChunkError("invalid-chunk-plan-page-or-request-identity")
        offset += row["page_count"]
        total += row["byte_size"]
    if (
        offset != plan["input_page_count"]
        or total > MAX_CHUNK_TOTAL_BYTES
        or len(plan["pages"]) != offset
        or any(
            p["index"] != i or p["source_sha256"] != plan["source_sha256"]
            for i, p in enumerate(plan["pages"])
        )
    ):
        raise PDFChunkError("invalid-original-page-coverage")
    budget = plan["request_budget"]
    count = len(plan["chunks"])
    if any(
        budget[k] != v
        for k, v in {
            "ocr": count,
            "upload": count,
            "delete": count,
            "total": 3 * count,
            "paid_pages": offset,
            "retry": 0,
        }.items()
    ):
        raise PDFChunkError("invalid-actual-chunk-request-budget")


def merge_payloads(plan, payloads):
    """Keep exact raw payloads separately; normalized pages have global indices.

    Chunk-local image/table identifiers and references are namespaced together.
    All other page fields, blocks, hyperlinks and annotations survive unchanged.
    """
    validate_plan(plan)
    if len(payloads) != len(plan["chunks"]):
        raise PDFChunkError("incomplete-ocr-chunk-set")
    pages, metadata, usage, models = [], [], [], []
    for row, payload in zip(plan["chunks"], payloads, strict=True):
        source_pages = payload.get("pages")
        model = payload.get("model")
        if (
            not isinstance(model, str)
            or not model
            or type(source_pages) is not list
            or len(source_pages) != row["page_count"]
        ):
            raise PDFChunkError("incomplete-ocr-chunk-response")
        models.append(model)
        usage.append(payload.get("usage_info"))
        metadata.append({k: v for k, v in payload.items() if k != "pages"})
        for local, original in enumerate(source_pages):
            if (
                type(original) is not dict
                or type(original.get("index")) is not int
                or original["index"] != local
                or not isinstance(original.get("markdown"), str)
            ):
                raise PDFChunkError("invalid-ocr-chunk-page-order")
            mapping = {}
            for field in ("images", "tables"):
                for asset in original.get(field) or []:
                    if isinstance(asset, dict) and isinstance(asset.get("id"), str):
                        name = asset["id"]
                        mapping[name] = (
                            f"chunk-{row['index']:04d}-page-{local:04d}-" + name
                        )

            def rename(value, field=None, *, mapping=mapping):
                if field in {"image_base64", "hyperlinks", "url", "document_url"}:
                    return value  # Never rewrite payloads or external hyperlinks.
                if isinstance(value, str):
                    if value in mapping:
                        return mapping[value]
                    # Rewrite asset destinations only, not matching prose/URLs.
                    for old, new in mapping.items():
                        for left, right in (
                            ("](", ")"),
                            ('src="', '"'),
                            ('href="', '"'),
                        ):
                            value = value.replace(
                                left + old + right, left + new + right
                            )
                    return value
                if isinstance(value, list):
                    return [rename(v, field) for v in value]
                if isinstance(value, dict):
                    return {k: rename(v, k) for k, v in value.items()}
                return value

            page = rename(deepcopy(original))
            page["index"] = row["page_offset"] + local
            pages.append(page)
    if [p["index"] for p in pages] != list(range(plan["input_page_count"])):
        raise PDFChunkError("ocr-page-coverage-gap-or-duplicate")
    keys = set().union(*(v.keys() for v in usage if isinstance(v, dict)))
    summed = {
        k: sum(v[k] for v in usage)
        for k in keys
        if all(isinstance(v, dict) and type(v.get(k)) in (int, float) for v in usage)
    }
    return {
        "model": models[0],
        "pages": pages,
        "usage_info": summed,
        "chunk_models": models,
        "chunk_usage_info": usage,
        "chunk_provider_metadata": metadata,
        "chunk_plan_sha256": sha(encode(plan)),
        "normalization": "global-zero-based-pages; namespaced-chunk-page-assets/v1",
    }


def _reader_api():
    # Reuse the selector's qualified anchored/no-follow census and hash route.
    # Imported lazily: retained_provenance itself imports PDF retention policy.
    from millefeuille.domain import tag_selection as api

    return api


@contextmanager
def _standalone_reader(root):
    from millefeuille.domain.retained_provenance import Reader

    api = _reader_api()
    inventory = api._Inventory()
    root = Path(root).absolute()
    with api._directory(root, inventory) as fd:
        reader = Reader(api, fd, root, api._entries(fd, inventory), inventory, {})
        try:
            yield reader
        finally:
            reader.stack.close()


def _private_read(path, cap=RESPONSE_MAX_BYTES):
    """Exact bytes via the qualified descriptor-anchored no-follow reader.

    Ancestors are traversed from filesystem root with O_DIRECTORY|O_NOFOLLOW;
    enumeration and file reads retain O_NOATIME. Never follow a symlinked parent.
    """
    path = Path(path).absolute()
    api = _reader_api()
    inventory = api._Inventory()
    with api._directory(path.parent, inventory) as fd:
        members = api._entries(fd, inventory)
        if path.name not in members or members[path.name]["size"] > cap:
            raise PDFChunkError("invalid-private-chunk-artifact")
        fields = (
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
        )
        before = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
        _, raw = api._file(fd, path.name, path, members[path.name], inventory)
        after = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
        if any(getattr(before, key) != getattr(after, key) for key in fields):
            raise PDFChunkError("changing-private-chunk-artifact")
        return raw


def _load(path):
    return json.loads(_private_read(path))


def _artifact(reader, path, cap=RESPONSE_MAX_BYTES):
    """Read and retain the exact wire hash, even when Reader parses JSON."""
    path = Path(path)
    _, entries = reader.directory(path.parent)
    if path.name not in entries or entries[path.name]["size"] > cap:
        raise PDFChunkError("invalid-private-chunk-artifact")
    return reader.read(path)


def _members(reader, path, required, optional=()):
    """An anchored complete census is a witness, not an exists()/glob check."""
    _, entries = reader.directory(Path(path))
    present = set(entries)
    required, optional = set(required), set(optional)
    if not required <= present or not present <= required | optional:
        raise PDFChunkError("unexpected-or-incomplete-chunk-namespace")
    return entries


CHUNK_ARTIFACTS = frozenset(
    {
        "reservation.json",
        "upload-started.json",
        "upload.json",
        "ocr-started.json",
        "provider-response.json",
        "cleanup.json",
        "fulltext.md",
        "evidence.json",
    }
)


def _chunk_namespace(reader, base, plan):
    """Every completed path, including aggregate resume, uses this census."""
    _members(
        reader,
        base,
        {
            "reservation.json",
            "chunk-plan.json",
            "chunks",
            "provider-response.json",
            "fulltext.md",
            "cleanup.json",
            "evidence.json",
        },
        {"original.pdf"},
    )
    expected = {f"{row['index']:04d}" for row in plan["chunks"]}
    _members(reader, base / "chunks", expected)
    for row in plan["chunks"]:
        parent = base / "chunks" / f"{row['index']:04d}"
        _members(reader, parent, {"chunk-identity.json", "direct-mistral"})
        _members(reader, parent / "direct-mistral", CHUNK_ARTIFACTS)


def _verified_chunk(run, row, *, reader=None):
    """No provider calls. ALL consumed leaves and ancestors enter Reader custody."""
    run = Path(run)
    if reader is None:
        with _standalone_reader(run.parent) as anchored:
            return _verified_chunk(run, row, reader=anchored)
    _members(reader, run.parent, {"chunk-identity.json", "direct-mistral"})
    _members(reader, run, CHUNK_ARTIFACTS)
    evidence_record, evidence = _artifact(reader, run / "evidence.json")
    raw_record, payload = _artifact(reader, run / "provider-response.json")
    text_record, fulltext = _artifact(reader, run / "fulltext.md")
    _, request = _artifact(reader, run.parent / "chunk-identity.json")
    _, cleanup = _artifact(reader, run / "cleanup.json")
    if (
        request != row
        or evidence["source_sha256"] != row["sha256"]
        or evidence["input_bytes"] != row["byte_size"]
        or evidence["page_count"] != row["page_count"]
        or evidence["requested_model"] != "mistral-ocr-latest"
        or evidence["raw_response_sha256"] != raw_record["sha256"]
        or evidence["fulltext_sha256"] != text_record["sha256"]
        or evidence["cleanup"] != "deleted"
        or cleanup["status"] != "deleted"
    ):
        raise PDFChunkError("chunk-checkpoint-identity-mismatch")
    _, journal = _artifact(reader, run / "reservation.json")
    _artifact(reader, run / "upload-started.json")
    _artifact(reader, run / "ocr-started.json")
    _, upload = _artifact(reader, run / "upload.json")
    if (
        not all(evidence.get(k) == v for k, v in journal.items())
        or upload["file_id"] != cleanup["file_id"]
    ):
        raise PDFChunkError("chunk-dispatch-or-cleanup-identity-mismatch")
    if (
        evidence["pages"] != payload["pages"]
        or evidence["returned_model"] != payload["model"]
    ):
        raise PDFChunkError("chunk-checkpoint-response-mismatch")
    expected = (
        (NL + NL)
        .join(
            f"<!-- page {i + 1} -->" + NL + p["markdown"]
            for i, p in enumerate(payload["pages"])
        )
        .encode("utf-8")
    )
    if expected != fulltext:
        raise PDFChunkError("chunk-checkpoint-fulltext-mismatch")
    return payload, {
        "index": row["index"],
        "request_identity": row["request_identity"],
        "source_sha256": row["sha256"],
        "raw_ref": str(run / "provider-response.json"),
        "raw_sha256": raw_record["sha256"],
        "evidence_ref": str(run / "evidence.json"),
        "evidence_sha256": evidence_record["sha256"],
        "page_offset": row["page_offset"],
        "page_count": row["page_count"],
    }


def verify_chunked(base, evidence=None, response=None, *, reader=None):
    """Recompose only through the supplied anchored retained-custody Reader.

    Parsed JSON is never re-encoded to guess its wire hash: Reader records supply
    the actual original byte SHA256. The standalone route uses the same anchored
    implementation with a private local inventory, including no-follow ancestors.
    """
    base = Path(base)
    if reader is None:
        with _standalone_reader(base) as anchored:
            return verify_chunked(base, evidence, response, reader=anchored)
    _, stored_evidence = _artifact(reader, base / "evidence.json")
    if evidence is not None and evidence != stored_evidence:
        raise PDFChunkError("chunk-evidence-reader-mismatch")
    evidence = stored_evidence
    if "chunk_plan_sha256" not in evidence:
        return  # Historical single-request source packs keep their existing shape.
    _, plan = _artifact(reader, base / "chunk-plan.json")
    validate_plan(plan)
    _chunk_namespace(
        reader, base, plan
    )  # Also mandatory on completed aggregate resume.
    if (
        sha(encode(plan)) != evidence["chunk_plan_sha256"]
        or plan["source_sha256"] != evidence["source_sha256"]
        or plan["input_bytes"] != evidence["input_bytes"]
        or plan["input_page_count"] != evidence["page_count"]
    ):
        raise PDFChunkError("chunk-plan-source-binding-mismatch")
    _, journal = _artifact(reader, base / "reservation.json")
    if not all(evidence.get(key) == value for key, value in journal.items()):
        raise PDFChunkError("chunk-reservation-binding-mismatch")
    payloads, refs = [], []
    for row in plan["chunks"]:
        run = base / "chunks" / f"{row['index']:04d}" / "direct-mistral"
        payload, ref = _verified_chunk(run, row, reader=reader)
        payloads.append(payload)
        refs.append(ref)
    combined = merge_payloads(plan, payloads)
    response_record, actual = _artifact(reader, base / "provider-response.json")
    text_record, fulltext = _artifact(reader, base / "fulltext.md")
    if response is not None and response != actual:
        raise PDFChunkError("chunk-response-reader-mismatch")
    if (
        combined != actual
        or evidence["chunks"] != refs
        or evidence["pages"] != combined["pages"]
        or evidence["raw_response_sha256"] != response_record["sha256"]
        or evidence["fulltext_sha256"] != text_record["sha256"]
    ):
        raise PDFChunkError("chunk-recombination-provenance-mismatch")
    expected = (
        (NL + NL)
        .join(
            f"<!-- page {i + 1} -->" + NL + p["markdown"]
            for i, p in enumerate(combined["pages"])
        )
        .encode("utf-8")
    )
    if expected != fulltext:
        raise PDFChunkError("chunk-recombination-fulltext-mismatch")
    _, cleanup = _artifact(reader, base / "cleanup.json")
    if cleanup != {"status": "deleted", "chunks": len(refs), "automatic_retry": False}:
        raise PDFChunkError("chunk-cleanup-incomplete")
    return plan


def _extract_chunked_locked(
    source,
    output_dir,
    data,
    plan,
    chunks,
    *,
    api_key,
    timeout_seconds,
    admission,
    resume=False,
):
    from datetime import UTC, datetime
    from millefeuille.clients.direct_mistral import (
        DirectOCRError,
        _extract_single,
        _json,
        _write,
    )

    base = Path(output_dir).absolute() / "direct-mistral"
    base.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if base.is_symlink() or base.parent.is_symlink():
        raise DirectOCRError("invalid chunk output custody")
    plan_hash = sha(encode(plan))
    if base.exists():
        if not resume:
            raise DirectOCRError(
                "OCR reservation exists; use explicit chunk resume, never a new root"
            )
        if (
            _load(base / "chunk-plan.json") != plan
            or sha(_private_read(base / "original.pdf", ORIGINAL_MAX_BYTES))
            != plan["source_sha256"]
        ):
            raise DirectOCRError("chunk resume original/plan mismatch")
        if (base / "evidence.json").exists():
            verify_chunked(base)
            ev = _load(base / "evidence.json")
            return _result(base, ev)
    else:
        if resume:
            raise DirectOCRError("no original chunk reservation to resume")
        base.mkdir(mode=0o700)
        journal = {
            "schema_version": "millefeuille-direct-ocr/v1",
            "created_at": datetime.now(UTC).isoformat(),
            "source_sha256": plan["source_sha256"],
            "canonical_filename": Path(source).name,
            "input_bytes": len(data),
            "input_page_count": plan["input_page_count"],
            "requested_model": "mistral-ocr-latest",
            "chunk_plan_sha256": plan_hash,
            "retry_policy": (
                "none; explicit resume reuses completed verified chunks only"
            ),
            "request_budget": plan["request_budget"],
            "timeout_seconds": timeout_seconds,
            "timeout_semantics": "per-chunk work budget; existing per-I/O transport",
        }
        _json(base / "reservation.json", journal)
        _write(base / "original.pdf", data)
        _json(base / "chunk-plan.json", plan)
        (base / "chunks").mkdir(mode=0o700)
    # Check every old chunk BEFORE any new dispatch, including later unknowns.
    directory = os.open(
        base / "chunks",
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_NOATIME", 0),
    )
    try:
        present = set(os.listdir(directory))
    finally:
        os.close(directory)
    expected = {f"{row['index']:04d}" for row, _ in chunks}
    if not present <= expected:
        raise DirectOCRError("unrelated chunk state exists; no new paid calls")
    gap = False
    for row, _ in chunks:
        parent = base / "chunks" / f"{row['index']:04d}"
        run = parent / "direct-mistral"
        if parent.exists():
            if parent.is_symlink() or _load(parent / "chunk-identity.json") != row:
                raise DirectOCRError("chunk resume checkpoint mismatch")
            if run.exists():
                if gap:
                    raise DirectOCRError("non-prefix chunk history; no new paid calls")
                try:
                    _verified_chunk(run, row)
                except (OSError, ValueError, KeyError, TypeError):
                    raise DirectOCRError(
                        "dispatched chunk incomplete or unknown; reconcile, no retry"
                    ) from None
            else:
                gap = True
        else:
            gap = True
    payloads, refs = [], []
    retained_raw_bytes = 0
    for row, chunk_data in chunks:
        if retained_raw_bytes > RESPONSE_MAX_BYTES:
            raise DirectOCRError(

                    "total chunk response budget reached; completed chunks reta"
                    "ined, no retry"

            )
        parent = base / "chunks" / f"{row['index']:04d}"
        run = parent / "direct-mistral"
        if not parent.exists():
            parent.mkdir(mode=0o700)
            _json(parent / "chunk-identity.json", row)
        if not run.exists():
            if admission is not None:
                admission()  # Real resource/authority check for EVERY chunk.
            _extract_single(
                source,
                parent,
                api_key=api_key,
                model="mistral-ocr-latest",
                timeout_seconds=timeout_seconds,
                max_pages=OCR_MAX_PAGES,
                max_input_bytes=OCR_MAX_BYTES,
                admission=admission,
                _prepared=(chunk_data, row["page_count"]),
                _retain_original=False,
            )
        payload, ref = _verified_chunk(run, row)
        retained_raw_bytes += (run / "provider-response.json").stat().st_size
        payloads.append(payload)
        refs.append(ref)
    combined = merge_payloads(plan, payloads)
    raw = encode(combined)
    fulltext = (
        (NL + NL)
        .join(
            f"<!-- page {i + 1} -->" + NL + p["markdown"]
            for i, p in enumerate(combined["pages"])
        )
        .encode("utf-8")
    )
    if len(raw) > RESPONSE_MAX_BYTES or len(fulltext) > RESPONSE_MAX_BYTES:
        raise DirectOCRError(

                "combined OCR evidence exceeds bounded native output; chunk"
                "s retained, no retry"

        )
    journal = _load(base / "reservation.json")
    evidence = {
        **journal,
        "provider": "mistral",
        "returned_model": combined["model"],
        "returned_models": combined["chunk_models"],
        "page_count": len(combined["pages"]),
        "pages": combined["pages"],
        "usage_info": combined["usage_info"],
        "chunks": refs,
        "raw_response_sha256": sha(raw),
        "fulltext_sha256": sha(fulltext),
        "original_pdf_path": str(base / "original.pdf"),
        "cleanup": "deleted",
        "provider_payload_disposition": "exact per-chunk wire JSON retained privately",
        "warnings": [
            "combined response is a deterministic normalization, not one wire response",
            "OCR evidence is not scientific or exact-value acceptance",
        ],
    }
    # Idempotent local assembly after fully settled chunks, never overwrite drift.
    for path, content in (
        (base / "provider-response.json", raw),
        (base / "fulltext.md", fulltext),
    ):
        if path.exists():
            if _private_read(path) != content:
                raise DirectOCRError("existing chunk assembly differs; no overwrite")
        else:
            _write(path, content)
    cleanup = {"status": "deleted", "chunks": len(refs), "automatic_retry": False}
    for path, value in (
        (base / "cleanup.json", cleanup),
        (base / "evidence.json", evidence),
    ):
        if path.exists():
            if _load(path) != value:
                raise DirectOCRError("existing chunk completion differs; no overwrite")
        else:
            _json(path, value)
    verify_chunked(base, evidence, combined)
    return _result(base, evidence)


def _result(base, evidence):
    return {
        "fulltext_path": str(base / "fulltext.md"),
        "evidence_path": str(base / "evidence.json"),
        "raw_response_path": str(base / "provider-response.json"),
        "requested_model": "mistral-ocr-latest",
        "returned_model": evidence["returned_model"],
        "page_count": evidence["page_count"],
        "chunk_count": len(evidence["chunks"]),
        "chunk_plan_sha256": evidence["chunk_plan_sha256"],
    }


def resume_paper_context(args, paper, selected):
    """Exact retained paper continuation, only before science was ever started.

    Does not consume/erase any hold or PAUSE. Unknown chunk outcomes stop before
    credential access or another paid request. Fresh selected identities must
    equal the retained immutable selection, including attachment size and MD5.
    """
    from millefeuille.domain import standalone_writeback as n
    from millefeuille.domain.pipeline_guards import check_pause

    paper = n.safe_path(paper)
    root = paper.parent
    check_pause(root / "PAUSE")
    directory = os.open(
        root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_NOATIME", 0)
    )
    try:
        holds = [
            name for name in os.listdir(directory) if name.startswith("FINAL-HELD")
        ]
    finally:
        os.close(directory)
    if holds:
        raise PDFChunkError("chunk-resume-cannot-consume-final-or-unrelated-hold")
    manifest = n.load(paper / "manifest.json")
    binding = n.load(paper / "reservation.json")
    run = paper / "runs" / manifest["run_id"]
    if (run / "03-ocr-completed.json").exists() or (
        run / "04-analysis-started.json"
    ).exists():
        raise PDFChunkError("chunk-resume-only-before-ocr-completion-and-science")
    if (
        manifest["item_key"] != args.item_key
        or manifest["library_type"] != args.library_type
        or manifest["tag"] != args.tag
        or manifest["run_id"] != binding["run_id"]
        or manifest["attachment_key"] != selected["attachment"]["key"]
    ):
        raise PDFChunkError("chunk-resume-paper-identity-mismatch")
    old = n.load(run / "00-selected.json")
    for role in ("item", "attachment"):
        if old[role] != selected[role]:
            raise PDFChunkError("chunk-resume-fresh-zotero-identity-changed")
    from millefeuille.domain.manifest_lineage import validate

    validated, _, _ = validate(run, require_pdf=True)
    if validated != manifest:
        raise PDFChunkError("chunk-resume-manifest-lineage-mismatch")
    started = n.load(run / "02-ocr-started.json")
    if (
        started["source_sha256"] != manifest["source"]["sha256"]
        or started["run_id"] != run.name
        or started["model"] != "mistral-ocr-latest"
    ):
        raise PDFChunkError("chunk-resume-started-identity-mismatch")
    base = run / "ocr" / "direct-mistral"
    plan = _load(base / "chunk-plan.json")
    data = read_original(paper / "source.pdf")
    actual, chunks = plan_pdf(
        data,
        max_pages=plan["limits"]["request_pages"],
        max_bytes=plan["limits"]["request_bytes"],
        max_chunks=plan["limits"]["chunks"],
    )
    if actual != plan or manifest["source"]["sha256"] != plan["source_sha256"]:
        raise PDFChunkError("chunk-resume-original-plan-drift")
    for row, _ in chunks:
        chunk = base / "chunks" / f"{row['index']:04d}"
        if (chunk / "direct-mistral").exists():
            _verified_chunk(chunk / "direct-mistral", row)
    return run, binding, manifest


def extract_chunked(source, output_dir, data, plan, chunks, **options):
    """Serialize one retained original's chunk owner, never duplicate paid work."""
    import fcntl
    from millefeuille.clients.direct_mistral import DirectOCRError
    from millefeuille.domain.standalone_writeback import safe_path

    parent = safe_path(output_dir)
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(
        parent / "chunk-execution.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600
    )
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_mode & 0o077
        ):
            raise DirectOCRError("invalid chunk execution lock custody")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DirectOCRError("another chunk execution owner is active") from None
        return _extract_chunked_locked(source, parent, data, plan, chunks, **options)
    finally:
        os.close(fd)
