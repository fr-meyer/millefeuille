"""Explicit, data-only campaign selection. No execution or recovery grants.

An explicit campaign is NOT an expansion of a historical tag invocation. Genuine
complete child transcripts are mandatory for qualified rows. Historical metadata
can describe multi-source membership, never manufacture a complete transcript.
"""

from __future__ import annotations

import copy
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import stat

INPUT_SCHEMA = "millefeuille-explicit-scope-input/v1"
SCOPE_SCHEMA = "millefeuille-explicit-scope/v1"
SNAPSHOT_SCHEMA = "millefeuille-explicit-selection/v1"


class ScopeError(ValueError):
    """Invalid or changed explicit-scope evidence."""


def require(condition, message):
    if not condition:
        raise ScopeError(message)


def wire(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def digest(value):
    return hashlib.sha256(wire(value)).hexdigest()


def seal(value, field):
    return {**value, field: digest(value)}


def checked(value, field):
    require(type(value) is dict and field in value, "Missing commitment")
    require(
        value[field] == digest({k: v for k, v in value.items() if k != field}),
        "Changed commitment",
    )
    return value


def read_evidence(path, *, maximum=16 * 1024**2):
    """Bounded regular-file read, no symlink traversal or access-time mutation."""
    p = Path(path)
    require(p.is_absolute(), "Absolute evidence path required")
    current = Path(p.anchor)
    for part in p.parts[1:]:
        current /= part
        require(not current.is_symlink(), "Evidence symlink forbidden")
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME)
    try:
        before = os.fstat(fd)
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_nlink == 1
            and before.st_uid == os.getuid()
            and before.st_size <= maximum,
            "Unowned, linked, oversized or nonregular evidence",
        )
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(maximum + 1)
        fields = (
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

        def identity(info):
            return tuple(getattr(info, k) for k in fields)

        require(
            len(raw) <= maximum
            and identity(before)
            == identity(os.fstat(fd))
            == identity(p.stat(follow_symlinks=False)),
            "Evidence changed during read",
        )
    finally:
        os.close(fd)
    return raw


def reference(path):
    p = str(Path(path).absolute())
    raw = read_evidence(p)
    return {"path": p, "sha256": hashlib.sha256(raw).hexdigest()}


def read_reference(ref):
    require(type(ref) is dict and set(ref) >= {"path", "sha256"}, "Reference required")
    require(re.fullmatch(r"[0-9a-f]{64}", ref["sha256"]) is not None, "SHA256 required")
    raw = read_evidence(ref["path"])
    require(
        hashlib.sha256(raw).hexdigest() == ref["sha256"], "Referenced bytes changed"
    )
    return json.loads(raw)


def _key(value):
    require(
        type(value) is str and re.fullmatch(r"[A-Z0-9]{8}", value), "Invalid Zotero key"
    )
    return value


def _validate_input(value):
    require(value.get("schema") == INPUT_SCHEMA, "Unsupported explicit input")
    require(
        value.get("library_type") == "user"
        and re.fullmatch(r"[1-9][0-9]{0,14}", value.get("library_id", "")),
        "Explicit user library required",
    )
    parents = value.get("parents")
    require(
        type(parents) is list and 1 <= len(parents) <= 10000,
        "Finite parent scope required",
    )
    require(
        type(value.get("max_revision_rounds", 1)) is int
        and 0 <= value.get("max_revision_rounds", 1) <= 1,
        "Revision bound exceeded",
    )
    seen, relations, group_members = set(), set(), {}
    for row in parents:
        key = _key(row["item_key"])
        require(key not in seen, "Duplicate explicit parent")
        seen.add(key)
        members = row.get("attachments")
        require(
            type(members) is list and 1 <= len(members) <= 1000,
            "Attachment membership required",
        )
        for member in members:
            attachment = _key(member["attachment_key"])
            require(attachment not in relations, "Attachment assigned more than once")
            relations.add(attachment)
            require(
                re.fullmatch(r"[0-9a-f]{32}", member.get("expected_pdf_md5", "")),
                "Accepted source MD5 required",
            )
            group = member.get("reading_group")
            require(
                type(group) is str and group in row["reading_groups"],
                "Unbound reading group",
            )
            group_members.setdefault((key, group), set()).add(attachment)
        require(
            len(row["reading_groups"]) == len(set(row["reading_groups"]))
            and set(row["reading_groups"]) == {g for k, g in group_members if k == key},
            "Reading group without sources",
        )
    groups = value.get("reading_groups")
    require(
        type(groups) is list and len(groups) == len(group_members),
        "Exact reading groups required",
    )
    seen_groups = set()
    for group in groups:
        pair = (group["parent_key"], group["reading_id"])
        require(
            pair not in seen_groups
            and pair in group_members
            and set(group["attachment_keys"]) == group_members[pair],
            "Reading-group mapping drift",
        )
        seen_groups.add(pair)
    for field in ("preserve_no_replay_item_keys", "preserve_science_item_keys"):
        require(
            set(value.get(field, ())) <= seen, "Prior policy outside explicit scope"
        )
    sources = value.get("known_partial_sources", {})
    require(
        type(sources) is dict and set(sources) <= seen, "Known partial outside scope"
    )
    for key, source in sources.items():
        require(
            type(source) is dict and set(source) == {"path", "sha256", "md5", "bytes"},
            "Exact known original source reference required",
        )
        require(
            Path(source["path"]).is_absolute()
            and ".." not in Path(source["path"]).parts,
            "Absolute known original path required",
        )
        require(
            re.fullmatch("[0-9a-f]{64}", source["sha256"]) is not None,
            "Known original hash required",
        )
        row = next(r for r in parents if r["item_key"] == key)
        require(
            len(row["attachments"]) == 1
            and source["md5"] == row["attachments"][0]["expected_pdf_md5"],
            "Known original attachment identity changed",
        )
        require(
            type(source["bytes"]) is int and 0 < source["bytes"] <= 16 * 1024**2,
            "Known original exceeds isolated source boundary",
        )
    counts = value.get("scope_counts")
    if counts is not None:
        require(
            counts
            == {
                "parents": len(parents),
                "reading_groups": len(groups),
                "attachments": len(relations),
            },
            "Explicit counts mismatch",
        )


def load_scope_manifest(path):
    """Return a committed generic scope; dataset claims grant no acceptance."""
    ref = reference(path)
    value = read_reference(ref)
    _validate_input(value)
    return seal(
        {"schema": SCOPE_SCHEMA, "input": value, "input_ref": ref}, "scope_sha256"
    )


def _scope(scope):
    checked(scope, "scope_sha256")
    require(scope["schema"] == SCOPE_SCHEMA, "Explicit scope required")
    _validate_input(scope["input"])
    require(read_reference(scope["input_ref"]) == scope["input"], "Input changed")
    return scope["input"]


def _records(parent, children, library_id):
    from millefeuille.domain.tag_selection import validate_record

    validate_record(parent, library_id)
    require(
        parent["data"].get("itemType") not in ("note", "attachment")
        and not parent["data"].get("parentItem"),
        "Top-level paper required",
    )
    seen = set()
    for child in children:
        validate_record(child, library_id)
        require(
            child["key"] not in seen
            and child["data"].get("parentItem") == parent["key"],
            "Child identity mismatch",
        )
        seen.add(child["key"])


def _proof(parent, children, selected, library_id):
    from millefeuille.domain.tag_selection import children_records

    require(
        type(selected) is dict and selected["item"] == parent, "Parent proof missing"
    )
    raw = selected["discovery_raw_utf8"].encode()
    require(
        hashlib.sha256(raw).hexdigest() == selected["discovery_sha256"]
        and json.loads(raw) == parent,
        "Parent raw proof drift",
    )
    require(children_records(selected) == children, "Incomplete genuine children")
    require(json.loads(selected["children_raw_utf8"]) == children, "Child proof drift")


def explicit_single_bindings(selected, *, library_id):
    """Exact singleton identity, without claiming selection came from a tag."""
    from types import SimpleNamespace

    from millefeuille.domain.paper_intake import _selected_pdf_identity
    from millefeuille.domain.tag_selection import validate_record

    parent, attachment = selected["item"], selected["attachment"]
    children = json.loads(selected["children_raw_utf8"])
    _records(parent, children, library_id)
    _proof(parent, children, selected, library_id)
    validate_record(attachment, library_id)
    data = attachment["data"]
    require(
        data.get("itemType") == "attachment"
        and data.get("contentType") == "application/pdf"
        and data.get("linkMode") in ("imported_file", "imported_url"),
        "Stored PDF attachment required",
    )
    pdfs = [
        c
        for c in children
        if c["data"].get("itemType") == "attachment"
        and c["data"].get("contentType") == "application/pdf"
    ]
    require(
        len(pdfs) == 1
        and pdfs[0]["key"] == attachment["key"]
        and pdfs[0]["data"] == data,
        "Ambiguous explicit singleton PDF selection",
    )
    pdf = _selected_pdf_identity(selected, SimpleNamespace())
    return {
        "selection_mode": "explicit-scope",
        "source_kind": "single",
        "item_key": parent["key"],
        "attachment_key": attachment["key"],
        "expected_attachment_key": attachment["key"],
        "expected_item_version": parent["version"],
        "expected_attachment_version": attachment["version"],
        "expected_pdf_size": pdf["byte_size"],
        "expected_pdf_md5": pdf["md5"],
        "expected_source_sha256": None,
        "library_type": "user",
        "max_items": 1,
    }


def ordinary_single_row(
    parent, children, attachment, *, library_id, selected, tag=None
):
    """Compatibility constructor for a tag-free typed explicit singleton row."""
    require(tag is None, "Explicit selection cannot supply an input tag")
    _records(parent, children, library_id)
    _proof(parent, children, selected, library_id)
    frozen = {
        **copy.deepcopy(selected),
        "attachment": copy.deepcopy(attachment),
        "selection_mode": "explicit-scope",
        "source_kind": "single",
    }
    binding = explicit_single_bindings(frozen, library_id=library_id)
    identity = {
        k: binding[k]
        for k in (
            "attachment_key",
            "expected_attachment_key",
            "expected_item_version",
            "expected_attachment_version",
            "expected_pdf_size",
            "expected_pdf_md5",
        )
    }
    return {**binding, "kind": "single-pdf", "identity": identity, "selected": frozen}


def multi_source_row(parent, children, members, groups, *, library_id, selected=None):
    """Typed multi membership, with historical-only rows explicitly unqualified."""
    _records(parent, children, library_id)
    pdfs = {
        c["key"]: c
        for c in children
        if c["data"].get("itemType") == "attachment"
        and c["data"].get("contentType") == "application/pdf"
    }
    require(
        len(members) > 1 and set(pdfs) == {m["attachment_key"] for m in members},
        "Full multi-PDF membership drift; never filter genuine children",
    )
    if selected is not None:
        _proof(parent, children, selected, library_id)
    identities = []
    for member in members:
        child = pdfs[member["attachment_key"]]
        data = child["data"]
        require(
            data.get("linkMode") in ("imported_file", "imported_url")
            and data.get("md5") == member["expected_pdf_md5"],
            "Multi source identity drift",
        )
        enclosure = child.get("links", {}).get("enclosure", {})
        pdf_identity = {"byte_size": enclosure.get("length"), "md5": data["md5"]}
        if selected is not None:
            # Use the existing exact PDF metadata checks without pretending that
            # the complete parent has only one PDF.
            from types import SimpleNamespace

            from millefeuille.domain.paper_intake import _selected_pdf_identity

            pdf_identity = _selected_pdf_identity(
                {"item": parent, "attachment": child}, SimpleNamespace()
            )
        identities.append(
            {
                "attachment_key": child["key"],
                "expected_item_version": parent["version"],
                "expected_attachment_version": child["version"],
                "expected_pdf_md5": data["md5"],
                "expected_pdf_size": pdf_identity["byte_size"],
                "reading_group": member["reading_group"],
            }
        )
    expected = {(m["reading_group"], m["attachment_key"]) for m in members}
    observed = {(g["reading_id"], a) for g in groups for a in g["attachment_keys"]}
    require(
        expected == observed and all(g["parent_key"] == parent["key"] for g in groups),
        "Multi reading-group drift",
    )
    return {
        "selection_mode": "explicit-scope",
        "source_kind": "multi",
        "kind": "multi-pdf",
        "item_key": parent["key"],
        "library_type": "user",
        "library_id": library_id,
        "members": identities,
        "reading_groups": copy.deepcopy(groups),
        "selected": copy.deepcopy(selected),
        "parent": copy.deepcopy(parent),
        "children": copy.deepcopy(children),
        "qualification": "complete-transcript"
        if selected is not None
        else "historical-needs-refresh",
    }


def bindings_for_row(row, library_id):
    """Expose checked tag-free bindings; multi never acquires a fake singleton ID."""
    require(
        row.get("selection_mode") == "explicit-scope" and "tag" not in row,
        "Tag-free explicit row required",
    )
    if row.get("source_kind") == "single":
        require(row.get("kind") == "single-pdf", "Wrong singleton source kind")
        result = explicit_single_bindings(row["selected"], library_id=library_id)
        require(
            all(row.get(k) == v for k, v in result.items()),
            "Explicit singleton binding drift",
        )
        identity = {
            k: result[k]
            for k in (
                "attachment_key",
                "expected_attachment_key",
                "expected_item_version",
                "expected_attachment_version",
                "expected_pdf_size",
                "expected_pdf_md5",
            )
        }
        require(row.get("identity") == identity, "Singleton identity drift")
        return result
    require(
        row.get("source_kind") == "multi" and row.get("kind") == "multi-pdf",
        "Unknown explicit source kind",
    )
    require(
        row.get("qualification") == "complete-transcript" and row.get("selected"),
        "Multi-source transcript needs fresh qualification",
    )
    selected = row["selected"]
    rebuilt = multi_source_row(
        selected["item"],
        json.loads(selected["children_raw_utf8"]),
        row["members"],
        row["reading_groups"],
        library_id=library_id,
        selected=selected,
    )
    require(rebuilt == row, "Explicit multi-source binding drift")
    return {
        "selection_mode": "explicit-scope",
        "source_kind": "multi",
        "item_key": row["item_key"],
        "library_type": "user",
        "library_id": library_id,
        "expected_item_version": row["parent"]["version"],
        "max_items": 1,
        "members": copy.deepcopy(row["members"]),
        "reading_groups": copy.deepcopy(row["reading_groups"]),
    }


def _accounting(value, candidates, skipped):
    return {
        "matched": len(value["parents"]),
        "observed_matching": len(value["parents"]),
        "query_total": None,
        "selected": len(candidates),
        "skipped": len(skipped),
        "unprocessed": len(value["parents"]) - len(candidates) - len(skipped),
        "single_source": sum(r["source_kind"] == "single" for r in candidates),
        "multi_source": sum(r["source_kind"] == "multi" for r in candidates),
        "source_pdfs": sum(len(p["attachments"]) for p in value["parents"]),
        "reading_groups": len(value["reading_groups"]),
    }


def _prior_accounting(value):
    return {
        "preserve_no_replay_claims": copy.deepcopy(
            value.get("preserve_no_replay_item_keys", [])
        ),
        "preserve_science_claims": copy.deepcopy(
            value.get("preserve_science_item_keys", [])
        ),
        "outcome_reference_count": len(value.get("prior_outcome_refs", [])),
        "qualified_outcomes": 0,
        "qualification": "requires-native-prior-adoption",
    }


async def _native_reader(key, library_id):
    from millefeuille.domain import tag_selection as t

    base = "https://api.zotero.org/users/" + library_id
    pages = t._Pages()
    parent, proof = await t._read(base + "/items/" + key, pages)
    start = len(pages)
    version = t._header(proof, "last_modified_version")
    children, _, _, complete = await t._paged(
        base + "/items/" + key + "/children",
        {},
        limit=10000,
        page_size=100,
        pages=pages,
        version=version,
    )
    require(complete, "Incomplete native children")
    child_pages = copy.deepcopy(pages[start:])
    for child in children:
        if child["data"].get("itemType") == "attachment":
            fresh, meta = await t._read(base + "/items/" + child["key"], pages)
            require(
                fresh == child and t._header(meta, "last_modified_version") == version,
                "Attachment changed during selection",
            )
    final, meta = await t._read(base + "/items/" + key, pages)
    require(
        final == parent and t._header(meta, "last_modified_version") == version,
        "Library changed during selection",
    )
    return {
        "item": parent,
        "discovery_raw_utf8": proof["raw_utf8"],
        "discovery_sha256": proof["sha256"],
        "children_raw_utf8": wire(children).decode(),
        "children_sha256": digest(children),
        "children_pages": child_pages,
    }


async def refresh_explicit_scope(scope, retained, library, *, reader=None):
    """Read exact keys only, isolate item errors, keep every item in accounting.

    reader(key, library_id) is a product-internal async/sync discovery adapter
    returning an ordinary selected proof. Supplied retained readers are ALWAYS
    labelled retained, never fresh. Omit it for supported native GET discovery.
    """
    value = _scope(scope)
    require(library == value["library_id"], "Invocation library differs from scope")
    candidates, skipped = [], []
    for item in value["parents"]:
        key = item["item_key"]
        try:
            observed = (
                _native_reader(key, library) if reader is None else reader(key, library)
            )
            selected = await observed if inspect.isawaitable(observed) else observed
            parent = selected["item"]
            require(parent["key"] == key, "Discovery returned another parent")
            children = json.loads(selected["children_raw_utf8"])
            members = item["attachments"]
            groups = [g for g in value["reading_groups"] if g["parent_key"] == key]
            if len(members) == 1:
                attachment = next(
                    c for c in children if c["key"] == members[0]["attachment_key"]
                )
                row = ordinary_single_row(
                    parent, children, attachment, library_id=library, selected=selected
                )
                require(
                    row["expected_pdf_md5"] == members[0]["expected_pdf_md5"],
                    "Accepted singleton MD5 changed",
                )
                row["reading_groups"] = copy.deepcopy(groups)
            else:
                row = multi_source_row(
                    parent,
                    children,
                    members,
                    groups,
                    library_id=library,
                    selected=selected,
                )
            candidates.append(row)
        except Exception as exc:
            # Metadata-only planning must isolate an invalid member, not grant
            # execution or turn native transport exceptions into paid retries.
            skipped.append(
                {
                    "item_key": key,
                    "reason": "needs-refresh-or-source-review",
                    "error_type": type(exc).__name__,
                    "detail": str(exc)[:300]
                    if isinstance(exc, ScopeError)
                    else "Native metadata proof unavailable or invalid",
                }
            )
    return seal(
        {
            "schema": SNAPSHOT_SCHEMA,
            "selection_mode": "explicit-scope",
            "scope": copy.deepcopy(scope),
            "library_type": "user",
            "library_id": library,
            "observation": "native-read" if reader is None else "retained-read",
            "retained_scope": copy.deepcopy(retained),
            "candidates": candidates,
            "skipped": skipped,
            "counts": _accounting(value, candidates, skipped),
            "prior_accounting": _prior_accounting(value),
            "complete": not skipped,
            "provider_calls": 0,
            "write_calls": 0,
            "execution_authority": "none",
        },
        "selection_sha256",
    )


def validate_explicit_selection(snapshot):
    """Recheck committed membership/proofs; never accept the tag-selection schema."""
    checked(snapshot, "selection_sha256")
    require(
        snapshot["schema"] == SNAPSHOT_SCHEMA
        and snapshot["selection_mode"] == "explicit-scope"
        and snapshot["execution_authority"] == "none",
        "Wrong selection kind",
    )
    value = _scope(snapshot["scope"])
    require(
        snapshot["library_id"] == value["library_id"]
        and snapshot["provider_calls"] == snapshot["write_calls"] == 0,
        "Library or effect accounting changed",
    )
    expected = {p["item_key"]: p for p in value["parents"]}
    seen = []
    for row in snapshot["candidates"]:
        bindings_for_row(row, value["library_id"])
        key = row["item_key"]
        require(key in expected, "Unselected candidate")
        spec = expected[key]
        groups = [g for g in value["reading_groups"] if g["parent_key"] == key]
        selected = row["selected"]
        children = json.loads(selected["children_raw_utf8"])
        if row["kind"] == "single-pdf":
            require(len(spec["attachments"]) == 1, "Multi source mislabelled singleton")
            rebuilt = ordinary_single_row(
                selected["item"],
                children,
                selected["attachment"],
                library_id=value["library_id"],
                selected=selected,
            )
            rebuilt["reading_groups"] = groups
            require(
                rebuilt["expected_pdf_md5"]
                == spec["attachments"][0]["expected_pdf_md5"]
                and rebuilt["attachment_key"]
                == spec["attachments"][0]["attachment_key"],
                "Singleton source drift",
            )
        else:
            require(row["kind"] == "multi-pdf", "Unknown candidate kind")
            rebuilt = multi_source_row(
                selected["item"],
                children,
                spec["attachments"],
                groups,
                library_id=value["library_id"],
                selected=selected,
            )
        require(row == rebuilt, "Candidate binding drift")
        seen.append(key)
    seen.extend(r["item_key"] for r in snapshot["skipped"])
    require(
        len(seen) == len(set(seen)) == len(expected) and set(seen) == set(expected),
        "Explicit campaign lost or duplicated parents",
    )
    require(
        snapshot["complete"] == (not snapshot["skipped"]), "False complete selection"
    )
    require(
        snapshot["counts"]
        == _accounting(value, snapshot["candidates"], snapshot["skipped"]),
        "Explicit selection counts drift",
    )
    require(
        snapshot["prior_accounting"] == _prior_accounting(value),
        "Prior claims are not verified acceptance",
    )
    return copy.deepcopy(snapshot)
