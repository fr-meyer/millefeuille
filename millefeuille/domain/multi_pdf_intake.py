"""Bounded member intake for the existing native item worker, not a coordinator.

Only effectful entry points require the caller's live native item capability.
The OCR evidence has its own schema: native embedded text is never Mistral OCR.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
import hashlib
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.pdf_chunks import ORIGINAL_MAX_BYTES, _private_read
from millefeuille.domain.source_packs import (
    RecoveredPdfEvidence,
    aggregate_source_hash,
    paper_id_for_zotero_item_key,
    source_ref_for_attachment_key,
    write_source_pack_from_recovered_pdfs,
)
from millefeuille.domain.source_scope import MultiSourceScope, SourceScopeMember

SCOPE_SCHEMA = "millefeuille-native-multi-pdf-intake/v1"
MEMBER_SCHEMA = "millefeuille-native-multi-pdf-member/v1"
OCR_SCHEMA = "millefeuille-mistral-ocr-multi-evidence/v1"
MAX_MEMBERS = 32
MAX_GROUPS = 32
MAX_JOINED_BYTES = 512 * 1024
MAX_EVIDENCE_BYTES = 64 * 1024 * 1024
_KEY = re.compile(r"[A-Z0-9]{8}\Z")
_GROUP = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}\Z")


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError("multi-PDF: " + message)


def _read(path: Path, cap: int = MAX_EVIDENCE_BYTES) -> bytes:
    """Existing anchored O_NOFOLLOW/O_NOATIME reader, with a real byte cap."""
    return _private_read(Path(path), cap)


def _load(path: Path) -> dict[str, Any]:
    value = n.parse(_read(path))
    _need(isinstance(value, dict), "expected JSON object")
    return value


def _pin(path: Path) -> dict[str, Any]:
    raw = _read(path)
    return {"path": str(path), "sha256": n.sha(raw), "byte_size": len(raw)}


def _checked(reference: Mapping[str, Any]) -> bytes:
    raw = _read(n.safe_path(reference["path"]), reference["byte_size"])
    _need(
        len(raw) == reference["byte_size"] and n.sha(raw) == reference["sha256"],
        "artifact reference drift",
    )
    return raw


def _mkdir(path: Path) -> None:
    from millefeuille.domain.deferred_execution import publishing
    from millefeuille.domain.final_durability import sync

    path = n.safe_path(path)
    if not path.exists():
        _mkdir(path.parent)
        with publishing(path):
            path.mkdir(mode=0o700)
            sync(path.parent)
    _need(path.is_dir() and path.stat().st_mode & 0o077 == 0, "nonprivate directory")


def _publish(path: Path, raw: bytes) -> None:
    from millefeuille.domain.deferred_execution import publishing
    from millefeuille.domain.final_durability import publish

    _mkdir(path.parent)
    if path.exists():
        _need(
            _read(path, max(len(raw), MAX_EVIDENCE_BYTES)) == raw,
            "immutable publication differs",
        )
        return
    with publishing(path):
        publish(path, raw)


def _save(path: Path, value: Any) -> None:
    _publish(path, n.canonical(value))


@dataclass(frozen=True)
class MemberSpec:
    item_key: str
    attachment_key: str
    reading_group: str
    md5: str
    byte_size: int | None
    canonical_filename: str
    zotero_version: int | None
    expected_sha256: str | None = None

    def __post_init__(self) -> None:
        _need(bool(_KEY.fullmatch(self.item_key)), "invalid parent key")
        _need(bool(_KEY.fullmatch(self.attachment_key)), "invalid attachment key")
        _need(bool(_GROUP.fullmatch(self.reading_group)), "invalid reading group")
        _need(bool(re.fullmatch(r"[0-9a-f]{32}", self.md5)), "invalid accepted MD5")
        _need(
            self.byte_size is None
            or (
                type(self.byte_size) is int
                and 1 <= self.byte_size <= ORIGINAL_MAX_BYTES
            ),
            "invalid member byte bound",
        )
        _need(
            self.zotero_version is None
            or (type(self.zotero_version) is int and self.zotero_version > 0),
            "invalid member version",
        )
        _need(
            self.expected_sha256 is None
            or bool(re.fullmatch(r"[0-9a-f]{64}", self.expected_sha256)),
            "invalid accepted SHA256",
        )
        name = self.canonical_filename
        _need(
            isinstance(name, str)
            and 0 < len(name) <= 240
            and name not in {".", ".."}
            and not any(c in name for c in "/\\\x00\r\n"),
            "unsafe canonical filename",
        )


def prepare_members(
    row: Mapping[str, Any], prior: Mapping[str, str] | None = None
) -> tuple[MemberSpec, ...]:
    """Pure normalization of a projected or freshly refreshed selection row.

    Required projection fields: item_key, attachments[{attachment_key,
    reading_group, expected_pdf_md5}], reading_groups. A live row additionally
    supplies item and the COMPLETE children envelopes. Historical versions are
    never treated as current. prior only adds SHA constraints, never retry rights.
    """
    key = row["item_key"]
    entries = row["attachments"]
    _need(
        isinstance(entries, list) and 2 <= len(entries) <= MAX_MEMBERS, "member bound"
    )
    _need(all(isinstance(e, dict) for e in entries), "invalid member selection")
    keys = [e["attachment_key"] for e in entries]
    _need(len(set(keys)) == len(keys), "duplicate attachment")
    groups = row["reading_groups"]
    _need(
        isinstance(groups, list)
        and 1 <= len(groups) <= MAX_GROUPS
        and len(set(groups)) == len(groups)
        and set(groups) == {e["reading_group"] for e in entries},
        "reading group membership drift",
    )
    current = {}
    if "item" in row or "children" in row:
        item, children = row["item"], row["children"]
        _need(item["key"] == item["data"]["key"] == key, "parent identity drift")
        _need(isinstance(children, list), "complete child envelopes required")
        _need(len({c["key"] for c in children}) == len(children), "duplicate child")
        for child in children:
            _need(child["data"].get("parentItem") == key, "foreign child")
            _need(child["key"] == child["data"]["key"], "child identity drift")
            if child["data"].get("itemType") == "attachment" and (
                child["data"].get("contentType") == "application/pdf"
            ):
                current[child["key"]] = child
        _need(
            set(current) == set(keys), "complete PDF member set differs from selection"
        )
    result = []
    prior = prior or {}
    _need(set(prior) <= set(keys), "prior SHA constraint outside membership")
    for entry in sorted(entries, key=lambda e: e["attachment_key"]):
        attachment = current.get(entry["attachment_key"])
        size, version = entry.get("expected_pdf_size"), None
        filename = entry.get("canonical_filename", entry["attachment_key"] + ".pdf")
        if attachment is not None:
            from millefeuille.domain.paper_intake import _selected_pdf_identity

            identity = _selected_pdf_identity(
                {"item": row["item"], "attachment": attachment},
                SimpleNamespace(
                    expected_pdf_md5=entry["expected_pdf_md5"],
                    expected_pdf_size=size,
                ),
            )
            _need(
                attachment["data"].get("linkMode") in {"imported_file", "imported_url"},
                "unsupported linked PDF",
            )
            _need(attachment["library"] == row["item"]["library"], "library drift")
            _need(
                attachment["version"] == attachment["data"]["version"],
                "attachment version drift",
            )
            size, version = identity["byte_size"], attachment["version"]
            filename = attachment["data"].get("filename") or filename
        result.append(
            MemberSpec(
                item_key=key,
                attachment_key=entry["attachment_key"],
                reading_group=entry["reading_group"],
                md5=entry["expected_pdf_md5"],
                byte_size=size,
                canonical_filename=filename,
                zotero_version=version,
                expected_sha256=prior.get(entry["attachment_key"])
                or entry.get("expected_pdf_sha256"),
            )
        )
    return tuple(result)


@dataclass(frozen=True)
class MultiPDFScope:
    run: Path
    store: Path
    selection: dict[str, Any]
    members: tuple[MemberSpec, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "run", n.safe_path(self.run))
        object.__setattr__(self, "store", n.safe_path(self.store))
        _need(self.run.parent.name == "runs", "native run namespace required")
        _need(
            bool(re.fullmatch(r"[0-9a-f]{32}", self.run.name)), "native run ID required"
        )
        _need(
            self.members
            == prepare_members(
                self.selection,
                {
                    m.attachment_key: m.expected_sha256
                    for m in self.members
                    if m.expected_sha256 is not None
                },
            ),
            "typed selection differs from members",
        )
        _need(
            "item" in self.selection and "children" in self.selection,
            "refresh required",
        )
        _need(
            all(m.byte_size and m.zotero_version for m in self.members),
            "fresh members required",
        )
        library = self.selection["item"]["library"]
        _need(library["type"] in {"user", "group"}, "invalid library type")
        _need(
            bool(re.fullmatch(r"[1-9][0-9]{0,14}", str(library["id"]))),
            "invalid library ID",
        )
        _need(
            self.paper.name == f"{library['type']}-{library['id']}-{self.item_key}",
            "paper namespace drift",
        )

    @property
    def paper(self) -> Path:
        return self.run.parent.parent

    @property
    def item_key(self) -> str:
        return self.selection["item_key"]

    @property
    def pack_root(self) -> Path:
        return self.paper / "source-pack"

    @property
    def pack(self) -> Path:
        return self.pack_root / "zotero" / paper_id_for_zotero_item_key(self.item_key)

    def member_path(self, member: MemberSpec) -> Path:
        _need(member in self.members, "member outside selected scope")
        return self.paper / "members" / member.attachment_key / "original.pdf"

    def ocr_root(self, member: MemberSpec) -> Path:
        _need(member in self.members, "member outside selected scope")
        return self.run / "ocr-members" / member.attachment_key

    def document(self) -> dict[str, Any]:
        return {
            "schema": SCOPE_SCHEMA,
            "run_dir": str(self.run),
            "store": str(self.store),
            "selection": self.selection,
            "selection_sha256": n.digest(self.selection),
            "members": [asdict(m) for m in self.members],
        }


def load_scope(run: Path) -> MultiPDFScope:
    value = _load(Path(run) / "multi-intake.json")
    _need(value["schema"] == SCOPE_SCHEMA, "unsupported intake schema")
    scope = MultiPDFScope(
        Path(value["run_dir"]),
        Path(value["store"]),
        value["selection"],
        tuple(MemberSpec(**m) for m in value["members"]),
    )
    _need(
        scope.run == n.safe_path(run) and scope.document() == value, "intake seal drift"
    )
    return scope


def _admit(scope: MultiPDFScope, role: str) -> None:
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.pipeline_resources import admit

    facts = require_current(scope.run, role=role)
    _need(facts["item_key"] == scope.item_key, "native owner differs")
    if (scope.run / "multi-intake.json").exists():
        _need(
            _load(scope.run / "multi-intake.json") == scope.document(),
            "live selection drift",
        )
    admit(scope.run, scope.store)


def initialize_scope(scope: MultiPDFScope) -> dict[str, Any]:
    """Bind caller-created native run/selection; does not mint or replace custody."""
    _admit(scope, "discovery")
    _save(scope.run / "multi-intake.json", scope.document())
    return scope.document()


async def acquire_member(member: MemberSpec, scope: MultiPDFScope) -> dict[str, Any]:
    """One ordinary safe GET, fresh-size/MD5 verification, immutable local source.

    Existing downloaded bytes are reused only after full content verification.
    No existing OCR attempt is adopted or erased by this function.
    """
    from millefeuille.credentials import credential_value
    from millefeuille.domain.paper_intake import _get

    _admit(scope, "discovery")
    _need(load_scope(scope.run).document() == scope.document(), "unbound intake")
    path = scope.member_path(member)
    receipt_path = scope.run / "member-downloads" / (member.attachment_key + ".json")
    if path.exists():
        _need(receipt_path.exists(), "unreconciled local source, no overwrite")
        record = _load(receipt_path)
        _need(record["member"] == asdict(member), "retained member identity drift")
        raw = _read(path, ORIGINAL_MAX_BYTES)
    else:
        _need(not receipt_path.exists(), "missing retained original, no reacquisition")
        library = scope.selection["item"]["library"]
        prefix = "users" if library["type"] == "user" else "groups"
        secret = credential_value("ZOTERO_READ_KEY", stage="discovery")
        raw = await _get(
            f"https://api.zotero.org/{prefix}/{library['id']}/items/{member.attachment_key}/file",
            secret,
            cap=ORIGINAL_MAX_BYTES,
            pdf=True,
        )
    sha256 = _verify_pdf_bytes(member, raw)
    _admit(scope, "discovery")
    _publish(path, raw)
    record = {
        "schema": MEMBER_SCHEMA,
        "member": asdict(member),
        "source": {
            "path": str(path),
            "sha256": sha256,
            "md5": member.md5,
            "byte_size": len(raw),
        },
        "selection_sha256": n.digest(scope.selection),
        "verification": "fresh-zotero-size-and-md5-and-local-sha256",
    }
    _save(receipt_path, record)
    return record


def _verify_pdf_bytes(member: MemberSpec, raw: bytes) -> str:
    sha256 = n.sha(raw)
    _need(
        raw.startswith(b"%PDF-")
        and len(raw) == member.byte_size
        and hashlib.md5(raw, usedforsecurity=False).hexdigest() == member.md5
        and (member.expected_sha256 is None or sha256 == member.expected_sha256),
        "source byte identity drift",
    )
    return sha256


def verify_member_ocr(
    member: MemberSpec, base: Path, source: Mapping[str, Any]
) -> dict[str, Any]:
    """Pure authentic single/chunk OCR readback, including each paid effect/cleanup."""
    from millefeuille.domain.pdf_chunks import verify_chunked

    base = n.safe_path(base)
    paths = {
        name: base / name
        for name in (
            "reservation.json",
            "evidence.json",
            "provider-response.json",
            "fulltext.md",
            "cleanup.json",
        )
    }
    journal, evidence, response, cleanup = (
        _load(paths[name])
        for name in (
            "reservation.json",
            "evidence.json",
            "provider-response.json",
            "cleanup.json",
        )
    )
    raw, fulltext = _read(paths["provider-response.json"]), _read(paths["fulltext.md"])
    _need(
        all(evidence.get(k) == v for k, v in journal.items()), "OCR reservation drift"
    )
    _need(
        evidence["schema_version"] == "millefeuille-direct-ocr/v1"
        and evidence["provider"] == "mistral"
        and evidence["requested_model"] == "mistral-ocr-latest"
        and evidence["returned_model"] == response["model"]
        and bool(re.fullmatch(r"mistral-ocr-[A-Za-z0-9.-]+", response["model"]))
        and evidence["source_sha256"] == source["sha256"]
        and evidence["input_bytes"] == source["byte_size"] == member.byte_size
        and source["md5"] == member.md5
        and evidence["raw_response_sha256"] == n.sha(raw)
        and evidence["fulltext_sha256"] == n.sha(fulltext)
        and evidence["cleanup"] == cleanup["status"] == "deleted"
        and evidence["original_pdf_path"] == str(base / "original.pdf"),
        "OCR source/model/cleanup drift",
    )
    pages = response["pages"]
    _need(isinstance(pages, list) and pages, "missing OCR pages")
    _need(
        evidence["page_count"] == len(pages) == journal["input_page_count"]
        and evidence["pages"] == pages
        and all(
            type(p["index"]) is int
            and p["index"] == i
            and isinstance(p["markdown"], str)
            for i, p in enumerate(pages)
        ),
        "OCR page membership drift",
    )
    expected = "\n\n".join(
        f"<!-- page {i + 1} -->\n{p['markdown']}" for i, p in enumerate(pages)
    ).encode()
    _need(fulltext == expected, "OCR fulltext differs from raw pages")
    plan = verify_chunked(base, evidence, response)
    effects = []
    units = (
        [(None, base)]
        if plan is None
        else [
            (chunk, base / "chunks" / f"{chunk['index']:04d}" / "direct-mistral")
            for chunk in plan["chunks"]
        ]
    )
    for chunk, unit in units:
        upload, deletion = _load(unit / "upload.json"), _load(unit / "cleanup.json")
        _need(
            isinstance(upload.get("file_id"), str)
            and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", upload["file_id"]))
            and upload["file_id"] == deletion["file_id"]
            and deletion["status"] == "deleted",
            "member upload/cleanup identity mismatch",
        )
        refs = {
            name: _pin(unit / name)
            for name in (
                "reservation.json",
                "upload-started.json",
                "upload.json",
                "ocr-started.json",
                "provider-response.json",
                "cleanup.json",
                "evidence.json",
                "fulltext.md",
            )
        }
        effects.append(
            {
                "effect_identity": n.digest(
                    {
                        "attachment_key": member.attachment_key,
                        "source_sha256": source["sha256"],
                        "chunk": chunk,
                        "reservation": refs["reservation.json"],
                    }
                ),
                "chunk_index": 0 if chunk is None else chunk["index"],
                "page_offset": 0 if chunk is None else chunk["page_offset"],
                "page_count": len(pages) if chunk is None else chunk["page_count"],
                "provider_file_id": upload["file_id"],
                "cleanup": "deleted",
                "files": refs,
            }
        )
    return {
        "schema": "millefeuille-mistral-ocr-member/v1",
        "attachment_key": member.attachment_key,
        "reading_group": member.reading_group,
        "source": dict(source),
        "requested_model": "mistral-ocr-latest",
        "returned_model": response["model"],
        "page_count": len(pages),
        "files": {name: _pin(path) for name, path in paths.items()},
        "effects": effects,
    }


def extract_member(
    member: MemberSpec, scope: MultiPDFScope, *, max_ocr_requests: int = 64
) -> dict[str, Any]:
    """Use existing Mistral/chunk transport, no retry, no second upload namespace."""
    from millefeuille.clients.direct_mistral import extract_pdf
    from millefeuille.domain.deferred_execution import publishing

    _admit(scope, "ocr")
    _need(
        type(max_ocr_requests) is int and 1 <= max_ocr_requests <= 64,
        "remaining native OCR request budget",
    )
    path = scope.member_path(member)
    source = _load(scope.run / "member-downloads" / (member.attachment_key + ".json"))
    _need(source["member"] == asdict(member), "download selection differs")
    _need(
        _verify_pdf_bytes(member, _read(path, ORIGINAL_MAX_BYTES))
        == source["source"]["sha256"],
        "download drift",
    )
    root = scope.ocr_root(member)
    base = root / "direct-mistral"
    if base.exists():
        # Read-only authenticated complete reuse. Partial/UNKNOWN stays held;
        # a missing member never authorizes replay of any other member.
        return verify_member_ocr(member, base, source["source"])
    _mkdir(root.parent)
    with publishing(root):
        extract_pdf(
            path,
            root,
            model="mistral-ocr-latest",
            admission=lambda: _admit(scope, "ocr"),
            max_ocr_requests=max_ocr_requests,
        )
    return verify_member_ocr(member, base, source["source"])


def join_ocr_members(
    scope: MultiPDFScope, receipts: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Materialize a truthful whole-pack OCR join only after every member settles."""
    from millefeuille.domain.deferred_execution import publishing

    _admit(scope, "ocr")
    actual = _verify_receipts(scope, receipts)
    records = [
        RecoveredPdfEvidence(
            item_key=scope.item_key,
            attachment_key=m.attachment_key,
            canonical_filename=m.canonical_filename,
            recovered_pdf_path=scope.member_path(m),
            expected_sha256=r["source"]["sha256"],
            item_title=scope.selection["item"]["data"].get("title"),
            file_size_bytes=m.byte_size,
            zotero_version=m.zotero_version,
            verification_strength="fresh-zotero-md5-size-and-local-sha256",
            recovery={
                "origin": "native-full-member-intake",
                "selection_sha256": n.digest(scope.selection),
            },
        )
        for m, r in zip(scope.members, actual, strict=True)
    ]
    # The pre-existing writer is confined to the owned new pack. It copies
    # originals individually; subsequent retention includes ALL of these copies.
    _mkdir(scope.pack.parent)
    was_new = not scope.pack.exists()
    from contextlib import nullcontext

    with publishing(scope.pack) if was_new else nullcontext():
        pack = write_source_pack_from_recovered_pdfs(
            evidence_records=records,
            source_pack_root=scope.pack_root,
        )
        if was_new:
            from millefeuille.domain.final_durability import sync

            scope.pack.chmod(0o700)
            for path in scope.pack.rglob("*"):
                path = n.safe_path(path)
                if path.is_file():
                    path.chmod(0o600)
                    sync(path)
                elif path.is_dir():
                    path.chmod(0o700)
            for path in sorted(scope.pack.rglob("*"), reverse=True):
                if path.is_dir():
                    sync(path)
            sync(scope.pack)
            sync(scope.pack.parent)
    source_scope = MultiSourceScope(
        aggregate_source_hash(r["source"]["sha256"] for r in actual),
        tuple(
            SourceScopeMember(
                m.attachment_key,
                m.canonical_filename,
                r["source"]["sha256"],
                source_ref_for_attachment_key(m.attachment_key),
                m.zotero_version,
            )
            for m, r in zip(scope.members, actual, strict=True)
        ),
    )
    _need(pack.source_hash == source_scope.source_hash, "source-pack aggregate drift")
    evidence, text, readings = _compose(scope, actual, source_scope)
    _publish(scope.run / "multi-ocr" / "fulltext.md", text)
    for group, raw in readings.items():
        _publish(scope.run / "multi-ocr" / "readings" / (group + ".md"), raw)
    _save(scope.run / "multi-ocr" / "evidence.json", evidence)
    verify_ocr_join(scope)
    return evidence


def _verify_receipts(
    scope: MultiPDFScope, receipts: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    _need(len(receipts) == len(scope.members), "all OCR members required")
    indexed = {r["attachment_key"]: r for r in receipts}
    _need(
        len(indexed) == len(receipts)
        and set(indexed) == {m.attachment_key for m in scope.members},
        "OCR member set drift",
    )
    result = []
    for member in scope.members:
        download = _load(
            scope.run / "member-downloads" / (member.attachment_key + ".json")
        )
        _need(download["member"] == asdict(member), "download member drift")
        _need(
            download["schema"] == MEMBER_SCHEMA
            and download["selection_sha256"] == n.digest(scope.selection)
            and download["source"]["path"] == str(scope.member_path(member))
            and download["source"]["md5"] == member.md5
            and download["source"]["byte_size"] == member.byte_size,
            "download source binding drift",
        )
        verify_source(
            scope,
            scope.member_path(member),
            sha256=download["source"]["sha256"],
            byte_size=download["source"]["byte_size"],
        )
        actual = verify_member_ocr(
            member, scope.ocr_root(member) / "direct-mistral", download["source"]
        )
        _need(actual == indexed[member.attachment_key], "OCR receipt drift")
        result.append(actual)
    return result


def _compose(
    scope: MultiPDFScope,
    receipts: Sequence[Mapping[str, Any]],
    source_scope: MultiSourceScope,
):
    page_map, spans, texts, readings = [], [], [], {}
    global_page = 0
    joined_size = 0
    for member, receipt in zip(scope.members, receipts, strict=True):
        payload = n.parse(_checked(receipt["files"]["provider-response.json"]))
        for local_page, page in enumerate(payload["pages"], 1):
            global_page += 1
            body = page["markdown"]
            locator = (
                f"reading-group:{member.reading_group}/"
                f"attachment:{member.attachment_key}/p.{local_page}"
            )
            heading = f"\n## Page {global_page}\n\n<!-- {locator} -->\n\n"
            text = heading + body + "\n"
            joined_size += len(text.encode())
            _need(
                joined_size <= MAX_JOINED_BYTES,
                "source exceeds native scientific fulltext bound",
            )
            texts.append(text)
            readings.setdefault(member.reading_group, []).append(text)
            lines = body.splitlines()
            member_spans = [
                {
                    "locator": f"{locator}:L{i + 1}-L{min(i + 40, len(lines))}",
                    "text": "\n".join(lines[i : i + 40]),
                }
                for i in range(0, len(lines), 40)
            ]
            spans.extend(member_spans)
            page_map.append(
                {
                    "global_page": global_page,
                    "local_page": local_page,
                    "attachment_key": member.attachment_key,
                    "reading_group": member.reading_group,
                    "source_sha256": receipt["source"]["sha256"],
                    "locator": locator,
                    "text_sha256": n.sha(body.encode()),
                    "character_count": len(body),
                    "spans": member_spans,
                }
            )
    joined = "".join(texts).encode()
    reading_bytes = {
        g: "".join(parts).encode() for g, parts in sorted(readings.items())
    }
    _need(
        len(joined) <= MAX_JOINED_BYTES,
        "source exceeds native scientific fulltext bound",
    )
    evidence = {
        "schema": OCR_SCHEMA,
        "run_dir": str(scope.run),
        "item_key": scope.item_key,
        "selection_sha256": n.digest(scope.selection),
        "source_hash": source_scope.source_hash,
        "source_scope": asdict(source_scope),
        "source_manifest": _pin(scope.pack / "manifest.json"),
        "requested_model": "mistral-ocr-latest",
        "extraction_kind": "mistral-ocr-multi",
        "members": list(receipts),
        "page_count": global_page,
        "page_map": page_map,
        "source_spans": spans,
        "fulltext_sha256": n.sha(joined),
        "reading_groups": [
            {
                "reading_group": g,
                "attachment_keys": [
                    m.attachment_key for m in scope.members if m.reading_group == g
                ],
                "fulltext_path": str(
                    scope.run / "multi-ocr" / "readings" / (g + ".md")
                ),
                "fulltext_sha256": n.sha(raw),
                "byte_size": len(raw),
            }
            for g, raw in reading_bytes.items()
        ],
        "scientific_acceptance": "not-claimed",
        "automatic_retry": False,
    }
    # dataclasses.asdict retains tuples; JSON's arrays are the wire contract.
    evidence = n.parse(n.canonical(evidence))
    return evidence, joined, reading_bytes


def verify_ocr_join(scope: MultiPDFScope) -> dict[str, Any]:
    """Provider-free exact recomposition, no writes and no implicit adoption."""
    stored = _load(scope.run / "multi-ocr" / "evidence.json")
    actual = _verify_receipts(scope, stored["members"])
    source_scope = MultiSourceScope.from_dict(stored["source_scope"])
    _checked(stored["source_manifest"])
    manifest = _load(scope.pack / "manifest.json")
    _need(
        manifest["source_hash"] == source_scope.source_hash,
        "pack manifest source drift",
    )
    _need(
        manifest["identity"]["zotero_item_key"] == scope.item_key, "pack parent drift"
    )
    _need(len(manifest["sources"]) == len(scope.members), "pack member count drift")
    expected_refs = {s.attachment_key: s for s in source_scope.sources}
    for source in manifest["sources"]:
        key = source["identity"]["zotero_attachment_key"]
        _need(key in expected_refs, "pack contains foreign member")
        member = expected_refs.pop(key)
        _need(
            source["ref"] == member.source_ref and source["sha256"] == member.sha256,
            "pack member hash/ref drift",
        )
        verify_source(
            scope,
            scope.pack / member.source_ref,
            sha256=member.sha256,
            byte_size=source["byte_size"],
        )
    _need(not expected_refs, "pack member missing")
    expected, fulltext, readings = _compose(scope, actual, source_scope)
    _need(stored == expected, "OCR multi evidence drift")
    _need(
        _read(scope.run / "multi-ocr" / "fulltext.md", MAX_JOINED_BYTES) == fulltext,
        "joined text drift",
    )
    for group, raw in readings.items():
        _need(
            _read(
                scope.run / "multi-ocr" / "readings" / (group + ".md"), MAX_JOINED_BYTES
            )
            == raw,
            "reading text drift",
        )
    return stored


def normalized_selection(row: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the scope author's genuine complete row without dropping children."""
    from millefeuille.domain.full_scope_selection import bindings_for_row

    library = str(row["library_id"])
    checked = bindings_for_row(row, library)
    _need(checked["source_kind"] == "multi", "multi row required")
    selected = row["selected"]
    children = n.parse(selected["children_raw_utf8"].encode())
    return {
        "item_key": row["item_key"],
        "attachments": [dict(m) for m in row["members"]],
        "reading_groups": sorted(g["reading_id"] for g in row["reading_groups"]),
        "item": selected["item"],
        "children": children,
        "selected_proof": selected,
        "row_sha256": n.digest(row),
    }


def physical_sources(scope: MultiPDFScope) -> tuple[dict[str, Any], ...]:
    """Deterministic original census, reconstructible without opening retired PDFs."""
    result = []
    for member in scope.members:
        download = _load(
            scope.run / "member-downloads" / (member.attachment_key + ".json")
        )
        _need(download["member"] == asdict(member), "source descriptor selection drift")
        source = download["source"]
        for kind, path in (
            ("downloaded-original", scope.member_path(member)),
            (
                "source-pack-member",
                scope.pack / source_ref_for_attachment_key(member.attachment_key),
            ),
            (
                "ocr-original-copy",
                scope.ocr_root(member) / "direct-mistral" / "original.pdf",
            ),
        ):
            result.append(
                {
                    "attachment_key": member.attachment_key,
                    "reading_group": member.reading_group,
                    "kind": kind,
                    "path": str(path),
                    "sha256": source["sha256"],
                    "byte_size": source["byte_size"],
                    "original_md5": member.md5,
                    "original_sha256": source["sha256"],
                }
            )
    return tuple(result)


def verify_source(
    scope: MultiPDFScope, path: Path, *, sha256: str, byte_size: int
) -> None:
    """Only the fixed genuine native PREUNLINK successor can explain absence."""
    path = n.safe_path(path)
    if path.exists():
        raw = _read(path, ORIGINAL_MAX_BYTES)
        _need(n.sha(raw) == sha256 and len(raw) == byte_size, "physical source drift")
        return
    from millefeuille.domain.parallel_stage_receipts import (
        verify_native_epoch_retired_source,
    )

    binding = verify_native_epoch_retired_source(str(scope.run))
    _need(
        binding.get("source_kind") == "multi", "not an authenticated multi retirement"
    )
    descriptors = {d["path"]: d for d in binding["source_descriptors"]}
    _need(str(path) in descriptors, "missing source outside retirement census")
    _need(
        descriptors[str(path)]["sha256"] == sha256
        and descriptors[str(path)]["byte_size"] == byte_size,
        "retired source descriptor drift",
    )
    _need(not path.is_symlink(), "retired source symlink")


def validate_manifest(run: Path, *, require_pdf: bool = True):
    """Typed manifest/selection lineage; absence always needs genuine retirement."""
    scope = load_scope(run)
    manifest = _load(scope.paper / "manifest.json")
    reservation = _load(scope.paper / "reservation.json")
    selected = _load(scope.run / "00-selected.json")
    _need(
        manifest["schema_version"] == "millefeuille-native-multi-source-pack/v1",
        "multi manifest schema",
    )
    _need(
        reservation["schema"] == "millefeuille-native-multi-pdf-reservation/v1",
        "multi reservation schema",
    )
    _need(
        all(manifest[k] == v for k, v in reservation.items()), "multi reservation drift"
    )
    _need(
        reservation == _load(scope.run / "01-download-started.json"),
        "multi start drift",
    )
    _need(
        reservation["run_id"] == scope.run.name
        and reservation["item_key"] == scope.item_key,
        "multi run drift",
    )
    _need(
        selected == scope.selection["selected_proof"],
        "complete selected transcript drift",
    )
    from millefeuille.domain.full_scope_selection import multi_source_row

    rebuilt = multi_source_row(
        scope.selection["item"],
        scope.selection["children"],
        reservation["members"],
        reservation["reading_groups"],
        library_id=reservation["library_id"],
        selected=selected,
    )
    _need(
        normalized_selection(rebuilt) == scope.selection,
        "raw complete multi transcript drift",
    )
    _need(
        n.digest(rebuilt) == reservation["row_sha256"] == scope.selection["row_sha256"],
        "accepted multi row drift",
    )
    _need(
        reservation["selection_sha256"] == n.digest(scope.selection),
        "accepted selection commitment drift",
    )
    _need(
        manifest["source"]["kind"] == "multi-pdf"
        and manifest["source"]["ref"]
        == str(scope.pack.relative_to(scope.paper) / "manifest.json"),
        "multi source map ref drift",
    )
    _need(
        manifest["provenance"]
        == {
            "intake_method": "live-zotero-api-multi-pdf",
            "selection_ref": f"runs/{scope.run.name}/00-selected.json",
        }
        and manifest["verification"] == "per-member-fresh-md5-size-and-sha256",
        "multi provenance drift",
    )
    _need(
        manifest["source"]["members"]
        == [
            asdict(m)
            | {
                "sha256": _load(
                    scope.run / "member-downloads" / (m.attachment_key + ".json")
                )["source"]["sha256"]
            }
            for m in scope.members
        ],
        "manifest member set drift",
    )
    _need(
        manifest["source"]["sha256"]
        == aggregate_source_hash(m["sha256"] for m in manifest["source"]["members"]),
        "multi source aggregate drift",
    )
    _need(
        manifest["source"]["byte_size"] == sum(m.byte_size for m in scope.members),
        "aggregate byte size drift",
    )
    for member in scope.members:
        source = _load(
            scope.run / "member-downloads" / (member.attachment_key + ".json")
        )["source"]
        # require_pdf=False is a reader policy, not authority to ignore absence.
        verify_source(
            scope,
            scope.member_path(member),
            sha256=source["sha256"],
            byte_size=source["byte_size"],
        )
    return (
        manifest,
        selected,
        {
            "manifest_sha256": n.sha(_read(scope.paper / "manifest.json")),
            "original_run_id": scope.run.name,
            "run_id": scope.run.name,
            "source_kind": "multi",
            "selection_sha256": n.digest(scope.selection),
        },
    )


def execute_native_intake(row, args):
    """Existing C4 worker body; no executor, alternate coordinator or launcher."""
    import asyncio
    import uuid

    from millefeuille.domain.deferred_execution import publishing
    from millefeuille.domain.deferred_final import seal
    from millefeuille.domain.final_durability import sync
    from millefeuille.domain.multi_pdf_science import analyze_scope, seal_multi_science
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.pipeline_guards import stage

    selection = normalized_selection(row)
    key, library = row["item_key"], str(row["library_id"])
    paper = n.safe_path(args.output_dir) / ("user-" + library + "-" + key)
    facts = require_current(paper, role="discovery")
    _need(
        facts["stage"] == "intake" and facts["run"] is None,
        "existing native intake required",
    )
    _need(
        not paper.exists(),
        "existing multi paper needs exact native continuation, no replay",
    )
    run_id = uuid.uuid4().hex
    run = paper / "runs" / run_id
    reservation = {
        "schema": "millefeuille-native-multi-pdf-reservation/v1",
        "source_kind": "multi",
        "run_id": run_id,
        "library_type": "user",
        "library_id": library,
        "item_key": key,
        "item_version": selection["item"]["version"],
        "selection_sha256": n.digest(selection),
        "row_sha256": n.digest(row),
        "members": row["members"],
        "reading_groups": row["reading_groups"],
        "max_items": 1,
        "zotero_writeback": "none",
    }
    # Preserve the existing finite initial-paper transaction exactly: only the
    # reservation, selected and download-started are produced before its exit.
    with publishing(paper):
        paper.mkdir(mode=0o700)
        (paper / "runs").mkdir(mode=0o700)
        run.mkdir(mode=0o700)
        for path, value in (
            (paper / "reservation.json", reservation),
            (run / "00-selected.json", row["selected"]),
            (run / "01-download-started.json", reservation),
        ):
            _save(path, value)
        sync(paper / "runs")
        sync(paper)
    scope = MultiPDFScope(
        run, n.safe_path(args.taxonomy_store), selection, prepare_members(selection)
    )
    initialize_scope(scope)
    for member in scope.members:
        asyncio.run(acquire_member(member, scope))
    _save(
        run / "01-download-verified.json",
        {
            "binding": reservation,
            "members": [
                _load(run / "member-downloads" / (m.attachment_key + ".json"))
                for m in scope.members
            ],
        },
    )
    source = {
        "kind": "multi-pdf",
        "ref": str(scope.pack.relative_to(paper) / "manifest.json"),
        "members": [
            asdict(m)
            | {
                "sha256": _load(
                    run / "member-downloads" / (m.attachment_key + ".json")
                )["source"]["sha256"]
            }
            for m in scope.members
        ],
        "sha256": aggregate_source_hash(
            _load(run / "member-downloads" / (m.attachment_key + ".json"))["source"][
                "sha256"
            ]
            for m in scope.members
        ),
        "byte_size": sum(m.byte_size for m in scope.members),
    }
    _save(
        paper / "manifest.json",
        {
            "schema_version": "millefeuille-native-multi-source-pack/v1",
            **reservation,
            "source": source,
            "provenance": {
                "intake_method": "live-zotero-api-multi-pdf",
                "selection_ref": f"runs/{run_id}/00-selected.json",
            },
            "verification": "per-member-fresh-md5-size-and-sha256",
        },
    )
    _save(
        run / "02-ocr-started.json",
        {"binding": reservation, "source": source, "model": "mistral-ocr-latest"},
    )
    receipts = []
    remaining = getattr(args, "max_ocr_requests", 64)
    _need(type(remaining) is int and 1 <= remaining <= 64, "native item OCR budget")
    with stage(run, "ocr"):
        for member in scope.members:
            _need(
                remaining > 0,
                "native item OCR request budget exhausted; completed members retained",
            )
            receipt = extract_member(member, scope, max_ocr_requests=remaining)
            remaining -= len(receipt["effects"])
            _need(remaining >= 0, "native OCR request budget drift")
            receipts.append(receipt)
        ocr = join_ocr_members(scope, receipts)
    _save(
        run / "03-ocr-completed.json",
        {
            "schema": OCR_SCHEMA,
            "source_hash": ocr["source_hash"],
            "evidence": _pin(run / "multi-ocr" / "evidence.json"),
            "members": ocr["members"],
        },
    )
    _save(
        run / "04-analysis-started.json",
        {"binding": reservation, "model": "openai/gpt-6-astra", "reasoning": "xhigh"},
    )
    with stage(run, "science"):
        science = analyze_scope(scope)
    _save(
        run / "05-analysis-completed.json",
        {
            "schema": "millefeuille-native-multi-analysis-completed/v1",
            "scientific": _pin(run / "analysis" / "multi-scientific.json"),
            "scientific_sha256": n.digest(science),
        },
    )
    seal_multi_science(run)
    result = seal(run)
    return {
        "item_key": key,
        "run_dir": str(run),
        "status": "science-ready-not-final",
        "science_receipt": {
            "path": str(run / "05-science-ready-not-final.json"),
            "sha256": n.sha(_read(run / "05-science-ready-not-final.json")),
        },
        "source_kind": "multi",
        "source_sha256": result["binding"].get("source_sha256", source["sha256"]),
    }
