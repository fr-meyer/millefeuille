"""Finite derived-input first-write and per-copy retirement adapters.

These are consumers of the separately owned known_partial_source producer.
They mint neither its assessment nor any current item/effect capability.
"""

import re

from millefeuille.domain import standalone_writeback as n


def kind(paper, path):
    parts = path.relative_to(paper).parts if path.is_relative_to(paper) else ()
    if (
        len(parts) != 3
        or parts[0] != "runs"
        or re.fullmatch("[0-9a-f]{32}", parts[1]) is None
    ):
        return None
    if parts[2] == "ocr-input":
        return "derived-source-directory"
    if parts[2] == "known-partial-source.json":
        return "derived-source-descriptor"
    return None


def check_path(value, row, paper, path, path_kind):
    n.require(
        row.get("selection_mode") == "explicit-scope" and row["source_kind"] == "single"
    )
    n.require(
        value["campaign_prior"]["dispositions"][row["item_key"]]["kind"]
        == "known-partial-source"
    )
    run_id = n.load(paper / "reservation.json")["run_id"]
    n.require(path.parent == paper / "runs" / run_id and kind(paper, path) == path_kind)


def additions(value, row, paper, path, path_kind):
    from millefeuille.domain.known_partial_source import _verify_transform
    from millefeuille.domain.ordinary_retained import directory_ref, ref

    check_path(value, row, paper, path, path_kind)
    if path_kind == "derived-source-descriptor":
        descriptor = n.load(path)
        n.require(descriptor["schema"] == "millefeuille-known-partial-source/v1")
        n.require(descriptor["intent"] == value["config"]["invocation_intent"])
        n.require(descriptor["selection"] == value["config"]["selection_ref"])
        n.require(descriptor["item_key"] == row["item_key"])
        n.require(descriptor["note_creation_permitted"] is False)
        n.require(descriptor["execution_authority"] is False)
        return {str(path): ref(path)}
    n.require(path_kind == "derived-source-directory")
    entries = list(path.iterdir())
    n.require({p.name for p in entries} == {"ocr-tiles.pdf", "transform.json"})
    n.require(all(p.is_file() and not p.is_symlink() for p in entries))
    transform = n.load(path / "transform.json")
    original = n.safe_path(paper / "source.pdf")
    source = {
        "path": str(original),
        "sha256": ref(original)["sha256"],
        "bytes": row["identity"]["expected_pdf_size"],
        "md5": row["expected_pdf_md5"],
    }
    derivative = {
        "path": str(path / "ocr-tiles.pdf"),
        "sha256": ref(path / "ocr-tiles.pdf")["sha256"],
        "bytes": (path / "ocr-tiles.pdf").stat().st_size,
        "pages": transform["derivative_pages"],
    }
    _verify_transform(transform, source, derivative, path)
    return {str(path): directory_ref(path), **{str(p): ref(p) for p in entries}}


def retention_binding(run, native_binding, chain):
    from millefeuille.domain.known_partial_source import _descriptor, physical_sources
    from millefeuille.domain.parallel_stage_receipts import checked
    from millefeuille.domain.postrun_reuse import _ref

    descriptor = _descriptor(run)
    manifest = checked(_ref(run.parent.parent / "manifest.json"))
    descriptors = physical_sources(run)
    n.require(len(descriptors) == len({d["path"] for d in descriptors}) == 3)
    return {
        "schema": "millefeuille-native-epoch-retention-binding/v1",
        "source_kind": "known-partial-source",
        "run_dir": str(run),
        "run_id": run.name,
        "library_type": manifest["library_type"],
        "library_id": manifest["library_id"],
        "item_key": manifest["item_key"],
        "attachment_key": manifest["attachment_key"],
        "source": manifest["source"],
        "attachment_md5": descriptor["original_source"]["md5"],
        "source_descriptors": descriptors,
        "native_binding": native_binding,
        "canonical_chain_sha256": n.digest(chain),
        "revision": chain["revision"],
        "epoch": chain["epoch"],
    }
