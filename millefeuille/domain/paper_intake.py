"""Explicit standalone, one-paper processing. No Zotero mutation surface."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlencode, urlsplit
import uuid

import httpx

from millefeuille.credentials import credential_value
from millefeuille.domain.pdf_chunks import ORIGINAL_MAX_BYTES
from millefeuille.domain.writeback_http import _identity, _pairs, _project

PDF_CAP = ORIGINAL_MAX_BYTES
JSON_CAP = 1_000_000


class ProcessError(ValueError):
    """Operator-safe message, never a remote payload or authenticated URL."""


class PaperIneligible(ProcessError):
    """Known selection/input refusal before any provider or mutation."""


def _json(raw):
    return json.loads(raw, object_pairs_hook=_pairs)


def _save(path, value):
    from millefeuille.domain.deferred_execution import publishing

    with publishing(path), path.open("x", encoding="utf-8") as stream:
        os.chmod(path, 0o600)
        json.dump(
            value,
            stream,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
            default=lambda obj: (
                str(obj)
                if isinstance(obj, Path)
                else (_ for _ in ()).throw(TypeError("Non-JSON adapter result"))
            ),
        )
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z0-9]{8}", value):
        raise ProcessError("Zotero returned an invalid item identity")
    return value


def _safe_path(path):
    path = Path(os.path.abspath(path))
    for part in (*reversed(path.parents), path):
        if part.is_symlink() or (hasattr(part, "is_junction") and part.is_junction()):
            raise ProcessError("Use a trusted output path without symlinks/junctions")
    return path


def _download_timeouts(*, pdf: bool) -> tuple[int, int | httpx.Timeout]:
    if pdf:
        return 1800, httpx.Timeout(connect=60, read=300, write=300, pool=60)
    return 60, 20


async def _get(url, secret, *, cap, pdf=False, response_metadata=None):
    # Caller constructs API URLs; credentials never cross a storage redirect.
    headers = {"Accept-Encoding": "identity", "Zotero-API-Version": "3"}
    if secret:
        headers["Zotero-API-Key"] = secret
    if response_metadata is not None:
        headers.update({"Cache-Control": "no-cache, no-store", "Pragma": "no-cache"})
    # Share one total budget across admission, storage redirect and body reads.
    total_timeout, request_timeout = _download_timeouts(pdf=pdf)
    async with asyncio.timeout(total_timeout):
        async with httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            transport=httpx.AsyncHTTPTransport(retries=0, trust_env=False),
            timeout=request_timeout,
        ) as client:
            for hop in range(2):
                from millefeuille.domain.batch_execution import (
                    admit_path as batch_admit_path,
                )
                from millefeuille.domain.deferred_execution import (
                    admit_path as deferred_admit_path,
                )

                batch_admit_path()
                deferred_admit_path(role="discovery")
                async with client.stream("GET", url, headers=headers) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        if not pdf or hop:
                            raise ProcessError("Unexpected Zotero redirect; no retry")
                        target = response.headers.get("location", "")
                        parts = urlsplit(target)
                        # Zotero-managed storage only, never arbitrary attachment URLs.
                        if (
                            parts.scheme != "https"
                            or parts.username
                            or parts.password
                            or parts.port not in (None, 443)
                            or parts.fragment
                            or parts.hostname
                            not in {
                                "zotero.s3.amazonaws.com",
                                "files.zotero.net",
                                "zotero.s3.us-east-1.amazonaws.com",
                                "zoterofilestorage.s3.us-east-1.amazonaws.com",
                            }
                        ):
                            host = parts.hostname or "missing"
                            safe_host = (
                                host
                                if re.fullmatch(r"[A-Za-z0-9.-]{1,253}", host)
                                else "redacted"
                            )
                            raise ProcessError(
                                "Unrecognized Zotero storage redirect host="
                                + safe_host
                                + "; URL/query withheld; no provider call made"
                            )
                        url = target
                        headers = {"Accept-Encoding": "identity"}
                        continue
                    if response.status_code != 200:
                        raise ProcessError(
                            f"Zotero read failed (HTTP {response.status_code}); "
                            "no retry"
                        )
                    if (
                        response.headers.get("content-encoding", "identity")
                        != "identity"
                    ):
                        raise ProcessError("Compressed transport body refused")
                    length = response.headers.get("content-length")
                    if length and not length.isdigit():
                        raise ProcessError("Invalid Zotero content length")
                    if cap is not None and length is not None and int(length) > cap:
                        raise ProcessError(
                            "Zotero response exceeds bounded input limit"
                        )
                    result = bytearray()
                    async for chunk in response.aiter_raw():
                        if cap is not None and len(result) + len(chunk) > cap:
                            raise ProcessError(
                                "Zotero response exceeds bounded input limit"
                            )
                        result.extend(chunk)
                    if length is not None and len(result) != int(length):
                        raise ProcessError("Zotero content-length mismatch")
                    if response_metadata is not None:
                        # Public response metadata only, never auth/storage URLs.
                        response_metadata.update(
                            {
                                "last_modified_version": response.headers.get(
                                    "last-modified-version"
                                ),
                                "total_results": response.headers.get("total-results"),
                            }
                        )
                    return bytes(result)
    raise ProcessError("Zotero response unavailable")


def native_explicit_row(args):
    """Resolve explicit selection only from a LIVE authenticated native claim."""
    from millefeuille.domain.full_scope_selection import (
        SNAPSHOT_SCHEMA,
        bindings_for_row,
        read_reference,
    )
    from millefeuille.domain.parallel_item_scope import (
        current_capability,
        require_current,
    )

    if current_capability() is None:
        if getattr(args, "selection_mode", None) == "explicit-scope":
            raise ProcessError("Explicit intake requires a live native item claim")
        return None
    facts = require_current(role="discovery")
    snapshot = read_reference(dict(facts["selection"]))
    if snapshot.get("schema") != SNAPSHOT_SCHEMA:
        return None
    matches = [r for r in snapshot["candidates"] if r["item_key"] == facts["item_key"]]
    if len(matches) != 1:
        raise ProcessError("Native explicit claim has no unique selected row")
    row = matches[0]
    bindings_for_row(row, snapshot["library_id"])
    if (
        getattr(args, "item_key", None) != row["item_key"]
        or getattr(args, "tag", None) is not None
    ):
        raise ProcessError("Explicit claim does not match tag-free intake arguments")
    return row


async def _discover_explicit(args, row, library):
    """Fresh supported GET discovery, complete children, no queue tag predicate."""
    from millefeuille.domain.full_scope_selection import (
        _native_reader,
        bindings_for_row,
        explicit_single_bindings,
    )

    expected = bindings_for_row(row, library)
    if expected["source_kind"] != "single":
        raise PaperIneligible("Typed multi-source rows require native multi intake")
    for field in (
        "item_key",
        "attachment_key",
        "expected_attachment_key",
        "expected_item_version",
        "expected_attachment_version",
        "expected_pdf_size",
        "expected_pdf_md5",
    ):
        if getattr(args, field, None) != expected[field]:
            raise ProcessError("Explicit intake argument identity changed")
    selected = await _native_reader(row["item_key"], library)
    children = json.loads(selected["children_raw_utf8"])
    selected["attachment"] = next(
        (c for c in children if c["key"] == expected["attachment_key"]), None
    )
    if selected["attachment"] is None:
        raise ProcessError("Explicit selected attachment disappeared")
    if explicit_single_bindings(selected, library_id=library) != expected:
        raise ProcessError("Explicit source changed after campaign selection")
    _, selected["item_proof"] = _project(
        _identity(
            {"library_type": "user", "library_id": library, "key": row["item_key"]}
        ),
        selected["discovery_raw_utf8"].encode(),
        selected["item"]["version"],
    )
    selected.update({"selection_mode": "explicit-scope", "source_kind": "single"})
    return selected


def compare_explicit_selected(left, right, *, library):
    """Exact source comparison for new tag-free singleton stage receipts."""
    from millefeuille.domain.full_scope_selection import explicit_single_bindings

    if explicit_single_bindings(left, library_id=library) != explicit_single_bindings(
        right, library_id=library
    ):
        raise ProcessError("Explicit selected source identity changed")
    return True


async def _discover(base, secret, tag, library_type, library_id, selected_key):
    query = urlencode(
        {
            "tag": tag,
            "limit": 1,
            "sort": "dateAdded",
            "direction": "desc",
            "format": "json",
        }
    )
    if selected_key:
        raw = await _get(f"{base}/items/{selected_key}", secret, cap=65536)
        rows = [_json(raw)]
    else:
        raw = await _get(f"{base}/items/top?{query}", secret, cap=JSON_CAP)
        rows = _json(raw)
    if not isinstance(rows, list) or len(rows) > 1:
        raise ProcessError("Discovery exceeded the one-paper bound")
    if not rows:
        return None
    row = rows[0]
    key = _key(row.get("key"))
    identity = _identity(
        {"library_type": library_type, "library_id": library_id, "key": key}
    )
    if selected_key and key != selected_key:
        raise ProcessError("Selected item key mismatch")
    # Reuse the repository's strict Zotero envelope/provenance validator.
    snapshot, proof = _project(identity, json.dumps(row).encode(), row.get("version"))
    data = snapshot["data"]
    if data.get("itemType") in ("attachment", "note") or tag not in {
        x.get("tag") for x in data.get("tags", []) if isinstance(x, dict)
    }:
        raise PaperIneligible("Selected item is not a parent paper with the exact tag")
    # Shared ordinary intake must not truncate a bulk-selected parent at ten
    # children. Enumerate every page under a finite bound before choosing a PDF.
    children = []
    children_pages = []
    total = version = None
    seen = set()
    while total is None or len(children) < total:
        if len(children) >= 10000:
            raise PaperIneligible("Attachment discovery exceeds finite child bound")
        metadata = {}
        current_secret = credential_value("ZOTERO_READ_KEY", stage="discovery")
        if current_secret != secret:
            raise ProcessError("Discovery credential generation changed")
        page_raw = await _get(
            f"{base}/items/{key}/children?"
            + urlencode(
                {
                    "start": len(children),
                    "limit": 100,
                    "format": "json",
                    "sort": "dateAdded",
                    "direction": "asc",
                }
            ),
            secret,
            cap=JSON_CAP,
            response_metadata=metadata,
        )
        children_pages.append(
            {
                **metadata,
                "raw_utf8": page_raw.decode("utf-8"),
                "sha256": hashlib.sha256(page_raw).hexdigest(),
                "start": len(children),
            }
        )
        page = _json(page_raw)
        count = metadata.get("total_results")
        current = metadata.get("last_modified_version")
        if (
            not isinstance(count, str)
            or not count.isdigit()
            or not isinstance(current, str)
            or not current.isdigit()
            or (total is not None and int(count) != total)
            or (version is not None and current != version)
        ):
            raise ProcessError("Incomplete or changed child pagination metadata")
        total, version = int(count), current
        if total > 10000:
            raise PaperIneligible("Attachment discovery exceeds finite child bound")
        if not isinstance(page, list) or len(page) != min(100, total - len(children)):
            raise ProcessError("Incomplete child discovery page")
        for child in page:
            child_key = _key(child.get("key"))
            if child_key in seen:
                raise ProcessError("Repeated child pagination identity")
            seen.add(child_key)
            child_data, child_library = child.get("data", {}), child.get("library", {})
            if (
                child_data.get("key") != child_key
                or type(child.get("version")) is not int
                or child["version"] < 1
                or type(child_data.get("version")) is not int
                or child_data.get("version") != child["version"]
                or child_library.get("type") != library_type
                or type(child_library.get("id")) is not int
                or str(child_library["id"]) != library_id
            ):
                raise ProcessError("Child library/version identity mismatch")
            if child["data"].get("parentItem") != key:
                raise ProcessError("Child parent mismatch")
        children.extend(page)
    children_raw = json.dumps(children, ensure_ascii=False, allow_nan=False).encode(
        "utf-8"
    )
    pdfs = []
    for child in children:
        child_data = child.get("data", {})
        if child_data.get("itemType") != "attachment":
            continue
        if child_data.get("contentType") != "application/pdf":
            continue
        attachment = _key(child.get("key"))
        if child_data.get("parentItem") != key:
            raise ProcessError("Attachment parent mismatch")
        if child_data.get("linkMode") not in ("imported_file", "imported_url"):
            raise PaperIneligible("PDF is not a Zotero-stored file; upload it first")
        library = child.get("library", {})
        if (
            child_data.get("key") != attachment
            or type(child.get("version")) is not int
            or child["version"] < 1
            or child_data.get("version") != child["version"]
            or library.get("type") != library_type
            or str(library.get("id")) != library_id
        ):
            raise ProcessError("Attachment library/version identity mismatch")
        pdfs.append(child)
    if len(pdfs) != 1:
        raise PaperIneligible(
            "Exactly one stored PDF is required; resolve missing/multiple PDFs"
        )
    return {
        "item": row,
        "item_proof": proof,
        "attachment": pdfs[0],
        "discovery_raw_utf8": raw.decode("utf-8"),
        "children_raw_utf8": children_raw.decode("utf-8"),
        "discovery_sha256": hashlib.sha256(raw).hexdigest(),
        "children_sha256": hashlib.sha256(children_raw).hexdigest(),
        "children_pages": children_pages,
    }


def _selected_pdf_identity(selected, args):
    """Bind fresh Zotero metadata; MD5 is a file identity, not authenticity proof."""
    item, attachment = selected["item"], selected["attachment"]
    data = attachment["data"]
    if data.get("parentItem") != item["key"]:
        raise ProcessError("Selected PDF parent identity changed")
    for flag in ("attachment_key", "expected_attachment_key"):
        expected_key = getattr(args, flag, None)
        if expected_key is not None and _key(expected_key) != attachment["key"]:
            raise ProcessError("Selected PDF attachment identity changed")
    for flag, observed in (
        ("expected_item_version", item["version"]),
        ("expected_attachment_version", attachment["version"]),
    ):
        expected = getattr(args, flag, None)
        if expected is not None and (
            type(expected) is not int or expected < 1 or expected != observed
        ):
            raise ProcessError("Selected Zotero version changed")
    links = attachment.get("links")
    if not isinstance(links, dict) or not isinstance(links.get("enclosure"), dict):
        raise ProcessError("Fresh Zotero PDF enclosure metadata required")
    enclosure = links["enclosure"]
    size, checksum = enclosure.get("length"), data.get("md5")
    if (
        enclosure.get("type") != "application/pdf"
        or type(size) is not int
        or not 1 <= size <= PDF_CAP
        or not isinstance(checksum, str)
        or not re.fullmatch(r"[0-9a-f]{32}", checksum)
    ):
        raise ProcessError("Fresh Zotero PDF size and MD5 required")
    expected_size = getattr(args, "expected_pdf_size", None)
    if expected_size is not None and (
        type(expected_size) is not int or expected_size < 1 or expected_size != size
    ):
        raise ProcessError("Selected PDF size changed in Zotero")
    expected_md5 = getattr(args, "expected_pdf_md5", None)
    if expected_md5 is not None and (
        not isinstance(expected_md5, str)
        or not re.fullmatch(r"[0-9a-f]{32}", expected_md5)
        or expected_md5 != checksum
    ):
        raise ProcessError("Selected PDF checksum changed in Zotero")
    return {"byte_size": size, "md5": checksum}


def _executor(value):
    if value is None:
        executable = shutil.which("codex")
        if executable is None:
            raise ProcessError(
                "Install Codex CLI on PATH and run codex login, or supply "
                "--executor-command JSON_ARGV before OCR spend"
            )
        # A local authentication-status check, not a generation request.
        # Never capture/print credentials or forward provider API-key fallbacks.
        environment = {
            key: val
            for key, val in os.environ.items()
            if key
            not in {
                "OPENAI_API_KEY",
                "CODEX_API_KEY",
                "ZOTERO_READ_KEY",
                "ZOTERO_WRITE_KEY",
                "MISTRAL_API_KEY",
            }
        }
        try:
            status = subprocess.run(
                [executable, "login", "status"],
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=environment,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise ProcessError(
                "Codex login status unavailable; authenticate first"
            ) from None
        if status.returncode != 0:
            raise ProcessError("Run codex login with your ChatGPT subscription first")
        # None selects the frozen analysis adapter native Codex route.
        # Its strict authentication/model checks remain authoritative.
        return None
    try:
        argv = _json(value)
    except (ValueError, TypeError):
        raise ProcessError(
            "--executor-command must be a JSON array of strings"
        ) from None
    if (
        not isinstance(argv, list)
        or not argv
        or len(argv) > 64
        or any(not isinstance(x, str) or not x or "\0" in x for x in argv)
    ):
        raise ProcessError("--executor-command must be a nonempty JSON argv array")
    executable = shutil.which(argv[0])
    if executable is None:
        raise ProcessError(
            "Executor executable not found; install/authenticate it first"
        )
    return [executable, *argv[1:]]


def _artifact(value, name, root):
    from millefeuille.domain.decisions_classification import (
        read_bytes as custody_read_bytes,
    )

    path = _safe_path(value.get(name, ""))
    if (
        not path.is_relative_to(root)
        or not path.is_file()
        or not 0 < path.stat().st_size <= 100_000_000
    ):
        raise ProcessError(f"Adapter did not produce a nonempty local {name}")
    try:
        raw = custody_read_bytes(path, cap=100_000_000)
    except (OSError, ValueError):
        raise ProcessError(f"Adapter did not produce a nonempty local {name}") from None
    if not 0 < len(raw) <= 100_000_000:
        raise ProcessError(f"Adapter did not produce a nonempty local {name}")
    return {
        "ref": path.relative_to(root).as_posix(),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def retained_papers(args):
    root = _safe_path(args.output_dir)
    if args.item_key:
        _key(args.item_key)
        library = os.environ.get("ZOTERO_LIBRARY_ID", "")
        paper_name = args.library_type + "-" + library + "-" + args.item_key
        from millefeuille.domain.batch_execution import (
            declared_roots as batch_declared_roots,
        )
        from millefeuille.domain.deferred_execution import (
            declared_roots as deferred_declared_roots,
        )

        roots = [
            root,
            *(
                _safe_path(p)
                for p in (*batch_declared_roots(), *deferred_declared_roots())
            ),
        ]
        if args.taxonomy_store:
            fence = (
                _safe_path(args.taxonomy_store)
                / "paper-lifecycle-ownership"
                / (library + "-" + args.item_key + ".json")
            )
            if fence.exists():
                from millefeuille.domain.standalone_writeback import load

                ownership = load(_safe_path(fence))
                if (
                    ownership["item_key"] != args.item_key
                    or ownership["library_id"] != library
                ):
                    raise ProcessError("Stored paper ownership identity mismatch")
                roots.append(_safe_path(ownership["output_dir"]))
                successors = fence.parent / (fence.stem + ".successors")
                if successors.exists():
                    for path in sorted(successors.glob("*.json")):
                        successor = load(_safe_path(path))["successor"]
                        if (
                            successor["item_key"] != args.item_key
                            or successor["library_id"] != library
                        ):
                            raise ProcessError("Stored successor identity mismatch")
                        roots.append(_safe_path(successor["output_dir"]))
        paths = list(
            dict.fromkeys(
                path / paper_name for path in roots if (path / paper_name).exists()
            )
        )
        from millefeuille.domain.batch_retry import retained_allowed

        paths = retained_allowed(paths, args)
        from millefeuille.domain.parallel_item_scope import (
            current_capability,
            require_current,
        )

        if current_capability() is not None:
            from millefeuille.domain.native_full_scope_campaign import current_campaign

            campaign = current_campaign(require_current(role="discovery"))
            if campaign is not None:
                # A live opaque proof + BOTH owners, never an on-disk plan,
                # permits only the proven predecessor paper to stay read-only.
                original = (
                    campaign.dispositions[args.item_key]
                    .get("assessment", {})
                    .get("original_adoption")
                )
                allowed = None if original is None else Path(original["paper"])
                paths = [path for path in paths if path != allowed]
        return paths
    return []


def completion_result(binding, run, source_sha256):
    """The original native completion-tail contract, shared without new claims."""
    return {
        "status": "local-processing-complete",
        **binding,
        "run_dir": str(run),
        "source_sha256": source_sha256,
        "canonical_stage_acceptance": "not-claimed",
    }


def clean_completion_result(context, binding, source_sha256, memory_dir=None):
    """Verify/export card; PDFs remain until success-only retention."""
    from millefeuille.domain.clean_cards import export

    result = completion_result(binding, context["run"], source_sha256)
    result["card"] = export(context, memory_dir)
    result["retention"] = "local-pdfs-preserved"
    result["taxonomy_store"] = str(_safe_path(context["store"]))
    return result


def publish_clean_completion(run, result):
    """Native exclusive atomic publication; equal historical JSON stays untouched."""
    from millefeuille.domain.decisions_classification import canonical, load, require
    from millefeuille.domain.final_durability import publish

    path = _safe_path(run) / "06-completed.json"
    if path.exists():
        require(load(path) == result)
        return
    publish(path, canonical(result))
    require(load(path) == result)


def extract_and_analyze(args):
    from millefeuille.domain.deferred_execution import continuing_download

    native_context = continuing_download()
    if native_context is not None and native_context.get("pdf_readmission") is not None:
        from millefeuille.domain.native_readmission_paths import readmission_extract

        return readmission_extract(args, native_context)
    if args.live and not args.legacy_analysis_only and not args.item_key:
        raise ProcessError("Live scientific processing requires --item-key")
    if args.max_items != 1:
        raise ProcessError("This bounded command requires --max-items 1")
    explicit_row = native_explicit_row(args)
    if explicit_row is None and (
        not args.tag or len(args.tag) > 128 or any(ord(c) < 32 for c in args.tag)
    ):
        raise ProcessError("Provide one nonempty exact tag, at most 128 characters")
    if getattr(args, "defer_final", False) and (
        args.legacy_analysis_only or not args.item_key
    ):
        raise ProcessError(
            "Deferred clean mode requires exact item key, never legacy mode"
        )
    root = _safe_path(args.output_dir)
    if hasattr(args, "writeback") and any(
        (parent / "RUN-AUTHORITY.json").exists() for parent in (root, *root.parents)
    ):
        raise ProcessError(
            "Use a new ordinary output directory, not a historical recovery root"
        )
    from millefeuille.domain.deferred_execution import continuing_download

    continuation = continuing_download()
    ocr_continuation = (
        continuation is not None
        and continuation.get("checkpoint") == "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED"
    )
    chunk_resume = bool(getattr(args, "resume_ocr_chunks", False))
    if chunk_resume and (not args.live or args.legacy_analysis_only):
        raise ProcessError("Chunk resume requires live native scientific processing")
    retained = retained_papers(args)
    if continuation is not None:
        from millefeuille.domain.ordinary_continue import check_download

        check_download(continuation)
        expected_paper = root / (
            args.library_type
            + "-"
            + os.environ.get("ZOTERO_LIBRARY_ID", "")
            + "-"
            + args.item_key
        )
        if Path(continuation["paper"]) != expected_paper:
            raise ProcessError("Download continuation paper identity mismatch")
        retained = [path for path in retained if path != expected_paper]
    expected_chunk_paper = root / (
        args.library_type
        + "-"
        + os.environ.get("ZOTERO_LIBRARY_ID", "")
        + "-"
        + str(args.item_key)
    )
    if chunk_resume and (
        continuation is not None or retained != [expected_chunk_paper]
    ):
        raise ProcessError(
            "Chunk resume requires only the exact retained original paper"
        )
    if retained and not chunk_resume:
        raise ProcessError(
            "Paper already has retained work; "
            "completed/held attempts are never replayed"
        )
    executor = None
    clean = not args.legacy_analysis_only
    if args.live:
        if clean:
            from millefeuille.domain.clean_evidence import analyze as analyze_paper
            from millefeuille.domain.clean_final import generation_preflight
            from millefeuille.domain.clean_taxonomy import current

            if args.taxonomy or args.final_taxonomy:
                raise ProcessError("Clean pipeline rejects historical taxonomy priors")
            registry = current(args.taxonomy_store)
            generation_preflight()
            if args.executor_command:
                raise ProcessError("Clean pipeline uses packaged adapter")
            if (
                registry["entries"]
                and not credential_value("OPENAI_API_KEY", stage="decisions").strip()
            ):
                raise ProcessError("Decisions credential required before OCR")
        else:
            if not args.legacy_analysis_only and not credential_value(
                "OPENAI_API_KEY", stage="decisions"
            ):
                raise ProcessError(
                    "Final classification requires OPENAI_API_KEY before OCR spend"
                )
            executor = _executor(args.executor_command)
            if not args.taxonomy:
                raise ProcessError(
                    "--live requires --taxonomy PATH before provider spend"
                )
            taxonomy = _safe_path(args.taxonomy)
            if not taxonomy.is_file() or taxonomy.stat().st_size > JSON_CAP:
                raise ProcessError("Taxonomy must be a local JSON file under 1 MB")
            from millefeuille.domain.taxonomy import load_taxonomy_registry

            registry = load_taxonomy_registry(taxonomy)
            if registry["status"] != "released":
                raise ProcessError("Use a released taxonomy registry")
            with taxonomy.open("rb") as stream:
                taxonomy_bytes = stream.read(JSON_CAP + 1)
            if len(taxonomy_bytes) > JSON_CAP:
                raise ProcessError("Taxonomy changed beyond byte budget")
            from millefeuille.domain.direct_analysis import analyze_paper
        if not ocr_continuation:
            if not credential_value("MISTRAL_API_KEY", stage="ocr").strip():
                raise ProcessError("Set MISTRAL_API_KEY for live OCR")
            from millefeuille.clients.direct_mistral import extract_pdf
    library = os.environ.get("ZOTERO_LIBRARY_ID", "")
    secret = credential_value("ZOTERO_READ_KEY", stage="discovery")
    if not re.fullmatch(r"[1-9][0-9]{0,14}", library):
        raise ProcessError("Set ZOTERO_LIBRARY_ID to the numeric library ID")
    if not re.fullmatch(r"[A-Za-z0-9]{1,128}", secret):
        raise ProcessError("Set ZOTERO_READ_KEY to a library-readable API key")
    if args.item_key:
        _key(args.item_key)
    prefix = "users" if args.library_type == "user" else "groups"
    base = f"https://api.zotero.org/{prefix}/{library}"
    selected = asyncio.run(
        _discover_explicit(args, explicit_row, library)
        if explicit_row is not None
        else _discover(
            base, secret, args.tag, args.library_type, library, args.item_key
        )
    )
    if selected is None:
        return {
            "status": "no-matching-paper",
            "provider_calls": 0,
            "zotero_writeback": "none",
        }
    item, attachment = selected["item"], selected["attachment"]
    pdf_identity = _selected_pdf_identity(selected, args)
    key, attachment_key = item["key"], attachment["key"]
    if not args.live:
        return {
            "status": "read-only-discovery",
            "item_key": key,
            "attachment_key": attachment_key,
            "provider_calls": 0,
            "files_written": 0,
            "zotero_writeback": "none",
            "live_requires": [
                "Packaged subscription adapter credentials"
                if clean
                else "Reviewed subscription adapter",
                "--taxonomy-store EXPLICIT_INITIALIZED_STORE"
                if clean
                else "--taxonomy PATH",
                "MISTRAL_API_KEY",
                "--live",
            ],
        }
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    from millefeuille.domain import standalone_writeback as native
    from millefeuille.domain.pipeline_resources import check as resource_check

    policy_path = root / "PIPELINE-POLICY.json"
    policy = native.load(policy_path) if policy_path.exists() else {}
    resource_store = (
        _safe_path(args.taxonomy_store)
        if getattr(args, "taxonomy_store", None)
        else root
    )
    resource_check(
        root,
        resource_store,
        policy.get("concurrency", 1),
        policy.get("max_revision_rounds", 0),
    )
    paper = root / f"{args.library_type}-{library}-{key}"
    from millefeuille.domain.deferred_execution import publishing

    if chunk_resume:
        from millefeuille.domain.pdf_chunks import resume_paper_context

        run, binding, chunk_manifest = resume_paper_context(args, paper, selected)
        run_id = run.name
    elif continuation is None:
        with publishing(paper):
            try:
                paper.mkdir(mode=0o700)
            except FileExistsError:
                raise ProcessError(
                    "Paper reservation already exists. "
                    "Inspect its journal; do not retry "
                    "uncertain provider work or change output roots to bypass it."
                ) from None
            run_id = uuid.uuid4().hex
            run = paper / "runs" / run_id
            run.parent.mkdir(mode=0o700)
            run.mkdir(mode=0o700)
            binding = {
                "run_id": run_id,
                "library_type": args.library_type,
                "library_id": library,
                "item_key": key,
                "attachment_key": attachment_key,
                "item_version": item["version"],
                "attachment_version": attachment["version"],
                "tag": args.tag,
                "max_items": 1,
                "zotero_writeback": "none",
            }
            _save(paper / "reservation.json", binding)
            _save(run / "00-selected.json", selected)
            _save(run / "01-download-started.json", binding)
    else:
        from millefeuille.domain.ordinary_continue import (
            check_download,
            compare_selected,
            n,
        )

        n.require(Path(continuation["paper"]) == paper)
        check_download(continuation)
        run_id = continuation["run_id"]
        run = Path(continuation["run"])
        binding = continuation["binding"]
        if explicit_row is not None:
            compare_explicit_selected(
                selected, n.load(run / "00-selected.json"), library=library
            )
        else:
            compare_selected(
                selected,
                n.load(run / "00-selected.json"),
                tag=args.tag,
                library=library,
            )
        n.require(binding["library_id"] == library and binding["item_key"] == key)
        # Preserve existing reservation/run/selected/download-started. Raw GET
        # may repeat; this is not a new selection or provider-stage retry.
    if ocr_continuation:
        from millefeuille.domain import standalone_writeback as n
        from millefeuille.domain.completed_ocr import resolve

        n.require(clean)
        resolve(run)
        pdf_path = paper / "source.pdf"
        digest = continuation["manifest"]["source"]["sha256"]
        ocr = n.load(run / "03-ocr-completed.json")["result"]
        taxonomy_copy = None
    else:
        if chunk_resume:
            from millefeuille.domain.pdf_chunks import read_original

            pdf = read_original(paper / "source.pdf")
        else:
            original_source = None
            if explicit_row is not None:
                from millefeuille.domain.native_full_scope_campaign import (
                    current_campaign,
                )
                from millefeuille.domain.parallel_item_scope import require_current

                campaign = current_campaign(require_current(paper))
                if campaign is not None:
                    assessment = campaign.dispositions[key].get("assessment", {})
                    from millefeuille.domain.ordinary_held_boundary import FIRST_OCR

                    if assessment.get("kind") == FIRST_OCR:
                        original_source = assessment["source"]
                        from millefeuille.domain.ordinary_retained import pin

                        pin(original_source)
                        pdf = native.read_bytes(Path(original_source["path"]), PDF_CAP)
                        if native.sha(pdf) != original_source["sha256"]:
                            raise ProcessError(
                                "Retained source changed before first OCR"
                            )
                        pin(original_source)
            if original_source is None:
                pdf = asyncio.run(
                    _get(
                        f"{base}/items/{attachment_key}/file",
                        secret,
                        cap=PDF_CAP,
                        pdf=True,
                    )
                )
        invalid_pdf_header = not pdf.startswith(b"%PDF-")
        if (
            len(pdf) != pdf_identity["byte_size"]
            or hashlib.md5(pdf, usedforsecurity=False).hexdigest()
            != pdf_identity["md5"]
        ):
            raise ProcessError("Downloaded PDF differs from fresh Zotero size/MD5")
        if not chunk_resume:
            _save(
                run / "01-download-verified.json",
                {
                    **binding,
                    "verification": "matches-fresh-zotero-size-and-md5",
                    "source_identity": pdf_identity,
                },
            )
            pdf_path = paper / "source.pdf"
            with publishing(pdf_path), pdf_path.open("xb") as stream:
                os.chmod(pdf_path, 0o600)
                stream.write(pdf)
                stream.flush()
                os.fsync(stream.fileno())
            if invalid_pdf_header:
                from millefeuille.clients.direct_mistral import document_failure

                raise document_failure(run / "ocr", pdf, "invalid-pdf-header")
            digest = hashlib.sha256(pdf).hexdigest()
            _save(
                paper / "manifest.json",
                {
                    "schema_version": "millefeuille-standalone-source-pack/v1",
                    **binding,
                    "created_at": datetime.now(UTC).isoformat(),
                    "source": {
                        "ref": "source.pdf",
                        "sha256": digest,
                        "byte_size": len(pdf),
                    },
                    "provenance": {
                        "intake_method": "live-zotero-api",
                        "selection_ref": f"runs/{run_id}/00-selected.json",
                    },
                    "verification": "download-size-and-md5-match-fresh-zotero-metadata",
                    **(
                        {
                            "native_original_source": original_source,
                            "source_admission": "original-first-ocr-no-retransmission",
                        }
                        if original_source is not None
                        else {}
                    ),
                },
            )
        if chunk_resume:
            pdf_path = paper / "source.pdf"
            digest = chunk_manifest["source"]["sha256"]
        del pdf
        taxonomy_copy = None
        if not clean:
            taxonomy_copy = run / "taxonomy.json"
            with taxonomy_copy.open("xb") as stream:
                os.chmod(taxonomy_copy, 0o600)
                stream.write(taxonomy_bytes)
            if load_taxonomy_registry(taxonomy_copy) != registry:
                raise ProcessError("Taxonomy changed after preflight")
        if not chunk_resume:
            _save(
                run / "02-ocr-started.json",
                {**binding, "source_sha256": digest, "model": "mistral-ocr-latest"},
            )
        if getattr(args, "shared_stop", None) and _safe_path(args.shared_stop).exists():
            from millefeuille.domain.pipeline_guards import Paused

            raise Paused("pause before OCR")
        from millefeuille.domain.pipeline_guards import stage
        from millefeuille.domain.pipeline_resources import admit

        admit(run, resource_store)
        with stage(run, "ocr"):
            ocr = extract_pdf(
                pdf_path,
                run / "ocr",
                model="mistral-ocr-latest",
                timeout_seconds=180.0,
                max_pages=250,
                max_input_bytes=PDF_CAP,
                admission=lambda: admit(run, resource_store),
                resume_chunks=chunk_resume,
                max_ocr_requests=getattr(args, "max_ocr_requests", 64),
            )
        if ocr.get("requested_model") != "mistral-ocr-latest" or not ocr.get(
            "returned_model"
        ):
            raise ProcessError("OCR model provenance missing or mismatched")
        ocr_files = {
            name: _artifact(ocr, name, run)
            for name in ("fulltext_path", "evidence_path", "raw_response_path")
        }
        _save(run / "03-ocr-completed.json", {"files": ocr_files, "result": ocr})
    from millefeuille.domain.pipeline_resources import admit

    analysis_started = {**binding, "model": "openai/gpt-6-astra", "reasoning": "xhigh"}
    if ocr_continuation:
        n.require(n.load(run / "04-analysis-started.json") == analysis_started)
    else:
        _save(run / "04-analysis-started.json", analysis_started)
    if getattr(args, "shared_stop", None) and _safe_path(args.shared_stop).exists():
        from millefeuille.domain.pipeline_guards import Paused

        raise Paused("pause before science")
    from millefeuille.domain.pipeline_guards import stage

    admit(run, resource_store)
    with stage(run, "science"):
        analysis = analyze_paper(
            ocr["fulltext_path"],
            run / "analysis",
            title=item["data"].get("title", ""),
            paper_id=f"zotero-{key}",
            executor_argv=executor,
            model="openai/gpt-6-astra",
            reasoning="xhigh",
            timeout_seconds=300,
            taxonomy_path=taxonomy_copy,
        )
    if (
        analysis.get("model") != "openai/gpt-6-astra"
        or analysis.get("reasoning") != "xhigh"
    ):
        raise ProcessError("Analysis model provenance mismatch")
    files = {
        name: _artifact(analysis, name, run)
        for name in (
            ("summary_path", "evidence_path")
            if clean
            else ("summary_path", "classification_path", "evidence_path")
        )
    }
    _save(run / "05-analysis-completed.json", {"files": files, "result": analysis})
    if clean and getattr(args, "defer_final", False):
        from millefeuille.domain.deferred_final import seal

        return seal(run)
    if clean:
        from millefeuille.domain.clean_final import execute, prepare

        context = prepare(run, args.taxonomy_store)
        asyncio.run(execute(context, live=True))
    if clean:
        result = clean_completion_result(context, binding, digest, args.memory_dir)
        publish_clean_completion(run, result)
        if not getattr(args, "writeback", False):
            from millefeuille.domain.clean_retention import finish

            return finish(run, result, keep_pdf=args.keep_pdf)
        return result
    result = completion_result(binding, run, digest)
    _save(run / "06-completed.json", result)
    from millefeuille.cli.standalone import finalize_completed_run

    result.update(
        finalize_completed_run(
            run,
            keep_pdf=args.keep_pdf,
            memory_dir=args.memory_dir,
            project_comment=args.memory_project_comment,
        )
    )
    return result
