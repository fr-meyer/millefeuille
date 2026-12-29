"""Typed multi source-producer custody inside ordinary native C4 ownership.

No independent worker or grant. The ordinary publisher calls these helpers only
with its authenticated same-thread intake claim and registered pre-write marker.
Original member PDFs and the newly generated source pack are committed exactly
once; transient OCR/science still use their existing native stage journals.
"""

import re

from millefeuille.domain import standalone_writeback as n


def kind(paper, path):
    parts = path.relative_to(paper).parts if path.is_relative_to(paper) else ()
    if (
        len(parts) == 3
        and parts[0] == "members"
        and re.fullmatch(r"[A-Z0-9]{8}", parts[1])
        and parts[2] == "original.pdf"
    ):
        return "multi-member-pdf"
    if parts in (("members",), ("source-pack",), ("source-pack", "zotero")):
        return "multi-source-directory"
    if (
        len(parts) == 2
        and parts[0] == "members"
        and re.fullmatch(r"[A-Z0-9]{8}", parts[1])
    ):
        return "multi-source-directory"
    if len(parts) == 3 and parts[:2] == ("source-pack", "zotero"):
        return "multi-source-pack"
    return None


def check_path(row, paper, path, path_kind):
    from millefeuille.domain.multi_pdf_intake import (
        normalized_selection,
        prepare_members,
    )
    from millefeuille.domain.source_packs import paper_id_for_zotero_item_key

    n.require(
        row.get("source_kind") == "multi"
        and row.get("selection_mode") == "explicit-scope"
    )
    n.require("tag" not in row)
    selection = normalized_selection(row)
    members = prepare_members(selection)
    expected = {paper / "members", paper / "source-pack", paper / "source-pack/zotero"}
    expected.add(
        paper / "source-pack/zotero" / paper_id_for_zotero_item_key(row["item_key"])
    )
    expected.update(paper / "members" / m.attachment_key for m in members)
    expected.update(
        paper / "members" / m.attachment_key / "original.pdf" for m in members
    )
    n.require(path in expected and kind(paper, path) == path_kind)
    return members


def additions(row, paper, path, path_kind):
    from millefeuille.domain.ordinary_retained import directory_ref, ref

    members = check_path(row, paper, path, path_kind)
    if path_kind == "multi-member-pdf":
        member = next(m for m in members if path.parent.name == m.attachment_key)
        identity = {
            "attachment_key": member.attachment_key,
            "expected_pdf_size": member.byte_size,
            "expected_pdf_md5": member.md5,
            "expected_source_sha256": member.expected_sha256,
        }
        return {str(path): ref(path, identity)}
    if path_kind == "multi-source-directory":
        return {str(path): directory_ref(path)}
    n.require(path_kind == "multi-source-pack")
    from millefeuille.domain.multi_pdf_intake import load_scope

    reservation = n.load(paper / "reservation.json")
    scope = load_scope(paper / "runs" / reservation["run_id"])
    n.require(scope.pack == path)
    # The pack writer has not published OCR join yet. Independently verify its
    # exact selected source PDF copies against the already committed originals.
    from millefeuille.domain.source_packs import source_ref_for_attachment_key

    references = {str(path): directory_ref(path)}
    entries = sorted(path.rglob("*"))
    n.require(len(entries) <= 256 and not any(p.is_symlink() for p in entries))
    copied = {}
    for entry in entries:
        if entry.is_dir():
            references[str(entry)] = directory_ref(entry)
        else:
            references[str(entry)] = ref(entry)
            if entry.suffix.lower() == ".pdf":
                copied[entry.relative_to(path).as_posix()] = references[str(entry)]
    expected_files = {
        source_ref_for_attachment_key(m.attachment_key) for m in members
    } | {"manifest.json"}
    n.require(
        {entry.relative_to(path).as_posix() for entry in entries if entry.is_file()}
        == expected_files
    )
    n.require(
        set(copied)
        == {source_ref_for_attachment_key(m.attachment_key) for m in members}
    )
    for member in members:
        original = ref(paper / "members" / member.attachment_key / "original.pdf")
        n.require(
            copied[source_ref_for_attachment_key(member.attachment_key)]["sha256"]
            == original["sha256"]
        )
    return references


def validate_item(value, custody, row, paper, previous):
    """No singleton identity/tag fallback; no fresh adoption of any existing PDF."""
    from millefeuille.domain.multi_pdf_intake import (
        aggregate_source_hash,
        normalized_selection,
        prepare_members,
    )
    from millefeuille.domain.ordinary_retained import _pin_owned, _pin_producer

    config = value["config"]
    key = row["item_key"]
    n.require(
        config.get("selection_mode") == "explicit-scope" and config["tag"] is None
    )
    selection = normalized_selection(row)
    members = prepare_members(selection)
    binding = n.load(paper / "reservation.json")
    n.require(binding["schema"] == "millefeuille-native-multi-pdf-reservation/v1")
    n.require(
        binding["item_key"] == key
        and str(binding["library_id"]) == config["library_id"]
    )
    n.require(binding["source_kind"] == "multi" and "tag" not in binding)
    n.require(
        binding["row_sha256"] == n.digest(row)
        and binding["selection_sha256"] == n.digest(selection)
    )
    n.require(
        binding["members"] == row["members"]
        and binding["reading_groups"] == row["reading_groups"]
    )
    run = paper / "runs" / binding["run_id"]
    n.require(n.load(run / "00-selected.json") == row["selected"])
    n.require(n.load(run / "01-download-started.json") == binding)
    for path in (
        paper / "reservation.json",
        run / "00-selected.json",
        run / "01-download-started.json",
    ):
        n.require(str(path) in previous)
    hashes = []
    for member in members:
        path = paper / "members" / member.attachment_key / "original.pdf"
        record = previous.get(str(path))
        if str(path) in custody.producers.get(key, {}):
            _pin_producer(value, custody, key, path)
        elif record is not None:
            _pin_owned(custody, key, record)
            hashes.append(record.get("original", record)["sha256"])
        else:
            n.require(not path.exists() and not path.is_symlink())
    manifest_path = paper / "manifest.json"
    if str(manifest_path) in custody.producers.get(key, {}):
        _pin_producer(value, custody, key, manifest_path)
    elif str(manifest_path) in previous:
        manifest = n.load(manifest_path)
        n.require(all(manifest[name] == field for name, field in binding.items()))
        n.require(len(hashes) == len(members))
        n.require(manifest["source"]["sha256"] == aggregate_source_hash(hashes))
        n.require(manifest["source"]["byte_size"] == sum(m.byte_size for m in members))
    else:
        n.require(not manifest_path.exists())
