"""Native claimed import of positively verified prior science; never provider replay.

Original paper directories/receipts remain immutable. A new native source producer
copies an existing verified PDF and exact scientific artifacts to its own paper.
The new seal is an import seal, not a claim of new OCR/scientific work or acceptance.
The live opaque two-owner campaign is required to CREATE it; serialized records
remain read-only provenance and cannot create an effect scope.
"""

import os
from pathlib import Path
import uuid

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.postrun_reuse import _ref

NAME = "native-science-import.json"
SCHEMA = "millefeuille-native-prior-science-import/v1"


def prior(run):
    from millefeuille.domain.parallel_stage_receipts import (
        checked,
        science_binding_source,
    )

    run = n.safe_path(run)
    descriptor = checked(_ref(run / NAME))
    n.require(descriptor["schema"] == SCHEMA and descriptor["run_dir"] == str(run))
    n.require(descriptor["new_scientific_execution"] is False)
    n.require(descriptor["execution_authority"] is False)
    checkpoint = descriptor["checkpoint"]
    n.require(
        descriptor["imported_retired_source"]
        == (checkpoint["mode"] == "completed-preserved")
    )
    old, _ = science_binding_source(
        checkpoint["science_receipt"],
        {"item_key": descriptor["item_key"]},
        Path(descriptor["producer_source"]),
        completed_checkpoint=checkpoint
        if checkpoint["mode"] == "completed-preserved"
        else None,
        initial=False,
    )
    oldrun = n.safe_path(old["run_dir"])
    n.require(oldrun != run and oldrun.parent.parent.parent != run.parent.parent.parent)
    n.require(old["binding"]["item_key"] == descriptor["item_key"])
    n.require(old["binding"]["library_id"] == descriptor["library_id"])
    binding = n.load(run.parent.parent / "reservation.json")
    n.require(binding == n.load(run / "01-download-started.json"))
    n.require(
        binding["run_id"] == run.name and binding["item_key"] == descriptor["item_key"]
    )
    n.require(descriptor["reservation"] == _ref(run.parent.parent / "reservation.json"))
    n.require(descriptor["selected"] == _ref(run / "00-selected.json"))
    intent, selection = checked(descriptor["intent"]), checked(descriptor["selection"])
    n.require(intent["selection"] == descriptor["selection"])
    rows = [
        r for r in selection["candidates"] if r["item_key"] == descriptor["item_key"]
    ]
    n.require(
        len(rows) == 1 and rows[0]["selected"] == n.load(run / "00-selected.json")
    )
    n.require(rows[0]["source_kind"] == "single")
    oldselected = n.load(oldrun / "00-selected.json")
    n.require(oldselected["attachment"]["key"] == rows[0]["attachment_key"])
    n.require(oldselected["attachment"]["data"]["md5"] == rows[0]["expected_pdf_md5"])
    from millefeuille.domain.deferred_final import _sha

    for relative, source in descriptor["copied_artifacts"].items():
        n.require(relative in ("analysis/fulltext.txt", "analysis/scientific.json"))
        checked(source)
        n.require(_sha(run / relative) == source["sha256"])
    n.require(
        set(descriptor["copied_artifacts"])
        == {"analysis/fulltext.txt", "analysis/scientific.json"}
    )
    # Producer proof is provenance; actual admission always requires current
    # native claim/ownership/credentials independently, never this JSON.
    checked(descriptor["intake_ownership"])
    checked(descriptor["intake_effect_proof"])
    return descriptor, oldrun


def evidence(run):
    from millefeuille.domain.clean_evidence import project

    _, oldrun = prior(run)
    return project(oldrun)


def science_evidence(run):
    from millefeuille.domain.clean_evidence import project
    from millefeuille.domain.completed_ocr import resolve
    from millefeuille.domain.deferred_final import _checkpoint_entries, _sha

    # One authenticated tuple for THIS read, never a cached decision, capability,
    # caller-supplied grant or cross-call shortcut. Both content readers use the
    # exact original run already authenticated by the strict retained chain.
    # Resolving the imported run would recursively call prior() again for each
    # reader, repeating the same expensive historical closure five times.
    run = n.safe_path(run)
    descriptor_ref = _ref(run / NAME)
    descriptor, oldrun = prior(run)
    paper = run.parent.parent
    binding = n.load(paper / "reservation.json")
    manifest = n.load(paper / "manifest.json")
    n.require(all(manifest[k] == v for k, v in binding.items()))
    n.require(
        manifest["source"] == n.load(oldrun.parent.parent / "manifest.json")["source"]
    )
    resolve(oldrun)
    project(oldrun)
    paths = [
        p
        for p in _checkpoint_entries(run, recursive=True)
        if p.is_file() and p.name != "05-science-ready-not-final.json"
    ]
    paths += [paper / "reservation.json", paper / "manifest.json", paper / "source.pdf"]
    if descriptor["checkpoint"]["mode"] == "completed-preserved":
        n.require(not (paper / "source.pdf").exists())
    elif (paper / "source.pdf").exists():
        n.require(manifest["source"]["sha256"] == _sha(paper / "source.pdf"))
    else:
        from millefeuille.domain.parallel_stage_receipts import (
            verify_native_epoch_retired_source,
        )

        n.require(
            verify_native_epoch_retired_source(str(run))["source"] == manifest["source"]
        )
    files = {str(p.relative_to(paper)): _sha(p) for p in sorted(paths) if p.exists()}
    if descriptor["checkpoint"]["mode"] != "completed-preserved":
        files["source.pdf"] = manifest["source"]["sha256"]
    # Close the local read without accepting a changed descriptor, selection,
    # reservation or copied scientific artifact. This reuses no acceptance
    # state outside this function; the next API call authenticates prior anew.
    n.require(_ref(run / NAME) == descriptor_ref)
    n.require(descriptor["reservation"] == _ref(paper / "reservation.json"))
    n.require(descriptor["selected"] == _ref(run / "00-selected.json"))
    n.require(binding == n.load(run / "01-download-started.json"))
    for relative, source in descriptor["copied_artifacts"].items():
        n.require(files["runs/" + run.name + "/" + relative] == source["sha256"])
    return {"binding": binding, "files": files}


def execute(args, row, campaign):
    """Runs only INSIDE NativeStageDriver.intake and its actual item capability."""
    from millefeuille.domain.deferred_execution import (
        admit_path,
        publishing,
    )
    from millefeuille.domain.full_scope_selection import bindings_for_row
    from millefeuille.domain.native_full_scope_campaign import current_campaign
    from millefeuille.domain.paper_intake import _save
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.parallel_stage_receipts import science_binding_source

    library = campaign.scope["input"]["library_id"]
    paper = Path(args.output_dir) / ("user-" + library + "-" + row["item_key"])
    facts = require_current(paper)
    n.require(current_campaign(facts) is campaign and facts["stage"] == "intake")
    disposition = campaign.dispositions[row["item_key"]]
    checkpoint = disposition["checkpoint"]
    n.require(disposition["kind"] == "qualified-science" and checkpoint is not None)
    original, _ = science_binding_source(
        checkpoint["science_receipt"],
        row,
        Path(disposition["producer_source"]),
        completed_checkpoint=checkpoint
        if checkpoint["mode"] == "completed-preserved"
        else None,
        initial=False,
    )
    oldrun = n.safe_path(original["run_dir"])
    from millefeuille.domain.manifest_lineage import validate
    from millefeuille.domain.native_readmission_paths import analysis_root

    imported_retired = checkpoint["mode"] == "completed-preserved"
    oldmanifest, oldselected, _ = validate(oldrun, require_pdf=not imported_retired)
    n.require(oldselected["attachment"]["key"] == row["attachment_key"])
    n.require(oldselected["attachment"]["data"]["md5"] == row["expected_pdf_md5"])
    run_id = uuid.uuid4().hex
    run = paper / "runs" / run_id
    binding = {
        "library_type": "user",
        "library_id": library,
        "item_key": row["item_key"],
        "attachment_key": row["attachment_key"],
        "item_version": row["selected"]["item"]["version"],
        "attachment_version": row["selected"]["attachment"]["version"],
        "tag": None,
        "selection_mode": "explicit-scope",
        "source_kind": "single",
        "run_id": run_id,
        "max_items": 1,
        "zotero_writeback": "none",
    }
    bindings_for_row(row, library)
    admit_path(paper, "discovery")
    n.require(not paper.exists())
    with publishing(paper):
        paper.mkdir(mode=0o700)
        (paper / "runs").mkdir(mode=0o700)
        run.mkdir(mode=0o700)
        _save(paper / "reservation.json", binding)
        _save(run / "00-selected.json", row["selected"])
        _save(run / "01-download-started.json", binding)
    import hashlib

    if not imported_retired:
        source = oldrun.parent.parent / "source.pdf"
        raw = n.read_bytes(source, 100 * 1024 * 1024)
        n.require(n.sha(raw) == oldmanifest["source"]["sha256"])
        n.require(
            hashlib.md5(raw, usedforsecurity=False).hexdigest()
            == row["expected_pdf_md5"]
        )
        with (
            publishing(paper / "source.pdf"),
            (paper / "source.pdf").open("xb") as stream,
        ):
            stream.write(raw)
            stream.flush()

            os.fsync(stream.fileno())
    (run / "analysis").mkdir(mode=0o700)
    copied = {}
    for name in ("fulltext.txt", "scientific.json"):
        source = analysis_root(oldrun) / name
        copied["analysis/" + name] = _ref(source)
        raw = n.read_bytes(source, 64 * 1024 * 1024)
        with (run / "analysis" / name).open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    _save(
        run / NAME,
        {
            "schema": SCHEMA,
            "run_dir": str(run),
            "item_key": row["item_key"],
            "library_id": library,
            "checkpoint": checkpoint,
            "producer_source": disposition["producer_source"],
            "intent": dict(facts["intent"]),
            "selection": dict(facts["selection"]),
            "intake_ownership": dict(facts["ownership"]),
            "intake_effect_proof": dict(facts["proof"]),
            "reservation": _ref(paper / "reservation.json"),
            "selected": _ref(run / "00-selected.json"),
            "copied_artifacts": copied,
            "held_adoption": campaign.adoption,
            "new_scientific_execution": False,
            "imported_retired_source": imported_retired,
            "current_epoch_accepted": False,
            "execution_authority": False,
        },
    )
    _save(
        paper / "manifest.json",
        {
            **binding,
            "title": row["selected"]["item"]["data"].get("title", ""),
            "source": oldmanifest["source"],
            "schema_version": "millefeuille-native-imported-source-pack/v1",
            "source_provenance": "verified-prior-science-import",
        },
    )
    from millefeuille.domain.deferred_final import seal

    sealed = seal(run)
    return {
        "schema_version": "millefeuille-process-result/v1",
        "status": "science-ready-not-final",
        "run_id": run_id,
        "run_dir": str(run),
        "paper_dir": str(paper),
        "science_receipt": _ref(run / "05-science-ready-not-final.json"),
        "source_sha256": oldmanifest["source"]["sha256"],
        "science_reused_without_replay": True,
        "new_scientific_execution": False,
        "current_epoch_accepted": False,
        "receipt": sealed,
    }


def validate_manifest(run, *, require_pdf=True):
    """Typed import identity; no rewrite or relaxation of old manifest schema."""
    from millefeuille.domain.full_scope_selection import explicit_single_bindings

    descriptor, oldrun = prior(run)
    paper = run.parent.parent
    manifest, selected = (
        n.load(paper / "manifest.json"),
        n.load(run / "00-selected.json"),
    )
    n.require(
        manifest["schema_version"] == "millefeuille-native-imported-source-pack/v1"
    )
    explicit_single_bindings(selected, library_id=descriptor["library_id"])
    for role, name in (("item", "item_key"), ("attachment", "attachment_key")):
        n.require(selected[role]["key"] == manifest[name])
    n.require(
        manifest["source"] == n.load(oldrun.parent.parent / "manifest.json")["source"]
    )
    n.require(manifest["source"]["ref"] == "source.pdf")
    if require_pdf and descriptor["checkpoint"]["mode"] != "completed-preserved":
        import hashlib

        raw = n.read_bytes(paper / "source.pdf", 100 * 1024 * 1024)
        n.require(n.sha(raw) == manifest["source"]["sha256"])
        n.require(len(raw) == manifest["source"]["byte_size"])
        n.require(
            hashlib.md5(raw, usedforsecurity=False).hexdigest()
            == selected["attachment"]["data"]["md5"]
        )
    return (
        manifest,
        selected,
        {
            "manifest_sha256": n.sha(n.read_bytes(paper / "manifest.json")),
            "original_run_id": run.name,
            "run_id": run.name,
        },
    )


def checkpoint(reference, row, config):
    """Finite no-provider import checkpoint for the ordinary native binder."""
    from millefeuille.domain.deferred_final import source_pins, verify
    from millefeuille.domain.ordinary_mixed_resume import inventory
    from millefeuille.domain.paper_intake import compare_explicit_selected
    from millefeuille.domain.parallel_stage_receipts import checked

    receipt = verify(reference["path"])
    n.require(checked(reference) == receipt)
    run = n.safe_path(receipt["run_dir"])
    n.require(
        run.parent.parent
        == Path(config["output_dir"])
        / ("user-" + config["library_id"] + "-" + row["item_key"])
    )
    prior(run)
    compare_explicit_selected(
        row["selected"], n.load(run / "00-selected.json"), library=config["library_id"]
    )
    files, directories = inventory(run.parent.parent)
    expected = {
        str(run.parent.parent / relative): pin
        for relative, pin in receipt["files"].items()
    }
    expected[reference["path"]] = reference["sha256"]
    n.require(set(files) == set(expected))
    for path, digest in expected.items():
        n.require(files[path]["sha256"] == digest)
    n.require(receipt["source_pins"] == source_pins())
    return (
        {
            "mode": "sealed-science-resume",
            "science_receipt": reference,
            "run_dir": str(run),
            "producer_source_pins_sha256": n.digest(receipt["source_pins"]),
            "producer_source_root": str(Path(__file__).resolve().parents[2]),
        },
        files,
        directories,
    )
