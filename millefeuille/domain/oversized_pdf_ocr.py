"""Bounded, lossless viewport tiling for oversize OCR pages, never extraction.

All PDF parsing/serialization runs inside the existing zero-I/O native sandbox.
This module creates derivative evidence only: it never admits/replays providers.
"""

from __future__ import annotations

from copy import copy
import hashlib
import io
import json
import math
import mmap
import os
import platform
import shutil
import socket
import subprocess
import sys
import time

from millefeuille.domain import native_decode_boundary as boundary
from millefeuille.domain import pdf_chunks

SCHEMA = "millefeuille-oversized-pdf-ocr/v1"
EDGE = 1440  # PDF user-space points, not a guessed raster resolution.
MAX_TILES = 64
MAX_DERIVATIVE = 32 * 1024**2
CONTROL = 262144
FLOOR = 20 * 1024**3
# The versioned adapter fails closed if the audited shared isolation changes.
_NATIVE_TEMPLATE = "4f4b663769c4451d74b70c0b3d3e8297330c8e01ac204feddc64c343244f3302"


class OversizedPDFError(ValueError):
    """No provider admission; a fixed local transform or isolation refusal."""


def _require(value, reason):
    if not value:
        raise OversizedPDFError(reason)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _encode(value):
    return pdf_chunks.encode(value)


def _streams(page):
    content = page.get_contents()
    objects = content if isinstance(content, list) else [content] if content else []
    return [_sha(bytes(obj.get_object()._data)) for obj in objects]


def _resources(page):
    """Compare encoded resources without inflating streams or extracting text."""
    count = 0
    active = set()

    def visit(value, depth=0):
        nonlocal count
        count += 1
        _require(count <= 20000 and depth <= 32, "resource-graph-limit")
        value = value.get_object() if hasattr(value, "get_object") else value
        if isinstance(value, (dict, list)):
            identity = id(value)
            _require(identity not in active, "resource-cycle-unsupported")
            active.add(identity)
            try:
                if isinstance(value, dict):
                    result = {
                        str(k): visit(v, depth + 1)
                        for k, v in sorted(value.items(), key=lambda item: str(item[0]))
                        if str(k) != "/Length"
                    }
                    if hasattr(value, "_data"):
                        result["encoded_stream_sha256"] = _sha(bytes(value._data))
                    return result
                return [visit(v, depth + 1) for v in value]
            finally:
                active.remove(identity)
        return str(value)

    return _sha(_encode(visit(page.get("/Resources", {}))))


def _box(value):
    result = [float(v) for v in value]
    _require(len(result) == 4 and all(math.isfinite(v) for v in result), "box-invalid")
    _require(result[0] < result[2] and result[1] < result[3], "box-empty")
    _require(max(abs(v) for v in result) <= 1000000, "coordinate-limit")
    return result


def _coverage(pages, tiles):
    """Exact rectangle partition: each row spans width; rows span full height."""
    for page in pages:
        box = page["visible_box"]
        rows = {}
        selected = [t for t in tiles if t["source_page"] == page["index"]]
        for tile in selected:
            left, bottom, right, top = tile["source_box"]
            _require(box[0] <= left < right <= box[2], "tile-x-coverage")
            _require(box[1] <= bottom < top <= box[3], "tile-y-coverage")
            rows.setdefault((bottom, top), []).append((left, right))
        y = box[1]
        for (bottom, top), spans in sorted(rows.items()):
            _require(bottom == y, "tile-row-gap-or-overlap")
            x = box[0]
            for left, right in sorted(spans):
                _require(left == x, "tile-column-gap-or-overlap")
                x = right
            _require(x == box[2], "tile-incomplete-width")
            y = top
        _require(y == box[3], "tile-incomplete-height")


def _operation(stream, raw, mode, binary, bounded_memory):
    """Child-only PDF operation, after the shared kernel filter and FD closure."""
    import PyPDF2
    from PyPDF2.generic import RectangleObject

    reader = PyPDF2.PdfReader(stream, strict=True)
    _require(not reader.is_encrypted, "encrypted-pdf")
    _require(1 <= len(reader.pages) <= 32, "source-page-limit")
    pages, tiles = [], []
    for index, page in enumerate(reader.pages):
        _require(int(page.get("/Rotate", 0)) == 0, "rotated-page-unsupported")
        _require(float(page.get("/UserUnit", 1)) == 1, "user-unit-unsupported")
        media, crop = _box(page.mediabox), _box(page.cropbox)
        visible = _box(
            [
                max(media[0], crop[0]),
                max(media[1], crop[1]),
                min(media[2], crop[2]),
                min(media[3], crop[3]),
            ]
        )
        pages.append(
            {
                "index": index,
                "media_box": media,
                "crop_box": crop,
                "visible_box": visible,
                "rotation": 0,
                "user_unit": 1,
                "encoded_content_sha256": _streams(page),
                "encoded_resources_sha256": _resources(page),
            }
        )
        nx = math.ceil((visible[2] - visible[0]) / EDGE)
        ny = math.ceil((visible[3] - visible[1]) / EDGE)
        _require(len(tiles) + nx * ny <= MAX_TILES, "tile-count-limit")
        # Top-to-bottom, left-to-right. No resampling, padding, overlap or CTM.
        for row in range(ny):
            top = visible[3] - row * EDGE
            bottom = max(visible[1], top - EDGE)
            for column in range(nx):
                left = visible[0] + column * EDGE
                right = min(visible[2], left + EDGE)
                tiles.append(
                    {
                        "derivative_page": len(tiles),
                        "source_page": index,
                        "source_box": [left, bottom, right, top],
                        "coordinate_system": "unrotated-original-PDF-user-space",
                        "pdf_to_source_affine": [1, 0, 0, 1, 0, 0],
                    }
                )
    _coverage(pages, tiles)
    result = {
        "schema": SCHEMA,
        "outcome": "geometry-verified",
        "source_sha256": _sha(raw),
        "source_md5": hashlib.md5(raw).hexdigest(),
        "source_bytes": len(raw),
        "source_pages": pages,
        "tiles": tiles,
        "edge_points": EDGE,
        "coverage": "exact-visible-box-partition",
        "text_extracted": False,
        "provider_admission": False,
        "new_source_attempt_required": True,
        "prior_effects": "unmodified; known-partial adjudication required",
    }
    if mode == "geometry":
        return result

    class BoundedOutput(io.BytesIO):
        def write(self, value):
            _require(
                self.tell() + len(value) <= MAX_DERIVATIVE, "derivative-byte-limit"
            )
            return super().write(value)

    writer = PyPDF2.PdfWriter()
    for tile in tiles:
        page = copy(reader.pages[tile["source_page"]])
        page.mediabox = RectangleObject(tile["source_box"])
        page.cropbox = RectangleObject(tile["source_box"])
        writer.add_page(page)
    output = BoundedOutput()
    writer.write(output)
    data = output.getvalue()
    verified = PyPDF2.PdfReader(bounded_memory(data), strict=True)
    _require(len(verified.pages) == len(tiles), "derivative-page-count")
    for page, tile in zip(verified.pages, tiles, strict=True):
        source = pages[tile["source_page"]]
        _require(_box(page.mediabox) == tile["source_box"], "derivative-media-box")
        _require(_box(page.cropbox) == tile["source_box"], "derivative-crop-box")
        _require(_streams(page) == source["encoded_content_sha256"], "content-changed")
        _require(
            _resources(page) == source["encoded_resources_sha256"], "resources-changed"
        )
    # Existing complete-page OCR planner runs INSIDE the same hard sandbox.
    chunk_plan, chunks = pdf_chunks.plan_pdf(data)
    _require(len(chunks) == 1 and chunks[0][1] == data, "unexpected-chunk-split")
    binary[: len(data)] = data
    result.update(
        {
            "outcome": "derivative-verified",
            "derivative_sha256": _sha(data),
            "derivative_bytes": len(data),
            "derivative_pages": len(tiles),
            "chunk_plan": chunk_plan,
            "ocr_request_count": len(chunks),
            "ocr_billable_pages_estimate": len(tiles),
            "encoded_content_and_resources_preserved": True,
            "pdf_to_source_mapping_sha256": _sha(_encode(tiles)),
            "pipeline_budget": {
                "ocr_requests": len(chunks),
                "ocr_pages": len(tiles),
                "upload_bytes": len(data),
                "science_calls_estimate": "caller-stage-policy",
                "spending_authorized": False,
            },
        }
    )
    return result


def _child_source():
    """Compose one version-pinned operation into unchanged shared isolation."""
    source = boundary._CHILD
    _require(
        _sha(source.encode()) == _NATIVE_TEMPLATE, "native-template-version-unsupported"
    )
    edits = [
        (
            "    from PyPDF2.generic import ContentStream, NumberObject, FloatObject",
            "    from PyPDF2.generic import ContentStream, NumberObject, FloatObject\n"
            "    from millefeuille.domain.oversized_pdf_ocr import (\n"
            "        _operation, OversizedPDFError)\n"
            '    hashlib.md5(b"warmup").hexdigest()',
        ),
        (
            "    out = mmap.mmap(outfd, 262144)",
            "    out = mmap.mmap(outfd, 262144)\n"
            "    binary = mmap.mmap(int(sys.argv[6]), 33554432)",
        ),
        (
            '    if mode not in ("decode", "scientific"):',
            '    if mode not in ("geometry", "tile"):',
        ),
    ]
    for before, after in edits:
        _require(source.count(before) == 1, "native-template-anchor-unsupported")
        source = source.replace(before, after, 1)
    start = source.index("        stream = BoundedMemory(raw)")
    end = source.index("except BaseException as exc:", start)
    source = (
        source[:start]
        + (
            "        stream = BoundedMemory(raw)\n"
            "        result = _operation(stream, raw, mode, binary, BoundedMemory)\n"
            '        result["logical_read_bytes"] = stream.charged\n'
            '        result["limits_enforced"] = True\n'
        )
        + source[end:]
    )
    source = source.replace(
        "str(exc) if type(exc) is ValueError and str(exc) in safe "
        'else "pdf-decode-error"',
        "str(exc) if isinstance(exc, OversizedPDFError) or "
        '(type(exc) is ValueError and str(exc) in safe) else "pdf-decode-error"',
    )
    compile(source, "<oversized-native-child>", "exec")
    return source


def _run(reference, mode):
    import fcntl

    _require(
        sys.platform == "linux" and platform.machine() == "x86_64", "native-platform"
    )
    _require(
        not any(
            os.environ.get(k)
            for k in (
                "LD_PRELOAD",
                "LD_AUDIT",
                "PYTHONPATH",
                "PYTHONHOME",
            )
        ),
        "native-startup-loader",
    )
    source = _child_source()
    descriptors = []
    mappings = []
    child = None
    started = time.monotonic()
    try:
        infd = os.memfd_create("ocr-source", os.MFD_ALLOW_SEALING)
        descriptors.append(infd)
        outfd = os.memfd_create("ocr-control", os.MFD_ALLOW_SEALING)
        descriptors.append(outfd)
        os.ftruncate(outfd, CONTROL)
        out = mmap.mmap(outfd, CONTROL)
        mappings.append(out)
        binaryfd = os.memfd_create("ocr-derivative", os.MFD_ALLOW_SEALING)
        descriptors.append(binaryfd)
        os.ftruncate(binaryfd, MAX_DERIVATIVE)
        binary = mmap.mmap(binaryfd, MAX_DERIVATIVE)
        mappings.append(binary)
        for fd in (outfd, binaryfd):
            fcntl.fcntl(
                fd,
                fcntl.F_ADD_SEALS,
                fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL,
            )

        def remaining():
            seconds = 20 - (time.monotonic() - started)
            _require(seconds > 0, "native-wall-deadline")
            return seconds

        from millefeuille.domain.secure_io import copy_verified_file_no_follow

        left, right = socket.socketpair()
        try:
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-c",
                    source,
                    str(right.fileno()),
                    str(infd),
                    str(outfd),
                    mode,
                    "original-pdf-v1",
                    str(binaryfd),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                pass_fds=(*descriptors, right.fileno()),
                env={},
                start_new_session=True,
            )
            right.close()
            left.settimeout(remaining())
            receipt = b""
            while not receipt.endswith(b"\n") and len(receipt) < 16:
                part = left.recv(1)
                _require(part, "native-unavailable-before-input")
                receipt += part
            _require(receipt == b"CAPABLE\n", "native-unavailable-before-input")
            # Existing supported sealed original-PDF staging, after kernel probe.
            size, digest = copy_verified_file_no_follow(
                reference["path"],
                infd,
                expected_sha256=reference["sha256"],
                max_bytes=16777216,
                check_deadline=remaining,
            )
            fcntl.fcntl(
                infd,
                fcntl.F_ADD_SEALS,
                fcntl.F_SEAL_WRITE
                | fcntl.F_SEAL_GROW
                | fcntl.F_SEAL_SHRINK
                | fcntl.F_SEAL_SEAL,
            )
            left.settimeout(remaining())
            left.sendall(str(size).encode() + b" " + digest.encode() + b"\n")
        finally:
            left.close()
            right.close()
        try:
            child.wait(timeout=remaining())
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise OversizedPDFError("native-wall-deadline") from None
        _require(
            child.returncode == 0 and out[:8] == b"ENFORCED", "native-boundary-refusal"
        )
        size = int.from_bytes(out[8:12], "big")
        _require(
            out[44:48] == b"DONE" and 0 < size <= CONTROL - 48,
            "native-control-incomplete",
        )
        encoded = out[48 : 48 + size]
        _require(
            hashlib.sha256(encoded).digest() == out[12:44], "native-control-digest"
        )
        result = json.loads(encoded)
        _require(
            result.get("schema") == SCHEMA,
            result.get("reason", "native-transform-refusal"),
        )
        _require(result.get("limits_enforced") is True, "native-limits-unproved")
        _require(result["source_sha256"] == digest, "source-identity-mismatch")
        if "bytes" in reference:
            _require(result["source_bytes"] == reference["bytes"], "source-size")
        if "md5" in reference:
            _require(result["source_md5"] == reference["md5"], "source-md5")
        _coverage(result["source_pages"], result["tiles"])
        length = result.get("derivative_bytes", 0)
        _require(
            type(length) is int and 0 <= length <= MAX_DERIVATIVE, "output-byte-limit"
        )
        data = binary[:length]
        if mode == "tile":
            _require(
                length > 0 and _sha(data) == result["derivative_sha256"],
                "output-digest",
            )
            pdf_chunks.validate_plan(result["chunk_plan"])
        result["boundary"] = {
            "schema": "millefeuille-oversized-pdf-isolation/v1",
            "shared_template_sha256": _NATIVE_TEMPLATE,
            "resource_setup_receipt": "seccomp-zero-io-mapped/v1",
            "child_reaped": True,
            "exit_code": child.returncode,
            "post_filter_fd_io_bytes": 0,
            "input_cap_bytes": 16777216,
            "control_cap_bytes": CONTROL,
            "derivative_cap_bytes": MAX_DERIVATIVE,
            "cpu_seconds": 10,
            "wall_seconds": 20,
            "address_space_bytes": 268435456,
            "logical_read_cap_per_parse_bytes": 67108864,
            "elapsed_seconds": time.monotonic() - started,
        }
        return result, data
    finally:
        if child is not None and child.poll() is None:
            child.kill()
            child.wait()
        for mapping in reversed(mappings):
            mapping.close()
        for fd in reversed(descriptors):
            os.close(fd)


def transform(source, *, materialize=False):
    """Read-only plan or in-memory derivative, never provider admission.

    source = {path, sha256[, md5, bytes]}. Probe runs before opening source.
    Returns (verified manifest, derivative bytes or empty bytes).
    """
    _require(
        type(source) is dict and {"path", "sha256"} <= set(source), "source-reference"
    )
    return _run(source, "tile" if materialize else "geometry")


def materialize(source, directory):
    """Exclusively write bounded derivative + provenance in a NEW directory."""
    from millefeuille.domain.standalone_writeback import safe_path

    directory = safe_path(directory)
    _require(directory.is_absolute(), "output-absolute-required")
    _require(
        shutil.disk_usage(directory.parent).free >= FLOOR + 2 * MAX_DERIVATIVE,
        "disk-floor-plus-transform-headroom",
    )
    result, data = transform(source, materialize=True)
    directory.mkdir(mode=0o700)
    result["derivative_path"] = str(directory / "ocr-tiles.pdf")
    for name, content in (("ocr-tiles.pdf", data), ("transform.json", _encode(result))):
        fd = os.open(
            directory / name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        try:
            _require(os.write(fd, content) == len(content), "artifact-short-write")
            os.fsync(fd)
        finally:
            os.close(fd)
    return result


def ocr_box_to_source(tile, box, *, rendered_width, rendered_height):
    """Map actual provider pixel bbox [l,t,r,b] to original PDF [l,b,r,t]."""
    _require(len(box) == 4 and all(math.isfinite(v) for v in box), "ocr-box")
    _require(
        all(math.isfinite(v) and v > 0 for v in (rendered_width, rendered_height)),
        "rendered-dimensions",
    )
    left, top, right, bottom = box
    _require(
        0 <= left <= right <= rendered_width and 0 <= top <= bottom <= rendered_height,
        "ocr-box-outside-render",
    )
    x0, y0, x1, y1 = tile["source_box"]
    sx, sy = (x1 - x0) / rendered_width, (y1 - y0) / rendered_height
    return [x0 + left * sx, y1 - bottom * sy, x0 + right * sx, y1 - top * sy]
