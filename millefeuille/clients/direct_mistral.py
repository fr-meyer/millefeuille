"""Explicit operator-only OCR, independent of the protected/legacy adapters.

Call only after approving forwarding this exact PDF to Mistral. No retry or
resume is automatic: an existing reservation requires operator reconciliation.
HTTP timeouts bound individual I/O waits, not a hard process wall deadline.
"""

from datetime import UTC, datetime
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import stat as stat
import time

from millefeuille.credentials import credential_value


class DirectOCRError(RuntimeError):
    """Safe error without provider payloads, URLs or credentials."""


class DirectOCRDocumentError(DirectOCRError):
    """Only a source-validated individual failure with settled cleanup."""

    def __init__(self, evidence_path):
        super().__init__("individual document rejected; no automatic retry")
        self.evidence_path = str(evidence_path)


class _InvalidDocumentError(DirectOCRError):
    pass


def document_failure(
    output_dir, data, reason, *, cleanup_settled=True, stage="local-admission"
):
    root = Path(output_dir).absolute() / "direct-mistral"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink():
        raise DirectOCRError("invalid document evidence custody")
    path = root / "DOCUMENT-FAILURE.json"
    _json(
        path,
        {
            "schema": "millefeuille-individual-document-failure/v1",
            "scope": "individual_document",
            "reason": reason,
            "source_sha256": _sha(data),
            "stage": stage,
            "cleanup_settled": cleanup_settled,
            "automatic_retry": False,
        },
    )
    return DirectOCRDocumentError(path)


def provider_document_code(exc):
    # Existing SDK's typed base, never exception-message classification.
    from mistralai.models import MistralError

    if not isinstance(exc, MistralError):
        return None
    status = getattr(exc, "status_code", None)
    if status not in {400, 413, 415, 422}:
        return None
    body = getattr(exc, "body", None)
    if not isinstance(body, str) or len(body.encode()) > 65536:
        return None
    try:
        value = json.loads(body)
        error = value.get("error", value)
        code = error.get("code")
        allowed = {
            "invalid_document",
            "document_parse_error",
            "unsupported_document_type",
            "max_pages_exceeded",
        }
        return code if code in allowed else None
    except (ValueError, TypeError, AttributeError):
        return None


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _write(path, data):
    with path.open("xb") as stream:
        os.chmod(path, 0o600)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _json(path, value):
    _write(path, json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))


def _page_count(data):
    try:
        from PyPDF2 import PdfReader
        from PyPDF2.errors import ParseError, PdfReadError
    except ImportError:
        raise DirectOCRError(
            "Install millefeuille[native] for PDF page admission"
        ) from None
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise _InvalidDocumentError("encrypted-pdf")
        count = len(reader.pages)
    except (PdfReadError, ParseError):
        raise _InvalidDocumentError("invalid-pdf") from None
    if count < 1:
        raise _InvalidDocumentError("zero-page-pdf")
    return count


def _extract_single(
    pdf_path,
    output_dir,
    *,
    api_key=None,
    model="mistral-ocr-latest",
    timeout_seconds=180.0,
    max_pages=250,
    max_input_bytes=50000000,
    admission=None,
    _prepared=None,
    _retain_original=True,
) -> dict:
    """Retain original, exact OCR wire JSON, page evidence and fulltext privately.

    At most one upload, OCR and delete request. Cleanup has its own timeout,
    capped at 30 seconds, so expiration of the work budget cannot skip deletion.
    Unknown upload outcomes remain reserved and require provider reconciliation.
    The caller owns Zotero identity/approval and source-pack manifest integration.
    POSIX modes are restrictive; Windows callers must supply a private ACL root.
    """
    if (
        type(timeout_seconds) not in (int, float)
        or not math.isfinite(timeout_seconds)
        or not 0 < timeout_seconds <= 3600
        or type(max_pages) is not int
        or not 1 <= max_pages <= 1000
        or type(max_input_bytes) is not int
        or not 1 <= max_input_bytes <= 50000000
        or not isinstance(model, str)
        or not re.fullmatch(r"mistral-ocr-[A-Za-z0-9.-]+", model)
    ):
        raise DirectOCRError("Invalid bounded OCR settings")
    from millefeuille.domain.postrun_reuse import forbid_new_provider

    forbid_new_provider()
    key = (
        api_key
        if api_key is not None
        else credential_value("MISTRAL_API_KEY", stage="ocr")
    )
    if not isinstance(key, str) or not key.strip():
        raise DirectOCRError("MISTRAL_API_KEY is required for explicit direct OCR")
    source = Path(pdf_path)
    if _prepared is None:
        from millefeuille.domain.pdf_chunks import PDFChunkError, read_original

        try:
            data = read_original(source, max_input_bytes)
            count = _page_count(data)
        except (_InvalidDocumentError, PDFChunkError):
            raise DirectOCRError(
                "Invalid, encrypted or over-limit original PDF"
            ) from None
    else:
        data, count = _prepared
        if (
            not data.startswith(b"%PDF-")
            or len(data) > max_input_bytes
            or not 1 <= count <= max_pages
        ):
            raise DirectOCRError("Invalid planned OCR chunk")
    if not 1 <= count <= max_pages:
        raise document_failure(output_dir, data, "pdf-page-limit-or-empty") from None

    import httpx
    from mistralai import Mistral

    root = Path(output_dir).absolute()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise DirectOCRError("Output must be a private directory")
    # One atomic persistent reservation per output root, including failures.
    run = root / "direct-mistral"
    try:
        run.mkdir(mode=0o700)
    except FileExistsError:
        raise DirectOCRError(
            "OCR reservation exists; reconcile journal before any new paid call"
        ) from None
    started = time.monotonic()
    journal = {
        "schema_version": "millefeuille-direct-ocr/v1",
        "created_at": datetime.now(UTC).isoformat(),
        "source_sha256": _sha(data),
        "canonical_filename": source.name,
        "input_bytes": len(data),
        "input_page_count": count,
        "requested_model": model,
        "retry_policy": "none; uncertain outcomes require operator reconciliation",
        "timeout_seconds": timeout_seconds,
        "timeout_semantics": "per-I/O; remaining work budget checked between calls",
    }
    _json(run / "reservation.json", journal)
    if _retain_original:
        _write(run / "original.pdf", data)
    file_id = None
    cleanup_ok = False
    failed = False
    failure = None
    stage = "upload"
    raw = None
    document_code = None

    def remaining_ms():
        seconds = timeout_seconds - (time.monotonic() - started)
        if seconds <= 0:
            raise DirectOCRError("OCR work budget expired")
        return max(1, int(seconds * 1000))

    def capture(response):
        nonlocal raw
        if response.request.url.path == "/v1/ocr" and response.status_code == 200:
            captured = bytearray()
            for part in response.iter_bytes():
                if len(captured) + len(part) > 64 * 1024**2:
                    raise DirectOCRError("OCR response exceeds private evidence bound")
                captured.extend(part)
            raw = bytes(captured)
            # Keep HTTPX SDK JSON decoding available after bounded stream consumption.
            response._content = raw
            _write(run / "provider-response.json", raw)

    from millefeuille.utils.progress import native_progress

    # Fixed vendor origin; no ambient proxy, redirects, URL fetches or SDK logging.
    with httpx.Client(
        trust_env=False,
        follow_redirects=False,
        transport=httpx.HTTPTransport(retries=0),
        event_hooks={"response": [capture]},
    ) as http:
        client = Mistral(
            api_key=key,
            server_url="https://api.mistral.ai",
            client=http,
            retry_config=None,
            timeout_ms=max(1, int(timeout_seconds * 1000)),
        )
        try:
            if admission is not None:
                admission()
            from millefeuille.domain.batch_execution import (
                admit_path as batch_admit_path,
            )
            from millefeuille.domain.deferred_execution import (
                admit_path as deferred_admit_path,
            )

            batch_admit_path(source)
            deferred_admit_path(source, "ocr")
            _json(run / "upload-started.json", {"outcome": "unknown_until_response"})
            native_progress("provider", "started", stage="ocr-upload")
            uploaded = client.files.upload(
                file={"file_name": "original.pdf", "content": data},
                purpose="ocr",
                retries=None,
                timeout_ms=remaining_ms(),
            )
            file_id = uploaded.id
            if not isinstance(file_id, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,128}", file_id
            ):
                file_id = None
                raise DirectOCRError(
                    "Invalid upload identity; reconcile provider files"
                )
            _json(run / "upload.json", {"file_id": file_id})
            native_progress("provider", "returned", stage="ocr-upload")
            stage = "ocr"
            if admission is not None:
                admission()
            batch_admit_path(source)
            deferred_admit_path(source, "ocr")
            _json(run / "ocr-started.json", {"outcome": "unknown_until_response"})
            native_progress("provider", "started", stage="ocr-request")
            client.ocr.process(
                model=model,
                document={"type": "file", "file_id": file_id},
                pages=list(range(count)),
                include_image_base64=False,
                table_format="markdown",
                retries=None,
                timeout_ms=remaining_ms(),
            )
            if raw is None:
                raise DirectOCRError("Missing exact provider response")
            native_progress("provider", "returned", stage="ocr-request")
        except Exception as exc:
            failed = True
            document_code = provider_document_code(exc)
            status = getattr(exc, "status_code", None)
            failure = {
                "stage": stage,
                "exception_type": type(exc).__name__,
                "http_status": status if type(status) is int else None,
                "automatic_retry": False,
            }
            # Never persist exception messages/response bodies: they may contain
            # credential-bearing URLs or private document content.
            _json(run / "failure.json", failure)
            native_progress(
                "provider",
                "failed",
                stage="ocr-request" if stage == "ocr" else "ocr-upload",
                exception_class=type(exc).__name__,
            )
        finally:
            if file_id is not None:
                native_progress("provider", "started", stage="ocr-cleanup")
                try:
                    deleted = client.files.delete(
                        file_id=file_id,
                        retries=None,
                        timeout_ms=max(1, int(min(timeout_seconds, 30) * 1000)),
                    )
                    cleanup_ok = deleted.deleted is True and deleted.id == file_id
                except Exception:
                    cleanup_ok = False
            _json(
                run / "cleanup.json",
                {
                    "file_id": file_id,
                    "status": "deleted" if cleanup_ok else "needs_reconciliation",
                    "automatic_retry": False,
                },
            )
            native_progress(
                "provider",
                "not-started"
                if file_id is None
                else "returned"
                if cleanup_ok
                else "held",
                stage="ocr-cleanup",
            )
    if (
        failed
        and document_code is not None
        and cleanup_ok
        and file_id is not None
        and stage == "ocr"
    ):
        raise document_failure(
            output_dir, data, document_code, stage="definitive-ocr-rejection"
        ) from None
    if failed or not cleanup_ok:
        detail = "cleanup unconfirmed"
        if failure is not None:
            detail = f"{failure['stage']} failed: {failure['exception_type']}" + (
                f" (HTTP {failure['http_status']})"
                if failure["http_status"] is not None
                else ""
            )
        raise DirectOCRError(
            f"Direct OCR {detail}; inspect private journal, "
            "reconcile provider files, do not blindly retry"
        ) from None
    try:
        payload = json.loads(raw)
        pages = payload["pages"]
        returned_model = payload["model"]
        if (
            not isinstance(returned_model, str)
            or not returned_model
            or not isinstance(pages, list)
            or len(pages) != count
            or any(
                type(page.get("index")) is not int
                or page["index"] != index
                or not isinstance(page.get("markdown"), str)
                for index, page in enumerate(pages)
            )
        ):
            raise ValueError()
        fulltext = "\n\n".join(
            f"<!-- page {index + 1} -->\n{page['markdown']}"
            for index, page in enumerate(pages)
        ).encode("utf-8")
        if not any(page["markdown"].strip() for page in pages):
            raise ValueError()
    except Exception:
        raise DirectOCRError(
            "Provider response incomplete; raw evidence retained, no automatic retry"
        ) from None
    _write(run / "fulltext.md", fulltext)
    evidence = {
        **journal,
        "provider": "mistral",
        "returned_model": returned_model,
        "page_count": len(pages),
        "pages": pages,
        "usage_info": payload.get("usage_info"),
        "raw_response_sha256": _sha(raw),
        "fulltext_sha256": _sha(fulltext),
        "original_pdf_path": str(run / "original.pdf"),
        "provider_payload_disposition": "retained privately; never commit",
        "cleanup": "deleted",
        "warnings": [
            "SDK does not expose OCR4 word-confidence/include_blocks request options",
            "OCR evidence alone is not classification or exact-value acceptance",
        ],
    }
    _json(run / "evidence.json", evidence)
    return {
        "fulltext_path": str(run / "fulltext.md"),
        "evidence_path": str(run / "evidence.json"),
        "raw_response_path": str(run / "provider-response.json"),
        "requested_model": model,
        "returned_model": returned_model,
        "page_count": len(pages),
    }


def extract_pdf(
    pdf_path,
    output_dir,
    *,
    api_key=None,
    model="mistral-ocr-latest",
    timeout_seconds=180.0,
    max_pages=250,
    max_input_bytes=128_000_000,
    admission=None,
    resume_chunks=False,
    max_ocr_requests=64,
):
    """One paper, bounded original, one or more fully admitted OCR requests.

    Explicit resume only reuses fully verified and cleaned-up chunk responses.
    It never retries an unknown upload, OCR, cleanup or incomplete checkpoint.
    """
    from millefeuille.domain.pdf_chunks import (
        ORIGINAL_MAX_BYTES,
        PDFChunkError,
        extract_chunked,
        plan_pdf,
        read_original,
    )

    if (
        model != "mistral-ocr-latest"
        or type(max_input_bytes) is not int
        or not 1 <= max_input_bytes <= ORIGINAL_MAX_BYTES
        or type(timeout_seconds) not in (int, float)
        or not math.isfinite(timeout_seconds)
        or not 0 < timeout_seconds <= 3600
    ):
        raise DirectOCRError("Invalid bounded native OCR settings")
    from millefeuille.domain.postrun_reuse import forbid_new_provider

    forbid_new_provider()
    try:
        data = read_original(pdf_path, max_input_bytes)
        plan, chunks = plan_pdf(data, max_pages=max_pages, max_chunks=max_ocr_requests)
    except PDFChunkError as exc:
        if "data" in locals():
            raise document_failure(output_dir, data, str(exc)) from None
        raise DirectOCRError(str(exc)) from None
    if len(chunks) == 1 and chunks[0][0]["sha256"] == plan["source_sha256"]:
        if resume_chunks:
            raise DirectOCRError(
                "single-request journals require existing operator reconciliation"
            )
        return _extract_single(
            pdf_path,
            output_dir,
            api_key=api_key,
            model=model,
            timeout_seconds=timeout_seconds,
            max_pages=max_pages,
            max_input_bytes=50_000_000,
            admission=admission,
            _prepared=(chunks[0][1], plan["input_page_count"]),
        )
    return extract_chunked(
        pdf_path,
        output_dir,
        data,
        plan,
        chunks,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
        admission=admission,
        resume=resume_chunks,
    )
