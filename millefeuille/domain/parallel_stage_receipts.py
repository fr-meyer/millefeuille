"""Append-only, typed native stage custody; never historical producer adoption."""

from contextlib import contextmanager
from contextvars import ContextVar
import fcntl
import math
import os
from pathlib import Path
import threading
import time

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.pipeline_receipts import save
from millefeuille.domain.postrun_reuse import _ref, read_role
from millefeuille.utils.progress import native_progress

RECIPE = "parallel-eventual-taxonomy/v1"
SCHEMA = "millefeuille-parallel-native-stage/v1"
STAGES = frozenset(
    {
        "classify_provisional",
        "review",
        "correction",
        "classify_reconciled",
        "publish",
        "readback",
        "retain",
    }
)
NEXT = {
    "classify_provisional": {"review", None},
    "classify_reconciled": {"review"},
    "review": {"correction", "publish", None},
    "correction": {"classify_provisional", "classify_reconciled"},
    "publish": {"readback"},
    "readback": {"retain", None},
    "retain": {None},
}


class UnknownStage(n.WritebackError):
    """A real stage started without a validated terminal journal. Never replay."""


def checked(reference):
    n.require(type(reference) is dict and set(reference) == {"path", "sha256"})
    n.require(_ref(reference["path"]) == reference)
    return read_role(reference)


def lifecycle_fence(config, key, intent):
    """Original modes stay strict; explicit mode verifies append-only successor."""
    if config.get("selection_mode") == "explicit-scope":
        from millefeuille.domain.native_full_scope_campaign import effective_fence

        value, refs = effective_fence(config, key, intent)
        for reference in refs:
            checked(reference)
        return value
    path = (
        Path(config["taxonomy_store"])
        / "paper-lifecycle-ownership"
        / (config["library_id"] + "-" + key + ".json")
    )
    value = n.load(path)
    n.require(value["authority_sha256"] == intent["sha256"])
    return value


def checked_source(pins, source_root):
    from millefeuille.domain.deferred_final import _sha

    root = n.safe_path(source_root)
    n.require(type(pins) is dict and pins)
    for relative, expected in pins.items():
        path = Path(relative)
        n.require(
            path.parts[0] == "millefeuille"
            and not path.is_absolute()
            and ".." not in path.parts
        )
        n.require(_sha(root / path) == expected)
    return n.digest(pins)


def recipe(
    path,
    config,
    rows,
    *,
    original_intent,
    selection,
    producer_source,
    current_invocation,
    pdf_readmission_plan=None,
    stopped_terminal_closure=None,
):
    """Actual successor recipe, retaining original intent/selection unchanged."""
    from millefeuille.domain.deferred_final import source_pins

    intent = checked(original_intent)
    selected = checked(selection)
    keys = [row["item_key"] for row in rows]
    n.require(len(keys) == len(set(keys)) and set(keys) <= set(intent["keys"]))
    selected_rows = {row["item_key"]: row for row in selected["candidates"]}
    n.require(
        all(selected_rows[key] == row for key, row in zip(keys, rows, strict=False))
    )
    n.require(
        intent["selection"] == selection and config["max_revision_rounds"] in (0, 1)
    )
    n.require(
        type(config["concurrency"]) is int
        and 0 < config["review_concurrency"] <= config["concurrency"]
    )
    if stopped_terminal_closure is not None:
        from millefeuille.domain.ordinary_stopped_terminal import projection

        facts = projection(
            stopped_terminal_closure,
            rows=selected["candidates"],
            current_invocation=Path(current_invocation["path"]).parent,
            expected_pdf_plan=pdf_readmission_plan,
        )
        n.require(set(keys) == set(facts["eligible_keys"]))
    value = {
        "schema": "millefeuille-parallel-native-recipe/v1",
        "scheduler": RECIPE,
        "original_intent": original_intent,
        "selection": selection,
        "admitted_keys": keys,
        "original_keys": intent["keys"],
        "aggregate_concurrency": config["concurrency"],
        "review_concurrency": config["review_concurrency"],
        "batch_size": config["batch_size"],
        "max_revision_rounds": config["max_revision_rounds"],
        "producer_source": str(n.safe_path(producer_source)),
        "execution_source_pins": source_pins(),
        "publication_policy": "only-frozen-final-exact-reviewed-candidate",
        "completed_membership": "science-preserved-final-only-reclassification",
        "current_invocation": current_invocation,
        "pdf_readmission_plan": pdf_readmission_plan,
        "readmission_candidate_keys": []
        if pdf_readmission_plan is None or stopped_terminal_closure is not None
        else checked(pdf_readmission_plan)["required_admission_keys"],
        **(
            {"stopped_terminal_closure": stopped_terminal_closure}
            if stopped_terminal_closure is not None
            else {}
        ),
        "unknown_policy": "excluded-never-retry",
    }
    save(n.safe_path(path), value)
    return _ref(path)


def science_binding_source(
    science_reference, row, producer_source, *, completed_checkpoint=None, initial=False
):
    """Authenticate science provenance, not an execution/admission capability."""
    from millefeuille.domain import deferred_final as final

    science = checked(science_reference)
    n.require(science["binding"]["item_key"] == row["item_key"])
    if completed_checkpoint is not None:
        from millefeuille.domain.ordinary_mixed_resume import (
            verify_completed_checkpoint,
        )

        n.require(completed_checkpoint["mode"] == "completed-preserved")
        completed = verify_completed_checkpoint(completed_checkpoint)
        n.require(completed_checkpoint["science_receipt"] == science_reference)
        n.require(completed["science_receipt"] == science_reference)
        n.require(completed["chain"]["science_receipt"] == science_reference)
        n.require(completed["binding"] == science["binding"])
        # The actual chain and retirement witness authenticate the ORIGINAL
        # science receipt while its qualified reader has a DIFFERENT source map.
        # Never relabel that map as science producer or assume a common root.
        reader = completed_checkpoint.get("completed_reader")
        n.require(
            final.read_sealed(science_reference, completed_reader_pins=reader)
            == science
        )
        reader_pins = final._completed_reader_source(reader)
        provenance = {
            "kind": "authenticated-completed-retirement-chain",
            "completed_reference": completed_checkpoint["completed_reference"],
            "completed_source_pins_sha256": n.digest(completed["source_pins"]),
            "completed_reader_source_pins_sha256": n.digest(reader_pins),
        }
        if reader is not None:
            n.require(
                type(reader) is dict
                and reader.get("schema") == "millefeuille-qualified-completed-reader/v1"
            )
            provenance.update(
                reader_source_root=reader["source_root"],
                reader_completion=reader["completion"],
                reader_witness=reader["witness"],
            )
    else:
        if initial:
            from millefeuille.domain.ordinary_seeded_prefix_resume import (
                stopped_science_read,
            )

            preserved = stopped_science_read(science_reference, row, producer_source)
            n.require(
                (
                    final.verify(science_reference["path"])
                    if preserved is None
                    else preserved
                )
                == science
            )
        else:
            n.require(final.read_sealed(science_reference) == science)
        current = final.source_pins()
        source = (
            Path(__file__).resolve().parents[2]
            if science["source_pins"] == current
            else producer_source
        )
        checked_source(
            science["source_pins"], source
        )  # UNCHANGED strict physical reader
        provenance = {
            "kind": "current-science"
            if science["source_pins"] == current
            else "explicit-frozen-science-producer",
            "source_root": str(n.safe_path(source)),
        }
    imported_run = Path(science["run_dir"])
    if (imported_run / "native-science-import.json").exists():
        from millefeuille.domain.native_science_import import prior

        imported, _ = prior(imported_run)
        provenance = {
            "kind": "native-prior-science-import-not-new-execution",
            "prior_science_receipt": imported["checkpoint"]["science_receipt"],
        }
    return science, {
        **provenance,
        "science_receipt": science_reference,
        "science_source_pins_sha256": n.digest(science["source_pins"]),
    }


def historical_binding_preflight(rows, checkpoints, producer_source):
    "Read the REAL binding source contract for every historical item, no mint/write."
    by_key = {row["item_key"]: row for row in rows}
    n.require(len(by_key) == len(rows) and type(checkpoints) is dict)
    n.require(set(checkpoints) <= set(by_key))
    result = {}
    for key, checkpoint in sorted(checkpoints.items()):
        n.require(
            checkpoint["mode"] in ("completed-preserved", "sealed-science-resume")
        )
        completed = checkpoint if checkpoint["mode"] == "completed-preserved" else None
        native_progress("startup", "started", stage="recovery-checkpoint", item_key=key)
        _, result[key] = science_binding_source(
            checkpoint["science_receipt"],
            by_key[key],
            producer_source,
            completed_checkpoint=completed,
            initial=True,
        )
        native_progress(
            "startup", "completed", stage="recovery-checkpoint", item_key=key
        )
    return result


def bind(
    root,
    row,
    science_reference,
    recipe_reference,
    *,
    producer,
    completed_checkpoint=None,
):
    """Authentic immutable science adoption, not a new science execution grant."""
    r = checked(recipe_reference)
    n.require(r["scheduler"] == RECIPE and row["item_key"] in r["admitted_keys"])
    science, _ = science_binding_source(
        science_reference,
        row,
        r["producer_source"],
        completed_checkpoint=completed_checkpoint,
        initial=True,
    )
    run = n.safe_path(science["run_dir"])
    root = n.safe_path(root)
    from millefeuille.domain.native_readmission_paths import final_root

    n.require(root == final_root(run) / "parallel-native" / n.digest(recipe_reference))
    _live_producer(producer)
    n.require(producer.recipe == recipe_reference)
    value = {
        "schema": "millefeuille-parallel-native-binding/v1",
        "item_key": row["item_key"],
        "run_dir": str(run),
        "science_receipt": science_reference,
        "recipe": recipe_reference,
        "original_intent": r["original_intent"],
        "selection": r["selection"],
        "reservation": _ref(run.parent.parent / "reservation.json"),
        "source_producer_pins": science["source_pins"],
        "execution_source_pins": r["execution_source_pins"],
        "root": str(root),
    }
    if science["binding"].get("source_kind") == "multi":
        from millefeuille.domain.multi_pdf_intake import (
            load_scope,
            normalized_selection,
        )

        n.require(normalized_selection(row) == load_scope(run).selection)
        n.require(science["binding"]["row_sha256"] == n.digest(row))
        value.update(
            source_kind="multi",
            manifest=_ref(run.parent.parent / "manifest.json"),
            selected=_ref(run / "00-selected.json"),
        )
    if (run / "known-partial-source.json").exists():
        value.update(
            source_kind="known-partial-source",
            manifest=_ref(run.parent.parent / "manifest.json"),
            selected=_ref(run / "00-selected.json"),
        )
    if (run / "native-science-import.json").exists():
        from millefeuille.domain.native_science_import import prior

        descriptor, _ = prior(run)
        value["scientific_origin"] = descriptor["checkpoint"]["science_receipt"]
        value["new_scientific_execution"] = False
        if descriptor["imported_retired_source"]:
            value["imported_retired_source"] = _ref(run / "native-science-import.json")
    if completed_checkpoint is not None:
        value["completed_checkpoint"] = completed_checkpoint
    subject = {"science": science_reference}
    if completed_checkpoint is not None:
        subject["completed_checkpoint"] = completed_checkpoint
    with _metadata_transaction(
        producer,
        "bind",
        row["item_key"],
        {root / "binding.json": value},
        subject=subject,
    ):
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(root / "binding.json", value)
    return _ref(root / "binding.json")


def verify_binding(reference):
    value = checked(reference)
    n.require(value["schema"] == "millefeuille-parallel-native-binding/v1")
    r = checked(value["recipe"])
    n.require(value["item_key"] in r["admitted_keys"])
    n.require(
        value["original_intent"] == r["original_intent"]
        and value["selection"] == r["selection"]
    )
    checked(value["original_intent"])
    checked(value["selection"])
    checked(value["reservation"])
    if value.get("imported_retired_source") is not None:
        from millefeuille.domain.native_science_import import prior

        imported, _ = prior(n.safe_path(value["run_dir"]))
        n.require(imported["imported_retired_source"] is True)
        n.require(
            value["imported_retired_source"]
            == _ref(Path(value["run_dir"]) / "native-science-import.json")
        )
    if value.get("scientific_origin") is not None:
        from millefeuille.domain.native_science_import import prior

        imported, _ = prior(n.safe_path(value["run_dir"]))
        n.require(
            value["scientific_origin"] == imported["checkpoint"]["science_receipt"]
        )
        n.require(value["new_scientific_execution"] is False)
    checkpoint = value.get("completed_checkpoint")
    science, _ = science_binding_source(
        value["science_receipt"],
        {"item_key": value["item_key"]},
        r["producer_source"],
        completed_checkpoint=checkpoint,
    )
    if checkpoint is not None:
        from millefeuille.domain.ordinary_mixed_resume import (
            verify_completed_checkpoint,
        )

        verify_completed_checkpoint(checkpoint)
        n.require(checkpoint["science_receipt"] == value["science_receipt"])
    run = n.safe_path(value["run_dir"])
    paper = run.parent.parent
    if value.get("source_kind") == "multi":
        from millefeuille.domain.multi_pdf_intake import (
            load_scope,
            normalized_selection,
        )

        n.require(value["manifest"] == _ref(paper / "manifest.json"))
        n.require(value["selected"] == _ref(run / "00-selected.json"))
        selected_rows = checked(value["selection"])["candidates"]
        source_row = next(
            row for row in selected_rows if row["item_key"] == value["item_key"]
        )
        n.require(normalized_selection(source_row) == load_scope(run).selection)
        n.require(n.digest(source_row) == science["binding"]["row_sha256"])
    n.require(
        science["run_dir"] == str(run)
        and science["source_pins"] == value["source_producer_pins"]
    )
    from millefeuille.domain.native_readmission_paths import final_root

    n.require(
        Path(value["root"])
        == final_root(run) / "parallel-native" / n.digest(value["recipe"])
    )
    n.require(science["binding"]["item_key"] == value["item_key"])
    from millefeuille.domain.deferred_final import _sha

    for relative, digest in science["files"].items():
        path = Path(relative)
        n.require(not path.is_absolute() and ".." not in path.parts)
        target = n.safe_path(paper / path)
        if not target.exists():
            if checkpoint is not None:
                # Exact existing completed reader authenticates original native
                # PDF retirement, not a self-hashed new witness.
                from millefeuille.domain.standalone_retention import _pdf_paths

                n.require(target in _pdf_paths(run))
                continue
            # Only a genuine native07/08 transition can explain absence. No
            # current absent-file ref is substituted for the original PDF pin.
            from millefeuille.domain.ordinary_retained import _pin_owned

            witnessed = False
            for producer in tuple(_PRODUCERS.values()):
                records = producer.custody.get(value["item_key"], {})
                record = records.get(str(target))
                if record is None or record.get("kind") not in {
                    "retiring-pdf",
                    "retired-pdf",
                    "retired-native-pdf",
                }:
                    continue
                n.require(record["original"]["sha256"] == digest)
                n.require(record["run_dir"] == str(run))
                _pin_owned(producer.custody, value["item_key"], record)
                witnessed = True
                break
            if not witnessed:
                from millefeuille.domain.standalone_retention import _pdf_paths

                n.require(target in _pdf_paths(run))
                local = verify_native_epoch_retired_source(str(run))
                if local.get("source_kind") in {"multi", "known-partial-source"}:
                    descriptors = {d["path"]: d for d in local["source_descriptors"]}
                    n.require(
                        str(target) in descriptors
                        and descriptors[str(target)]["sha256"] == digest
                    )
                else:
                    n.require(local["source"]["sha256"] == digest)
                n.require(not target.exists() and not target.is_symlink())
            continue
        n.require(_sha(target) == digest)
    source_root = Path(__file__).resolve().parents[2]
    from millefeuille.domain.deferred_final import source_pins as current_source_pins

    if checkpoint is not None:
        # Completed metadata is historical evidence, not current producer
        # authority. Qualify its actual full source generation independently.
        from millefeuille.domain.retained_native_metadata import binding_metadata

        witness = n.load(n.safe_path(value["run_dir"]) / "07-retention-intent.json")[
            "successor_witness"
        ]
        metadata, _, qualified_source = binding_metadata(
            reference, value["run_dir"], witness
        )
        n.require(
            metadata == value
            and qualified_source["source_pins"] == value["execution_source_pins"]
        )
        source_root = n.safe_path(qualified_source["source_root"])
    elif value["execution_source_pins"] != current_source_pins():
        # Only the fixed, source-authenticated stopped R19 sealed binding. No
        # completed checkpoint, retirement witness or generic historical grant.
        from millefeuille.domain.ordinary_seeded_prefix_resume import (
            sealed_binding_metadata,
        )

        metadata, _, qualified_source = sealed_binding_metadata(reference)
        n.require(metadata == value)
        source_root = n.safe_path(qualified_source["source_root"])
    checked_source(value["execution_source_pins"], source_root)
    n.require(value["execution_source_pins"] == r["execution_source_pins"])
    return value


def stage_root(binding, phase, revision, stage):
    n.require(phase in {"provisional", "reconciled"} and stage in STAGES)
    n.require(type(revision) is int and 0 <= revision <= 1)
    return Path(binding["root"]) / (phase + "-r" + str(revision) + "-" + stage)


def _started_value(
    binding_reference,
    phase,
    revision,
    stage,
    predecessor,
    epoch,
    *,
    producer,
    seed=None,
):
    _live_producer(producer)
    binding = verify_binding(binding_reference)
    n.require(binding["recipe"] == producer.recipe)
    _ordered_transition(
        binding_reference, phase, revision, stage, predecessor, epoch, seed
    )
    r = checked(binding["recipe"])
    n.require(revision <= r["max_revision_rounds"])
    if predecessor is not None:
        old = verify(predecessor)
        n.require(old["binding"] == binding_reference)
        n.require(
            old["next_stage"] == stage
            or (
                old["phase"] == "provisional"
                and old["next_stage"] is None
                and phase == "reconciled"
                and stage == "classify_reconciled"
                and epoch is not None
            )
        )
    root = stage_root(binding, phase, revision, stage)
    if root.exists():
        # Started stage is never a claim of NOT_STARTED. Even an existing
        # completed result is read-only reuse by seed(), never a second dispatch.
        raise UnknownStage("stage namespace already exists; observe, do not replay")
    value = {
        "schema": SCHEMA,
        "state": "STARTED",
        "binding": binding_reference,
        "item_key": binding["item_key"],
        "phase": phase,
        "revision": revision,
        "stage": stage,
        "predecessor": predecessor,
        "epoch": epoch,
        "execution_source_pins": binding["execution_source_pins"],
        "producer_guard": producer.guard,
        "actor": producer.actor,
        "initial_seed": seed,
    }
    if phase == "reconciled":
        value["final_selector"] = verify_final_selector(epoch)
    return root, value


def begin(
    binding_reference,
    phase,
    revision,
    stage,
    predecessor,
    epoch,
    *,
    producer,
    seed=None,
):
    root, value = _started_value(
        binding_reference,
        phase,
        revision,
        stage,
        predecessor,
        epoch,
        producer=producer,
        seed=seed,
    )
    # A direct call cannot create an unregistered stage; only the fixed current
    # native claim may have reserved these literal metadata bytes.
    with _PRODUCER_LOCK:
        active = [
            r
            for r in _METADATA_AUTHORITIES.values()
            if r["producer"] is producer
            and r["thread"] == threading.get_ident()
            and r["state"] == "BEFORE_VERIFIED"
            and r["records"].get(str(root / "started.json")) == value
        ]
    n.require(len(active) == 1)
    root.mkdir(mode=0o700)
    save(root / "started.json", value)
    from millefeuille.domain.final_durability import sync

    sync(root)
    return _ref(root / "started.json")


def native_files(root):
    import stat

    from millefeuille.domain.ordinary_continue import _native_entries

    root = n.safe_path(root)
    result = {}

    def visit(directory):
        for name, status in _native_entries(directory):
            path = directory / name
            if stat.S_ISDIR(status.st_mode):
                visit(path)
            else:
                n.require(stat.S_ISREG(status.st_mode))
                if path == root / "completed.json":
                    continue
                result[path.relative_to(root).as_posix()] = _ref(path)

    visit(root)
    return result


def complete(started_reference, *, next_stage, evidence, result):
    started = checked(started_reference)
    n.require(started["schema"] == SCHEMA and started["state"] == "STARTED")
    proof_ref = _ref(Path(started_reference["path"]).parent / "effect-scope.json")
    with _PRODUCER_LOCK:
        claim = _CLAIMS.get(proof_ref["path"])
        n.require(claim is not None and claim["reference"] == proof_ref)
        n.require(
            claim["started"] == started_reference
            and claim["thread"] == threading.get_ident()
        )
    _live_producer(claim["producer"])
    verify_item_effect_scope(proof_ref["path"], proof_ref["sha256"])
    n.require(next_stage in NEXT[started["stage"]])
    n.require(type(evidence) is dict and evidence)
    for reference in evidence.values():
        n.require(_ref(reference["path"]) == reference)
    value = {
        **started,
        "state": "COMPLETED",
        "started": started_reference,
        "next_stage": next_stage,
        "evidence": evidence,
        "result": result,
        "native_files": native_files(Path(started_reference["path"]).parent),
    }
    value["effect_proof"] = proof_ref
    _verify_stage_evidence(value)
    dest = Path(started_reference["path"]).with_name("completed.json")
    save(dest, value)
    from millefeuille.domain.final_durability import sync

    sync(dest.parent)
    return _ref(dest)


def _verify_uncached(reference, *, binding_reference=None, _seen=None):
    seen = set() if _seen is None else _seen
    n.require(reference["path"] not in seen and len(seen) < 32)
    seen.add(reference["path"])
    value = checked(reference)
    n.require(value["schema"] == SCHEMA and value["state"] == "COMPLETED")
    binding = verify_binding(value["binding"])
    if binding_reference is not None:
        n.require(value["binding"] == binding_reference)
    n.require(value["item_key"] == binding["item_key"])
    root = stage_root(binding, value["phase"], value["revision"], value["stage"])
    n.require(Path(reference["path"]) == root / "completed.json")
    started = checked(value["started"])
    n.require(Path(value["started"]["path"]) == root / "started.json")
    n.require(all(value[key] == val for key, val in started.items() if key != "state"))
    n.require(
        started["state"] == "STARTED" and value["next_stage"] in NEXT[value["stage"]]
    )
    n.require(value["execution_source_pins"] == binding["execution_source_pins"])
    for evidence in value["evidence"].values():
        n.require(_ref(evidence["path"]) == evidence)
    n.require(value["native_files"] == native_files(root))
    proof, guard, facts = _effect_record(value["effect_proof"])
    n.require(proof["ownership"] == value["started"])
    n.require(
        started["producer_guard"] == proof["guard"]
        and started["actor"] == proof["actor"]
    )
    _ordered_transition(
        value["binding"],
        value["phase"],
        value["revision"],
        value["stage"],
        value["predecessor"],
        value["epoch"],
        started.get("initial_seed"),
    )
    _verify_stage_evidence(value)
    if value["predecessor"] is not None:
        predecessor = verify(
            value["predecessor"], binding_reference=value["binding"], _seen=seen
        )
        n.require(
            predecessor["next_stage"] == value["stage"]
            or (
                predecessor["phase"] == "provisional"
                and predecessor["next_stage"] is None
                and value["phase"] == "reconciled"
                and value["stage"] == "classify_reconciled"
                and value["epoch"] is not None
            )
        )
    return value


def next_not_started(reference):
    value = verify(reference)
    binding = checked(value["binding"])
    stage = value["next_stage"]
    if stage is None:
        return True
    revision = value["revision"] + (stage == "correction")
    root = stage_root(binding, value["phase"], revision, stage)
    return not os.path.lexists(root)


def observe(binding_reference):
    """Typed factual census. Any incomplete stage is UNKNOWN, never retried."""
    binding = verify_binding(binding_reference)
    from millefeuille.domain.ordinary_continue import _native_entries

    known = {"binding.json"}
    completed = []
    unknown = []
    for name, status in _native_entries(Path(binding["root"])):
        if name in {
            "binding.json",
            "item-effect.lock",
            "provisional-seed.json",
            "reconciled-seed.json",
        }:
            continue
        import stat

        n.require(stat.S_ISDIR(status.st_mode))
        root = Path(binding["root"]) / name
        intent = checked(_ref(root / "started.json"))
        n.require(
            root
            == stage_root(binding, intent["phase"], intent["revision"], intent["stage"])
        )
        if not (root / "completed.json").exists():
            unknown.append(_ref(root / "started.json"))
        else:
            reference = _ref(root / "completed.json")
            verify(reference, binding_reference=binding_reference)
            completed.append(reference)
        known.add(name)
    return {
        "schema": "millefeuille-parallel-native-observation/v1",
        "binding": binding_reference,
        "completed": completed,
        "unknown": unknown,
        "status": "UNKNOWN_EFFECT_HOLD" if unknown else "NATIVE_STAGE_CHECKPOINT",
        "execution_authority": False,
    }


def checkpoint(science_reference, row, config, producer_source):
    """Typed new-producer observation, never an old FINAL_TAIL_PRODUCER claim."""
    from millefeuille.domain.ordinary_continue import _native_entries, compare_selected
    from millefeuille.domain.ordinary_mixed_resume import inventory

    science = checked(science_reference)
    run = n.safe_path(science["run_dir"])
    paper = run.parent.parent
    n.require(
        paper
        == Path(config["output_dir"])
        / ("user-" + config["library_id"] + "-" + row["item_key"])
    )
    n.require(science["binding"]["library_id"] == config["library_id"])
    if row.get("source_kind") == "multi":
        from millefeuille.domain.multi_pdf_intake import (
            load_scope,
            normalized_selection,
        )

        n.require(n.load(run / "00-selected.json") == row["selected"])
        n.require(normalized_selection(row) == load_scope(run).selection)
    else:
        if config.get("selection_mode") == "explicit-scope":
            from millefeuille.domain.paper_intake import compare_explicit_selected

            compare_explicit_selected(
                row["selected"],
                n.load(run / "00-selected.json"),
                library=config["library_id"],
            )
        else:
            compare_selected(
                row["selected"],
                n.load(run / "00-selected.json"),
                tag=config["tag"],
                library=config["library_id"],
            )
    roots = list(_native_entries(run / "parallel-native"))
    # Multiple explicitly admitted pass recipes need an explicit predecessor
    # selector. Never infer newest by mtime/directory order or overwrite history.
    n.require(len(roots) == 1)
    binding_ref = _ref(run / "parallel-native" / roots[0][0] / "binding.json")
    binding = verify_binding(binding_ref)
    n.require(binding["science_receipt"] == science_reference)
    science_binding_source(
        science_reference,
        row,
        producer_source,
        completed_checkpoint=binding.get("completed_checkpoint"),
    )
    observation = observe(binding_ref)
    files, directories = inventory(paper)
    permitted = {str(paper / relative) for relative in science["files"]}
    permitted.add(science_reference["path"])
    permitted.add(binding_ref["path"])
    for reference in observation["completed"]:
        value = verify(reference)
        permitted.add(reference["path"])
        permitted.update(ref["path"] for ref in value["native_files"].values())
        # Revision scientific artifacts are explicit output refs, not broad
        # namespace exemptions; each output remains byte-exact.
        permitted.update(
            ref["path"]
            for ref in value["evidence"].values()
            if Path(ref["path"]).is_relative_to(paper)
        )
    if observation["unknown"]:
        return (
            {
                "mode": "parallel-native-stage-held",
                "binding": binding_ref,
                "observation": observation,
                "reason": "UNKNOWN_EFFECT_HOLD",
            },
            files,
            directories,
        )
    # Reuse the native observation verifier for exact preexisting observational
    # captures; do not silently permit arbitrary extra files under the paper.
    pairs = {}
    for path in files:
        if Path(path).parent == paper / "pipeline-observations":
            value = n.load(path)
            n.require(
                value["run_dir"] == str(run) and value["item_key"] == row["item_key"]
            )
            n.require(value["library_id"] == config["library_id"])
            n.require(value["stage"] in ("ocr", "science"))
            n.require(value["binding_sha256"] == n.digest(science["binding"]))
            pairs.setdefault(value["observation_id"], []).append(value)
            permitted.add(path)
    for pair in pairs.values():
        n.require(len(pair) == 2)
        start = next(value for value in pair if "started_at" in value)
        end = next(value for value in pair if "ended_at" in value)
        n.require(
            end["ended_at"] >= start["started_at"] and end["stage"] == start["stage"]
        )
    n.require(set(files) <= permitted)
    expected_dirs = {str(paper)}
    for path in files:
        expected_dirs.update(
            str(parent) for parent in Path(path).parents if parent.is_relative_to(paper)
        )
    n.require(set(directories) == expected_dirs)
    predecessors = {
        verify(ref)["predecessor"]["path"]
        for ref in observation["completed"]
        if verify(ref)["predecessor"] is not None
    }
    tips = [ref for ref in observation["completed"] if ref["path"] not in predecessors]
    n.require(len(tips) <= 1)
    tip = tips[0] if tips else None
    n.require(tip is None or next_not_started(tip))
    return (
        {
            "mode": "parallel-native-stage-resume",
            "binding": binding_ref,
            "observation": observation,
            "tip": tip,
            "execution_authority": False,
        },
        files,
        directories,
    )


# Native authorities are opaque live producers, never permission dictionaries or
# caller-supplied validators. Durable proofs remain factual records after exit;
# a crashed actor cannot reacquire its unfinished stage by loading its JSON.

_PRODUCER_MINT = object()
_PRODUCERS = {}
_CLAIMS = {}
_PRODUCER_LOCK = threading.RLock()
_ROLES = {
    "classify_provisional": ("classification", ["classification"]),
    "classify_reconciled": ("classification", ["classification"]),
    "review": ("review", ["review"]),
    "correction": ("correction", ["science"]),
    "publish": ("publication", ["note", "taxonomy-tag", "readback"]),
    "readback": ("readback", ["readback"]),
    "retain": ("retention", ["retention", "readback"]),
}


def _actor():
    # PID reuse is excluded by kernel process-start ticks and boot identity.
    pid = os.getpid()
    stat = Path("/proc/self/stat").read_text()
    return {
        "pid": pid,
        "start_ticks": stat[stat.rfind(")") + 2 :].split()[19],
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
    }


def _root_owned(root):
    path = n.safe_path(root) / "parallel-stage-owner.lock"
    status = path.stat(follow_symlinks=False)
    identity = (os.major(status.st_dev), os.minor(status.st_dev), status.st_ino)
    for line in Path("/proc/locks").read_text().splitlines():
        fields = line.split()
        if "->" in fields or len(fields) < 8 or fields[1] != "FLOCK":
            continue
        major, minor, ino = fields[5].split(":")
        if (int(major, 16), int(minor, 16), int(ino)) == identity:
            n.require(fields[3] == "WRITE" and int(fields[4]) == os.getpid())
            return
    raise UnknownStage("native output-root process claim is not held")


class NativeProducer:
    __slots__ = (
        "guard",
        "guard_custody",
        "value",
        "custody",
        "entered",
        "recipe",
        "actor",
        "closed",
        "credential_epoch",
    )

    def __new__(cls, mint=None):
        n.require(mint is _PRODUCER_MINT)
        return super().__new__(cls)

    def __reduce__(self):
        raise TypeError("native producer is not serializable")


def guard_wire_reference(custody_reference):
    """Typed FULL custody -> canonical wire pair, never a custody fallback."""
    from millefeuille.domain.ordinary_retained import canonical_custody

    n.require(
        type(custody_reference) is dict
        and set(custody_reference) == {"path", "sha256", "dev", "ino", "custody"}
    )
    canonical = canonical_custody(custody_reference["custody"])
    n.require(canonical == custody_reference["custody"])
    n.require(
        custody_reference["dev"] == canonical["dev"]
        and custody_reference["ino"] == canonical["ino"]
    )
    return {key: custody_reference[key] for key in ("path", "sha256")}


def guard_reference_contract(custody_reference):
    """Authenticate original exact custody AND its exact narrow wire identity."""
    from millefeuille.domain.ordinary_retained import pin

    wire = guard_wire_reference(custody_reference)
    pin(custody_reference)  # unchanged strict actual == expected, all9 custody fields
    value = checked(wire)  # unchanged exact {path,sha256} schema
    return wire, value


def metadata_reference_contract(guard_wire, value, recipe_reference):
    "Same literal reference shapes read before producer mint and each metadata claim."
    n.require(type(guard_wire) is dict and set(guard_wire) == {"path", "sha256"})
    n.require(
        guard_wire["path"] == str(Path(value["events"]).parent / "retained-guard.json")
    )
    r = checked(recipe_reference)
    n.require(
        r["schema"] == "millefeuille-parallel-native-recipe/v1"
        and r["scheduler"] == RECIPE
    )
    intent = checked(r["original_intent"])
    selection = checked(r["selection"])
    n.require(
        intent["selection"] == r["selection"]
        and selection["candidates"] == value["rows"]
    )
    n.require(
        value["config"]["invocation_intent"] == r["original_intent"]
        and value["config"]["selection_ref"] == r["selection"]
    )
    current = value.get("continuation_record", value.get("not_started"))
    expected = (
        r["original_intent"]
        if current is None
        else {key: current[key] for key in ("path", "sha256")}
    )
    n.require(r["current_invocation"] == expected)
    checked(r["current_invocation"])
    n.require(Path(recipe_reference["path"]).parent == Path(value["events"]).parent)
    n.require(
        Path(r["current_invocation"]["path"]).parent == Path(value["events"]).parent
    )
    return r


def producer_input_preflight(
    guard_custody_reference,
    custody,
    entered,
    recipe_reference,
    execution_source_root,
    execution_source_pins,
    *,
    historical_binding_reference=None,
):
    """REAL readonly open_producer inputs; NO NativeProducer/actor/registry mint."""
    from millefeuille.domain import deferred_final as final
    from millefeuille.domain.ordinary_retained import Custody, validate

    n.require(type(custody) is Custody and custody.parallel and type(entered) is set)
    guard_wire, value = guard_reference_contract(guard_custody_reference)
    recipe_value = metadata_reference_contract(guard_wire, value, recipe_reference)
    n.require(recipe_value["execution_source_pins"] == execution_source_pins)
    source = n.safe_path(execution_source_root)
    physical = {
        path.relative_to(source).as_posix(): final._sha(path)
        for path in sorted(
            final._checkpoint_entries(source / "millefeuille", recursive=True)
        )
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }
    n.require(physical == execution_source_pins)  # complete physical source, not subset
    keys = {row["item_key"] for row in value["rows"]}
    excluded = {
        key
        for key, item in value.get("reservation_continuations", {}).items()
        if item.get("passive_checkpoint") is not None
    }
    candidates = set(recipe_value["readmission_candidate_keys"])
    terminal = value.get("stopped_terminal_closure")
    n.require(historical_binding_reference is None or terminal is not None)
    if terminal is not None:
        from millefeuille.domain.ordinary_stopped_terminal import partition_for_guard

        if historical_binding_reference is None:
            facts = partition_for_guard(
                value
            )  # original active current-generation path
        else:
            # READONLY authentic completed-binding evidence, never a producer mint.
            from millefeuille.domain.ordinary_stopped_terminal import (
                _read,
                materialized_binding_plan,
            )
            from millefeuille.domain.retained_native_metadata import binding_metadata

            historical = checked(historical_binding_reference)
            run = n.safe_path(historical["run_dir"])
            witness = n.load(run / "07-retention-intent.json")["successor_witness"]
            historical, bound_record, qualified = binding_metadata(
                historical_binding_reference, run, witness
            )
            record = checked(recipe_value["current_invocation"])
            n.require(
                bound_record == record
                and historical["recipe"] == recipe_reference
                and qualified["source_pins"] == execution_source_pins
                and n.safe_path(qualified["source_root"]) == source
            )
            materialized_binding_plan(record, recipe_value, value, qualified)
            facts = _read(terminal)
        n.require(recipe_value.get("stopped_terminal_closure") == terminal)
        n.require(
            recipe_value["pdf_readmission_plan"] == facts["pdf_plan"] and not candidates
        )
        n.require(set(facts["historical_admissions"]) <= excluded)
        n.require(set(recipe_value["admitted_keys"]) == set(facts["eligible_keys"]))
    elif candidates:
        n.require(recipe_value.get("stopped_terminal_closure") is None)
        from millefeuille.domain.pdf_refusal_readmission import plan

        proposed = checked(recipe_value["pdf_readmission_plan"])
        n.require(
            proposed == plan(proposed["eligibility_ref"], proposed["qualification_ref"])
        )
        from millefeuille.domain.pdf_refusal_readmission import admission_report_inputs

        admission_report_inputs(proposed)
        n.require(
            proposed["intent"] == recipe_value["original_intent"]
            and proposed["selection"] == recipe_value["selection"]
        )
        n.require(candidates == set(proposed["required_admission_keys"]) <= excluded)
    n.require(set(recipe_value["admitted_keys"]) == keys - (excluded - candidates))
    _root_owned(value["config"]["output_dir"])
    validate(value, custody, entered=entered)
    from millefeuille.domain.native_epoch_contracts import preflight_epoch_contracts

    preflight_epoch_contracts(guard_custody_reference, custody, recipe_reference)
    return value, guard_wire


def open_producer(guard_reference, custody, entered, recipe_reference):
    """Called by ordinary_batch after native retained guard/root-lock creation.

    The established old baseline is checked by the existing native validator.
    This API neither creates a baseline nor changes intent/selection authority.
    """
    from millefeuille.domain.deferred_final import source_pins

    value, guard_wire = producer_input_preflight(
        guard_reference,
        custody,
        entered,
        recipe_reference,
        Path(__file__).resolve().parents[2],
        source_pins(),
    )
    producer = NativeProducer(_PRODUCER_MINT)
    producer.guard, producer.value = guard_wire, value
    producer.guard_custody = n.parse(n.canonical(guard_reference))
    producer.custody, producer.entered = custody, entered
    producer.recipe, producer.actor, producer.closed = recipe_reference, _actor(), False
    producer.credential_epoch = None
    with _PRODUCER_LOCK:
        key = guard_reference["path"]
        n.require(key not in _PRODUCERS)
        _PRODUCERS[key] = producer
    return producer


def close_producer(producer):
    n.require(type(producer) is NativeProducer)
    with _PRODUCER_LOCK:
        n.require(not any(c["producer"] is producer for c in _CLAIMS.values()))
        n.require(_PRODUCERS.get(producer.guard["path"]) is producer)
        del _PRODUCERS[producer.guard["path"]]
        producer.closed = True


def _live_producer(producer):
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_retained import pin

    n.require(type(producer) is NativeProducer and not producer.closed)
    with _PRODUCER_LOCK:
        n.require(_PRODUCERS.get(producer.guard["path"]) is producer)
    n.require(producer.actor == _actor())
    n.require(guard_wire_reference(producer.guard_custody) == producer.guard)
    pin(producer.guard_custody)
    n.require(checked(producer.recipe)["execution_source_pins"] == source_pins())
    _root_owned(producer.value["config"]["output_dir"])
    return producer.value


def _effect_record(reference):
    """Authenticate immutable proof ancestry without granting live authority."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_retained import pin

    value = checked(reference)
    if value.get("schema") == "millefeuille-native-epoch-task-proof/v1":
        return _epoch_task_record(reference)
    n.require(value["schema"] == "millefeuille-native-item-effect-proof/v1")
    binding = verify_binding(value["binding"])
    recipe_value = checked(binding["recipe"])
    n.require(value["intent"] == binding["original_intent"])
    n.require(value["selection"] == binding["selection"])
    guard_wire, guard = guard_reference_contract(value["guard_custody"])
    n.require(guard_wire == value["guard"])
    n.require(guard["config"]["invocation_intent"] == value["intent"])
    n.require(guard["config"]["selection_ref"] == value["selection"])
    keys = {row["item_key"] for row in guard["rows"]}
    key = binding["item_key"]
    n.require(key in keys and key in recipe_value["admitted_keys"])
    previous = guard.get("reservation_continuations", {}).get(key, {})
    n.require(previous.get("passive_checkpoint") is None)
    intent = checked(value["intent"])
    n.require(
        key in intent["keys"] and intent["live"] is True and intent["writeback"] is True
    )
    selection = checked(value["selection"])
    rows = [row for row in selection["candidates"] if row["item_key"] == key]
    n.require(len(rows) == 1 and rows[0] in guard["rows"])
    started = checked(value["ownership"])
    n.require(started["schema"] == SCHEMA and started["state"] == "STARTED")
    n.require(started["binding"] == value["binding"] and started["item_key"] == key)
    n.require(started["epoch"] == value["epoch_ref"])
    if started["phase"] == "reconciled":
        n.require(
            started["final_selector"] == verify_final_selector(value["epoch_ref"])
        )
    n.require(started["stage"] in _ROLES)
    n.require(started["execution_source_pins"] == value["source_pins"] == source_pins())
    root = stage_root(binding, started["phase"], started["revision"], started["stage"])
    n.require(Path(value["ownership"]["path"]) == root / "started.json")
    n.require(Path(reference["path"]) == root / "effect-scope.json")
    n.require(
        started["producer_guard"] == value["guard"]
        and started["actor"] == value["actor"]
    )
    if started["predecessor"] is not None:
        old = verify(started["predecessor"], binding_reference=value["binding"])
        n.require(
            old["next_stage"] == started["stage"]
            or (
                old["phase"] == "provisional"
                and old["next_stage"] is None
                and started["phase"] == "reconciled"
                and started["stage"] == "classify_reconciled"
            )
        )
    _ordered_transition(
        value["binding"],
        started["phase"],
        started["revision"],
        started["stage"],
        started["predecessor"],
        value["epoch_ref"],
        started.get("initial_seed"),
    )
    # Persistent original item reservation and lifecycle fence, not selected
    # key strings alone, authenticate actual native ownership provenance.
    reservation = checked(binding["reservation"])
    run = n.safe_path(binding["run_dir"])
    paper = run.parent.parent
    n.require(reservation["run_id"] == run.name and reservation["item_key"] == key)
    fence = (
        Path(guard["config"]["taxonomy_store"])
        / "paper-lifecycle-ownership"
        / (intent["library_id"] + "-" + key + ".json")
    )
    n.require(
        checked(value["fence"]) == n.load(fence)
        and value["fence"]["path"] == str(fence)
    )
    n.require(
        lifecycle_fence(guard["config"], key, value["intent"])["authority_sha256"]
        == value["intent"]["sha256"]
    )
    n.require(
        paper
        == Path(intent["output_dir"]) / ("user-" + intent["library_id"] + "-" + key)
    )
    epoch = n.load(value["epoch_ref"]["path"])
    pin(value["epoch_ref"])
    n.require(epoch["invocation_ref"]["path"] == value["intent"]["path"])
    n.require(epoch["invocation_ref"]["sha256"] == value["intent"]["sha256"])
    n.require(epoch["selection_ref"]["path"] == value["selection"]["path"])
    n.require(epoch["selection_ref"]["sha256"] == value["selection"]["sha256"])
    n.require(epoch["source_pins"] == value["source_pins"])
    n.require(any(member["item_key"] == key for member in epoch["members"]))
    expiry = value["expires_at"]
    n.require(type(expiry) in (int, float) and math.isfinite(expiry))
    if value.get("credential_epoch") is not None:
        from millefeuille.domain.native_credential_epochs import verify_epoch

        credential_epoch = verify_epoch(
            value["credential_epoch"],
            recipe=binding["recipe"],
            guard=value["guard"],
            intent=value["intent"],
            selection=value["selection"],
            expected_actor=value["generation_actor"],
        )
        n.require(expiry == credential_epoch["expires_at"])
    elif guard.get("continuation_record") is None:
        n.require(expiry <= intent["expires_at"])
    else:
        handoff = n.load(Path(guard["events"]).parent / "handoff-intent.json")
        n.require(handoff["same_invocation"] == value["intent"])
        n.require(expiry == handoff["credential_expires_at"])
    stage, roles = _ROLES[started["stage"]]
    facts = {
        "schema": "millefeuille-native-item-effect-scope/v1",
        "producer_authenticated": True,
        "unknown_effects": "NONE",
        "proof": reference,
        "ownership": value["ownership"],
        "intent": value["intent"],
        "selection": value["selection"],
        "item_key": key,
        "paper": str(paper),
        "run": str(run),
        "stage": stage,
        "allowed_roles": roles,
        "revision": started["revision"],
        "epoch": value["epoch_ref"]["sha256"],
        "source_pins": value["source_pins"],
        "expires_at": expiry,
    }
    if binding.get("completed_checkpoint") is not None:
        n.require(epoch["kind"] == "final" and started["stage"] != "retain")
        facts["native_final_pass"] = {
            "schema": "millefeuille-native-completed-science-final-pass/v1",
            "native_binding": value["binding"],
            "completed_checkpoint": binding["completed_checkpoint"],
            "epoch_ref": value["epoch_ref"],
            "new_stage_root": binding["root"],
        }
    if started["stage"] == "retain":
        facts["retention07_hook"] = {
            "schema": "millefeuille-native-preunlink-publication-hook/v1",
            "source_path": "millefeuille/domain/parallel_native_stages.py",
            "source_sha256": facts["source_pins"][
                "millefeuille/domain/parallel_native_stages.py"
            ],
        }
    return value, guard, facts


@contextmanager
def claim_stage(
    producer,
    binding_reference,
    phase,
    revision,
    stage,
    predecessor,
    epoch_ref,
    *,
    expires_at,
    seed=None,
):
    """Exclusive authentic stage: registered metadata commits BEFORE capability."""
    _live_producer(producer)
    from millefeuille.domain.ordinary_stopped_terminal import historical_reader_context

    with historical_reader_context(producer.value):
        value = _live_producer(producer)
        binding = verify_binding(binding_reference)
        n.require(binding["recipe"] == producer.recipe)
        key = binding["item_key"]
        admitted = _PDF_READMISSIONS.get((producer.guard["path"], key))
        n.require(
            key in producer.entered
            and (key not in producer.custody.frozen or admitted is not None)
        )
        n.require(not observe(binding_reference)["unknown"])
        n.require(type(expires_at) in (float, int) and time.time() < expires_at)
        root, started = _started_value(
            binding_reference,
            phase,
            revision,
            stage,
            predecessor,
            epoch_ref,
            producer=producer,
            seed=seed,
        )
        started_ref = _prospective_ref(root / "started.json", started)
        fence = (
            Path(value["config"]["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (value["config"]["library_id"] + "-" + key + ".json")
        )
        proof = {
            "schema": "millefeuille-native-item-effect-proof/v1",
            "guard": producer.guard,
            "guard_custody": producer.guard_custody,
            "binding": binding_reference,
            "intent": binding["original_intent"],
            "selection": binding["selection"],
            "ownership": started_ref,
            "actor": producer.actor,
            "epoch_ref": epoch_ref,
            "fence": _ref(fence),
            "source_pins": binding["execution_source_pins"],
            "expires_at": expires_at,
        }
        if producer.credential_epoch is not None:
            proof["credential_epoch"] = producer.credential_epoch
        lockpath = Path(binding["root"]) / "item-effect.lock"
        lock = None
        proof_ref = None
        try:
            with _metadata_transaction(
                producer,
                "claim",
                key,
                {
                    root / "started.json": started,
                    root / "effect-scope.json": proof,
                    lockpath: None,
                },
                subject={"binding": binding_reference, "started_value": started},
            ):
                lock = os.open(lockpath, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                n.require(
                    begin(
                        binding_reference,
                        phase,
                        revision,
                        stage,
                        predecessor,
                        epoch_ref,
                        producer=producer,
                        seed=seed,
                    )
                    == started_ref
                )
                save(root / "effect-scope.json", proof)
            proof_ref = _ref(root / "effect-scope.json")
            with _PRODUCER_LOCK:
                n.require(proof_ref["path"] not in _CLAIMS)
                _CLAIMS[proof_ref["path"]] = {
                    "producer": producer,
                    "reference": proof_ref,
                    "thread": threading.get_ident(),
                    "fd": lock,
                    "started": started_ref,
                }
            yield started_ref, proof_ref
        finally:
            if proof_ref is not None:
                with _PRODUCER_LOCK:
                    _CLAIMS.pop(proof_ref["path"], None)
            if lock is not None:
                os.close(lock)


def verify_item_effect_scope(proof_path, proof_sha256):
    """Fixed read-only native verifier, never an injected authority callback."""
    from millefeuille.domain.ordinary_retained import validate
    from millefeuille.domain.pipeline_guards import check_pause

    reference = {"path": str(n.safe_path(proof_path)), "sha256": proof_sha256}
    candidate = checked(reference)
    if candidate.get("schema") == "millefeuille-native-epoch-task-proof/v1":
        return _verify_epoch_task_scope(reference)
    if candidate.get("schema") == "millefeuille-native-intake-effect-proof/v1":
        return _verify_intake_effect_scope(reference)
    proof, guard, facts = _effect_record(reference)
    with _PRODUCER_LOCK:
        claim = _CLAIMS.get(reference["path"])
        n.require(claim is not None and claim["reference"] == reference)
        n.require(claim["thread"] == threading.get_ident())
    producer = claim["producer"]
    _live_producer(producer)
    n.require(producer.guard == proof["guard"] and producer.actor == proof["actor"])
    n.require(time.time() < facts["expires_at"])
    status = os.fstat(claim["fd"])
    lockpath = Path(checked(proof["binding"])["root"]) / "item-effect.lock"
    current = lockpath.stat(follow_symlinks=False)
    n.require((status.st_dev, status.st_ino) == (current.st_dev, current.st_ino))
    for stop in [
        Path(guard["config"]["output_dir"]) / "PAUSE",
        guard["config"]["shared_stop"],
    ]:
        check_pause(n.safe_path(stop))
    key = facts["item_key"]
    admitted = _PDF_READMISSIONS.get((producer.guard["path"], key))
    if admitted is not None:
        n.require(
            verify_pdf_readmission_adjudication(
                admitted["admission"]["path"], admitted["admission"]["sha256"]
            )
        )
    n.require(
        key in producer.entered
        and (key not in producer.custody.frozen or admitted is not None)
    )
    lifecycle_fence(guard["config"], key, guard["config"]["invocation_intent"])
    n.require(key not in producer.custody.failed)
    # Baseline plus ONLY native verified own CAS/tombstone successors. This
    # validator never calls admit_path and so cannot recursively mint authority.
    validate(guard, producer.custody, key, producer.entered)
    observation = observe(proof["binding"])
    n.require(all(item == claim["started"] for item in observation["unknown"]))
    return facts


def _epoch_material(prepared):
    """Recompute semantic mappings from native proposals and real responses."""
    from millefeuille.domain import final_classification as classifier
    from millefeuille.domain.ordinary_retained import pin

    pin(prepared["material_ref"])
    material = n.load(prepared["material_ref"]["path"])
    plan = material["plan"]
    epoch_ref = plan["epoch"]
    epoch = classifier._epoch_document(epoch_ref)
    closed = classifier._epoch_load(plan["closed_ref"])
    n.require(closed["epoch"] == epoch_ref and closed["state"] == "PROPOSALS_CLOSED")
    proposals = [
        classifier._epoch_verify_proposal(ref) for ref in closed["proposal_refs"]
    ]
    n.require(
        {p["member"]["item_key"] for p in proposals}
        == {m["item_key"] for m in epoch["members"]}
    )
    rebuilt = classifier.epoch_merge_plan(epoch["registry"], plan["current"], proposals)
    rebuilt.update(
        closed_ref=plan["closed_ref"], current_ref=plan["current_ref"], epoch=epoch_ref
    )
    n.require(rebuilt == plan)
    n.require(
        classifier.epoch_resolve_plan(plan, material["adjudications"])
        == material["resolved"]
    )
    # Pure semantic response validation is not custody: require the native
    # no-replay request/response dispatch evidence for EACH actual adjudication.
    for pair in material["adjudications"]:
        request, response = pair["request"], pair["response"]
        from millefeuille.clients.direct_generation import validate_response

        validate_response(request, response)
        n.require("transport_evidence" in response)
        root = (
            Path(epoch_ref["path"]).parent
            / "adjudication"
            / n.digest(plan)
            / n.sha(n.canonical(request["input"]["pair"]))
        )
        request_ref = classifier._epoch_ref(
            root / "classification-adjudication-request.json"
        )
        response_ref = classifier._epoch_ref(
            root / "classification-adjudication-response.json"
        )
        n.require(classifier._epoch_load(request_ref) == request)
        n.require(classifier._epoch_load(response_ref) == response)
    registry = material["resolved"]["registry"]
    n.require(prepared["before"] == classifier._epoch_pointer(plan["current"]))
    n.require(prepared["after"] == classifier._epoch_pointer(registry))
    n.require(prepared["epoch_ref"] == epoch_ref)
    n.require(prepared["epoch"] == epoch_ref["sha256"])
    n.require(prepared["execution_source_pins"] == epoch["source_pins"])
    n.require(prepared["intent"]["path"] == epoch["invocation_ref"]["path"])
    n.require(prepared["intent"]["sha256"] == epoch["invocation_ref"]["sha256"])
    n.require(prepared["selection"]["path"] == epoch["selection_ref"]["path"])
    n.require(prepared["selection"]["sha256"] == epoch["selection_ref"]["sha256"])
    return material, epoch


def prepare_taxonomy_epoch_precommit(producer, effect_proof_reference, material_ref):
    """Real native prepared producer, invoked BEFORE the short custody lock.

    The classifier's immutable material is already written before admit_install.
    No caller-provided mapping or authority dictionary is accepted as evidence.
    """
    from millefeuille.domain.ordinary_retained import ref

    _live_producer(producer)
    facts = verify_item_effect_scope(
        effect_proof_reference["path"], effect_proof_reference["sha256"]
    )
    n.require(facts["stage"] == "classification")
    from millefeuille.domain import final_classification as classifier
    from millefeuille.domain.ordinary_retained import pin

    pin(material_ref)
    material = n.load(material_ref["path"])
    plan = material["plan"]
    n.require(plan["epoch"]["sha256"] == facts["epoch"])
    n.require(
        material["resolved"]
        == classifier.epoch_resolve_plan(plan, material["adjudications"])
    )
    pointer = Path(producer.value["config"]["taxonomy_store"]) / "current.json"
    old = ref(pointer)
    n.require(old == plan["current_ref"])
    root = Path(effect_proof_reference["path"]).parent
    target = root / "taxonomy-precommit.json"
    prepared = {
        "schema": "millefeuille-native-taxonomy-epoch-precommit/v1",
        "state": "PREPARED",
        "producer_authenticated": True,
        "effect_proof": effect_proof_reference,
        "material_ref": material_ref,
        "intent": facts["intent"],
        "selection": facts["selection"],
        "epoch": facts["epoch"],
        "epoch_ref": plan["epoch"],
        "execution_source_pins": facts["source_pins"],
        "old_pointer": old,
        "before": classifier._epoch_pointer(plan["current"]),
        "after": classifier._epoch_pointer(material["resolved"]["registry"]),
        "custody_record_path": str(root / "retained-taxonomy-custody.json"),
    }
    _epoch_material(prepared)
    save(target, prepared)
    return _ref(target)


def _prepared_record(reference):
    prepared = checked(reference)
    n.require(prepared["schema"] == "millefeuille-native-taxonomy-epoch-precommit/v1")
    n.require(
        prepared["state"] == "PREPARED" and prepared["producer_authenticated"] is True
    )
    proof, guard, facts = _effect_record(prepared["effect_proof"])
    n.require(facts["stage"] == "classification")
    n.require(
        prepared["intent"] == facts["intent"]
        and prepared["selection"] == facts["selection"]
    )
    n.require(
        prepared["epoch"] == facts["epoch"]
        and prepared["execution_source_pins"] == facts["source_pins"]
    )
    root = Path(prepared["effect_proof"]["path"]).parent
    n.require(Path(reference["path"]) == root / "taxonomy-precommit.json")
    n.require(
        prepared["custody_record_path"] == str(root / "retained-taxonomy-custody.json")
    )
    material, epoch = _epoch_material(prepared)
    # A saved full ref authenticates the old pointer's bytes/identity; the old
    # pathname need not still contain those bytes after a legitimate native CAS.
    old = prepared["old_pointer"]
    n.require(old["path"] == str(Path(epoch["store"]) / "current.json"))
    n.require(old == material["plan"]["current_ref"])
    return prepared, facts, material, epoch


def verify_taxonomy_epoch_precommit(proof_path, proof_sha256):
    """Read-only live PREPARED verifier; complete hashes BEFORE custody lock."""
    from millefeuille.domain.ordinary_retained import pin

    reference = {"path": str(n.safe_path(proof_path)), "sha256": proof_sha256}
    prepared, facts, _, _ = _prepared_record(reference)
    current = verify_item_effect_scope(
        prepared["effect_proof"]["path"], prepared["effect_proof"]["sha256"]
    )
    n.require(current == facts)
    pin(prepared["old_pointer"])
    n.require(n.load(prepared["old_pointer"]["path"]) == prepared["before"])
    n.require(not os.path.lexists(prepared["custody_record_path"]))
    return prepared


def verify_taxonomy_epoch_custody(proof):
    """Historical own-CAS verifier: later same-lineage native CAS is legitimate.

    Never substitutes the current pointer for old identity, never searches for
    arbitrary ancestry to excuse foreign writes, and never upgrades a caller
    dict to a live item capability.
    """
    from millefeuille.domain.ordinary_retained import ref

    n.require(
        type(proof) is dict
        and proof["schema"] == "millefeuille-native-taxonomy-epoch-cas-custody/v1"
    )
    prepared, facts, material, epoch = _prepared_record(proof["prepared"])
    n.require(n.load(prepared["custody_record_path"]) == proof)
    n.require(proof["effect_proof"] == prepared["effect_proof"])
    n.require(
        proof["intent"] == facts["intent"] and proof["selection"] == facts["selection"]
    )
    n.require(
        proof["epoch"] == facts["epoch"] and proof["item_key"] == facts["item_key"]
    )
    n.require(proof["run_dir"] == facts["run"] and proof["stage"] == "classification")
    n.require(
        proof["revision"] == facts["revision"]
        and proof["execution_source_pins"] == facts["source_pins"]
    )
    record = checked(prepared["effect_proof"])
    n.require(
        proof["guard"]
        == {"path": record["guard"]["path"], "sha256": record["guard"]["sha256"]}
    )
    n.require(proof["fence"] == record["fence"])
    _retained_binding = verify_binding(record["binding"])
    n.require(proof["reservation"] == ref(Path(facts["paper"]) / "reservation.json"))
    n.require(proof["old_pointer"] == prepared["old_pointer"])
    n.require(
        proof["before"] == prepared["before"] and proof["after"] == prepared["after"]
    )
    after = proof["new_pointer"]
    n.require(after["path"] == proof["old_pointer"]["path"])
    if prepared["before"] == prepared["after"]:
        n.require(after == proof["old_pointer"])
    else:
        n.require(after["sha256"] == n.sha(n.canonical(prepared["after"])))
    successor = material["resolved"]["registry"]
    from millefeuille.domain.clean_taxonomy import validate

    validate(successor)
    n.require(
        n.load(Path(epoch["store"]) / (successor["taxonomy_version"] + ".json"))
        == successor
    )
    # Native install_epoch records exact before/after and immutable transition
    # identity. Verification of the current pointer is the caller custody
    # chain's responsibility, so historical predecessors remain valid.
    transition_root = Path(prepared["material_ref"]["path"]).parent
    install = n.load(transition_root / "installation.json")
    from millefeuille.domain.clean_final import _epoch_install_transition

    n.require(install == _epoch_install_transition(material, prepared["material_ref"]))
    n.require(
        n.load(
            Path(epoch["store"]) / (".adoption-" + install["binding_sha256"] + ".json")
        )
        == install
    )
    return True


@contextmanager
def claim_intake(producer, row, *, expires_at):
    _live_producer(producer)
    from millefeuille.domain.ordinary_stopped_terminal import historical_reader_context

    with historical_reader_context(producer.value):
        from millefeuille.domain.ordinary_retained import ref

        value = _live_producer(producer)
        key = row["item_key"]
        n.require(key in checked(producer.recipe)["admitted_keys"])
        n.require(
            row == next(item for item in value["rows"] if item["item_key"] == key)
        )
        admitted = _PDF_READMISSIONS.get((producer.guard["path"], key))
        if admitted is not None:
            n.require(
                verify_pdf_readmission_adjudication(
                    admitted["admission"]["path"], admitted["admission"]["sha256"]
                )
            )
        n.require(
            key in producer.entered
            and (key not in producer.custody.frozen or admitted is not None)
        )
        root = Path(value["events"])
        actor_ref = ref(
            root
            / (
                key
                + ("-readmission-start.json" if admitted is not None else "-start.json")
            )
        )
        actor = n.load(actor_ref["path"])
        n.require(
            actor["item_key"] == key
            and actor["intent"] == value["config"]["invocation_intent"]
        )
        n.require(actor["selection"] == value["config"]["selection_ref"])
        epoch = "intake:" + n.digest(
            {
                "intent": value["config"]["invocation_intent"],
                "selection": value["config"]["selection_ref"],
                "item_key": key,
                "source_pins": checked(producer.recipe)["execution_source_pins"],
            }
        )
        started = {
            "schema": "millefeuille-native-intake-stage/v1",
            "state": "STARTED",
            "guard": producer.guard,
            "recipe": producer.recipe,
            "item_key": key,
            "row": row,
            "actor": actor_ref,
            "kernel_actor": producer.actor,
            "intent": value["config"]["invocation_intent"],
            "selection": value["config"]["selection_ref"],
            "epoch": epoch,
            "source_pins": checked(producer.recipe)["execution_source_pins"],
        }
        started_path = root / (key + "-intake-started.json")
        started_ref = _prospective_ref(started_path, started)
        proof = {
            "schema": "millefeuille-native-intake-effect-proof/v1",
            "ownership": started_ref,
            "expires_at": expires_at,
        }
        if producer.credential_epoch is not None:
            proof["credential_epoch"] = producer.credential_epoch
        if admitted is not None:
            proof["pdf_readmission"] = admitted
        proof_path = root / (key + "-intake-effect-scope.json")
        lockpath = root / (key + "-intake.lock")
        lock = None
        proof_ref = None
        try:
            with _metadata_transaction(
                producer,
                "claim",
                key,
                {started_path: started, proof_path: proof, lockpath: None},
                subject={"started_value": started},
            ):
                lock = os.open(lockpath, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                save(started_path, started)
                save(proof_path, proof)
            proof_ref = _ref(proof_path)
            with _PRODUCER_LOCK:
                n.require(proof_ref["path"] not in _CLAIMS)
                _CLAIMS[proof_ref["path"]] = {
                    "producer": producer,
                    "reference": proof_ref,
                    "thread": threading.get_ident(),
                    "fd": lock,
                    "started": started_ref,
                    "row": row,
                }
            yield started_ref, proof_ref
            done = {
                "schema": "millefeuille-native-intake-stage/v1",
                "state": "COMPLETED",
                "started": started_ref,
                "proof": proof_ref,
                "actor": actor_ref,
                "source_pins": started["source_pins"],
            }
            with _metadata_transaction(
                producer, "claim", key, {root / (key + "-intake-completed.json"): done}
            ):
                save(root / (key + "-intake-completed.json"), done)
        finally:
            if proof_ref is not None:
                with _PRODUCER_LOCK:
                    _CLAIMS.pop(proof_ref["path"], None)
            if lock is not None:
                os.close(lock)


def _verify_intake_effect_scope(reference):
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_retained import pin, validate
    from millefeuille.domain.pipeline_guards import check_pause

    proof = checked(reference)
    n.require(proof["schema"] == "millefeuille-native-intake-effect-proof/v1")
    started = checked(proof["ownership"])
    n.require(
        started["schema"] == "millefeuille-native-intake-stage/v1"
        and started["state"] == "STARTED"
    )
    with _PRODUCER_LOCK:
        claim = _CLAIMS.get(reference["path"])
        n.require(claim is not None and claim["reference"] == reference)
        n.require(
            claim["thread"] == threading.get_ident()
            and claim["started"] == proof["ownership"]
        )
    producer = claim["producer"]
    value = _live_producer(producer)
    config = value["config"]
    key = started["item_key"]
    root = Path(value["events"])
    n.require(
        started["guard"] == producer.guard and started["recipe"] == producer.recipe
    )
    n.require(started["kernel_actor"] == producer.actor)
    n.require(
        started["intent"] == config["invocation_intent"]
        and started["selection"] == config["selection_ref"]
    )
    n.require(
        started["source_pins"]
        == source_pins()
        == checked(producer.recipe)["execution_source_pins"]
    )
    n.require(
        key in checked(producer.recipe)["admitted_keys"] and key in producer.entered
    )
    admitted = _PDF_READMISSIONS.get((producer.guard["path"], key))
    if admitted is not None:
        n.require(
            verify_pdf_readmission_adjudication(
                admitted["admission"]["path"], admitted["admission"]["sha256"]
            )
        )
    lifecycle_fence(config, key, config["invocation_intent"])
    n.require(key not in producer.custody.failed)
    n.require(key not in producer.custody.frozen or admitted is not None)
    n.require(
        claim["row"]
        == started["row"]
        == next(row for row in value["rows"] if row["item_key"] == key)
    )
    n.require(Path(proof["ownership"]["path"]) == root / (key + "-intake-started.json"))
    n.require(Path(reference["path"]) == root / (key + "-intake-effect-scope.json"))
    n.require(not os.path.lexists(root / (key + "-intake-completed.json")))
    pin(started["actor"])
    actor = n.load(started["actor"]["path"])
    n.require(
        started["actor"]["path"]
        == str(
            root
            / (
                key
                + ("-readmission-start.json" if admitted is not None else "-start.json")
            )
        )
    )
    n.require(proof.get("pdf_readmission") == admitted)
    n.require(
        actor["intent"] == started["intent"]
        and actor["selection"] == started["selection"]
    )
    n.require(actor["item_key"] == key and actor["library_id"] == config["library_id"])
    epoch = "intake:" + n.digest(
        {
            "intent": started["intent"],
            "selection": started["selection"],
            "item_key": key,
            "source_pins": source_pins(),
        }
    )
    n.require(started["epoch"] == epoch)
    expiry = proof["expires_at"]
    n.require(
        type(expiry) in (float, int) and math.isfinite(expiry) and time.time() < expiry
    )
    if proof.get("credential_epoch") is not None:
        from millefeuille.domain.native_credential_epochs import verify_epoch

        credential_epoch = verify_epoch(
            proof["credential_epoch"],
            recipe=producer.recipe,
            guard=producer.guard,
            intent=started["intent"],
            selection=started["selection"],
            expected_actor=producer.actor,
        )
        n.require(proof["credential_epoch"] == producer.credential_epoch)
        n.require(expiry == credential_epoch["expires_at"])
    else:
        n.require(
            expiry
            == n.load(root.parent / "handoff-intent.json")["credential_expires_at"]
        )
    for stop in (Path(config["output_dir"]) / "PAUSE", Path(config["shared_stop"])):
        check_pause(stop)
    # Authenticated native source-production transactions are tracked by the
    # existing custody validator. Their own in-progress files are not UNKNOWN
    # predecessors, and never cause run:null to change to a guessed UUID.
    validate(value, producer.custody, key, producer.entered)
    lock = os.fstat(claim["fd"])
    current = (root / (key + "-intake.lock")).stat(follow_symlinks=False)
    n.require((lock.st_dev, lock.st_ino) == (current.st_dev, current.st_ino))
    return {
        "schema": "millefeuille-native-item-effect-scope/v1",
        "producer_authenticated": True,
        "unknown_effects": "NONE",
        "proof": reference,
        "ownership": proof["ownership"],
        "intent": started["intent"],
        "selection": started["selection"],
        "item_key": key,
        "paper": str(
            Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
        ),
        "run": None,
        "pdf_readmission": admitted,
        "stage": "intake",
        "allowed_roles": ["discovery", "ocr", "science"],
        "revision": 0,
        "epoch": epoch,
        "source_pins": source_pins(),
        "expires_at": expiry,
    }


def verify_final_selector(epoch_reference):
    """Exact typed final selector, no alternate/orphan epoch acceptance."""
    from millefeuille.domain import final_classification as classifier
    from millefeuille.domain.ordinary_retained import pin, ref

    epoch = classifier._epoch_document(epoch_reference)
    n.require(epoch["kind"] == "final")
    path = (
        Path(epoch_reference["path"]).parent.parent.parent
        / "classification-final-epoch.json"
    )
    reference = ref(path)
    pin(reference)
    selector = n.load(path)
    n.require(selector["schema"] == "millefeuille-native-final-epoch-selector/v1")
    n.require(selector["epoch_ref"] == epoch_reference)
    n.require(selector["binding_sha256"] == n.digest(epoch))
    n.require(selector["members"] == epoch["members"])
    n.require(selector["invocation_ref"] == epoch["invocation_ref"])
    n.require(selector["selection_ref"] == epoch["selection_ref"])
    n.require(
        selector["registry_pointer"] == classifier._epoch_pointer(epoch["registry"])
    )
    return reference


@contextmanager
def claim_epoch_task(producer, binding_reference, epoch_reference, task, *, expires_at):
    """Finite immutable epoch task, on the caller's existing C-bounded pool.

    Distinct comparisons have disjoint O_EXCL namespaces. They do not take the
    paper mutation lock or a taxonomy/global lock across model/HTTP waits.
    """
    _live_producer(producer)
    from millefeuille.domain.ordinary_stopped_terminal import historical_reader_context

    with historical_reader_context(producer.value):
        from millefeuille.domain import final_classification as c

        binding = verify_binding(binding_reference)
        n.require(binding["recipe"] == producer.recipe)
        _live_producer(producer)
        epoch = c._epoch_document(epoch_reference)
        n.require(epoch["kind"] == "provisional")
        n.require(any(m["item_key"] == binding["item_key"] for m in epoch["members"]))
        plan = c.epoch_reconcile_plan(task["closed"], epoch["store"])
        n.require(plan == task["plan"])
        if task["kind"] == "adjudication":
            n.require(task["request"] in c.epoch_adjudication_requests(plan))
        else:
            n.require(task["kind"] == "install" and task["request"] is None)
        root = Path(binding["root"]) / "epoch-tasks" / n.digest(task)
        fd = None
        reference = None
        try:
            key = binding["item_key"]
            config = producer.value["config"]
            fence = (
                Path(config["taxonomy_store"])
                / "paper-lifecycle-ownership"
                / (config["library_id"] + "-" + key + ".json")
            )
            value = {
                "schema": "millefeuille-native-epoch-task-proof/v1",
                "binding": binding_reference,
                "epoch_ref": epoch_reference,
                "guard": producer.guard,
                "recipe": producer.recipe,
                "intent": binding["original_intent"],
                "selection": binding["selection"],
                "task": task,
                "actor": producer.actor,
                "fence": _ref(fence),
                "source_pins": binding["execution_source_pins"],
                "expires_at": expires_at,
            }
            if producer.credential_epoch is not None:
                value["credential_epoch"] = producer.credential_epoch
            with _metadata_transaction(
                producer,
                "epoch-task",
                key,
                {root / "effect-scope.json": value, root / "task.lock": None},
                subject={"binding": binding_reference, "task": task},
            ):
                root.mkdir(mode=0o700, parents=True, exist_ok=False)
                fd = os.open(
                    root / "task.lock",
                    os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW,
                    0o600,
                )
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                save(root / "effect-scope.json", value)
            reference = _ref(root / "effect-scope.json")
            with _PRODUCER_LOCK:
                _CLAIMS[reference["path"]] = {
                    "producer": producer,
                    "reference": reference,
                    "thread": threading.get_ident(),
                    "fd": fd,
                    "started": reference,
                    "epoch_task": True,
                }
            yield reference
            settled = {
                "schema": "millefeuille-native-epoch-task-settled/v1",
                "proof": reference,
                "task": task,
                "automatic_retry": False,
            }
            with _metadata_transaction(
                producer,
                "epoch-task",
                key,
                {root / "settled.json": settled},
                subject={"binding": binding_reference, "task": task},
            ):
                save(root / "settled.json", settled)
        finally:
            if reference is not None:
                with _PRODUCER_LOCK:
                    _CLAIMS.pop(reference["path"], None)
            if fd is not None:
                os.close(fd)


def _epoch_task_record(reference):
    from millefeuille.domain import final_classification as c
    from millefeuille.domain.deferred_final import source_pins

    value = checked(reference)
    n.require(value["schema"] == "millefeuille-native-epoch-task-proof/v1")
    binding = verify_binding(value["binding"])
    guard = checked(value["guard"])
    epoch = c._epoch_document(value["epoch_ref"])
    task = value["task"]
    key = binding["item_key"]
    config = guard["config"]
    n.require(value["recipe"] == binding["recipe"])
    from millefeuille.domain.native_epoch_contracts import pinned_wire

    n.require(
        value["intent"]
        == binding["original_intent"]
        == pinned_wire(epoch["invocation_ref"])
        == config["invocation_intent"]
    )
    n.require(
        value["selection"]
        == binding["selection"]
        == pinned_wire(epoch["selection_ref"])
        == config["selection_ref"]
    )
    n.require(
        task["plan"]["epoch"] == value["epoch_ref"]
        and task["closed"] == task["plan"]["closed_ref"]
    )
    closed = c.epoch_closed_document(task["closed"])
    n.require(closed["epoch"] == value["epoch_ref"])
    n.require(key in {m["item_key"] for m in epoch["members"]})
    n.require(
        value["source_pins"]
        == binding["execution_source_pins"]
        == epoch["source_pins"]
        == source_pins()
    )
    n.require(
        Path(reference["path"])
        == Path(binding["root"]) / "epoch-tasks" / n.digest(task) / "effect-scope.json"
    )
    if task["kind"] == "adjudication":
        n.require(task["request"] in c.epoch_adjudication_requests(task["plan"]))
    else:
        n.require(task["kind"] == "install" and task["request"] is None)
    fence = (
        Path(config["taxonomy_store"])
        / "paper-lifecycle-ownership"
        / (config["library_id"] + "-" + key + ".json")
    )
    n.require(value["fence"]["path"] == str(fence))
    checked(value["fence"])
    n.require(
        lifecycle_fence(config, key, value["intent"])["authority_sha256"]
        == value["intent"]["sha256"]
    )
    n.require(checked(value["recipe"])["original_intent"] == value["intent"])
    if value.get("credential_epoch") is not None:
        from millefeuille.domain.native_credential_epochs import verify_epoch

        credential_epoch = verify_epoch(
            value["credential_epoch"],
            recipe=value["recipe"],
            guard=value["guard"],
            intent=value["intent"],
            selection=value["selection"],
            expected_actor=value["actor"],
        )
        n.require(value["expires_at"] == credential_epoch["expires_at"])
    facts = {
        "schema": "millefeuille-native-item-effect-scope/v1",
        "producer_authenticated": True,
        "unknown_effects": "NONE",
        "proof": reference,
        "ownership": reference,
        "intent": value["intent"],
        "selection": value["selection"],
        "item_key": key,
        "paper": str(Path(binding["run_dir"]).parent.parent),
        "run": binding["run_dir"],
        "stage": "classification",
        "allowed_roles": ["classification"],
        "revision": 0,
        "epoch": value["epoch_ref"]["sha256"],
        "source_pins": value["source_pins"],
        "expires_at": value["expires_at"],
    }
    return value, guard, facts


def _verify_epoch_task_scope(reference):
    from millefeuille.domain.ordinary_retained import validate
    from millefeuille.domain.pipeline_guards import check_pause

    proof, guard, facts = _epoch_task_record(reference)
    with _PRODUCER_LOCK:
        claim = _CLAIMS.get(reference["path"])
        n.require(claim is not None and claim.get("epoch_task") is True)
        n.require(
            claim["reference"] == reference and claim["thread"] == threading.get_ident()
        )
    producer = claim["producer"]
    _live_producer(producer)
    n.require(producer.guard == proof["guard"] and producer.actor == proof["actor"])
    n.require(time.time() < facts["expires_at"])
    lock = os.fstat(claim["fd"])
    expected = (Path(reference["path"]).parent / "task.lock").stat(
        follow_symlinks=False
    )
    n.require((lock.st_dev, lock.st_ino) == (expected.st_dev, expected.st_ino))
    for path in (
        Path(guard["config"]["output_dir"]) / "PAUSE",
        guard["config"]["shared_stop"],
    ):
        check_pause(n.safe_path(path))
    validate(guard, producer.custody, facts["item_key"], producer.entered)
    return facts


def _ordered_transition(
    binding_reference, phase, revision, stage, predecessor, epoch, seed=None
):
    from millefeuille.domain import final_classification as c

    binding = verify_binding(binding_reference)
    document = c._epoch_document(epoch)
    n.require(phase in {"provisional", "reconciled"})
    n.require(
        document["kind"] == ("provisional" if phase == "provisional" else "final")
    )
    member = next(
        m for m in document["members"] if m["item_key"] == binding["item_key"]
    )
    if predecessor is None:
        n.require(
            stage in {"classify_provisional", "classify_reconciled"} and revision == 0
        )
        n.require(seed is not None)
        value = checked(seed)
        n.require(value["schema"] == "millefeuille-native-stage-seed/v1")
        n.require(value["binding"] == binding_reference and value["epoch"] == epoch)
        n.require(
            value["phase"] == phase
            and value["next_stage"] == stage
            and value["predecessor"] is None
        )
        n.require(Path(seed["path"]) == Path(binding["root"]) / (phase + "-seed.json"))
        if stage == "classify_provisional":
            n.require(
                phase == "provisional" and member.get("completed_checkpoint") is None
            )
        else:
            n.require(
                phase == "reconciled"
                and binding.get("completed_checkpoint") is not None
            )
            n.require(member["completed_checkpoint"] == binding["completed_checkpoint"])
        return
    old = verify(predecessor, binding_reference=binding_reference)
    if old["phase"] == "provisional":
        n.require(old["stage"] == "classify_provisional" and old["next_stage"] is None)
        n.require(
            stage == "classify_reconciled" and phase == "reconciled" and revision == 0
        )
        return
    n.require(old["phase"] == phase == "reconciled" and old["epoch"] == epoch)
    allowed = {
        "classify_reconciled": "review",
        "review": old["next_stage"],
        "correction": "classify_reconciled",
        "publish": "readback",
        "readback": "retain",
    }
    n.require(old["stage"] in allowed and allowed[old["stage"]] == stage)
    n.require(old["next_stage"] == stage)
    n.require(revision == old["revision"] + (stage == "correction"))
    n.require(stage != "correction" or revision == 1)
    if old["stage"] == "review":
        outcome = checked(old["evidence"]["review"])
        n.require(
            (stage == "publish" and outcome["decision"] == "PASS")
            or (stage == "correction" and outcome["decision"] == "REVISE")
        )


def _stage_render_binding(value, binding, rendered, manifest):
    """Inner authenticity never substitutes for exact outer A-item ancestry."""
    reservation = checked(binding["reservation"])
    n.require(rendered["run_dir"] == binding["run_dir"])
    n.require(rendered["science_ref"] == binding["science_receipt"])
    n.require(manifest["item_key"] == binding["item_key"] == reservation["item_key"])
    n.require(str(manifest["library_id"]) == str(reservation["library_id"]))
    n.require(
        rendered["epoch"] == value["epoch"]
        and rendered["revision"] == value["revision"]
    )
    from millefeuille.domain.final_classification import _epoch_verify_proposal

    proposal = _epoch_verify_proposal(rendered["proposal_ref"])
    n.require(proposal["member"]["item_key"] == binding["item_key"])
    n.require(proposal["member"]["science_ref"] == binding["science_receipt"])


def _verify_stage_evidence(value):
    """Typed native evidence, not arbitrary caller evidence dictionaries."""
    from millefeuille.domain import final_classification as c
    from millefeuille.domain import parallel_native_stages as stages

    binding = verify_binding(value["binding"])
    stage = value["stage"]
    evidence = value["evidence"]
    expected = {
        "classify_provisional": {"proposal"},
        "classify_reconciled": {"proposal"},
        "review": {"render", "review"},
        "correction": {"science", "parent_review"},
        "publish": {"publication"},
        "readback": {"readback", "publication"},
        "retain": {"retention", "intent", "completed"},
    }
    n.require(set(evidence) == expected[stage])
    if stage.startswith("classify_"):
        proposal = c._epoch_verify_proposal(evidence["proposal"])
        n.require(proposal["member"]["item_key"] == binding["item_key"])
        n.require(proposal["member"]["science_ref"] == binding["science_receipt"])
        n.require(proposal["epoch"] == value["epoch"])
        n.require(proposal["member"].get("revision", 0) == value["revision"])
    elif stage == "review":
        predecessor = verify(value["predecessor"], binding_reference=value["binding"])
        n.require(predecessor["stage"] == "classify_reconciled")
        rendered, manifest, selected = stages.exact_render(evidence["render"])
        _stage_render_binding(value, binding, rendered, manifest)
        n.require(rendered["proposal_ref"] == predecessor["evidence"]["proposal"])
        own = stage_root(binding, value["phase"], value["revision"], stage)
        n.require(
            Path(evidence["render"]["path"]).parent == own
            and Path(evidence["review"]["path"]).parent == own
        )
        outcome = checked(evidence["review"])
        n.require(
            rendered["epoch"] == value["epoch"]
            and rendered["revision"] == value["revision"]
        )
        stages.verify_epoch_review_outcome(evidence["render"], evidence["review"])
        n.require(
            value["next_stage"]
            == (
                "publish"
                if outcome["decision"] == "PASS"
                else "correction"
                if outcome["decision"] == "REVISE"
                and value["revision"] == 0
                and checked(binding["recipe"])["max_revision_rounds"] == 1
                else None
            )
        )
    elif stage == "correction":
        from millefeuille.domain.clean_evidence import project
        from millefeuille.domain.scientific_revision import science_path

        n.require(value["revision"] == 1)
        n.require(
            evidence["science"] == _ref(science_path(Path(binding["run_dir"]), 1))
        )
        n.require(
            project(Path(binding["run_dir"]), revision=1)["summary"]
            == checked(evidence["science"])["summary"]
        )
        predecessor = verify(value["predecessor"])
        n.require(predecessor["evidence"]["review"] == evidence["parent_review"])
    elif stage == "publish":
        predecessor = verify(value["predecessor"], binding_reference=value["binding"])
        n.require(
            predecessor["stage"] == "review" and predecessor["next_stage"] == "publish"
        )
        publication, rendered, manifest = stages.verify_native_publication(
            evidence["publication"]
        )
        n.require(publication["render"] == predecessor["evidence"]["render"])
        n.require(publication["review"] == predecessor["evidence"]["review"])
        _stage_render_binding(value, binding, rendered, manifest)
        n.require(
            Path(evidence["publication"]["path"]).parent
            == stage_root(binding, value["phase"], value["revision"], stage)
        )
    elif stage == "readback":
        predecessor = verify(value["predecessor"], binding_reference=value["binding"])
        n.require(predecessor["stage"] == "publish")
        n.require(evidence["publication"] == predecessor["evidence"]["publication"])
        publication, rendered, manifest = stages.verify_native_publication(
            evidence["publication"]
        )
        _stage_render_binding(value, binding, rendered, manifest)
        readback = stages.verify_native_readback(
            evidence["publication"], evidence["readback"]
        )
        n.require(readback["publication"] == predecessor["evidence"]["publication"])
        n.require(
            Path(evidence["readback"]["path"]).parent
            == stage_root(binding, value["phase"], value["revision"], stage)
        )
        n.require(
            value["next_stage"]
            == (
                None
                if binding.get("completed_checkpoint") is not None
                or binding.get("imported_retired_source") is not None
                else "retain"
            )
        )
    elif stage == "retain":
        local = verify_native_epoch_completed_retention(binding["run_dir"])
        n.require(local["item_key"] == binding["item_key"])
        n.require(
            evidence["intent"]
            == _ref(Path(binding["run_dir"]) / "07-retention-intent.json")
        )
        n.require(
            evidence["completed"]
            == _ref(Path(binding["run_dir"]) / "08-retention-completed.json")
        )
        n.require(checked(evidence["retention"])["status"] == "no-local-pdf")
    return True


_VERIFY_CACHE = ContextVar("native_stage_verification_cache", default=None)


def verify(reference, *, binding_reference=None, _seen=None):
    cache = _VERIFY_CACHE.get()
    own = cache is None
    token = _VERIFY_CACHE.set({}) if own else None
    cache = _VERIFY_CACHE.get()
    key = (reference["path"], reference["sha256"])
    try:
        if key in cache:
            value = cache[key]
            n.require(value is not None)
            if binding_reference is not None:
                n.require(value["binding"] == binding_reference)
            return value
        cache[key] = None  # recursive ancestry cycle is a denial, never a PASS
        value = _verify_uncached(
            reference, binding_reference=binding_reference, _seen=_seen
        )
        cache[key] = value
        return value
    finally:
        if own:
            _VERIFY_CACHE.reset(token)


def verify_native_epoch_retention_owner(proof_path, proof_sha256):
    from millefeuille.domain.standalone_retention import _pdf_paths

    reference = {"path": proof_path, "sha256": proof_sha256}
    facts = verify_item_effect_scope(proof_path, proof_sha256)
    n.require(facts["stage"] == "retention")
    proof, guard, _ = _effect_record(reference)
    started = checked(proof["ownership"])
    n.require(started["stage"] == "retain")
    previous = verify(started["predecessor"])
    n.require(previous["stage"] == "readback" and previous["next_stage"] == "retain")
    binding = verify_binding(started["binding"])
    n.require(
        previous["binding"] == started["binding"]
        and previous["epoch"] == started["epoch"]
    )
    references = [
        started["predecessor"],
        *previous["evidence"].values(),
        binding["science_receipt"],
        binding["manifest"],
        binding["reservation"],
        binding["selected"],
    ]
    result = {
        "schema": "millefeuille-native-epoch-retention-owner/v1",
        "producer_authenticated": True,
        "native_binding": started["binding"],
        "item_key": binding["item_key"],
        "run_dir": binding["run_dir"],
        "canonical_refs": references,
        "deletion_set": [str(p) for p in _pdf_paths(Path(binding["run_dir"]))],
        "retention07_hook": facts["retention07_hook"],
    }
    if binding.get("source_kind") == "multi":
        from millefeuille.domain.multi_pdf_intake import load_scope, physical_sources

        descriptors = list(physical_sources(load_scope(Path(binding["run_dir"]))))
        n.require(set(result["deletion_set"]) == {d["path"] for d in descriptors})
        result.update(source_kind="multi", source_descriptors=descriptors)
    elif binding.get("source_kind") == "known-partial-source":
        from millefeuille.domain.known_partial_source import physical_sources

        descriptors = physical_sources(Path(binding["run_dir"]))
        n.require(set(result["deletion_set"]) == {d["path"] for d in descriptors})
        n.require(len(descriptors) == 3)
        result.update(
            source_kind="known-partial-source", source_descriptors=descriptors
        )
    return result


def produce_native_epoch_retirement_successor(intent_reference):
    """Actual native retain producer, BEFOREdelete and before publishing exit."""
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.parallel_native_stages import epoch_retention_local

    facts = dict(require_current(Path(intent_reference["path"]), role="retention"))
    owner = verify_native_epoch_retention_owner(
        facts["proof"]["path"], facts["proof"]["sha256"]
    )
    with _PRODUCER_LOCK:
        claim = _CLAIMS[facts["proof"]["path"]]
        producer = claim["producer"]
    intent = checked(intent_reference)
    witness = intent["successor_witness"]
    run, _, binding = epoch_retention_local(witness)
    n.require(
        intent["binding"] == binding
        and Path(intent_reference["path"]) == run / "07-retention-intent.json"
    )
    n.require(intent["successor_witness_sha256"] == n.digest(witness))
    with producer.custody.lock:
        transition = dict(producer.custody.retirements[facts["item_key"]])
    transition_ref = {k: transition[k] for k in ("path", "sha256")}
    original = checked(transition_ref)
    n.require(
        original["effect_proof"] == facts["proof"]
        and original["ownership"] == facts["ownership"]
    )
    n.require(
        set(original["originals"]) == set(intent["files"]) == set(owner["deletion_set"])
    )
    descriptors = {d["path"]: d for d in binding.get("source_descriptors", [])}
    for path, before in original["originals"].items():
        expected_sha = (
            descriptors[path]["sha256"]
            if binding.get("source_kind") in {"multi", "known-partial-source"}
            else binding["source"]["sha256"]
        )
        n.require(before["sha256"] == expected_sha)
        n.require(Path(path).exists())
        n.require(n.sha(n.read_bytes(path)) == before["sha256"])
        n.require(
            all(
                str(v) == before["custody"][k] for k, v in intent["files"][path].items()
            )
        )
    destination = Path(producer.value["events"]) / (
        facts["item_key"] + "-native-epoch-PREUNLINK.json"
    )
    value = {
        "schema": "millefeuille-native-preunlink-retirement-successor/v1",
        "producer_guard": producer.guard,
        "effect_proof": facts["proof"],
        "intent_ref": intent_reference,
        "transition_ref": transition_ref,
        "item_key": facts["item_key"],
        "run_dir": str(run),
        "successor_witness_sha256": n.digest(witness),
        "execution_source_pins": facts["source_pins"],
        "canonical_chain_sha256": n.digest(witness["chain"]),
        "canonical_refs": witness["chain"]["refs"],
        "native_binding": owner["native_binding"],
        "source": binding["source"],
        "actor": producer.actor,
        "state": "PREUNLINK_AUTHENTICATED_NO_REPLAY",
    }
    save(destination, value)
    from millefeuille.domain.final_durability import sync

    sync(destination.parent)
    return _ref(destination)


def _epoch_successor_core(intent_reference, transition_reference):
    from millefeuille.domain.deferred_final import source_pins

    intent = checked(intent_reference)
    transition = checked(transition_reference)
    witness = intent["successor_witness"]
    proof = checked(transition["effect_proof"])
    started = checked(proof["ownership"])
    guard = checked(proof["guard"])
    n.require(
        started["stage"] == "retain"
        and proof["schema"] == "millefeuille-native-item-effect-proof/v1"
    )
    n.require(
        proof["ownership"] == transition["ownership"]
        and proof["actor"] == started["actor"]
    )
    n.require(started["producer_guard"] == proof["guard"])
    n.require(transition["item_key"] == started["item_key"])
    n.require(
        transition["intent"] == started["intent"]
        if "intent" in started
        else transition["intent"] == guard["config"]["invocation_intent"]
    )
    n.require(
        Path(intent_reference["path"])
        == Path(transition["run_dir"]) / "07-retention-intent.json"
    )
    n.require(
        transition_reference["path"]
        == str(
            Path(guard["events"])
            / (transition["item_key"] + "-retirement-in-progress.json")
        )
    )
    canonical_ref = _ref(
        Path(guard["events"])
        / (transition["item_key"] + "-native-epoch-PREUNLINK.json")
    )
    canonical = checked(canonical_ref)
    n.require(
        canonical["schema"] == "millefeuille-native-preunlink-retirement-successor/v1"
    )
    n.require(canonical["state"] == "PREUNLINK_AUTHENTICATED_NO_REPLAY")
    n.require(
        canonical["intent_ref"] == intent_reference
        and canonical["transition_ref"] == transition_reference
    )
    n.require(
        canonical["effect_proof"] == transition["effect_proof"]
        and canonical["producer_guard"] == proof["guard"]
    )
    n.require(canonical["actor"] == proof["actor"])
    n.require(witness["schema"] == "millefeuille-native-epoch-retention-witness/v1")
    n.require(
        canonical["successor_witness_sha256"]
        == intent["successor_witness_sha256"]
        == n.digest(witness)
    )
    n.require(canonical["canonical_chain_sha256"] == n.digest(witness["chain"]))
    n.require(
        canonical["native_binding"]
        == started["binding"]
        == witness["chain"]["native_binding"]
    )
    n.require(
        canonical["source"] == witness["chain"]["source"] == intent["binding"]["source"]
    )
    n.require(canonical["canonical_refs"] == witness["chain"]["refs"])
    n.require(
        canonical["execution_source_pins"]
        == transition["execution_source_pins"]
        == proof["source_pins"]
        == source_pins()
    )
    native = checked(canonical["native_binding"])
    recipe = checked(native["recipe"])
    n.require(recipe["original_intent"] == guard["config"]["invocation_intent"])
    n.require(recipe["selection"] == guard["config"]["selection_ref"])
    n.require(native["item_key"] == canonical["item_key"] == transition["item_key"])
    n.require(native["run_dir"] == canonical["run_dir"] == transition["run_dir"])
    n.require(set(intent["files"]) == set(transition["originals"]))
    multi = intent["binding"].get("source_kind") == "multi"
    if multi:
        from millefeuille.domain.multi_pdf_intake import load_scope, physical_sources
        from millefeuille.domain.multi_pdf_science import verify_cloud_receipt

        descriptors = list(physical_sources(load_scope(Path(canonical["run_dir"]))))
        n.require(intent["binding"]["source_descriptors"] == descriptors)
        n.require(set(intent["files"]) == {d["path"] for d in descriptors})
        n.require(len(descriptors) == 3 * len(canonical["source"]["members"]))
        verify_cloud_receipt(intent["cloud_readback"], intent["binding"])
        by_path = {d["path"]: d for d in descriptors}
    elif intent["binding"].get("source_kind") == "known-partial-source":
        from millefeuille.domain.known_partial_source import physical_sources
        from millefeuille.domain.standalone_retention import _receipt

        descriptors = physical_sources(Path(canonical["run_dir"]))
        n.require(intent["binding"]["source_descriptors"] == descriptors)
        n.require(set(intent["files"]) == {d["path"] for d in descriptors})
        n.require(len(descriptors) == 3)
        _receipt(intent["cloud_readback"], intent["binding"])
        by_path = {d["path"]: d for d in descriptors}
    else:
        n.require(len(intent["files"]) == 2)
        by_path = None
    for path, original in transition["originals"].items():
        expected_sha = (
            by_path[path]["sha256"]
            if by_path is not None
            else canonical["source"]["sha256"]
        )
        n.require(original["sha256"] == expected_sha)
        n.require(str(intent["files"][path]["size"]) == original["custody"]["size"])
        n.require(
            all(
                str(v) == original["custody"][k]
                for k, v in intent["files"][path].items()
            )
        )
    for reference in canonical["canonical_refs"]:
        checked(reference)
    return canonical_ref, canonical, intent, transition


def verify_retirement_intent_successor(
    intent_path, intent_sha256, transition_path, transition_sha256, *, phase
):
    n.require(phase in {"before-unlink", "authorized-absence"})
    intent_reference = {"path": intent_path, "sha256": intent_sha256}
    transition_reference = {"path": transition_path, "sha256": transition_sha256}
    canonical_ref, canonical, intent, transition = _epoch_successor_core(
        intent_reference, transition_reference
    )
    if phase == "before-unlink":
        facts = verify_item_effect_scope(
            transition["effect_proof"]["path"], transition["effect_proof"]["sha256"]
        )
        n.require(
            facts["stage"] == "retention" and facts["item_key"] == canonical["item_key"]
        )
        from millefeuille.domain.parallel_native_stages import epoch_retention_local

        n.require(
            epoch_retention_local(intent["successor_witness"])[2] == intent["binding"]
        )
        n.require(all(Path(p).exists() for p in intent["files"]))
    return {
        "schema": "millefeuille-native-retirement-intent-successor/v1",
        "producer_authenticated": True,
        "intent_ref": intent_reference,
        "transition_ref": transition_reference,
        "item_key": canonical["item_key"],
        "run_dir": canonical["run_dir"],
        "successor_witness_sha256": canonical["successor_witness_sha256"],
        "execution_source_pins": canonical["execution_source_pins"],
        "canonical_successor_ref": canonical_ref,
    }


def verify_native_epoch_retired_source(run_dir):
    """Non-recursive exact source tombstone core for immutable science readers.

    Full review/writeback/readback verification is performed by the enclosing
    typed completed reader. This core prevents a circular missing-PDF reader.
    """
    run = n.safe_path(run_dir)
    intent_ref = _ref(run / "07-retention-intent.json")
    intent = checked(intent_ref)
    witness = intent["successor_witness"]
    readback = checked(witness["readback"])
    native = checked(readback["binding"])
    recipe = checked(native["recipe"])
    invocation = Path(recipe["current_invocation"]["path"]).parent
    transition_ref = _ref(
        invocation / "events" / (native["item_key"] + "-retirement-in-progress.json")
    )
    _, canonical, _, _ = _epoch_successor_core(intent_ref, transition_ref)
    n.require(
        native["run_dir"] == str(run)
        and intent["binding"]["source"] == canonical["source"]
    )
    return intent["binding"]


def verify_native_epoch_completed_retention(run_dir):
    from millefeuille.domain.parallel_native_stages import (
        validate_epoch_completed_retention,
    )

    return validate_epoch_completed_retention(n.safe_path(run_dir))


_PDF_CONTEXTS = {}
_PDF_READMISSIONS = {}


def pdf_admission_input_preflight(guard, plan_reference):
    """Same actual proof inputs BEFORE handoff/mint and before PDF claim writes.

    Never synthesize/rebase a prospective baseline to hide a missing gate.
    Historical public reports keep their role; result/guard stay private wire;
    established baseline stays its original authenticated FULL custody ref.
    """
    from millefeuille.domain.native_epoch_contracts import pinned_wire
    from millefeuille.domain.pdf_refusal_readmission import admission_report_inputs

    proposed = checked(plan_reference)
    reports = admission_report_inputs(proposed)
    predecessor_result = reports["predecessor_result"]
    checked(predecessor_result)
    predecessor_guard = _ref(
        Path(predecessor_result["path"]).parent / "retained-guard.json"
    )
    checked(predecessor_guard)
    # The pre-existing admission gate is mandatory, not inferred from metadata.
    if "prospective_baseline" in guard:
        baseline = guard["prospective_baseline"]
    else:
        from millefeuille.domain.ordinary_mixed_resume import (
            inherited_established_baseline,
        )

        baseline = inherited_established_baseline(guard)
    checked(pinned_wire(baseline))  # existing R6 pin-first projection; no fresh ref()
    return {
        "predecessor_result": predecessor_result,
        "predecessor_guard": predecessor_guard,
        "established_baseline": baseline,
    }


@contextmanager
def pdf_readmission_claim(producer, plan_reference, key):
    """One finite metadata reservation, actual PDF-owner producer, then commit.

    The existing readmission API requires its short native taxonomy lock. This
    scope ends before intake/provider/PDF work; it never encloses scientific IO.
    """
    _live_producer(producer)
    from millefeuille.domain.ordinary_stopped_terminal import historical_reader_context

    with historical_reader_context(producer.value):
        from millefeuille.domain.pdf_refusal_readmission import (
            begin_admission,
            eligibility,
            plan,
        )
        from millefeuille.domain.pipeline_guards import Lane

        _live_producer(producer)
        proposed = checked(plan_reference)
        n.require(
            proposed == plan(proposed["eligibility_ref"], proposed["qualification_ref"])
        )
        n.require(proposed["intent"] == producer.value["config"]["invocation_intent"])
        n.require(proposed["selection"] == producer.value["config"]["selection_ref"])
        entry = next(e for e in proposed["entries"] if e["item_key"] == key)
        n.require(
            eligibility(entry)["eligible"]
            and key in proposed["required_admission_keys"]
        )
        old = producer.value["reservation_continuations"][key]
        n.require(
            old["passive_checkpoint"]["item"]["status"] == "ineligible-before-provider"
        )
        n.require(old["passive_checkpoint"]["item"] == entry["oldOutcome"])
        root = Path(producer.value["events"])
        barrier_path = root / (key + "-pdf-admission-open.json")
        barrier = {
            "schema": "millefeuille-native-final-admission-open/v1",
            "intent": proposed["intent"],
            "selection": proposed["selection"],
            "plan": plan_reference,
            "producer_guard": producer.guard,
            "state": "ADMISSION_OPEN",
        }
        admission_barrier = _prospective_ref(barrier_path, barrier)
        recipe_value = checked(producer.recipe)
        identity = n.digest(
            {
                "plan": n.digest(proposed),
                "item_key": key,
                "refusal": entry["refusal"],
                "invocation": recipe_value["current_invocation"],
            }
        )
        stage_root = Path(entry["old_run"]) / "document-readmissions" / identity
        inputs = pdf_admission_input_preflight(producer.value, plan_reference)
        predecessor_result, predecessor_guard = (
            inputs["predecessor_result"],
            inputs["predecessor_guard"],
        )
        fence = (
            Path(producer.value["config"]["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (producer.value["config"]["library_id"] + "-" + key + ".json")
        )
        record = {
            "schema": "millefeuille-native-pdf-readmission-context-proof/v1",
            "producer_guard": producer.guard,
            "recipe": producer.recipe,
            "plan": plan_reference,
            "item_key": key,
            "actor": producer.actor,
            "admission_identity": identity,
            "stage_root": str(stage_root),
            "ownership": _ref(fence),
            "authority": proposed["intent"],
            "predecessor_guard": predecessor_guard,
            "predecessor_result": predecessor_result,
            "established_baseline": inputs["established_baseline"],
            "admission_barrier": admission_barrier,
            "taxonomy_custody": [dict(v) for v in producer.custody.taxonomy],
        }
        path = root / (key + "-pdf-readmission-context.json")
        reference = _prospective_ref(path, record)
        # Exact expected serializer outputs of the separately owned real producer.
        # These are metadata plans, not replacement writes or manufactured evidence.
        adjudication = {
            "schema": "millefeuille-native-pdf-refusal-adjudication/v1",
            "item_key": key,
            "admission_identity": identity,
            "plan": plan_reference,
            "plan_identity": n.digest(proposed),
            "context": reference,
            "intent": proposed["intent"],
            "selection": proposed["selection"],
            "authority": record["authority"],
            "predecessor_guard": predecessor_guard,
            "predecessor_result": predecessor_result,
            "established_baseline": record["established_baseline"],
            "taxonomy_custody": record["taxonomy_custody"],
            "current_invocation": recipe_value["current_invocation"],
            "execution_source_pins": recipe_value["execution_source_pins"],
            "old_refusal": entry["oldOutcome"]["document_failure"],
            "old_download": entry["download"],
            "old_actor": entry["priorActor"],
            "original_run": entry["old_run"],
            "original_source": entry["source"],
            "closed_inventory": entry["sealedInventory"],
            "eligibility_proof": proposed["eligibility_ref"],
            "qualification_proof": proposed["qualification_ref"],
            "fixed_planner": proposed["fixed_planner"],
            "stage_root": str(stage_root),
            "historical_outcome_unchanged": True,
            "kind": "FIRST_PROVIDER_ADMISSION_AFTER_FALSE_LOCAL_REFUSAL",
            "provider_dispatch": "NOT_STARTED",
            "automatic_retry": False,
        }
        started = {
            "schema": "millefeuille-native-pdf-readmission-started/v1",
            "adjudication": _prospective_ref(
                stage_root / "ADJUDICATION.json", adjudication
            ),
            "item_key": key,
            "admission_identity": identity,
            "state": "ADMITTED_AWAITING_FIRST_NATIVE_STAGE",
            "automatic_retry": False,
        }
        with Lane(Path(producer.value["config"]["taxonomy_store"])) as lane:
            with _metadata_transaction(
                producer,
                "admission",
                key,
                {
                    barrier_path: barrier,
                    path: record,
                    stage_root / "ADJUDICATION.json": adjudication,
                    stage_root / "ADMISSION-STARTED.json": started,
                },
            ):
                save(barrier_path, barrier)
                save(path, record)
                n.require(_ref(path) == reference)
                with _PRODUCER_LOCK:
                    n.require(reference["path"] not in _PDF_CONTEXTS)
                    _PDF_CONTEXTS[reference["path"]] = {
                        "producer": producer,
                        "reference": reference,
                        "thread": threading.get_ident(),
                        "lane": lane,
                    }
                # Only the genuine fsync-fixed owned PDF producer creates these.
                try:
                    admitted = begin_admission(plan_reference, reference, key)
                    n.require(
                        admitted["admission"]
                        == _prospective_ref(
                            stage_root / "ADMISSION-STARTED.json", started
                        )
                    )
                except BaseException:
                    with _PRODUCER_LOCK:
                        _PDF_CONTEXTS.pop(reference["path"], None)
                    raise
            try:
                # Custody has now committed exact physical metadata. Registration
                # occurs while existing PDF API's actual native lock is still held.
                yield reference, admitted
            finally:
                with _PRODUCER_LOCK:
                    _PDF_CONTEXTS.pop(reference["path"], None)


def _pdf_context_record(reference):
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.pdf_refusal_readmission import eligibility

    context = checked(reference)
    guard = checked(context["producer_guard"])
    recipe = checked(context["recipe"])
    proposed = checked(context["plan"])
    key = context["item_key"]
    n.require(
        context["schema"] == "millefeuille-native-pdf-readmission-context-proof/v1"
    )
    n.require(
        recipe["original_intent"]
        == proposed["intent"]
        == guard["config"]["invocation_intent"]
    )
    n.require(
        recipe["selection"] == proposed["selection"] == guard["config"]["selection_ref"]
    )
    n.require(recipe["execution_source_pins"] == source_pins())
    n.require(
        key in proposed["required_admission_keys"] and key in recipe["admitted_keys"]
    )
    entry = next(e for e in proposed["entries"] if e["item_key"] == key)
    n.require(eligibility(entry)["eligible"])
    identity = n.digest(
        {
            "plan": n.digest(proposed),
            "item_key": key,
            "refusal": entry["refusal"],
            "invocation": recipe["current_invocation"],
        }
    )
    n.require(context["admission_identity"] == identity)
    n.require(
        context["stage_root"]
        == str(Path(entry["old_run"]) / "document-readmissions" / identity)
    )
    n.require(context["established_baseline"] == guard["prospective_baseline"])
    n.require(
        context["admission_barrier"]["path"]
        == str(Path(guard["events"]) / (key + "-pdf-admission-open.json"))
    )
    barrier = checked(context["admission_barrier"])
    n.require(
        barrier["producer_guard"] == context["producer_guard"]
        and barrier["plan"] == context["plan"]
    )
    n.require(barrier["state"] == "ADMISSION_OPEN")
    for name in ("authority", "predecessor_guard", "predecessor_result", "ownership"):
        checked(context[name])
    from millefeuille.domain.native_epoch_contracts import pinned_wire

    checked(pinned_wire(context["established_baseline"]))
    fence = checked(context["ownership"])
    n.require(fence["authority_sha256"] == proposed["intent"]["sha256"])
    n.require(fence["output_dir"] == guard["config"]["output_dir"])
    n.require(context["authority"] == proposed["intent"])
    from millefeuille.domain.pdf_refusal_readmission import admission_report_inputs

    n.require(
        context["predecessor_result"]
        == admission_report_inputs(proposed)["predecessor_result"]
    )
    n.require(
        Path(reference["path"])
        == Path(guard["events"]) / (key + "-pdf-readmission-context.json")
    )
    return context, guard, recipe, proposed, entry


def verify_pdf_readmission_context(path, sha256):
    path = str(n.safe_path(path))
    reference = {"path": path, "sha256": sha256}
    context, guard, recipe, proposed, entry = _pdf_context_record(reference)
    with _PRODUCER_LOCK:
        claim = _PDF_CONTEXTS.get(path)
        n.require(
            claim is not None
            and claim["reference"] == reference
            and claim["thread"] == threading.get_ident()
        )
    producer = claim["producer"]
    _live_producer(producer)
    n.require(
        producer.guard == context["producer_guard"]
        and producer.actor == context["actor"]
    )
    stream = claim["lane"].local.stream
    n.require(_kernel_lock_owned(claim["lane"].path, stream.fileno()))
    n.require(
        not (
            Path(guard["events"]).parent / "classification-admission-closed.json"
        ).exists()
    )
    facts = {
        "schema": "millefeuille-native-pdf-readmission-context/v1",
        "producer_authenticated": True,
        "native_root_and_taxonomy_locks_held": True,
        "item_key": context["item_key"],
        "prior_unknown_effects": "NONE",
        "final_epoch_state": "ADMISSION_OPEN",
        "intent": proposed["intent"],
        "selection": proposed["selection"],
        "eligibility_ref": proposed["eligibility_ref"],
        "qualification_ref": proposed["qualification_ref"],
        "execution_source_pins": recipe["execution_source_pins"],
        "output_root": guard["config"]["output_dir"],
        "admission_identity": context["admission_identity"],
        "stage_root": context["stage_root"],
        "current_invocation": recipe["current_invocation"],
        "item_ownership": context["ownership"],
    }
    for name in (
        "authority",
        "predecessor_guard",
        "predecessor_result",
        "established_baseline",
        "admission_barrier",
        "taxonomy_custody",
    ):
        facts[name] = context[name]
    started = Path(context["stage_root"]) / "ADMISSION-STARTED.json"
    if started.exists():
        facts["admission"] = _ref(started)
    return facts


def verify_pdf_readmission_adjudication(admission_path, sha256):
    admission_path = str(n.safe_path(admission_path))
    reference = {"path": admission_path, "sha256": sha256}
    started = checked(reference)
    record = checked(started["adjudication"])
    context, guard, recipe, proposed, entry = _pdf_context_record(record["context"])
    n.require(started["schema"] == "millefeuille-native-pdf-readmission-started/v1")
    n.require(record["schema"] == "millefeuille-native-pdf-refusal-adjudication/v1")
    n.require(
        record["plan"] == context["plan"]
        and record["context"]["path"]
        == str(
            Path(guard["events"])
            / (context["item_key"] + "-pdf-readmission-context.json")
        )
    )
    n.require(record["item_key"] == started["item_key"] == context["item_key"])
    n.require(
        record["admission_identity"]
        == started["admission_identity"]
        == context["admission_identity"]
    )
    n.require(
        record["original_run"] == entry["old_run"]
        and record["original_source"] == entry["source"]
    )
    n.require(record["old_refusal"] == entry["oldOutcome"]["document_failure"])
    n.require(
        record["old_actor"] == entry["priorActor"]
        and record["closed_inventory"] == entry["sealedInventory"]
    )
    n.require(record["current_invocation"] == recipe["current_invocation"])
    n.require(record["execution_source_pins"] == recipe["execution_source_pins"])
    for name in (
        "authority",
        "predecessor_guard",
        "predecessor_result",
        "established_baseline",
        "taxonomy_custody",
    ):
        n.require(record[name] == context[name])
    n.require(record["stage_root"] == context["stage_root"])
    n.require(
        Path(admission_path) == Path(context["stage_root"]) / "ADMISSION-STARTED.json"
    )
    n.require(
        started["adjudication"]["path"]
        == str(Path(context["stage_root"]) / "ADJUDICATION.json")
    )
    n.require(
        record["historical_outcome_unchanged"] is True
        and record["automatic_retry"] is False
    )
    n.require(
        started["automatic_retry"] is False
        and record["provider_dispatch"] == "NOT_STARTED"
    )
    return True


def observe_pdf_readmission_effects(admission_path, sha256):
    reference = {"path": admission_path, "sha256": sha256}
    n.require(verify_pdf_readmission_adjudication(admission_path, sha256))
    started = checked(reference)
    record = checked(started["adjudication"])
    root = Path(record["stage_root"])
    guard = checked(checked(record["context"])["producer_guard"])
    key = record["item_key"]
    marker = Path(guard["events"]) / (key + "-intake-started.json")
    # These native per-item terminal holds DOMINATE namespace readiness and
    # any historical retained-science observation. Presence can only deny; it
    # cannot create live scope/retry authority or clear another UNKNOWN.
    held_root = Path(guard["events"]).parent / "held"
    coordinator_held = any(
        os.path.lexists(held_root / (prefix + key + ".json"))
        for prefix in ("HELD-", "FINAL-HELD-")
    )
    intake_present = marker.exists()
    if coordinator_held:
        return {
            "producer_authenticated": True,
            "item_key": key,
            "state": "HELD_UNKNOWN_NO_REPLAY",
            "automatic_retry": False,
            "coordinator_held": True,
            "intake_marker_present": intake_present,
        }
    state = "HELD_UNKNOWN_NO_REPLAY"
    if intake_present:
        intake = checked(_ref(marker))
        n.require(
            intake["guard"] == checked(record["context"])["producer_guard"]
            and intake["item_key"] == key
        )
        live = any(
            _PRODUCERS.get(p.guard["path"]) is p
            and p.value["events"] == guard["events"]
            for p in tuple(_PRODUCERS.values())
        )
        state = "NATIVE_STAGE_ACTIVE_NO_REPLAY" if live else "HELD_UNKNOWN_NO_REPLAY"
    from millefeuille.domain.deferred_final import RECEIPT

    if (root / RECEIPT).exists():
        science_ref = _ref(root / RECEIPT)
        science = checked(science_ref)
        n.require(science["run_dir"] == record["original_run"])
        state = "SCIENCE_READY_NOT_FINAL"
    if (Path(guard["events"]).parent / "classification-admission-closed.json").exists():
        state = "FINAL_REVIEW_PENDING" if state == "SCIENCE_READY_NOT_FINAL" else state
    original = Path(record["original_run"])
    if (original / "08-retention-completed.json").exists():
        verify_native_epoch_completed_retention(str(original))
        state = "SCIENTIFIC_PUBLICATION_VERIFIED_NO_LOCAL_PDF"
    return {
        "producer_authenticated": True,
        "item_key": key,
        "state": state,
        "automatic_retry": False,
        "coordinator_held": False,
        "intake_marker_present": intake_present,
    }


def _kernel_lock_owned(path, fd):
    identity = os.fstat(fd)
    expected = n.safe_path(path).stat(follow_symlinks=False)
    n.require((identity.st_dev, identity.st_ino) == (expected.st_dev, expected.st_ino))
    _lock_major, _lock_minor, _lock_inode = (
        os.major(identity.st_dev),
        os.minor(identity.st_dev),
        identity.st_ino,
    )

    device = f"{_lock_major:02x}:{_lock_minor:02x}:{_lock_inode}"
    for line in Path("/proc/locks").read_text().splitlines():
        fields = line.split()
        if (
            len(fields) > 5
            and fields[1] == "FLOCK"
            and fields[3] == "WRITE"
            and fields[4] == str(os.getpid())
            and fields[5] == device
        ):
            return True
    return False


def verify_native_epoch_final_pass(proof_path, proof_sha256):
    """Exact retired scientific checkpoint NEW final-pass scope, not replay."""
    from millefeuille.domain import final_classification as c
    from millefeuille.domain.ordinary_mixed_resume import verify_completed_checkpoint

    reference = {"path": proof_path, "sha256": proof_sha256}
    facts = verify_item_effect_scope(proof_path, proof_sha256)
    proof, guard, _ = _effect_record(reference)
    started = checked(proof["ownership"])
    binding = verify_binding(started["binding"])
    checkpoint = binding.get("completed_checkpoint")
    n.require(checkpoint is not None)
    verify_completed_checkpoint(checkpoint)
    epoch = c._epoch_document(proof["epoch_ref"])
    n.require(epoch["kind"] == "final")
    member = next(m for m in epoch["members"] if m["item_key"] == facts["item_key"])
    n.require(
        member["completed_checkpoint"] == checkpoint
        and member["science_ref"] == checkpoint["science_receipt"]
    )
    n.require(
        started["stage"]
        in {"classify_reconciled", "review", "correction", "publish", "readback"}
    )
    selector = verify_final_selector(proof["epoch_ref"])
    return {
        "schema": "millefeuille-native-completed-science-final-pass/v1",
        "producer_authenticated": True,
        "item_key": facts["item_key"],
        "native_binding": started["binding"],
        "completed_checkpoint": checkpoint,
        "original_science": checkpoint["science_receipt"],
        "epoch_ref": proof["epoch_ref"],
        "final_selector": selector,
        "new_stage_root": binding["root"],
        "stage": started["stage"],
        "revision": started["revision"],
        "science_replay": False,
        "original_pdf_retirement_unchanged": True,
        "allowed_roles": facts["allowed_roles"],
    }


def verify_pdf_readmission_membership(guard_path, guard_sha256):
    """Only actually applied native admissions for THIS original85 guard.

    Monotonic factual membership is not an execution grant. Existing frozen
    epochs must retain their own exclusion snapshot; newer admissions must not
    invalidate old provisional snapshots or force another final T* pass.
    """
    guard_reference = {"path": str(n.safe_path(guard_path)), "sha256": guard_sha256}
    guard = checked(guard_reference)
    with _PRODUCER_LOCK:
        live = _PRODUCERS.get(guard_reference["path"])
    if live is not None:
        _live_producer(live)
    result = []
    for key, previous in guard.get("reservation_continuations", {}).items():
        checkpoint = previous.get("passive_checkpoint")
        if (
            checkpoint is None
            or checkpoint.get("item", {}).get("status") != "ineligible-before-provider"
        ):
            continue
        # In this live coordinator, an ADMISSION marker is not applied until
        # its metadata transaction and custody registration both committed.
        # Concurrent normal provisional work retains the old passive exclusion
        # while those few metadata writes are in progress; it never observes a
        # partially written context/STARTED as an applied admission.
        if live is not None and (guard_reference["path"], key) not in _PDF_READMISSIONS:
            continue
        context_path = Path(guard["events"]) / (key + "-pdf-readmission-context.json")
        if not context_path.exists():
            continue
        context_ref = _ref(context_path)
        context, _, _, proposed, entry = _pdf_context_record(context_ref)
        n.require(context["producer_guard"] == guard_reference)
        reference = _ref(Path(context["stage_root"]) / "ADMISSION-STARTED.json")
        n.require(
            verify_pdf_readmission_adjudication(reference["path"], reference["sha256"])
        )
        result.append(key)
    return sorted(result)


# This registry is process-local authority, not an adoptable on-disk proof. Its
# only mint callers are the fixed native producer functions below. The custody
# owner authenticates it both sides of its short finite-path reservation.
_METADATA_MINT = object()
_METADATA_AUTHORITIES = {}
_METADATA_ITEMS = {}
_METADATA_HELD = set()


class NativeMetadataAuthority:
    __slots__ = ("_committed",)

    def __new__(cls, mint=None):
        n.require(mint is _METADATA_MINT)
        return super().__new__(cls)

    def __reduce__(self):
        raise TypeError("native metadata authority is not serializable")


def _metadata_caller(frame):
    from millefeuille.domain.native_campaign_checkpoint import (
        emit as campaign_checkpoint,
    )
    from millefeuille.domain.native_credential_epochs import NativeCredentialEpochs
    from millefeuille.domain.native_prior_publication import (
        reconcile as prior_reconcile,
    )
    from millefeuille.domain.parallel_native_coordinator import NativeCoordinator
    from millefeuille.domain.parallel_native_stages import NativeStageDriver

    functions = (
        campaign_checkpoint,
        prior_reconcile,
        bind,
        claim_stage,
        claim_intake,
        claim_epoch_task,
        pdf_readmission_claim,
        NativeStageDriver.descriptor,
        NativeCoordinator._put,
        NativeCoordinator.journal,
        NativeCredentialEpochs._commit,
    )
    return any(
        frame.f_code is getattr(fn, "__wrapped__", fn).__code__ for fn in functions
    )


def _metadata_payload_path(producer, kind, key, subject, path, payload):
    "Derive each literal output path from its fixed native payload, not a root grant."
    value = producer.value
    events = Path(value["events"])
    binding_ref = subject.get("binding")
    binding = verify_binding(binding_ref) if binding_ref is not None else None
    root = Path(subject["stage_root"]) if subject.get("stage_root") else None
    schema = payload.get("schema") if type(payload) is dict else None
    target = None
    if schema in {
        "millefeuille-prior-current-outcome/v1",
        "millefeuille-prior-current-outcome-commit/v1",
    }:
        from millefeuille.domain.native_prior_publication import payload_path

        payload_path(producer, kind, key, path, payload)
        target = Path(path)
    elif schema in {
        "millefeuille-native-campaign-checkpoint/v1",
        "millefeuille-native-campaign-checkpoint-commit/v1",
    }:
        from millefeuille.domain.native_campaign_checkpoint import payload_path

        payload_path(producer, kind, key, path, payload)
        target = Path(path)
    elif schema == "millefeuille-parallel-native-binding/v1":
        n.require(kind == "bind" and payload["recipe"] == producer.recipe)
        n.require(payload["science_receipt"] == subject["science"])
        n.require(payload["item_key"] == key and payload["root"] == str(root))
        target = root / "binding.json"
    elif schema == "millefeuille-native-stage-seed/v1":
        n.require(kind == "seed" and payload["binding"] == binding_ref)
        from millefeuille.domain.native_epoch_contracts import epoch_binding_document

        epoch = epoch_binding_document(payload["epoch"], binding)
        n.require(
            payload["phase"] in ("provisional", "reconciled")
            and payload["revision"] == 0
        )
        n.require(any(m["item_key"] == key for m in epoch["members"]))
        n.require(
            epoch["kind"]
            == ("final" if payload["phase"] == "reconciled" else "provisional")
        )
        if payload["phase"] == "reconciled":
            verify_final_selector(payload["epoch"])
        target = root / (payload["phase"] + "-seed.json")
    elif schema in (
        "millefeuille-native-intake-seed/v1",
        "millefeuille-native-preserved-science-seed/v1",
    ):
        n.require(
            kind == "seed"
            and payload["recipe"] == producer.recipe
            and payload["item_key"] == key
        )
        if schema == "millefeuille-native-preserved-science-seed/v1":
            n.require(
                payload["binding"] == binding_ref
                and payload["completed_checkpoint"] == subject["completed_checkpoint"]
            )
            suffix = "-preserved-science-seed.json"
        else:
            n.require(
                payload["row"] == next(r for r in value["rows"] if r["item_key"] == key)
            )
            n.require(
                payload["guard"] == producer.guard
                and payload["execution_authority"] is False
            )
            suffix = "-intake-seed.json"
        target = events / (key + suffix)
    elif schema in (
        "millefeuille-native-credential-epoch/v2",
        "millefeuille-native-credential-epoch-commit/v1",
    ):
        from millefeuille.domain.native_credential_epochs import (
            COMMIT_SCHEMA,
            _record_path,
            _verify_record,
            _verify_seal,
        )

        n.require(kind == "claim")
        if schema == COMMIT_SCHEMA:
            epoch = checked(payload["epoch"])
            n.require(
                epoch["actor"] == producer.actor and payload["actor"] == producer.actor
            )
            _verify_record(
                epoch,
                recipe=producer.recipe,
                guard=producer.guard,
                intent=value["config"]["invocation_intent"],
                selection=value["config"]["selection_ref"],
            )
            _verify_seal(payload, payload["epoch"], epoch)
            target = _record_path(producer.guard, payload["sequence"], seal=True)
        else:
            _verify_record(
                payload,
                recipe=producer.recipe,
                guard=producer.guard,
                intent=value["config"]["invocation_intent"],
                selection=value["config"]["selection_ref"],
            )
            n.require(payload["actor"] == producer.actor)
            if payload["sequence"] == 0:
                n.require(payload["previous"] is None)
            else:
                old_seal = checked(payload["previous"])
                previous_epoch = checked(old_seal["epoch"])
                n.require(previous_epoch["sequence"] + 1 == payload["sequence"])
                n.require(previous_epoch["guard"] == producer.guard)
                if payload.get("cold_checkpoint") is not None:
                    from millefeuille.domain.native_credential_epochs import (
                        _verify_cold_transition,
                    )

                    _verify_cold_transition(payload, previous_epoch)
                else:
                    n.require(
                        payload["transition"]["generation"]
                        == previous_epoch["generation"]
                    )
            target = _record_path(producer.guard, payload["sequence"])
    elif schema == "millefeuille-native-coordinator-event/v1":
        n.require(kind == "claim" and payload["item_key"] == key)
        n.require(
            payload["intent"] == value["config"]["invocation_intent"]
            and payload["selection"] == value["config"]["selection_ref"]
        )
        event = payload["event_kind"]
        n.require(event in ("science-start", "science-end", "stage-start", "stage-end"))
        if event.startswith("science-"):
            admitted = _PDF_READMISSIONS.get((producer.guard["path"], key))
            suffix = "-readmission" if admitted is not None else ""
            target = events / (
                key
                + suffix
                + ("-start.json" if event == "science-start" else "-end.json")
            )
            n.require(payload["library_id"] == value["config"]["library_id"])
        else:
            n.require(type(payload["sequence"]) is int and payload["sequence"] > 0)
            seed = checked(payload["input"])
            n.require(seed["item_key"] == key)
            n.require(payload["phase"] in ("provisional", "reconciled"))
            target = events / (
                key
                + "-stage-"
                + str(payload["sequence"]).zfill(6)
                + ("-start.json" if event == "stage-start" else "-end.json")
            )
    elif schema == SCHEMA:
        n.require(
            kind == "claim"
            and payload["state"] == "STARTED"
            and payload["binding"] == binding_ref
        )
        n.require(
            payload["item_key"] == key and payload["producer_guard"] == producer.guard
        )
        _ordered_transition(
            binding_ref,
            payload["phase"],
            payload["revision"],
            payload["stage"],
            payload["predecessor"],
            payload["epoch"],
            payload["initial_seed"],
        )
        target = (
            stage_root(binding, payload["phase"], payload["revision"], payload["stage"])
            / "started.json"
        )
    elif schema == "millefeuille-native-item-effect-proof/v1":
        n.require(
            kind == "claim"
            and payload["binding"] == binding_ref
            and payload["guard"] == producer.guard
            and payload["guard_custody"] == producer.guard_custody
        )
        started = subject["started_value"]
        n.require(
            payload["ownership"]
            == _prospective_ref(Path(path).parent / "started.json", started)
        )
        n.require(payload["source_pins"] == binding["execution_source_pins"])
        target = (
            stage_root(binding, started["phase"], started["revision"], started["stage"])
            / "effect-scope.json"
        )
    elif schema == "millefeuille-native-intake-stage/v1":
        n.require(kind == "claim")
        if payload["state"] == "STARTED":
            n.require(
                payload["guard"] == producer.guard
                and payload["recipe"] == producer.recipe
                and payload["item_key"] == key
            )
            suffix = "-intake-started.json"
        else:
            n.require(payload["state"] == "COMPLETED")
            started = checked(payload["started"])
            n.require(started["item_key"] == key and started["guard"] == producer.guard)
            n.require(checked(payload["proof"])["ownership"] == payload["started"])
            suffix = "-intake-completed.json"
        target = events / (key + suffix)
    elif schema == "millefeuille-native-intake-effect-proof/v1":
        n.require(
            kind == "claim"
            and payload["ownership"]
            == _prospective_ref(
                events / (key + "-intake-started.json"), subject["started_value"]
            )
        )
        n.require(
            payload.get("pdf_readmission")
            == _PDF_READMISSIONS.get((producer.guard["path"], key))
        )
        target = events / (key + "-intake-effect-scope.json")
    elif schema == "millefeuille-native-epoch-task-proof/v1":
        from millefeuille.domain import final_classification as classifier

        n.require(
            kind == "epoch-task"
            and payload["binding"] == binding_ref
            and payload["guard"] == producer.guard
        )
        plan = classifier.epoch_reconcile_plan(
            payload["task"]["closed"],
            classifier._epoch_document(payload["epoch_ref"])["store"],
        )
        n.require(plan == payload["task"]["plan"])
        n.require(
            payload["task"]["kind"] == "install"
            and payload["task"]["request"] is None
            or payload["task"]["kind"] == "adjudication"
            and payload["task"]["request"]
            in classifier.epoch_adjudication_requests(plan)
        )
        target = root / "epoch-tasks" / n.digest(payload["task"]) / "effect-scope.json"
    elif schema == "millefeuille-native-epoch-task-settled/v1":
        n.require(kind == "epoch-task" and payload["automatic_retry"] is False)
        proof = _epoch_task_record(payload["proof"])[0]
        n.require(proof["binding"] == binding_ref and proof["task"] == payload["task"])
        target = root / "epoch-tasks" / n.digest(payload["task"]) / "settled.json"
    elif schema == "millefeuille-native-final-admission-open/v1":
        n.require(kind == "admission" and payload["producer_guard"] == producer.guard)
        n.require(payload["plan"] == checked(producer.recipe)["pdf_readmission_plan"])
        n.require(payload["state"] == "ADMISSION_OPEN")
        target = events / (key + "-pdf-admission-open.json")
    elif schema == "millefeuille-native-pdf-readmission-context-proof/v1":
        n.require(kind == "admission" and payload["producer_guard"] == producer.guard)
        n.require(payload["plan"] == checked(producer.recipe)["pdf_readmission_plan"])
        n.require(payload["item_key"] == key and payload["stage_root"] == str(root))
        target = events / (key + "-pdf-readmission-context.json")
    elif schema in (
        "millefeuille-native-pdf-refusal-adjudication/v1",
        "millefeuille-native-pdf-readmission-started/v1",
    ):
        n.require(kind == "admission" and payload["item_key"] == key)
        target = root / (
            "ADJUDICATION.json"
            if schema.endswith("adjudication/v1")
            else "ADMISSION-STARTED.json"
        )
    elif payload is None:  # Only newly created empty native kernel lock files.
        n.require(kind in ("claim", "epoch-task"))
        allowed = {events / (key + "-intake.lock")}
        if root is not None:
            allowed.add(root / "item-effect.lock")
            if subject.get("task") is not None:
                allowed.add(
                    root / "epoch-tasks" / n.digest(subject["task"]) / "task.lock"
                )
        n.require(Path(path) in allowed)
        target = Path(path)
    n.require(target is not None and n.safe_path(path) == target)


def _prospective_ref(path, value):
    # Exact serializer of real native metadata only, never a provider/PASS receipt.
    return {"path": str(n.safe_path(path)), "sha256": n.digest(value)}


def _metadata_transaction(producer, kind, key, records, *, subject=None):
    """Called only by the fixed literal native writes, before their first mkdir."""
    import inspect

    n.require(_metadata_caller(inspect.currentframe().f_back))
    value = _live_producer(producer)
    metadata_reference_contract(producer.guard, value, producer.recipe)
    n.require(kind in ("bind", "seed", "claim", "epoch-task", "admission"))
    n.require(key in checked(producer.recipe)["admitted_keys"])
    subject = n.parse(n.canonical(subject or {}))
    _retained_events = Path(value["events"])
    config = value["config"]
    paper = Path(config["output_dir"]) / ("user-" + config["library_id"] + "-" + key)
    run = root = None
    invocation_control = len(records) == 1 and all(
        type(v) is dict
        and v.get("schema")
        in {
            "millefeuille-native-credential-epoch/v2",
            "millefeuille-native-credential-epoch-commit/v1",
            "millefeuille-native-campaign-checkpoint/v1",
            "millefeuille-native-campaign-checkpoint-commit/v1",
            "millefeuille-prior-current-outcome/v1",
            "millefeuille-prior-current-outcome-commit/v1",
        }
        for v in records.values()
    )
    if invocation_control:
        n.require(not subject)
    if subject.get("binding") is not None:
        binding = verify_binding(subject["binding"])
        n.require(binding["item_key"] == key)
        run, root = Path(binding["run_dir"]), Path(binding["root"])
        if binding.get("completed_checkpoint") is not None:
            subject["completed_checkpoint"] = binding["completed_checkpoint"]
    elif subject.get("science") is not None:
        from millefeuille.domain.native_readmission_paths import final_root

        science, _ = science_binding_source(
            subject["science"],
            next(row for row in value["rows"] if row["item_key"] == key),
            checked(producer.recipe)["producer_source"],
            completed_checkpoint=subject.get("completed_checkpoint"),
        )
        run = Path(science["run_dir"])
        root = final_root(run) / "parallel-native" / n.digest(producer.recipe)
        checkpoint = subject.get("completed_checkpoint")
        if checkpoint is not None:
            from millefeuille.domain.ordinary_mixed_resume import (
                verify_completed_checkpoint,
            )

            verify_completed_checkpoint(checkpoint)
            n.require(checkpoint["science_receipt"] == subject["science"])
    elif kind == "admission":
        from millefeuille.domain.pdf_refusal_readmission import eligibility, plan

        recipe_value = checked(producer.recipe)
        proposed = checked(recipe_value["pdf_readmission_plan"])
        n.require(
            proposed == plan(proposed["eligibility_ref"], proposed["qualification_ref"])
        )
        entry = next(e for e in proposed["entries"] if e["item_key"] == key)
        n.require(
            eligibility(entry)["eligible"]
            and key in proposed["required_admission_keys"]
        )
        old = value["reservation_continuations"][key]["passive_checkpoint"]["item"]
        n.require(
            old == entry["oldOutcome"] and old["provider_dispatch"] == "NOT_STARTED"
        )
        identity = n.digest(
            {
                "plan": n.digest(proposed),
                "item_key": key,
                "refusal": entry["refusal"],
                "invocation": recipe_value["current_invocation"],
            }
        )
        run = Path(entry["old_run"])
        root = run / "document-readmissions" / identity
    if (
        not invocation_control
        and run is None
        and (producer.guard["path"], key) in _PDF_READMISSIONS
    ):
        applied = _PDF_READMISSIONS[(producer.guard["path"], key)]
        n.require(
            verify_pdf_readmission_adjudication(
                applied["admission"]["path"], applied["admission"]["sha256"]
            )
        )
        run = Path(applied["original_run"])
        root = (
            Path(applied["final_root"]) / "parallel-native" / n.digest(producer.recipe)
        )
    if run is not None:
        n.require(run.parent.parent == paper and run.parent.name == "runs")
    subject["stage_root"] = str(root) if root else None
    records = {str(n.safe_path(p)): n.parse(n.canonical(v)) for p, v in records.items()}
    for path, payload in records.items():
        _metadata_payload_path(producer, kind, key, subject, path, payload)
    facts = {
        "schema": "millefeuille-native-metadata-transaction/v1",
        "producer_authenticated": True,
        "metadata_only": True,
        "allowed_roles": [],
        "transaction_id": os.urandom(32).hex(),
        "kind": kind,
        "item_key": key,
        "guard": producer.guard,
        "intent": config["invocation_intent"],
        "selection": config["selection_ref"],
        "current_invocation": checked(producer.recipe)["current_invocation"],
        "recipe_ref": producer.recipe,
        "paper": str(paper),
        "run": str(run) if run else None,
        "stage_root": str(root) if root else None,
        "source_pins": checked(producer.recipe)["execution_source_pins"],
    }
    control_schemas = {
        "millefeuille-native-credential-epoch/v2": "credential-epoch",
        "millefeuille-native-credential-epoch-commit/v1": "credential-epoch",
        "millefeuille-native-campaign-checkpoint/v1": "campaign-checkpoint",
        "millefeuille-native-campaign-checkpoint-commit/v1": "campaign-checkpoint",
        "millefeuille-prior-current-outcome/v1": "prior-current-outcome",
        "millefeuille-prior-current-outcome-commit/v1": "prior-current-outcome",
    }
    controls = {
        control_schemas.get(v.get("schema"))
        for v in records.values()
        if type(v) is dict
    }
    if len(records) == 1 and len(controls) == 1 and None not in controls:
        # Dedicated fixed callers and _metadata_payload_path already authenticated
        # the literal schema/path. Invocation metadata never enters a paper,
        # becomes a stage capability, or changes effect-admitted recipe keys.
        n.require(kind == "claim" and run is None and root is None)
        n.require(key == checked(producer.recipe)["admitted_keys"][0])
        facts["invocation_metadata"] = controls.pop()
    if subject.get("completed_checkpoint") is not None:
        facts["completed_checkpoint"] = subject["completed_checkpoint"]
    admission = (
        None
        if invocation_control
        else _PDF_READMISSIONS.get((producer.guard["path"], key))
    )
    if admission is not None:
        n.require(
            verify_pdf_readmission_adjudication(
                admission["admission"]["path"], admission["admission"]["sha256"]
            )
        )
        facts["admission_reference"] = admission["admission"]
    authority = NativeMetadataAuthority(_METADATA_MINT)
    authority._committed = None
    with _PRODUCER_LOCK:
        lock = _METADATA_ITEMS.setdefault(
            (producer.guard["path"], key), threading.Lock()
        )
    return _metadata_enter(authority, producer, facts, subject, records, lock)


@contextmanager
def _metadata_enter(authority, producer, facts, subject, records, lock):
    from millefeuille.domain.ordinary_retained import native_metadata_transaction

    key = facts["item_key"]
    lock.acquire()
    record = {
        "producer": producer,
        "facts": facts,
        "subject": subject,
        "records": records,
        "thread": threading.get_ident(),
        "actor": _actor(),
        "state": "REGISTERED",
    }
    try:
        with _PRODUCER_LOCK:
            n.require((producer.guard["path"], key) not in _METADATA_HELD)
        new = {}
        anchors = {}
        for raw, payload in records.items():
            path = Path(raw)
            if os.path.lexists(path):
                # Only an already registered empty lock can be an anchor.
                n.require(
                    payload is None
                    and path.is_file()
                    and not path.is_symlink()
                    and path.stat().st_size == 0
                )
                anchors[str(path)] = n.sha(n.read_bytes(path))
                continue
            new[str(path)] = {
                "path": str(path),
                "kind": "lock" if payload is None else "json",
            }
            parent = path.parent
            while not parent.exists():
                n.require(parent != parent.parent)
                new[str(parent)] = {"path": str(parent), "kind": "directory"}
                parent = parent.parent
        facts["new_paths"] = sorted(
            new.values(), key=lambda p: (len(Path(p["path"]).parts), p["path"])
        )
        n.require(facts["new_paths"])
        record["anchors"] = anchors
        record["facts_sha256"] = n.digest(facts)
        record["records_sha256"] = n.digest(records)
        with _PRODUCER_LOCK:
            _METADATA_AUTHORITIES[authority] = record
        with native_metadata_transaction(
            producer.value, producer.custody, producer.entered, key, authority
        ):
            n.require(record["state"] == "BEFORE_VERIFIED")
            yield authority
        n.require(record["state"] == "AFTER_VERIFIED")
        record["state"] = "COMMITTED"
        authority._committed = {
            "schema": "millefeuille-native-metadata-commit/v1",
            "facts": n.parse(
                n.canonical({**record["facts"], "new_paths": record["paths"]})
            ),
            "actor": record["actor"],
            "subject": record["subject"],
            "records_sha256": record["records_sha256"],
            "outputs": record["outputs"],
        }
    except BaseException:
        with _PRODUCER_LOCK:
            _METADATA_HELD.add((producer.guard["path"], key))
        record["state"] = "HELD_NO_RETRY"
        if facts["kind"] == "admission":
            with _PRODUCER_LOCK:
                for path, claim in tuple(_PDF_CONTEXTS.items()):
                    if (
                        claim["producer"] is producer
                        and Path(path).name == key + "-pdf-readmission-context.json"
                    ):
                        _PDF_CONTEXTS.pop(path, None)
        raise
    finally:
        with _PRODUCER_LOCK:
            _METADATA_AUTHORITIES.pop(authority, None)
        lock.release()


def native_metadata_commit_receipt(authority):
    """Serializable completed-transaction provenance, never new authority."""
    n.require(type(authority) is NativeMetadataAuthority)
    n.require(authority._committed is not None)
    return n.parse(n.canonical(authority._committed))


def verify_native_metadata_authority(authority, *, phase="before"):
    """Fixed reader: opaque live registry and literal payloads, not JSON grants."""
    import stat

    from millefeuille.domain.deferred_final import source_pins

    n.require(
        type(authority) is NativeMetadataAuthority and phase in ("before", "after")
    )
    with _PRODUCER_LOCK:
        record = _METADATA_AUTHORITIES.get(authority)
    n.require(
        record is not None
        and record["thread"] == threading.get_ident()
        and record["actor"] == _actor()
    )
    producer = record["producer"]
    _live_producer(producer)
    facts = record["facts"]
    n.require(n.digest(facts) == record["facts_sha256"])
    n.require(n.digest(record["records"]) == record["records_sha256"])
    n.require(facts["source_pins"] == source_pins())
    n.require(
        facts["guard"] == producer.guard and facts["recipe_ref"] == producer.recipe
    )
    if phase == "before":
        n.require(record["state"] == "REGISTERED")
        for entry in facts["new_paths"]:
            n.require(not os.path.lexists(entry["path"]))
        record["state"] = "BEFORE_VERIFIED"
        return n.parse(n.canonical(facts))
    n.require(record["state"] == "BEFORE_VERIFIED")
    outputs = []
    expected = {p["path"] for p in facts["new_paths"]}
    for entry in facts["new_paths"]:
        path = n.safe_path(entry["path"])
        status = path.lstat()
        n.require(not stat.S_ISLNK(status.st_mode))
        output = dict(entry)
        if entry["kind"] == "directory":
            n.require(stat.S_ISDIR(status.st_mode))
            n.require(all(str(p) in expected for p in path.iterdir()))
        else:
            n.require(
                stat.S_ISREG(status.st_mode)
                and status.st_nlink == 1
                and status.st_size <= 8 * 1024 * 1024
            )
            raw = n.read_bytes(path, 8 * 1024 * 1024)
            if entry["kind"] == "lock":
                n.require(raw == b"")
            else:
                payload = n.parse(raw)
                wanted = record["records"][str(path)]
                n.require(payload == wanted)
                _metadata_payload_path(
                    producer,
                    facts["kind"],
                    facts["item_key"],
                    record["subject"],
                    path,
                    payload,
                )
            output["sha256"] = n.sha(raw)
        outputs.append(output)
    for path, digest in record["anchors"].items():
        n.require(n.sha(n.read_bytes(path)) == digest)
    # Admission bootstrap is not a provider grant; its completed outputs must
    # nevertheless be the genuine new typed ADMISSION, never mere eligibility.
    if facts["kind"] == "admission":
        admission = Path(facts["stage_root"]) / "ADMISSION-STARTED.json"
        n.require(
            verify_pdf_readmission_adjudication(
                str(admission), _ref(admission)["sha256"]
            )
        )
    from millefeuille.domain.final_durability import sync

    for parent in {Path(p["path"]).parent for p in facts["new_paths"]}:
        sync(parent)
    record["outputs"] = outputs
    record["state"] = "AFTER_VERIFIED"
    return {**n.parse(n.canonical(facts)), "outputs": outputs}
