"""Strict science-ready seals and ordinary exactly-once finalization."""

from pathlib import Path

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.decisions_classification import load, require, safe_path
from millefeuille.domain.protected_recovery import protected_value
from millefeuille.domain.standalone_writeback import save_new as _save

RECEIPT = "05-science-ready-not-final.json"


def _sha(path):
    from millefeuille.domain.deferred_inventory import stable_hash

    return stable_hash(path)


def _science_evidence(run, *, completed_reader_pins=None):
    if (run / "native-science-import.json").exists():
        from millefeuille.domain.native_science_import import science_evidence

        return science_evidence(run)
    if (run / "multi-intake.json").exists():
        from millefeuille.domain.multi_pdf_science import science_evidence

        return science_evidence(run)
    from millefeuille.domain.native_readmission_paths import (
        analysis_root,
        stage_path,
        stage_root,
    )

    work = stage_root(run)
    paper = run.parent.parent
    require(run.parent.name == "runs" and len(_checkpoint_entries(run.parent)) == 1)
    binding = load(paper / "reservation.json")
    require(binding == load(run / "01-download-started.json"))
    require(binding["run_id"] == run.name and binding["max_items"] == 1)
    manifest = load(paper / "manifest.json")
    require(all(manifest[k] == v for k, v in binding.items()))
    retired = None
    intent_path = run / "07-retention-intent.json"
    native_intent = load(intent_path) if intent_path.exists() else None
    native_absence = (
        native_intent is not None
        and native_intent.get("successor_witness", {}).get("schema")
        == "millefeuille-native-epoch-retention-witness/v1"
        and not (paper / "source.pdf").exists()
    )
    if (run / "08-retention-completed.json").exists() or native_absence:
        from millefeuille.domain.standalone_retention import (
            validate_completed_retention,
        )

        # Exact genuine PREUNLINK+07 source provenance also spans our own
        # authorized unlink -> durable08 window. This is source authentication,
        # NOT completion; native completed reader still requires actual08.
        intent = load(intent_path)
        if (
            intent.get("successor_witness", {}).get("schema")
            == "millefeuille-native-epoch-retention-witness/v1"
        ):
            from millefeuille.domain.parallel_stage_receipts import (
                verify_native_epoch_retired_source,
            )

            retired = verify_native_epoch_retired_source(str(run))
        else:
            retired = validate_completed_retention(run)
            from millefeuille.domain.clean_retention import verify_witness

            verify_witness(
                run,
                intent["successor_witness"],
                completed_reader_pins=completed_reader_pins,
            )
        require(retired["source"] == manifest["source"])
    else:
        require(manifest["source"]["sha256"] == _sha(paper / "source.pdf"))
    require((analysis_root(run) / "scientific.json").is_file())
    from millefeuille.domain.clean_evidence import project
    from millefeuille.domain.completed_ocr import resolve as resolve_completed_ocr

    resolve_completed_ocr(run)
    evidence = project(run)
    require(evidence["provenance"]["kind"] == "taxonomy-free-scientific-analysis")
    for stage in ("03-ocr-completed.json", "05-analysis-completed.json"):
        for artifact in load(stage_path(run, stage))["files"].values():
            ref = Path(artifact["ref"])
            require(not ref.is_absolute() and ".." not in ref.parts)
            path = safe_path(work / ref)
            require(_sha(path) == artifact["sha256"])
    paths = [
        p
        for p in _checkpoint_entries(run, recursive=True)
        if p.is_file() and p.name != RECEIPT
    ]
    paths += [paper / "reservation.json", paper / "manifest.json", paper / "source.pdf"]
    files = {
        str(p.relative_to(paper)): _sha(safe_path(p))
        for p in sorted(paths)
        if p.exists()
    }
    if retired is not None:
        intent = load(run / "07-retention-intent.json")
        for path, descriptor in intent["files"].items():
            path = safe_path(path)
            require(paper in path.parents and not path.exists())
            from millefeuille.domain.standalone_retention import source_identity

            source = source_identity(retired, path)
            require(descriptor["size"] == source["byte_size"])
            files[str(path.relative_to(paper))] = source["sha256"]
    return {"binding": binding, "files": files}


def _snapshot(run):
    # Default fresh science remains strict: no prior final/classification attempt.
    require(not (run / "06-completed.json").exists())
    require(not (run / "deferred-final-attempt.json").exists())
    require(not (run.parent.parent / "decisions").exists())
    return _science_evidence(run)


def seal(run_dir):
    run = safe_path(run_dir)
    receipt = {
        "schema_version": "millefeuille-deferred-science/v2",
        "source_pins": source_pins(),
        "status": "science-ready-not-final",
        "run_dir": str(run),
        "final_classification": "not-started",
        "zotero_writeback": "none",
        **_snapshot(run),
    }
    from millefeuille.domain.native_readmission_paths import stage_path

    _save(stage_path(run, RECEIPT), receipt)
    from millefeuille.domain.final_durability import sync

    sync(run)
    return receipt


def source_pins():
    """Package code/data only; never recursively collect a private working tree."""
    root = Path(__file__).resolve().parents[2]
    return {
        path.relative_to(root).as_posix(): _sha(path)
        for path in sorted(_checkpoint_entries(root / "millefeuille", recursive=True))
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }


def verify(receipt_path):
    """Strictly read-only: no locks, artifacts, credentials, SDK or remote calls."""
    receipt_path = safe_path(receipt_path)
    require(receipt_path.name == RECEIPT)
    receipt = load(receipt_path)
    run = safe_path(receipt["run_dir"])
    from millefeuille.domain.native_readmission_paths import stage_path

    require(receipt_path == stage_path(run, RECEIPT))
    require(
        receipt["schema_version"]
        in {"millefeuille-deferred-science/v1", "millefeuille-deferred-science/v2"}
    )
    require(receipt["status"] == "science-ready-not-final")
    require(receipt["run_dir"] == str(run))
    require(receipt["final_classification"] == "not-started")
    require(receipt["zotero_writeback"] == "none")
    actual = _snapshot(run)
    require(all(receipt[key] == value for key, value in actual.items()))
    return receipt


def process_args(
    receipt,
    store,
    *,
    writeback=False,
    historical=(),
    memory_dir=None,
    max_revision_rounds=1,
):
    from types import SimpleNamespace

    binding = receipt["binding"]
    return SimpleNamespace(
        live=True,
        writeback=writeback,
        legacy_analysis_only=False,
        defer_final=False,
        max_items=1,
        item_key=binding["item_key"],
        tag=binding["tag"],
        library_type=binding["library_type"],
        output_dir=str(Path(receipt["run_dir"]).parent.parent.parent),
        taxonomy_store=str(safe_path(store)),
        historical_taxonomy=list(historical),
        memory_dir=memory_dir,
        max_revision_rounds=max_revision_rounds,
    )


def _completion_shape(chain):
    """Exact existing canonical producer schema, with no invented recipe field."""
    require(type(chain["writeback"]) is bool)
    fields = {
        "science_receipt",
        "binding",
        "source_pins",
        "source",
        "manifest",
        "final_attempt",
        "classification",
        "writeback",
        "max_revision_rounds",
        "memory_dir",
        "card",
        "card_revision",
        "card_receipt",
        "card_ref",
    }
    if chain["writeback"]:
        fields.update(
            {
                "refs",
                "revision",
                "note_key",
                "note_version",
                "final",
                "taxonomy_tags",
                "fresh_independent_readback",
                "admissions_verified",
                "execution_authority",
            }
        )
        require(chain["execution_authority"] is False)
        require(chain["admissions_verified"] is True)
        require(chain["fresh_independent_readback"] is True)
    for name in (
        "final_tail_execution",
        "retirement_execution",
        "mixed_wave_execution",
    ):
        if name in chain:
            fields.add(name)
    require(set(chain) == fields)


def completion_value(chain, *, keep_pdf, successor=None):
    """The ONE exact completed-record recipe, also admitted before unlink.

    All fields are genuine canonical-chain inputs already known before07;
    no future inode/timestamp/receipt identity or speculative write is needed.
    """
    from millefeuille.domain import standalone_writeback as n

    _completion_shape(chain)
    require(type(keep_pdf) is bool and type(chain["writeback"]) is bool)
    writeback = chain["writeback"]
    value = {
        "schema_version": "millefeuille-deferred-final-result/v2",
        "chain": chain,
        "card": chain["card"],
        "card_revision": chain["card_revision"],
        "science_receipt": chain["science_receipt"],
        "binding": chain["binding"],
        "source_pins": chain["source_pins"],
        "note_key": chain["note_key"] if writeback else None,
        "memory_dir": chain["memory_dir"],
        "max_revision_rounds": chain["max_revision_rounds"],
        "status": (
            "scientific-publication-verified-pdf-retained"
            if writeback
            else "local-processing-complete"
        ),
        "writeback": writeback,
        "independent_remote_readback": writeback,
        "automatic_retry": False,
        "local_pdfs_retained": keep_pdf,
    }
    if not keep_pdf:
        require(successor["chain"] == chain)
        require(
            successor["kind"]
            == ("deferred-completion" if writeback else "deferred-local")
        )
        value.update(
            status=value["status"].replace("pdf-retained", "no-local-pdf"),
            retention={
                "status": "no-local-pdf",
                "source_sha256": successor["paper_files"]["source.pdf"]["sha256"],
            },
            retention_witness=successor,
        )
    # Same canonical bytes as _save/save_new, no newline or future fields.
    n.canonical(value)
    return value


def _classify_candidate(
    run,
    store,
    receipt_path,
    receipt,
    *,
    writeback,
    memory_target,
    max_revision_rounds,
    mixed_continuation,
):
    """Original initial-classification transaction; caller owns the final Lane.

    Internal extraction only, not a resumable stage descriptor. Preserve original
    attempt identity and source provenance, and never overwrite a prior attempt.
    """
    import asyncio

    from millefeuille.domain.clean_final import execute, prepare
    from millefeuille.domain.final_durability import sync
    from millefeuille.domain.paper_intake import (
        clean_completion_result,
        publish_clean_completion,
    )

    # Immutable local journal precedes every Decisions/science/provider call.
    _save(
        run / "deferred-final-attempt.json",
        {
            "schema_version": "millefeuille-deferred-final-attempt/v2",
            **(
                {"mixed_wave_continuation": mixed_continuation}
                if mixed_continuation is not None
                else {}
            ),
            "receipt_sha256": _sha(receipt_path),
            "science_receipt": {
                "path": str(safe_path(receipt_path)),
                "sha256": _sha(receipt_path),
            },
            "binding": receipt["binding"],
            "source_pins": receipt["source_pins"],
            "manifest_sha256": _sha(run.parent.parent / "manifest.json"),
            "taxonomy_store": str(safe_path(store)),
            "writeback": writeback,
            "automatic_retry": False,
            "max_revision_rounds": max_revision_rounds,
            "memory_dir": memory_target,
        },
    )

    sync(run)
    context = prepare(run, store)
    asyncio.run(execute(context, live=True))
    result = clean_completion_result(
        context,
        receipt["binding"],
        load(run.parent.parent / "manifest.json")["source"]["sha256"],
        memory_target,
    )
    publish_clean_completion(run, result)
    return result


def finalize(
    receipt_path,
    store,
    *,
    writeback=False,
    keep_pdf=False,
    keep_reason="explicit-keep",
    historical=(),
    memory_dir=None,
    max_revision_rounds=1,
    final_checkpoint=None,
    continuation_record=None,
    mixed_continuation=None,
):
    """One real finalization, or an explicitly authenticated pre-review tail.

    The caller owns the normal invocation credential scope. Old receipts can be
    inspected, never silently upgraded into current ordinary execution grants.
    """
    import os

    from millefeuille.cli.standalone import (
        publication_in_final_lane,
        writeback_preflight,
    )
    from millefeuille.domain.deferred_execution import retention_preflight
    from millefeuille.domain.final_durability import sync
    from millefeuille.domain.pipeline_guards import Lane, check_pause
    from millefeuille.domain.request_recovery import _normal_stage_scope, _root

    if final_checkpoint is not None:
        require(final_checkpoint["mode"] != COMPLETED_PRESERVED)
    retention_preflight(keep_pdf)  # Before Decisions/science/provider effects.
    memory_target = None if memory_dir is None else str(safe_path(memory_dir))
    if final_checkpoint is None:
        require(continuation_record is None)
        receipt = verify(receipt_path)
    else:
        require(writeback is True and continuation_record is not None)
        from millefeuille.domain.postrun_reuse import _ref

        reference = _ref(receipt_path)
        require(
            final_tail_checkpoint(
                reference,
                store,
                mode=final_checkpoint["mode"],
                memory_dir=memory_target,
                max_revision_rounds=max_revision_rounds,
            )
            == final_checkpoint
        )
        receipt = read_sealed(reference)
    if mixed_continuation is not None:
        require(final_checkpoint is None)
        from millefeuille.domain.ordinary_mixed_resume import validate_execution

        validate_execution(mixed_continuation, receipt, current=True)
    require(receipt["schema_version"] == "millefeuille-deferred-science/v2")
    require(type(max_revision_rounds) is int and 0 <= max_revision_rounds <= 1)
    run = safe_path(receipt["run_dir"])
    _normal_stage_scope(_root(run))
    require(os.environ.get("ZOTERO_LIBRARY_ID") == receipt["binding"]["library_id"])
    require(receipt["binding"]["library_type"] == "user")
    if final_checkpoint is not None and final_checkpoint["mode"] == RETIRED_PENDING:
        require(writeback is True and keep_pdf is False and max_revision_rounds == 1)
        with Lane(safe_path(store)):
            return _complete_retired(
                receipt_path, final_checkpoint, continuation_record
            )
    args = process_args(
        receipt,
        store,
        writeback=writeback,
        historical=historical,
        memory_dir=memory_target,
        max_revision_rounds=max_revision_rounds,
    )
    from millefeuille.domain.deferred_execution import admit_path

    published_retirement = (
        final_checkpoint is not None and final_checkpoint["mode"] == PUBLISHED_PENDING
    )
    if published_retirement:
        require(writeback is True and keep_pdf is False and max_revision_rounds == 1)
        admit_path(run)
    else:
        admit_path(run, "classification")
        if writeback:
            writeback_preflight(args)
    with Lane(safe_path(store)):
        if published_retirement:
            return _retire_published(
                receipt_path, receipt, run, store, final_checkpoint, continuation_record
            )
        if final_checkpoint is None:
            require(verify(receipt_path) == receipt)
        else:
            require(
                final_tail_checkpoint(
                    reference,
                    store,
                    mode=final_checkpoint["mode"],
                    memory_dir=memory_target,
                    max_revision_rounds=max_revision_rounds,
                )
                == final_checkpoint
            )
            from millefeuille.domain.postrun_reuse import read_role

            handoff = read_role(continuation_record)
            require(
                handoff["schema"] == "millefeuille-native-final-tail-continuation/v1"
            )
            require(handoff["execution_source_pins"] == source_pins())
            require(
                handoff["final_checkpoint"][receipt["binding"]["item_key"]]
                == final_checkpoint
            )
            _save(
                run
                / (
                    "deferred-final-continuation.json"
                    if final_checkpoint["mode"] == "classified-pre-review"
                    else "deferred-final-execution.json"
                ),
                {
                    "schema": "millefeuille-native-final-tail-execution/v1",
                    "science_receipt": reference,
                    "producer_source_pins_sha256": FINAL_TAIL_PRODUCER,
                    "execution_source_pins": source_pins(),
                    "continuation_record": continuation_record,
                    "checkpoint": final_checkpoint,
                    "automatic_retry": False,
                },
            )
        check_pause(run.parent.parent.parent / "PAUSE")
        admit_path(run, "classification")
        if (
            final_checkpoint is not None
            and final_checkpoint["mode"] == "classified-pre-review"
        ):
            # Exact verification above already authenticated the installed Decision,
            # unchanged06 and exported card. No execute/install/export call here.
            result = load(run / "06-completed.json")
        else:
            result = _classify_candidate(
                run,
                store,
                receipt_path,
                receipt,
                writeback=writeback,
                memory_target=memory_target,
                max_revision_rounds=max_revision_rounds,
                mixed_continuation=mixed_continuation,
            )
        if writeback:
            result = publication_in_final_lane(args, result)
        chain = completion_chain(receipt_path, writeback=writeback)
        require(result["card"] == chain["card"])
        require(result.get("revision", 0) == chain["card_revision"])
        from millefeuille.domain.clean_retention import finish

        result = finish(
            run,
            result,
            keep_pdf=keep_pdf,
            publication=writeback,
            max_revision_rounds=max_revision_rounds,
            completion_receipt=receipt_path,
            keep_reason=keep_reason,
        )
        if not keep_pdf:
            require(result["retention_witness"]["chain"] == chain)
        completed = completion_value(
            chain, keep_pdf=keep_pdf, successor=result.get("retention_witness")
        )
        require(completed["status"] == result["status"])
        if not keep_pdf:
            require(completed["retention"] == result["retention"])
        _save(run / "deferred-final-completed.json", completed)
        sync(run)
        return result


def read_sealed(reference, *, completed_reader_pins=None):
    """Read original immutable science after finalization without re-consuming it."""
    from millefeuille.domain.postrun_reuse import read_role

    value = read_role(reference)
    require(value["schema_version"] == "millefeuille-deferred-science/v2")
    run = safe_path(value["run_dir"])
    from millefeuille.domain.native_readmission_paths import stage_path

    require(Path(reference["path"]) == stage_path(run, RECEIPT))
    evidence = _science_evidence(run, completed_reader_pins=completed_reader_pins)
    require(evidence["binding"] == value["binding"])
    for name, pin in value["files"].items():
        require(evidence["files"][name] == pin)
    return value


def publication_chain(run, binding, *, max_revision_rounds, require_admissions=True):
    """Read-only actual ordinary producer chain, also usable on retained records.

    Observations and completion receipts never grant process/recovery authority.
    The explicit execution_authority=False marker applies even to verified
    records. Current completion still unconditionally requires real admissions.
    No science seal, approval, provider call, replay or receipt is manufactured.
    Native note preparation and the existing verified tag-journal branch are
    pure consumers here; every required terminal record is checked first.
    """
    import asyncio

    from millefeuille.cli.standalone_writeback import prepare as native_prepare
    from millefeuille.domain import clean_writeback as tags
    from millefeuille.domain import standalone_writeback as n
    from millefeuille.domain.clean_final import directory, prepare
    from millefeuille.domain.pipeline_receipts import admission_records
    from millefeuille.domain.scientific_revision import note_directory

    require(type(max_revision_rounds) is int and max_revision_rounds in (0, 1))
    require(type(require_admissions) is bool)
    run = safe_path(run)
    paper = run.parent.parent
    note_path = paper / "standalone-writeback-NOTE.json"
    note_intent = load(note_path)
    entry = note_intent["approval"]
    revision = entry.get("revision", 0)
    require(type(revision) is int and 0 <= revision <= max_revision_rounds)
    dest = note_directory(run, revision)
    evidence_path = dest / "NOTE-EVIDENCE.json"
    context = native_prepare(
        run, binding["item_key"], binding["library_id"], evidence_path
    )
    require(context["entry"] == entry and context["binding"] == note_intent["binding"])
    require(context["binding"] == n.digest(entry))
    require(note_intent["schema"] == "millefeuille-standalone-note-journal/v1")
    require(note_intent["payload"] == context["payload"])
    require(note_intent["parent_before"] == context["original"])
    require(note_intent["attachment_before"] == context["attachment"])
    require(
        not any(
            context["marker"] in child["data"].get("note", "")
            for child in note_intent["children_before"]
        )
    )
    require(entry["run_dir"] == str(run) and entry["run_id"] == run.name)
    require(entry["item_key"] == binding["item_key"])
    require(context["library"] == binding["library_id"])

    note_ack = load(paper / "standalone-writeback-NOTE-ack.json")
    note_result = load(paper / "standalone-writeback-NOTE-result.json")
    require(note_result["status"] == "written-verified")
    require(note_result["binding"] == note_intent["binding"])
    require(set(note_ack.get("successful", {})) == {"0"})
    require(not note_ack.get("unchanged") and not note_ack.get("failed"))
    acknowledged = note_ack["successful"]["0"]
    actual_note = note_result["note"]
    n.verify_note(actual_note, context)
    note_key = actual_note["key"]
    require(acknowledged["key"] == note_key == note_result["note_key"])
    require(
        acknowledged["version"] == actual_note["version"] == note_result["note_version"]
    )
    n.item_identity(note_result["parent_after"], context["key"], context["library"])
    require(n.semantic(note_result["parent_after"]) == n.semantic(context["original"]))
    require(note_result["attachment_after"]["data"] == context["attachment"]["data"])
    before_children = {
        child["key"]: child["data"] for child in note_intent["children_before"]
    }
    after_children = {
        child["key"]: child["data"] for child in note_result["children_after"]
    }
    require(len(before_children) == len(note_intent["children_before"]))
    require(len(after_children) == len(note_result["children_after"]))
    require(note_key not in before_children)
    require(after_children == {**before_children, note_key: actual_note["data"]})
    local_note = load(dest / "NOTE-RESULT.json")
    require(local_note["status"] in {"written-verified", "already-written-verified"})
    require(local_note["note_key"] == note_key)

    final_root = directory(run, revision)
    writeback = final_root / "writeback"
    tag_paths = [
        writeback / name
        for name in ("intent.json", "before.json", "after.json", "verified.json")
    ]
    require(all(path.is_file() for path in tag_paths))
    tag_intent, before, after, verified = (load(path) for path in tag_paths)
    require(tag_intent["binding"]["item_key"] == binding["item_key"])
    require(tag_intent["binding"]["library_id"] == binding["library_id"])
    require(tag_intent["binding"]["final_sha256"] == entry["final_sha256"])
    require(
        tag_intent["binding"]["final_lock_identity"] == entry["final_lock_identity"]
    )
    require(verified["status"] == "verified")
    require(verified["binding"] == tag_intent["binding"])
    require(verified["after_sha256"] == n.digest(after))
    mutated = (writeback / "mutation-started.json").exists()
    if mutated:
        require(
            load(writeback / "mutation-started.json")["binding"]
            == tag_intent["binding"]
        )
        require(load(writeback / "http.json")["status"] == 204)
        require(after["parent"]["version"] > before["parent"]["version"])
        if require_admissions:
            records = admission_records(writeback / "intent.json")
            require(records and records[-1]["state"] == "DISPATCH_RESERVED")
    else:
        require(tags.tags_equal(before["parent"]["data"]["tags"], tag_intent["tags"]))
        require(after == before)
    if require_admissions:
        note_admission = admission_records(note_path)
        require(note_admission and note_admission[-1]["state"] == "DISPATCH_RESERVED")

    # Consume the exact existing terminal tag journal in read-only mode. This
    # revalidates ordinary Decisions bindings, taxonomy lineage/inventory/CAS.
    provenance = load(dest / "EFFECTIVE-LINEAGE.json")
    inventory_path = dest / "inventory.json"
    inventory = load(inventory_path)
    inputs = provenance.get("input_sha256", provenance.get("approved_input_sha256", {}))
    historical = []
    for source in inventory["sources"]:
        matches = [
            safe_path(path)
            for path, pin in inputs.items()
            if pin == source["source_sha256"] and _sha(path) == pin
        ]
        require(len(matches) == 1)
        historical.append(matches[0])
    final_context = prepare(run, entry["taxonomy_store"], revision=revision)
    tag_check = asyncio.run(
        tags.execute(
            final_context,
            None,
            provenance["effective_chain_paths"],
            inventory_path=inventory_path,
            historical_paths=historical,
            snapshot_path=dest / "AFTER-NOTE.json",
            live=False,
            operator_live=True,
        )
    )
    require(tag_check["status"] == "replayed-read-only")

    completed = load(dest / "PUBLICATION.json")
    require(
        completed["status"] == "publication-verified-pdf-retained"
        and completed["note_key"] == note_key
    )
    require(completed["review_sha256"] == _sha(dest / "review-pass.json"))
    after_note = load(dest / "AFTER-NOTE.json")
    fresh = load(dest / "FRESH-WRITEBACK.json")
    for snapshot in (after_note, before, after, fresh):
        tags.identities(snapshot, binding["item_key"], binding["library_id"], "user")
        children = snapshot["children"]
        require(len({child["key"] for child in children}) == len(children))
        attached = [
            child for child in children if child["key"] == entry["attachment_key"]
        ]
        require(
            len(attached) == 1 and attached[0]["data"] == context["attachment"]["data"]
        )
        notes = [child for child in children if child["key"] == note_key]
        require(len(notes) == 1 and notes[0]["data"] == actual_note["data"])
    require(after_note["parent"]["data"] == note_result["parent_after"]["data"])
    require(before["parent"]["data"] == after_note["parent"]["data"])
    tags.validate(
        before,
        after,
        tag_intent["tags"],
        binding["item_key"],
        binding["library_id"],
        "user",
    )
    require(fresh["parent"]["data"] == after["parent"]["data"])
    require(
        {v["key"]: v["data"] for v in fresh["children"]}
        == {v["key"]: v["data"] for v in after["children"]}
    )
    paths = [
        note_path,
        paper / "standalone-writeback-NOTE-ack.json",
        paper / "standalone-writeback-NOTE-result.json",
        *tag_paths,
        evidence_path,
        dest / "NOTE-RESULT.json",
        dest / "PUBLICATION.json",
        dest / "AFTER-NOTE.json",
        dest / "FRESH-WRITEBACK.json",
        dest / "EFFECTIVE-LINEAGE.json",
        inventory_path,
    ]
    paths.extend(
        path
        for request in (note_path, writeback / "intent.json")
        for path in request.with_name(request.name + ".admission").glob("*.json")
    )
    return {
        "refs": {str(path): _sha(path) for path in paths},
        "revision": revision,
        "max_revision_rounds": max_revision_rounds,
        "note_key": note_key,
        "note_version": actual_note["version"],
        "final": n.digest(final_context["binding"]),
        "taxonomy_tags": tag_intent["tags"],
        "fresh_independent_readback": True,
        "admissions_verified": require_admissions,
        "execution_authority": False,
    }


def completion_chain(receipt_path, *, writeback, max_revision_rounds=None):
    from millefeuille.domain.clean_cards import validate_export
    from millefeuille.domain.clean_final import prepare
    from millefeuille.domain.postrun_reuse import _ref
    from millefeuille.domain.scientific_revision import science_path

    science_ref = _ref(receipt_path)
    receipt = read_sealed(science_ref)
    run = safe_path(receipt["run_dir"])
    if (run / "08-retention-completed.json").exists():
        from millefeuille.domain.clean_retention import committed_chain

        chain = committed_chain(run)
        require(chain["writeback"] is writeback)
        require(chain["max_revision_rounds"] == max_revision_rounds)
        return chain
    attempt_path = run / "deferred-final-attempt.json"
    attempt = load(attempt_path)
    admitted = attempt["max_revision_rounds"]
    require(type(admitted) is int and admitted in (0, 1))
    if max_revision_rounds is not None:
        require(type(max_revision_rounds) is int and max_revision_rounds == admitted)
    require(attempt["receipt_sha256"] == science_ref["sha256"])
    require(attempt["science_receipt"] == science_ref)
    require(attempt["writeback"] is writeback and attempt["automatic_retry"] is False)
    require(attempt["binding"] == receipt["binding"])
    require(attempt["source_pins"] == receipt["source_pins"])
    require(attempt["manifest_sha256"] == _sha(run.parent.parent / "manifest.json"))
    chain = {
        "science_receipt": science_ref,
        "binding": receipt["binding"],
        "source_pins": receipt["source_pins"],
        "source": _ref(run.parent.parent / "source.pdf"),
        "manifest": _ref(run.parent.parent / "manifest.json"),
        "final_attempt": _ref(attempt_path),
        "classification": _ref(run / "06-completed.json"),
        "writeback": writeback,
        "max_revision_rounds": admitted,
        "memory_dir": attempt["memory_dir"],
    }
    if "mixed_wave_continuation" in attempt:
        from millefeuille.domain.ordinary_mixed_resume import validate_execution

        validate_execution(attempt["mixed_wave_continuation"], receipt)
        chain["mixed_wave_execution"] = attempt["mixed_wave_continuation"]
    if (run / "deferred-final-execution.json").exists() or (
        run / "deferred-final-continuation.json"
    ).exists():
        chain["final_tail_execution"] = final_tail_execution(run, receipt)
    if writeback:
        chain.update(
            publication_chain(
                run,
                receipt["binding"],
                max_revision_rounds=admitted,
                require_admissions=True,
            )
        )
    revision = chain.get("revision", 0)
    context = prepare(run, attempt["taxonomy_store"], revision=revision)
    card = validate_export(context, attempt["memory_dir"])
    card_receipt = (
        run / "06-completed.json"
        if revision == 0
        else science_path(run, revision).parent / "classification-completed.json"
    )
    require(load(card_receipt)["card"] == card)
    chain.update(
        card=card,
        card_revision=revision,
        card_receipt=_ref(card_receipt),
        card_ref=_ref(card["path"]),
    )
    retirement = retirement_execution(run, receipt, chain)
    if retirement is not None:
        chain["retirement_execution"] = retirement
    _completion_shape(chain)
    return chain


def verify_completed(reference, *, completed_reader_pins=None):
    """Re-derive an admitted full chain; historical observations grant nothing."""
    from millefeuille.domain.batch_reporting import publication_success
    from millefeuille.domain.postrun_reuse import read_role

    value = read_role(reference)
    require(publication_success(value["status"]))
    require(
        (value["status"] == "scientific-publication-verified-pdf-retained")
        is value["local_pdfs_retained"]
    )
    require(value["schema_version"] == "millefeuille-deferred-final-result/v2")
    require(
        value["independent_remote_readback"] is True
        and type(value["local_pdfs_retained"]) is bool
    )
    require(value["writeback"] is True)
    require(type(value["max_revision_rounds"]) is int)
    receipt_path = Path(value["science_receipt"]["path"])
    require(
        Path(reference["path"]) == receipt_path.parent / "deferred-final-completed.json"
    )
    if value["local_pdfs_retained"] is False:
        from millefeuille.domain.clean_retention import retained_chain

        actual = retained_chain(value, completed_reader_pins=completed_reader_pins)
    else:
        actual = completion_chain(
            receipt_path,
            writeback=True,
            max_revision_rounds=value["max_revision_rounds"],
        )
    require(value["chain"] == actual)
    require(value["science_receipt"] == actual["science_receipt"])
    require(
        value["binding"] == actual["binding"]
        and value["source_pins"] == actual["source_pins"]
    )
    require(value["note_key"] == actual["note_key"])
    require(value["memory_dir"] == actual["memory_dir"])
    require(value["card"] == actual["card"])
    require(value["card_revision"] == actual["card_revision"])
    require(actual["admissions_verified"] is True)
    return value


# Exact 273-file producer map of the qualified frozen R19 science build.
# This is provenance compatibility, never a historical execution grant.
FINAL_TAIL_PRODUCER = "737f6f71f8e0bf3b3702d255ac6a23546b52b2168033eea1d9fce7557b3dbe4d"
RETIREMENT_INPUT = "deferred-retirement-execution.json"
PUBLISHED_PENDING = "publication-complete-retirement-pending"
R29_SOURCE = "1e0a4552c29d98b0c373864bf310a383bd7b6612915e81bc98c2731afdaeab48"
R29_EXECUTION = "088d898be63dfd469605f5e88e046be9e6908a5e34662f36f65436660f834fe8"
R29_HANDOFF = "69c802566d2fc9fa4ea6feb92963d1c90cf32668711c51944f67cdeca07477e6"
R29_GUARD = "482ed4f9535f9508de783566615ec016d252325a2d86c65bc88b5594de24c53d"
R29_CONTINUATION = "32eb0bb37d5d480c816d9152050086c7"


def final_tail_checkpoint(reference, store, *, mode, memory_dir, max_revision_rounds):
    """Authenticate one bounded pre-review checkpoint, with no filesystem writes."""
    from millefeuille.domain.clean_cards import validate_export
    from millefeuille.domain.clean_final import (
        directory,
        prepare,
    )
    from millefeuille.domain.clean_final import (
        verify as verify_final,
    )
    from millefeuille.domain.decisions_classification import canonical, read_bytes, sha
    from millefeuille.domain.paper_intake import completion_result
    from millefeuille.domain.postrun_reuse import _ref

    receipt = read_sealed(reference)
    require(sha(canonical(receipt["source_pins"])) == FINAL_TAIL_PRODUCER)
    require(receipt["status"] == "science-ready-not-final")
    require(receipt["final_classification"] == "not-started")
    require(receipt["zotero_writeback"] == "none")
    run = safe_path(receipt["run_dir"])
    require(reference == _ref(run / RECEIPT))
    require(
        mode
        in (
            "classified-pre-review",
            "science-ready",
            PUBLISHED_PENDING,
            RETIRED_PENDING,
            COMPLETED_PRESERVED,
        )
    )
    require(type(max_revision_rounds) is int and max_revision_rounds in (0, 1))
    memory = None if memory_dir is None else str(safe_path(memory_dir))
    if mode == COMPLETED_PRESERVED:
        checkpoint = _retired_checkpoint(
            reference, receipt, run, store, memory, max_revision_rounds
        )
        completion = _ref(run / "deferred-final-completed.json")
        require(
            completion["sha256"]
            == R36_ANCHORS[("first", "deferred-final-completed.json")][0]
        )
        require(
            verify_completed(completion)["status"]
            == "scientific-publication-verified-no-local-pdf"
        )
        return {
            **checkpoint,
            "mode": COMPLETED_PRESERVED,
            "completed_reference": completion,
        }
    if mode == RETIRED_PENDING:
        return _retired_checkpoint(
            reference, receipt, run, store, memory, max_revision_rounds
        )
    if mode == PUBLISHED_PENDING:
        return _published_checkpoint(
            reference, receipt, run, store, memory, max_revision_rounds
        )
    require(not (run / RETIREMENT_INPUT).exists())
    require(not (run / "deferred-final-completed.json").exists())
    prior_execution = None
    if (run / "deferred-final-execution.json").exists():
        require(mode == "classified-pre-review")
        history = r36_classified_history(run, current=True, boundary=True)
        require(n.safe_path(store) == history_store(history))
        prior_execution = history["execution"]
    require(not (run / "deferred-final-continuation.json").exists())
    require(not (run / "07-retention-intent.json").exists())
    require(not (run / "08-retention-completed.json").exists())
    # Only exact revision-zero native prepared bytes are local pre-review state.
    # Never exempt a whole writeback directory or a review/POST/result record.
    prepared = {}
    if mode == "classified-pre-review":
        from millefeuille.domain.clean_evidence import project
        from millefeuille.domain.manifest_lineage import validate
        from millefeuille.domain.scientific_note import prepared_note
        from millefeuille.domain.scientific_revision import note_directory

        manifest, selected, _lineage = validate(run)
        final = verify_final(prepare(run, store))
        _identity, note, payload = prepared_note(
            run, manifest, selected, project(run), final
        )
        note_root = note_directory(run, 0)
        prepared = {
            note_root / "note.html": note.encode(),
            note_root / "note-payload.json": canonical(payload),
        }
        present = {path for path in prepared if path.exists()}
        require(not present or present == set(prepared))
    require(
        not any(
            path.name.startswith("standalone-writeback-NOTE")
            for path in _checkpoint_entries(run.parent.parent)
        )
    )
    for path in _checkpoint_entries(run, recursive=True):
        require(not path.is_symlink())
        if path.is_file():
            if path in prepared:
                require(read_bytes(path) == prepared[path])
                continue
            # Empty prepared directories are not a provider dispatch. Persisted
            # review/admission/publication artifacts are a different checkpoint.
            names = "/".join(path.relative_to(run).parts).lower()
            require(
                not any(
                    token in names
                    for token in (
                        "review",
                        "correction",
                        "publication",
                        "writeback",
                        "taxonomy-tag",
                    )
                )
            )
    observations = run.parent.parent / "pipeline-observations"
    require(not observations.is_symlink())
    observed_paths = _checkpoint_entries(observations) if observations.exists() else []
    for path in observed_paths:
        require(path.is_file() and path.name.endswith(".json"))
        value = load(path)
        if value["run_dir"] == str(run):
            require(
                value["stage"]
                in ("discovery", "download", "ocr", "science", "classification")
            )
    result = {
        "science_receipt": reference,
        "mode": mode,
        "run_dir": str(run),
        "producer_source_pins_sha256": FINAL_TAIL_PRODUCER,
    }
    if mode == "science-ready":
        require(verify(reference["path"]) == receipt)
        require(not directory(run).exists())
        return result
    context = prepare(run, store)
    verify_final(context)  # Never execute/reinstall/re-export the saved Decision.
    card = validate_export(context, memory)
    expected = completion_result(
        receipt["binding"],
        run,
        load(run.parent.parent / "manifest.json")["source"]["sha256"],
    )
    expected.update(
        card=card,
        retention="local-pdfs-preserved",
        taxonomy_store=str(safe_path(store)),
    )
    require(load(run / "06-completed.json") == expected)
    expected_attempt = {
        "schema_version": "millefeuille-deferred-final-attempt/v2",
        "receipt_sha256": reference["sha256"],
        "science_receipt": reference,
        "binding": receipt["binding"],
        "source_pins": receipt["source_pins"],
        "manifest_sha256": _sha(run.parent.parent / "manifest.json"),
        "taxonomy_store": str(safe_path(store)),
        "writeback": True,
        "automatic_retry": False,
        "max_revision_rounds": max_revision_rounds,
        "memory_dir": memory,
    }
    require(load(run / "deferred-final-attempt.json") == expected_attempt)
    result.update(
        final_attempt=_ref(run / "deferred-final-attempt.json"),
        classification=_ref(run / "06-completed.json"),
        card=card,
        card_ref=_ref(card["path"]),
    )
    if prior_execution is not None:
        result["prior_execution"] = prior_execution
    return result


def _completed_reader_source(pins):
    """Read-only historical V3 provenance, never producer/continuation authority."""
    current = source_pins()
    if pins is None:
        return current
    if isinstance(pins, dict) and pins.get("schema") in {
        "millefeuille-qualified-completed-reader/v1",
        "millefeuille-qualified-standalone-publication-reader/v1",
    }:
        # Read-only historical completion compatibility, NOT execution authority.
        # A current reviewed continuation names the frozen previous producer.
        from millefeuille.domain.postrun_reuse import read_role

        n.require(
            type(pins) is dict
            and set(pins)
            == {"schema", "source_root", "source_pins", "completion", "witness"}
        )
        historical = pins["source_pins"]
        # Historical producers need not contain modules introduced by the
        # successor. Authenticate their COMPLETE frozen package instead; this
        # read-only map must never be replaced by current execution pins.
        n.require(type(historical) is dict and historical)
        for name, digest in historical.items():
            n.require(type(name) is str and type(digest) is str)
            relative = Path(name)
            n.require(not relative.is_absolute() and ".." not in relative.parts)
            n.require(relative.parts and relative.parts[0] == "millefeuille")
            n.require(relative.as_posix() == name)
            n.require(
                len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
            )
        n.require(type(pins["source_root"]) is str)
        source = safe_path(pins["source_root"])
        n.require(str(source) == pins["source_root"])
        for reference in (pins["completion"], pins["witness"]):
            n.require(type(reference) is dict and set(reference) == {"path", "sha256"})
            n.require(type(reference["path"]) is str)
            reference_path = Path(reference["path"])
            n.require(reference_path.is_absolute() and ".." not in reference_path.parts)
            n.require(reference_path.as_posix() == reference["path"])
            digest = reference["sha256"]
            n.require(
                type(digest) is str
                and len(digest) == 64
                and all(c in "0123456789abcdef" for c in digest)
            )
        physical = {
            path.relative_to(source).as_posix(): _sha(path)
            for path in sorted(
                _checkpoint_entries(source / "millefeuille", recursive=True)
            )
            if path.is_file()
            and "__pycache__" not in path.parts
            and path.suffix != ".pyc"
        }
        n.require(physical == historical)
        completed = read_role(pins["completion"])
        witness = read_role(pins["witness"])
        run = Path(pins["witness"]["path"]).parent
        n.require(Path(pins["witness"]["path"]) == run / "07-retention-intent.json")
        n.require(
            witness["successor_witness_sha256"]
            == n.digest(witness["successor_witness"])
        )
        n.require(witness["successor_witness"]["run_dir"] == str(run))
        n.require(witness["successor_witness"]["source_pins"] == historical)
        if pins["schema"] == "millefeuille-qualified-completed-reader/v1":
            n.require(
                Path(pins["completion"]["path"])
                == run / "deferred-final-completed.json"
            )
            n.require(witness["successor_witness"]["binding"] == completed["binding"])
            n.require(completed["binding"]["run_id"] == run.name)
            n.require(completed["science_receipt"]["path"] == str(run / RECEIPT))
            n.require(
                witness["successor_witness"]["chain"]["science_receipt"]
                == completed["science_receipt"]
            )
        else:
            n.require(completed["run_dir"] == str(run))
            n.require(
                completed["status"] == "scientific-publication-verified-no-local-pdf"
            )
            n.require(completed["retention_witness"] == witness["successor_witness"])
            n.require(witness["successor_witness"]["kind"] == "publication")
        return historical
    n.require(type(pins) is dict and len(pins) == 273)
    n.require(set(pins) == set(current))
    n.require(
        n.sha(n.canonical(pins))
        == "1937f0c17f9f339b601e3edb95e7de066c507cc26ca2ba19a17bc25342c65084"
    )
    return pins


def final_tail_execution(run, receipt, *, completed_reader_pins=None):
    """Qualified historical evidence remains separate from current execution."""
    from millefeuille.domain.postrun_reuse import _ref, read_role

    paths = [
        run / name
        for name in (
            "deferred-final-execution.json",
            "deferred-final-continuation.json",
        )
    ]
    present = [path for path in paths if path.exists()]
    if len(present) == 2:
        history = r36_classified_history(run)
        n.require(_ref(paths[0]) == history["execution"])
        present = [paths[1]]
    n.require(len(present) == 1)
    reference = _ref(present[0])
    value = read_role(reference)
    n.require(value["schema"] == "millefeuille-native-final-tail-execution/v1")
    n.require(value["science_receipt"] == _ref(run / RECEIPT))
    n.require(n.sha(n.canonical(receipt["source_pins"])) == FINAL_TAIL_PRODUCER)
    n.require(value["producer_source_pins_sha256"] == FINAL_TAIL_PRODUCER)
    pins = value["execution_source_pins"]
    if pins == _completed_reader_source(completed_reader_pins):
        handoff = _native_final_handoff(value["continuation_record"])
        if len([path for path in paths if path.exists()]) == 2:
            n.require(
                value["checkpoint"].get("prior_execution") == history["execution"]
            )
    elif reference["sha256"] == R36_EXECUTION:
        history = r36_classified_history(run)
        n.require(reference == history["execution"])
        handoff = _native_final_handoff(history["handoff"])
        n.require(n.digest(pins) == R36_SOURCE)
    else:
        n.require(reference["sha256"] == R29_EXECUTION)
        n.require(len(pins) == 273 and set(pins) == set(source_pins()))
        n.require(n.sha(n.canonical(pins)) == R29_SOURCE)
        handoff = _r29_handoff(value["continuation_record"])
    n.require(value["automatic_retry"] is False)
    n.require(handoff["schema"] == "millefeuille-native-final-tail-continuation/v1")
    n.require(handoff["execution_source_pins"] == pins)
    n.require(
        value["checkpoint"]
        == handoff["final_checkpoint"][receipt["binding"]["item_key"]]
    )
    return reference


def _native_final_handoff(reference):
    """Read the actual ordinary begin() contract, not future policy fields."""
    from millefeuille.domain.ordinary_continue import FINAL_TAIL_STATE
    from millefeuille.domain.postrun_reuse import read_role

    path = n.safe_path(reference["path"])
    n.require(path.name == "final-tail-continuation.json")
    value = read_role(reference)
    n.require(value["schema"] == "millefeuille-native-final-tail-continuation/v1")
    n.require(value["outcome"] == FINAL_TAIL_STATE)
    n.require(value["download_checkpoint"] is None and value["ocr_checkpoint"] is None)
    n.require(value["raw_pdf_get"] == "preserved; download/OCR/science must not repeat")
    n.require(
        value["basis"]
        == (
            "verified completed science; completed Decision reused; "
            "exact no-review boundary"
        )
    )
    return value


def _r29_handoff(reference):
    n.require(reference["sha256"] == R29_HANDOFF)
    path = n.safe_path(reference["path"])
    n.require(path.name == "final-tail-continuation.json")
    n.require(path.parent.name == R29_CONTINUATION)
    value = _native_final_handoff(reference)
    pins = value["execution_source_pins"]
    n.require(len(pins) == 273 and set(pins) == set(source_pins()))
    n.require(n.sha(n.canonical(pins)) == R29_SOURCE)
    return value


def r29_history_guard(intent):
    """Qualified native guard, not a parent diagnostic or a new clearance."""
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.postrun_reuse import _ref, read_role

    parent = n.safe_path(intent["path"]).parent
    folder = parent / "continuations" / R29_CONTINUATION
    handoff_ref = _ref(folder / "final-tail-continuation.json")
    handoff = _r29_handoff(handoff_ref)
    n.require(handoff["intent"] == intent)
    guard_ref = _ref(folder / "retained-guard.json")
    n.require(guard_ref["sha256"] == R29_GUARD)
    guard = read_role(guard_ref)
    n.require(guard["schema"] == "millefeuille-retained-deny-snapshot/v1")
    # capture() emits no map: its fully pinned typed handoff carries the map.
    pin(guard["continuation_record"])
    n.require(guard["config"]["invocation_intent"] == handoff["intent"])
    n.require(guard["config"]["selection_ref"] == handoff["selection"])
    n.require(
        all(
            guard["continuation_record"][k] == handoff_ref[k]
            for k in ("path", "sha256")
        )
    )
    return handoff_ref, handoff, guard_ref, guard


RETIRED_PENDING = "retirement-complete-final-pending"
COMPLETED_PRESERVED = "completed-preserved"
R33_SOURCE = "e9bdaf926bcfdaffb6db2554d2bd980d4ce24ed6ade747179ca785cf391e9437"
R33_RETIREMENT = "8bdc77b09f17073dfa0bff346e644a36786c0e79d9ce766fee8edb64fd8564c7"
R33_HANDOFF = "5385fc6aa63598ec783b75774a01e7eab1462e624d49bb4e351b91fcf0180671"
R33_GUARD = "e8d8e9744f516c9d66da7147f396a434f8945d8f39012237c5af7626ddbb4473"
R33_RETENTION_INTENT = (
    "38d9d504a4d0030610162e5857eb7f56ff22ead6561c81dba3fdaa8ebbec575c"
)
R33_RETENTION_DONE = "aebbdfd1044034cf203211e5ea2abb49793d7d6bd4ffab6ce9fad6fa5f1ab304"


def retirement_reader_pins(run, value, *, completed_reader_pins=None):
    """Exact completed R33 evidence only; never prospective authority."""
    from millefeuille.domain.postrun_reuse import _ref

    pins = value["execution_source_pins"]
    if pins != _completed_reader_source(completed_reader_pins):
        n.require(len(pins) == 273 and set(pins) == set(source_pins()))
        n.require(n.sha(n.canonical(pins)) == R33_SOURCE)
        n.require(n.sha(n.canonical(value)) == R33_RETIREMENT)
        n.require(_ref(run / RETIREMENT_INPUT)["sha256"] == R33_RETIREMENT)
        n.require(
            _ref(run / "07-retention-intent.json")["sha256"] == R33_RETENTION_INTENT
        )
        n.require(
            _ref(run / "08-retention-completed.json")["sha256"] == R33_RETENTION_DONE
        )
        n.require(value["continuation_record"]["sha256"] == R33_HANDOFF)
        n.require(value["current_guard"]["sha256"] == R33_GUARD)
    return pins


def _retirement_authority(value, receipt, prefix):
    import math

    from millefeuille.domain.ordinary_continue import state_ref
    from millefeuille.domain.ordinary_ocr_continue import native_reference
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.postrun_reuse import read_role

    _completion_shape(prefix)
    n.require("retirement_execution" not in prefix)
    n.require(value["schema"] == "millefeuille-native-retirement-execution/v1")
    n.require(value["binding"] == receipt["binding"])
    n.require(value["writeback"] is True and value["keep_pdf"] is False)
    n.require(value["automatic_retry"] is False)
    reader_pins = retirement_reader_pins(n.safe_path(receipt["run_dir"]), value)
    checkpoint = value["checkpoint"]
    n.require(checkpoint["mode"] == PUBLISHED_PENDING)
    n.require(checkpoint["publication_prefix"] == prefix)
    n.require(checkpoint["science_receipt"] == prefix["science_receipt"])
    n.require(checkpoint["source_pins"] == receipt["source_pins"])
    n.require(checkpoint["original_execution"] == value["original_execution"])
    n.require(value["original_execution"] == prefix["final_tail_execution"])
    n.require(value["original_execution"]["sha256"] == R29_EXECUTION)
    original = read_role(value["original_execution"])
    n.require(value["original_handoff"] == original["continuation_record"])
    n.require(checkpoint["original_handoff"] == value["original_handoff"])
    old = _r29_handoff(value["original_handoff"])
    handoff = _native_final_handoff(value["continuation_record"])
    n.require(handoff["execution_source_pins"] == reader_pins)
    key = receipt["binding"]["item_key"]
    n.require(handoff["final_checkpoint"][key] == checkpoint)
    n.require(len(handoff["final_checkpoint"]) == 2)
    n.require(
        all(
            c["mode"] == "science-ready"
            for k, c in handoff["final_checkpoint"].items()
            if k != key
        )
    )
    n.require(
        handoff["intent"] == old["intent"] and handoff["selection"] == old["selection"]
    )
    _href, _old, _gref, old_guard = r29_history_guard(old["intent"])
    guard = read_role(value["current_guard"])
    folder = Path(value["continuation_record"]["path"]).parent
    n.require(value["current_guard"]["path"] == str(folder / "retained-guard.json"))
    n.require(guard["schema"] == "millefeuille-retained-deny-snapshot/v1")
    # This immutable guard ref pins the already verified current-map handoff.
    pin(guard["continuation_record"])
    n.require(
        native_reference(guard["continuation_record"])
        == native_reference(value["continuation_record"])
    )
    n.require(
        {k: v for k, v in guard["config"].items() if k != "held_output_dir"}
        == {k: v for k, v in old_guard["config"].items() if k != "held_output_dir"}
    )
    n.require(guard["config"]["held_output_dir"] == str(folder / "held"))
    n.require(
        old_guard["config"]["held_output_dir"]
        == str(Path(value["original_handoff"]["path"]).parent / "held")
    )
    config = guard["config"]
    n.require(config["writeback"] is True and config["keep_pdf"] is False)
    n.require(config["invocation_intent"] == handoff["intent"])
    n.require(config["selection_ref"] == handoff["selection"])
    n.require(value["handoff_intent"]["path"] == str(folder / "handoff-intent.json"))
    n.require(
        value["handoff_completed"]["path"] == str(folder / "handoff-completed.json")
    )
    opening, completed = (
        read_role(value[k]) for k in ("handoff_intent", "handoff_completed")
    )
    n.require(
        opening["same_invocation"] == completed["same_invocation"] == handoff["intent"]
    )
    n.require(
        native_reference(completed["final_tail"])
        == native_reference(value["continuation_record"])
    )
    n.require(opening["prior_workers_drained"] is True)
    n.require(opening["fences"] == completed["fences"])
    credential_binding = value.get("credential_epoch_binding")
    if credential_binding is None:
        n.require(value["deadline"] == opening["credential_expires_at"])
    else:
        from millefeuille.domain.native_credential_epochs import (
            verify_retirement_epoch_binding,
        )

        deadline = verify_retirement_epoch_binding(
            credential_binding,
            run=receipt["run_dir"],
            binding=receipt["binding"],
            guard=value["current_guard"],
            intent=handoff["intent"],
            selection=handoff["selection"],
        )
        n.require(value["deadline"] == deadline)
    n.require(
        type(value["deadline"]) in (int, float)
        and math.isfinite(value["deadline"])
        and value["deadline"] > 0
    )
    if not (Path(receipt["run_dir"]) / "08-retention-completed.json").exists():
        import time

        n.require(time.time() < value["deadline"])
    intent = read_role(handoff["intent"])
    fences = opening["fences"]
    n.require(isinstance(fences, dict) and set(fences) == set(intent["keys"]))
    for item, reference in fences.items():
        path = (
            Path(config["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (config["library_id"] + "-" + item + ".json")
        )
        n.require(Path(reference["path"]) == path and state_ref(path) == reference)
        owner = read_role(reference)
        n.require(owner["authority_sha256"] == handoff["intent"]["sha256"])
        n.require(owner["output_dir"] == config["output_dir"])


def retirement_execution(run, receipt, prefix):
    from millefeuille.domain.postrun_reuse import _ref, read_role

    path = run / RETIREMENT_INPUT
    if not path.exists():
        return None
    reference = _ref(path)
    _retirement_authority(read_role(reference), receipt, prefix)
    return reference


def _retired_checkpoint(reference, receipt, run, store, memory, rounds):
    from millefeuille.domain.clean_retention import committed_chain
    from millefeuille.domain.postrun_reuse import _ref, read_role

    n.require(rounds == 1 and type(rounds) is int)
    chain = committed_chain(run)
    marker = _ref(run / RETIREMENT_INPUT)
    value = read_role(marker)
    n.require(marker["sha256"] == R33_RETIREMENT)
    n.require(chain["retirement_execution"] == marker)
    original = value["checkpoint"]
    n.require(original["mode"] == PUBLISHED_PENDING)
    n.require(
        original["publication_prefix"]
        == {k: v for k, v in chain.items() if k != "retirement_execution"}
    )
    n.require(original["science_receipt"] == reference)
    successor = load(run / "07-retention-intent.json")["successor_witness"]
    n.require(successor["result_inputs"]["taxonomy_store"] == str(n.safe_path(store)))
    n.require(chain["memory_dir"] == str(memory))
    n.require(chain["max_revision_rounds"] == rounds)
    path = run / "deferred-final-completed.json"
    if path.exists():
        expected = completion_value(chain, keep_pdf=False, successor=successor)
        n.require(verify_completed(_ref(path)) == expected)
    else:
        n.require(not path.is_symlink())
    return {
        **original,
        "mode": RETIRED_PENDING,
        "retirement_execution": marker,
        "retention_intent": _ref(run / "07-retention-intent.json"),
        "retention_completed": _ref(run / "08-retention-completed.json"),
    }


def _complete_retired(reference, checkpoint, continuation_record):
    """Normal native finalize: local canonical completion only, no retirement."""
    from millefeuille.domain.clean_retention import committed_chain
    from millefeuille.domain.deferred_execution import _ACTIVE, admit_path, publishing
    from millefeuille.domain.ordinary_ocr_continue import native_reference
    from millefeuille.domain.ordinary_retained import pin
    from millefeuille.domain.postrun_reuse import _ref, read_role

    run = n.safe_path(checkpoint["run_dir"])
    active = _ACTIVE.get()
    n.require(active is not None and active.paper == str(run.parent.parent))
    n.require(active.stages == ("finalize",))
    n.require(active.download_context["final_checkpoint"] == checkpoint)
    wire = n.parse(active.child_scope)
    guard = read_role(wire["retained_guard"])
    pin(guard["continuation_record"])
    n.require(native_reference(guard["continuation_record"]) == continuation_record)
    handoff = _native_final_handoff(continuation_record)
    n.require(handoff["execution_source_pins"] == source_pins())
    marker = read_role(checkpoint["retirement_execution"])
    previous = _native_final_handoff(marker["continuation_record"])
    n.require(handoff["intent"] == previous["intent"])
    n.require(handoff["selection"] == previous["selection"])
    key = read_role(checkpoint["retention_intent"])["binding"]["item_key"]
    n.require(handoff["final_checkpoint"][key] == checkpoint)
    n.require(guard["config"]["invocation_intent"] == handoff["intent"])
    n.require(guard["config"]["selection_ref"] == handoff["selection"])
    n.require(guard["reservation_continuations"][key]["final_checkpoint"] == checkpoint)
    admit_path(run, "finalize")
    n.require(checkpoint["science_receipt"] == _ref(reference))
    n.require(checkpoint["retention_intent"] == _ref(run / "07-retention-intent.json"))
    n.require(
        checkpoint["retention_completed"] == _ref(run / "08-retention-completed.json")
    )
    chain = committed_chain(run)
    n.require(chain["retirement_execution"] == checkpoint["retirement_execution"])
    successor = load(run / "07-retention-intent.json")["successor_witness"]
    value = completion_value(chain, keep_pdf=False, successor=successor)
    path = run / "deferred-final-completed.json"
    if not path.exists():
        n.require(not path.is_symlink())
        with publishing(path):
            admit_path(run, "finalize")
            _save(path, value)
    verified = verify_completed(_ref(path))
    n.require(verified == value)
    return verified


def _published_checkpoint(reference, receipt, run, store, memory, rounds):
    from millefeuille.domain.postrun_reuse import _ref, read_role

    n.require(rounds == 1 and type(rounds) is int)
    for name in (
        RETIREMENT_INPUT,
        "07-retention-intent.json",
        "08-retention-completed.json",
        "deferred-final-completed.json",
    ):
        path = run / name
        n.require(not path.exists() and not path.is_symlink())
    original = final_tail_execution(run, receipt)
    n.require(original["sha256"] == R29_EXECUTION)
    execution = read_role(original)
    old = _r29_handoff(execution["continuation_record"])
    n.require(
        old["final_checkpoint"][receipt["binding"]["item_key"]]["mode"]
        == "classified-pre-review"
    )
    attempt_path = run / "deferred-final-attempt.json"
    attempt = load(attempt_path)
    n.require(Path(attempt["taxonomy_store"]) == safe_path(store))
    n.require(
        attempt["max_revision_rounds"] == rounds and attempt["memory_dir"] == memory
    )
    n.require(attempt["science_receipt"] == reference)
    prefix = completion_chain(
        reference["path"], writeback=True, max_revision_rounds=rounds
    )
    n.require(
        prefix["admissions_verified"] is True
        and prefix["fresh_independent_readback"] is True
    )
    n.require(prefix["execution_authority"] is False)
    n.require(prefix["final_tail_execution"] == original)
    n.require(
        type(prefix["card_revision"]) is int
        and prefix["card_revision"] == prefix["revision"] == 0
    )
    return {
        "mode": PUBLISHED_PENDING,
        "run_dir": str(run),
        "science_receipt": reference,
        "producer_source_pins_sha256": FINAL_TAIL_PRODUCER,
        "source_pins": receipt["source_pins"],
        "original_execution": original,
        "original_handoff": execution["continuation_record"],
        "attempt_ref": _ref(attempt_path),
        "memory_dir": memory,
        "max_revision_rounds": rounds,
        "publication_prefix": prefix,
    }


def _retire_published(receipt_path, receipt, run, store, checkpoint, continuation):
    from millefeuille.domain.clean_retention import finish
    from millefeuille.domain.deferred_execution import admit_path, publishing
    from millefeuille.domain.final_durability import sync
    from millefeuille.domain.pipeline_guards import check_pause
    from millefeuille.domain.postrun_reuse import _ref, read_role

    check_pause(run.parent.parent.parent / "PAUSE")
    admit_path(run)
    n.require(
        final_tail_checkpoint(
            _ref(receipt_path),
            store,
            mode=PUBLISHED_PENDING,
            memory_dir=checkpoint["memory_dir"],
            max_revision_rounds=1,
        )
        == checkpoint
    )
    folder = Path(continuation["path"]).parent
    opening = _ref(folder / "handoff-intent.json")
    value = {
        "schema": "millefeuille-native-retirement-execution/v1",
        "binding": receipt["binding"],
        "continuation_record": continuation,
        "checkpoint": checkpoint,
        "original_execution": checkpoint["original_execution"],
        "original_handoff": checkpoint["original_handoff"],
        "execution_source_pins": source_pins(),
        "current_guard": _ref(folder / "retained-guard.json"),
        "handoff_intent": opening,
        "handoff_completed": _ref(folder / "handoff-completed.json"),
        "deadline": read_role(opening)["credential_expires_at"],
        "keep_pdf": False,
        "writeback": True,
        "automatic_retry": False,
    }
    from millefeuille.domain.native_credential_epochs import retirement_epoch_binding

    credential_binding = retirement_epoch_binding(
        run,
        receipt["binding"],
        guard=value["current_guard"],
        intent=read_role(opening)["same_invocation"],
        selection=read_role(read_role(opening)["same_invocation"])["selection"],
    )
    if credential_binding is not None:
        value["credential_epoch_binding"] = credential_binding
        value["deadline"] = credential_binding["deadline"]
    prefix = checkpoint["publication_prefix"]
    _retirement_authority(value, receipt, prefix)
    with publishing(run / RETIREMENT_INPUT):
        _save(run / RETIREMENT_INPUT, value)
    chain = completion_chain(receipt_path, writeback=True, max_revision_rounds=1)
    attempt = read_role(checkpoint["attempt_ref"])
    result = {
        **load(run / "06-completed.json"),
        "status": completion_value(chain, keep_pdf=True)["status"],
        "card": chain["card"],
        "revision": chain["card_revision"],
        "taxonomy_store": attempt["taxonomy_store"],
        "publication": {"note_key": chain["note_key"]},
    }
    admit_path(run)
    result = finish(
        run,
        result,
        keep_pdf=False,
        publication=True,
        max_revision_rounds=1,
        completion_receipt=receipt_path,
    )
    n.require(result["retention_witness"]["chain"] == chain)
    completed = completion_value(
        chain, keep_pdf=False, successor=result["retention_witness"]
    )
    n.require(
        completed["status"] == result["status"]
        and completed["retention"] == result["retention"]
    )
    _save(run / "deferred-final-completed.json", completed)
    sync(run)
    verify_completed(_ref(run / "deferred-final-completed.json"))
    return result


# Exact installed R36 own-CAS failure: historical evidence, never execution authority.
R36_SOURCE = "1d92769a02aa03f6b5096dddf03f16d7f4d56718d3598770650611026b3c264c"
R36_GUARD = "e87dad62a119c5483762309bbf4f0ae1111739c9e28eb50b484a5999388b1924"
R36_HANDOFF = "49ec6eab4a80a713ce2bcff27415eb5e70381876ae454fd3be9e775543719fc9"
R36_EXECUTION = "d6bbaa2f3624dd753c61d6410a26633745cb36953cb122b2937ae24c394ac112"
R36_ANCHORS = {
    ("first", "07-retention-intent.json"): (
        "38d9d504a4d0030610162e5857eb7f56ff22ead6561c81dba3fdaa8ebbec575c",
        "defb04806bb4fd8e7325df8bc1e1d55de1c1d86511712d45c6357e16109bf1fc",
    ),
    ("first", "08-retention-completed.json"): (
        "aebbdfd1044034cf203211e5ea2abb49793d7d6bd4ffab6ce9fad6fa5f1ab304",
        "2f24781e28b6fe40d4010ae6eac279861a60aac6dd16fb40bf92c40fb0126a4e",
    ),
    ("first", "deferred-final-completed.json"): (
        "56314446b154a1c6d57343009a5b04fe55110b46d9285b557fcd2adb8f3cfc17",
        "930cc2c1540f35f91f8584caa4413a1e0d93f7d35d416db406bb307ce1a0e3f3",
    ),
    ("first", "deferred-retirement-execution.json"): (
        "8bdc77b09f17073dfa0bff346e644a36786c0e79d9ce766fee8edb64fd8564c7",
        "e7c45a129b6cf8c907495f21c6a2ec01e2cdae7c2e88e4eda2b7f56cc369f409",
    ),
    ("handoff", "final-tail-continuation.json"): (
        "49ec6eab4a80a713ce2bcff27415eb5e70381876ae454fd3be9e775543719fc9",
        "f80ed7aa61c0f61a4cc7eca3e7f3034825a699fb6846e94cc4de8958575be0b4",
    ),
    ("handoff", "handoff-completed.json"): (
        "7ecaccea055a3fb6b3947d53a1a3d02cfeff2ec71977174feb1d7ed0c935eacb",
        "c2e90cf364a2280e1bf708ca34c14902ca1d96523680487e5ac699bf862190db",
    ),
    ("handoff", "handoff-intent.json"): (
        "ca99f123f6138c2f5765bd6b8126aca2aa3a071f096dd88a9277f64ea9d61e5a",
        "85f42f57e519372dd30b8f056129ba2785dae9c35c83968e3a43e54614fda914",
    ),
    ("handoff", "result.json"): (
        "0f96598fd71554ab4acaa86e0b4e0d82ffd04f5f771dfdece82a8444ea5e919e",
        "49b8026574747c8135ad046e96c6b7bae71a963a8c2397bfa63445d61448ac4e",
    ),
    ("handoff", "retained-guard.json"): (
        "e87dad62a119c5483762309bbf4f0ae1111739c9e28eb50b484a5999388b1924",
        "47cea53dc301210d08f8cd92119e204bb0b38fcdfd58b4d5cfc96223bacb06d3",
    ),
    ("paper", "decisions/clean-final-v1/final.json"): (
        "c6c404bd8da38dc0f5993bb8b5fa61e8c709f921444ff34e9a7b0af6b746a346",
        "3fa2f72c54245e91e1b7c88d585367e455f33e0f1be7a4e874205c445b9752ce",
    ),
    ("paper", "decisions/clean-final-v1/http.json"): (
        "f733c5c0efa97639201ef91b6975c05e4cdf993631456f1f04782ede6a99123f",
        "ead67d695ecf9ee408e6a3252199774c57e62b4fd83a2e91419e939891daa94b",
    ),
    ("paper", "decisions/clean-final-v1/installation.json"): (
        "32752b2244a613542b5424157b2d06fca4def1fcdd87a2518dcea1be0a102f39",
        "a4eb7f6686f026109ebc1238a9dae21036da7e425afeffe91f4104649b1d7ba2",
    ),
    ("paper", "decisions/clean-final-v1/intent.json"): (
        "b02258f3397cd1cc3a510d126553e98cdd80bd5bc46c64488412f221f43ef0d0",
        "357e7ce1507780efdbf8d0c308f7785ea8415aea22e3adc2b30a2bbe4510cbb5",
    ),
    ("paper", "decisions/clean-final-v1/selected-taxonomy.json"): (
        "19f188ea588b2ccae73cfd75802b6fe7c8c20b21eb9afe364a612e4049b8b58f",
        "4b6e6f9f3409fc7904119972b351701203dc3d148e9bf1e9b0e281e3eb2b99a4",
    ),
    ("paper", "decisions/clean-final-v1/taxonomy-lock.json"): (
        "07dcc74b653658c882f16ce535073f3de4d0175f0a62ef247917807eab9ce3c0",
        "3892aaf8aa3def1dfd48f990d8b3b8a60f94441dfed38a7936dd6a1e8a6d4d59",
    ),
    ("paper", "decisions/clean-final-v1/transition.json"): (
        "32752b2244a613542b5424157b2d06fca4def1fcdd87a2518dcea1be0a102f39",
        "d43d7af4bb7c65239813eb82139d8e04fa1524bd13e6f18253477ad8d1dcbf88",
    ),
    ("run", "05-science-ready-not-final.json"): (
        "d2536e5923787a849d586f759d909a1e5df3029f4c80f1322efe3901efaf7335",
        "953df537d1265fff18f57ea79648cb68b56240d81593840b58d17a525e532eba",
    ),
    ("run", "06-completed.json"): (
        "8e886e1fb6f6ff20c49ad220c6e8e7b5a042d19e0ba15a1d2acf499c8197eabe",
        "d59ffbb28558c3e11b20cc1a35f62ca3eec9dd6a0ecb5e0ba89642567ddb6ad7",
    ),
    ("run", "deferred-final-attempt.json"): (
        "69a06dc8edd95cb3d46e0fed59702b2eb9b3f7d8525d1b1a0838e3b20d013e15",
        "fa1bf415a7c808aa0339fa160aa107c715f0a56347a433b0a22daedb691b0249",
    ),
    ("run", "deferred-final-execution.json"): (
        "d6bbaa2f3624dd753c61d6410a26633745cb36953cb122b2937ae24c394ac112",
        "c34339c76db2fe8e9b3a0f67060c10c9602a885e69b6d4a43086dd742d4750e8",
    ),
    (
        "store",
        (
            ".adoption-b02258f3397cd1cc3a510d126553e98cdd80bd5bc46c64488412f221f43ef0"
            "d0.json"
        ),
    ): (
        "32752b2244a613542b5424157b2d06fca4def1fcdd87a2518dcea1be0a102f39",
        "010e2d35397e9bfe92c33130397c6024f9cb615cbba9d7c8a084cf64f07cc8eb",
    ),
    ("store", "current.json"): (
        "17fa3e2dd591ea135927dfc2414c7de67b14d25fb450d76527061a98ff6c76d6",
        "4bcaf5cefdb466f904f9aaee0a3949da0d1992583576b0e9d20cdc45638f412c",
    ),
}
R36_CLASSIFIED_FILES = {
    (
        "memory",
        (
            "clean-43d0f0afbfd44928ad572c5fe7c32059/version-a20a73f7429c75386ec514e17"
            "f9271b9/c6c404bd8da38dc0f5993bb8b5fa61e8c709f921444ff34e9a7b0af6b746a346"
            ".md"
        ),
    ): "bde43ad7e7d86dc8c425182da990e9414007f2033f569facfae4b6db59c73b21",
    (
        "paper",
        "decisions/clean-final-v1/category-request.json",
    ): "e2dc03a8e4d5edfd6218f208e74056d76d57b271e75c69c1cf77a2a48f9bf6d0",
    (
        "paper",
        "decisions/clean-final-v1/category-request.json.admission/000001.json",
    ): "5fe9968af11419e0db731b791a9a7dfd5085889f3b52db7e7e489ba2a40c7228",
    (
        "paper",
        "decisions/clean-final-v1/category-response.json",
    ): "0e9179e149093a68da7e7dd105adf4692da72570638cfbfeb39bdd008c3734e1",
    (
        "paper",
        "decisions/clean-final-v1/final.json",
    ): "3fa2f72c54245e91e1b7c88d585367e455f33e0f1be7a4e874205c445b9752ce",
    (
        "paper",
        "decisions/clean-final-v1/http.json",
    ): "ead67d695ecf9ee408e6a3252199774c57e62b4fd83a2e91419e939891daa94b",
    (
        "paper",
        "decisions/clean-final-v1/installation.json",
    ): "a4eb7f6686f026109ebc1238a9dae21036da7e425afeffe91f4104649b1d7ba2",
    (
        "paper",
        "decisions/clean-final-v1/intent.json",
    ): "357e7ce1507780efdbf8d0c308f7785ea8415aea22e3adc2b30a2bbe4510cbb5",
    (
        "paper",
        "decisions/clean-final-v1/request.json",
    ): "c6f13eef1b066f6e84aaa94df4bf2d13d4701e9fe0b3d0b1d4a64fe337c2350c",
    (
        "paper",
        "decisions/clean-final-v1/request.json.admission/000001.json",
    ): "0f8d5db3ca159b24bd9f65fa93011da196e9fbdb26c0559b5772d2be40f4ed2b",
    (
        "paper",
        "decisions/clean-final-v1/response.json",
    ): "a6892caa217d22a439626d822ca24ce32485df5037ed6b8a9c7a7932dc6c5cf4",
    (
        "paper",
        "decisions/clean-final-v1/selected-taxonomy.json",
    ): "4b6e6f9f3409fc7904119972b351701203dc3d148e9bf1e9b0e281e3eb2b99a4",
    (
        "paper",
        "decisions/clean-final-v1/taxonomy-lock.json",
    ): "3892aaf8aa3def1dfd48f990d8b3b8a60f94441dfed38a7936dd6a1e8a6d4d59",
    (
        "paper",
        "decisions/clean-final-v1/transition.json",
    ): "d43d7af4bb7c65239813eb82139d8e04fa1524bd13e6f18253477ad8d1dcbf88",
    (
        "run",
        "06-completed.json",
    ): "d59ffbb28558c3e11b20cc1a35f62ca3eec9dd6a0ecb5e0ba89642567ddb6ad7",
    (
        "run",
        "scientific-writeback/note-payload.json",
    ): "4a1978e7ff10e8e07cd1875bb71ff3c678030393693f2e578c1a44c3c7872345",
    (
        "run",
        "scientific-writeback/note.html",
    ): "d3ef563bdc561288440a64ded2568fe2bec6c1a5603b877079b0de3ee3e2d716",
}
R36_CLASSIFIED_DIRS = {
    ("memory", "clean-43d0f0afbfd44928ad572c5fe7c32059"): (
        "324fff4b6ae49a04da1f49a9618bd2221ff5e93244fd1c052c725e2a153509d6",
        "0d27034dc1008d25b96494657da2deb62c14717b4e9adc8357fe185522504951",
    ),
    (
        "memory",
        (
            "clean-43d0f0afbfd44928ad572c5fe7c32059/version-a20a73f7429c75386ec514e17"
            "f9271b9"
        ),
    ): (
        "e9b659bb7fe4da9a3e9cec7cdbd6be6551bb6ca1916366c7786d2d31f02a7d2b",
        "760ffe9ac33f46a348ce64aadef2b3aeefa6537a5b8b28af997b4e794b383cfa",
    ),
    ("paper", "decisions"): (
        "a7362a444367d5655a5a82ac255f23053cff5c5d7069ca19191b1c482dfedd37",
        "38e41a186f4a4266cd41b2ebd82c32f53e898f2b3ba0cb51c1f9d6d20a37e1c2",
    ),
    ("paper", "decisions/clean-final-v1"): (
        "f4981ff302724ea785b9a03d1a1de9d7e61b80a12bb9faad4178adbaa2bd49a8",
        "95b5ab7cd38570bdb7a419ade95d41203c3f4ee3fa4b5fb852cdf8a268427416",
    ),
    ("paper", "decisions/clean-final-v1/category-attempt"): (
        "9201681f7cf5eb6d54f5e82e499efc513021d49eec38a83931ba6b82eb0a85d8",
        "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
    ),
    ("paper", "decisions/clean-final-v1/category-request.json.admission"): (
        "78a6b5e286c85a664a975d8f768ece69cb8946e3c8a6687cd16a61a7c670f1dd",
        "7af4c5171c02d56ca50ea9eee5a13f0ae8ee693f65f3413e300408e4a6cf5c4a",
    ),
    ("paper", "decisions/clean-final-v1/request.json.admission"): (
        "4072372c784fbb0d7ab26bbad100401aa67591f153cf747b583dc14520883b2f",
        "7af4c5171c02d56ca50ea9eee5a13f0ae8ee693f65f3413e300408e4a6cf5c4a",
    ),
    ("paper", "decisions/supplemental-category-v1"): (
        "cef978ab5f08d88c42ba874dd327c37a749a654c3c0054abf50d5f752df45293",
        "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
    ),
    ("run", "scientific-writeback"): (
        "79d0557a806ccdea158a6ec9097ae0d14b678f8026369c2740e73e54a9128403",
        "696379d6f9cdcc5bf8576c741aa36c6fa98cc0d22fb92b221843e03dbc9a0099",
    ),
}
# Private historical data is supplied only by the native protected-input scope.


def r36_classified_history(run, *, current=False, boundary=False):
    """One exact admitted historical Decision/CAS; not a source-map exemption."""
    from millefeuille.domain.clean_final import (
        directory,
        prepare,
    )
    from millefeuille.domain.clean_final import (
        verify as verify_final,
    )
    from millefeuille.domain.ordinary_retained import directory_ref, pin, ref
    from millefeuille.domain.postrun_reuse import _ref, read_role

    run = safe_path(run)
    execution_ref = _ref(run / "deferred-final-execution.json")
    require(execution_ref["sha256"] == R36_EXECUTION)
    execution = read_role(execution_ref)
    handoff_ref = execution["continuation_record"]
    require(handoff_ref["sha256"] == R36_HANDOFF)
    handoff = _native_final_handoff(handoff_ref)
    folder = Path(handoff_ref["path"]).parent
    guard_ref = _ref(folder / "retained-guard.json")
    require(guard_ref["sha256"] == R36_GUARD)
    guard = read_role(guard_ref)
    config = guard["config"]
    pin(guard["continuation_record"])
    require(
        all(
            guard["continuation_record"][field] == handoff_ref[field]
            for field in ("path", "sha256")
        )
    )
    require(handoff["intent"] == config["invocation_intent"])
    require(handoff["selection"] == config["selection_ref"])
    pins = execution["execution_source_pins"]
    require(pins == handoff["execution_source_pins"])
    require(len(pins) == 273 and set(pins) == set(source_pins()))
    require(n.digest(pins) == R36_SOURCE)
    require(execution["automatic_retry"] is False)
    receipt = n.load(run / RECEIPT)
    key = receipt["binding"]["item_key"]
    require(key == max(p["item_key"] for p in guard["rows"]))
    require(execution["science_receipt"] == _ref(run / RECEIPT))
    require(execution["checkpoint"] == handoff["final_checkpoint"][key])
    require(execution["checkpoint"]["mode"] == "science-ready")
    require(guard["reservation_continuations"][key]["run"] == str(run))
    first_key = min(p["item_key"] for p in guard["rows"])
    first_run = Path(guard["reservation_continuations"][first_key]["run"])
    bases = {
        "run": run,
        "paper": run.parent.parent,
        "store": Path(config["taxonomy_store"]),
        "memory": Path(config["memory_dir"]),
        "handoff": folder,
        "first": first_run,
    }
    anchors, files, directories = {}, {}, {}
    for (base, relative), (expected_sha, custody_sha) in R36_ANCHORS.items():
        path = bases[base] / relative
        if path == bases["store"] / "current.json":
            continue  # historical predecessor/successor handled explicitly below
        record = ref(path)
        require(record["sha256"] == expected_sha and n.digest(record) == custody_sha)
        anchors[(base, relative)] = record
    for (base, relative), custody_sha in R36_CLASSIFIED_FILES.items():
        record = ref(bases[base] / relative)
        require(n.digest(record) == custody_sha)
        files[record["path"]] = record
    for (base, relative), (custody_sha, children_sha) in R36_CLASSIFIED_DIRS.items():
        path = bases[base] / relative
        record = directory_ref(path)
        require(n.digest(record) == custody_sha)
        if boundary:
            require(n.digest(_history_children(path)) == children_sha)
        directories[record["path"]] = record
    context = prepare(run, bases["store"])
    verify_final(context)
    root = directory(run)
    transition = n.load(root / "transition.json")
    require(transition == n.load(root / "installation.json"))
    adoption = bases["store"] / (".adoption-" + context["binding_sha256"] + ".json")
    require(transition == n.load(adoption))
    lock = n.load(root / "taxonomy-lock.json")
    successor = lock["registry_snapshot"]
    require(transition["binding_sha256"] == context["binding_sha256"])
    require(transition["final_sha256"] == _ref(root / "final.json")["sha256"])
    require(transition["lock_sha256"] == _ref(root / "taxonomy-lock.json")["sha256"])
    require(transition["predecessor"] == context["registry"]["content_identity"])
    require(transition["successor"] == successor["content_identity"])
    require(
        transition["proposal_sha256"] == _ref(root / "category-response.json")["sha256"]
    )
    previous = handoff["taxonomy_noop_cas"]
    pointer_path = str(bases["store"] / "current.json")
    predecessor = [p for p in guard["pins"] if p["path"] == pointer_path]
    require(predecessor == [previous["new_pointer"]])
    require(
        predecessor[0]["sha256"]
        == n.digest(
            {
                k: context["registry"][k]
                for k in ("taxonomy_version", "content_identity")
            }
        )
    )
    successor_pointer = {
        **protected_value("R36_SUCCESSOR_POINTER"),
        "path": pointer_path,
    }
    expected_pointer = {
        k: successor[k] for k in ("taxonomy_version", "content_identity")
    }
    require(n.digest(expected_pointer) == successor_pointer["sha256"])
    if current:
        pin(successor_pointer)
        require(n.load(pointer_path) == expected_pointer)
    for version in (context["registry"], successor):
        path = bases["store"] / (version["taxonomy_version"] + ".json")
        require(n.load(path) == version)
        if version == successor:
            require(_sha(path) == n.digest(version))
            files[str(path)] = ref(path)
    files[str(adoption)] = ref(adoption)
    # Preserve the actual first canonical completion; independently verify it.
    completion = _ref(first_run / "deferred-final-completed.json")
    require(
        verify_completed(completion)["status"]
        == "scientific-publication-verified-no-local-pdf"
    )
    return {
        "schema": "millefeuille-r36-classified-own-cas-history/v1",
        "run_dir": str(run),
        "guard": guard_ref,
        "handoff": handoff_ref,
        "execution": execution_ref,
        "first_completion": completion,
        "old_pointer": previous["old_pointer"],
        "predecessor_pointer": predecessor[0],
        "new_pointer": successor_pointer,
        "transition": _ref(root / "transition.json"),
        "installation": _ref(root / "installation.json"),
        "adoption": _ref(adoption),
        "binding_sha256": context["binding_sha256"],
        "files": files,
        "directories": directories,
    }


def history_store(history):
    """Exact typed pointer path, not a caller-selected taxonomy namespace."""
    return safe_path(history["new_pointer"]["path"]).parent


def _history_children(path):
    """Exact native names through the same lossless protected fd reader."""
    return [child.name for child in _checkpoint_entries(path)]


def _checkpoint_entries(path, *, recursive=False):
    """All native entries, no links/special files, exact full metadata stability."""
    import os
    import stat

    require(type(recursive) is bool)
    root = safe_path(path)
    noatime = getattr(os, "O_NOATIME", 0)
    require(type(noatime) is int and noatime > 0)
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
        values = tuple(getattr(info, field) for field in fields)
        require(all(type(value) is int for value in values))
        return values

    paths = []

    def visit(directory, parent_fd=None, name=None):
        before = directory.lstat()
        require(stat.S_ISDIR(before.st_mode))
        fd = os.open(
            directory if parent_fd is None else name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC | noatime,
            dir_fd=parent_fd,
        )
        try:
            require(identity(before) == identity(os.fstat(fd)))
            children = [
                (name, os.stat(name, dir_fd=fd, follow_symlinks=False))
                for name in sorted(os.listdir(fd))
            ]
            for child_name, child_before in children:
                require(
                    stat.S_ISDIR(child_before.st_mode)
                    or stat.S_ISREG(child_before.st_mode)
                )
                child = directory / child_name
                paths.append(child)
                if recursive and stat.S_ISDIR(child_before.st_mode):
                    visit(child, fd, child_name)
                require(
                    identity(child_before)
                    == identity(os.stat(child_name, dir_fd=fd, follow_symlinks=False))
                    == identity(child.lstat())
                )
            require(
                identity(before)
                == identity(os.fstat(fd))
                == identity(directory.lstat())
            )
        finally:
            os.close(fd)

    visit(root)
    return paths


def _terminal_identity(info):
    values = (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_atime_ns,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )
    n.require(all(type(value) is int for value in values))
    return values


def _terminal_reference(reference, *, source=False):
    """Exact explicit reference, mandatory NOATIME, full native stat custody."""
    import os
    import stat

    from millefeuille.domain.postrun_reuse import _read_raw

    n.require(type(reference) is dict and set(reference) == {"path", "sha256"})
    path = n.safe_path(reference["path"])
    digest = reference["sha256"]
    n.require(type(reference["path"]) is str and str(path) == reference["path"])
    n.require(path.is_absolute())
    n.require(type(digest) is str and len(digest) == 64)
    n.require(all(ch in "0123456789abcdef" for ch in digest))
    noatime = getattr(os, "O_NOATIME", 0)
    n.require(type(noatime) is int and noatime > 0)
    before = path.lstat()
    n.require(stat.S_ISREG(before.st_mode))
    n.require(before.st_uid == os.geteuid() and before.st_nlink == 1)
    n.require(stat.S_IMODE(before.st_mode) in ({0o600, 0o644} if source else {0o600}))
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | noatime)
    try:
        opened = os.fstat(fd)
        n.require(_terminal_identity(before) == _terminal_identity(opened))
        raw = b""
        while chunk := os.read(fd, 1024 * 1024):
            raw += chunk
        n.require(
            _terminal_identity(before)
            == _terminal_identity(opened)
            == _terminal_identity(os.fstat(fd))
            == _terminal_identity(path.lstat())
        )
    finally:
        os.close(fd)
    n.require(n.sha(raw) == digest)
    n.require(_read_raw(path, source_receipt=source) == raw)
    value = n.parse(raw)
    identity = _terminal_identity(path.lstat())
    n.require(identity == _terminal_identity(before))
    return value, identity


def _terminal_snapshot(root):
    """Metadata-only observation: includes held/control files, no file writes."""
    import os
    import stat

    entries = [root, *_checkpoint_entries(root, recursive=True)]
    snapshot = {}
    for path in entries:
        info = path.lstat()
        n.require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))
        n.require(info.st_uid == os.geteuid())
        if stat.S_ISREG(info.st_mode):
            n.require(info.st_nlink == 1)
        snapshot[str(path)] = _terminal_identity(info)
    return snapshot


def verify_existing_completed_pair(
    invocation_intent_reference, references, reader_source
):
    """Verify two immutable chains; not an attempt retry or execution admission."""
    import re
    import sys

    from millefeuille.domain.batch_policy import keys as ordinary_keys

    n.require(sys.dont_write_bytecode is True)
    n.require(type(references) is list and len(references) == 2)
    n.require(len({ref["path"] for ref in references}) == 2)
    intent, intent_identity = _terminal_reference(invocation_intent_reference)
    pins, pins_identity = _terminal_reference(reader_source, source=True)
    _completed_reader_source(pins)
    # Historical ordinary process-full provenance, NOT renewed admission.
    n.require(type(intent) is dict)
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["operation"] == "process-full")
    ordinary_keys(intent["keys"])
    n.require(len(intent["keys"]) == 2)
    for field in ("max_items", "batch_size", "concurrency", "max_revision_rounds"):
        n.require(type(intent[field]) is int)
    n.require(intent["max_items"] == intent["batch_size"] == 2)
    n.require(1 <= intent["concurrency"] <= intent["batch_size"])
    n.require(intent["max_revision_rounds"] == 1)
    for field in ("live", "writeback", "keep_pdf"):
        n.require(type(intent[field]) is bool)
    n.require(type(intent["tag"]) is str and 0 < len(intent["tag"]) <= 128)
    n.require(not any(ord(ch) < 32 for ch in intent["tag"]))
    n.require(type(intent["library_id"]) is str)
    n.require(re.fullmatch(r"[1-9][0-9]{0,14}", intent["library_id"]))
    n.require(type(intent["output_dir"]) is str)
    root = n.safe_path(intent["output_dir"])
    n.require(root.is_absolute() and str(root) == intent["output_dir"])
    intent_path = n.safe_path(invocation_intent_reference["path"])
    invocation = intent_path.parent
    n.require(intent_path.name == "intent.json")
    n.require(invocation.parent == root / "ordinary-invocations")
    n.require(re.fullmatch(r"[0-9a-f]{32}", invocation.name))
    selection_reference = intent["selection"]
    n.require(type(selection_reference) is dict)
    n.require(selection_reference["path"] == str(invocation / "selection.json"))
    before = _terminal_snapshot(root)
    selection, selection_identity = _terminal_reference(selection_reference)
    initial = [_terminal_reference(ref) for ref in references]
    checked = []
    keys = set()
    for reference, (original, identity) in zip(references, initial, strict=False):
        value = verify_completed(reference, completed_reader_pins=pins)
        n.require(value == original)
        binding = value["binding"]
        n.require(binding["library_type"] == "user")
        n.require(binding["library_id"] == intent["library_id"])
        key = binding["item_key"]
        n.require(key in intent["keys"] and key not in keys)
        paper = root / ("user-" + intent["library_id"] + "-" + key)
        run = n.safe_path(reference["path"]).parent
        n.require(run.parent == paper / "runs")
        n.require(reference["path"] == str(run / "deferred-final-completed.json"))
        n.require(value["science_receipt"]["path"] == str(run / RECEIPT))
        again, after_identity = _terminal_reference(reference)
        n.require(again == value and after_identity == identity)
        keys.add(key)
        checked.append({"item_key": key, "completion": reference})
    n.require(keys == set(intent["keys"]))
    n.require(_terminal_snapshot(root) == before)
    n.require(
        _terminal_reference(invocation_intent_reference) == (intent, intent_identity)
    )
    n.require(
        _terminal_reference(selection_reference) == (selection, selection_identity)
    )
    n.require(_terminal_reference(reader_source, source=True) == (pins, pins_identity))
    return {
        "schema": "millefeuille-verified-already-completed-pair/v1",
        "status": "verified-already-completed",
        "invocation_intent": invocation_intent_reference,
        "selection": selection_reference,
        "completed": checked,
        "reader_source": reader_source,
        "protected_namespace_metadata_sha256": n.digest(before),
        "protected_namespace_metadata_unchanged": True,
        "original_attempt_result": "preserved; not reinterpreted as passed",
        "historical_live_writeback": "observation only; not execution authority",
        "original_failed_exit": "preserved; no exit2 rewrite",
        "pause_unknown_held_failed": "preserved; no continuation admission",
        "execution_authorized": False,
        "product_effects": False,
        "remote_readback": "canonical historical evidence; no fresh remote call",
    }
