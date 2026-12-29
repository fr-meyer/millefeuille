"""Exact native retention appends; no historical capability restoration."""

from contextlib import contextmanager
from contextvars import ContextVar
import copy
import os
from pathlib import Path
import stat

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.ordinary_retained import pin
from millefeuille.domain.postrun_reuse import _ref

_SOURCES = ContextVar("metadata_historical_sources", default=())
_CLOSURE = ContextVar("metadata_retention_closure", default=())


def qualify_source(root, pins):
    from millefeuille.domain import deferred_final as f

    root = n.safe_path(root)
    n.require(type(pins) is dict and pins)
    physical = {
        p.relative_to(root).as_posix(): f._sha(p)
        for p in f._checkpoint_entries(root / "millefeuille", recursive=True)
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    n.require(physical == pins)
    return {"source_root": str(root), "source_pins": copy.deepcopy(pins)}


@contextmanager
def historical_sources(descriptors):
    "Read-only byte qualification. Not a producer, proof, actor or verifier callback."
    n.require(type(descriptors) in (list, tuple) and len(descriptors) <= 16)
    values = tuple(
        qualify_source(d["source_root"], d["source_pins"]) for d in descriptors
    )
    token = _SOURCES.set(values)
    try:
        yield
    finally:
        _SOURCES.reset(token)


def _source(pins, records):
    from millefeuille.domain.deferred_final import source_pins

    if pins == source_pins():
        return qualify_source(Path(__file__).resolve().parents[2], pins)
    candidates = list(_SOURCES.get())
    for record in records:
        recovery = record.get("mixed_plan", {}).get("metadata_only_recovery")
        if recovery is not None:
            candidates.append(recovery["historical_source"])
            if (
                recovery["schema"]
                == "millefeuille-native-post-first-binding-recovery/v1"
            ):
                chain = recovery["historical_sources"]
                n.require(
                    recovery["observational_fields_grant_authority"] is False
                    and recovery["old_authority_restored"] is False
                    and recovery["automatic_retry"] is False
                )
                n.require(
                    type(chain) is list
                    and 1 <= len(chain) <= 16
                    and recovery["historical_source"] in chain
                )
                n.require(
                    n.digest(recovery["historical_source"]["source_pins"])
                    == (
                        "070ed0d8e4a8d35e46792da808b43575677b3428958521c230648adbc6"
                        "7dedbc"
                    )
                )
                candidates.extend(chain)
            if recovery["schema"] == "millefeuille-native-stopped-six-seed-recovery/v1":
                from millefeuille.domain.ordinary_seeded_prefix_resume import (
                    MODE,
                    SOURCE,
                )

                chain = recovery["historical_sources"]
                n.require(
                    recovery["schema"] == MODE
                    and recovery["observational_fields_grant_authority"] is False
                    and recovery["old_authority_restored"] is False
                    and recovery["automatic_retry"] is False
                )
                n.require(
                    type(chain) is list
                    and 1 <= len(chain) <= 16
                    and chain[-1] == recovery["historical_source"]
                    and n.digest(chain[-1]["source_pins"]) == SOURCE
                )
                candidates.extend(
                    chain
                )  # flat physically qualified sources; never execute one
            if (
                recovery["schema"]
                == "millefeuille-native-metadata-only-preserved-seed-prefix-recovery/v2"
            ):
                chain = recovery["historical_sources"]
                n.require(
                    type(chain) is list
                    and len(chain) == 2
                    and chain[0] == recovery["historical_source"]
                )
                n.require(
                    {n.digest(d["source_pins"]) for d in chain}
                    == {
                        "110be6cee4a69e47f537dd55c876198b42fc7533a8b568ed0639acf4e9295c80",
                        "fae33d562ffbfaf7e50ef4f110adf553aaa473c8677315dc6be92ba349504ae9",
                    }
                )
                candidates.extend(
                    chain
                )  # explicit flat TWO; no ancestor recursion/retry

    matches = [d for d in candidates if d["source_pins"] == pins]
    n.require(matches)
    return qualify_source(matches[0]["source_root"], pins)


def binding_metadata(reference, run, witness, *, related_records=()):
    """Nonrecursive native binding semantics anchored to the ORIGINAL07 witness."""
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.deferred_final import _completed_reader_source

    run = n.safe_path(run)
    paper = run.parent.parent
    value = j.checked(reference)
    recipe = j.checked(value["recipe"])
    n.require(Path(reference["path"]) == Path(value["root"]) / "binding.json")
    n.require(
        Path(value["root"]) == run / "parallel-native" / n.digest(value["recipe"])
    )
    n.require(
        recipe["schema"] == "millefeuille-parallel-native-recipe/v1"
        and recipe["scheduler"] == j.RECIPE
    )
    record = j.checked(recipe["current_invocation"])
    previous = Path(recipe["current_invocation"]["path"]).parent
    n.require(
        Path(recipe["current_invocation"]["path"])
        == previous / "mixed-wave-continuation.json"
    )
    n.require(Path(value["recipe"]["path"]) == previous / "native-stage-recipe.json")
    guard_ref = _ref(previous / "retained-guard.json")
    guard = j.checked(guard_ref)
    j.metadata_reference_contract(guard_ref, guard, value["recipe"])
    n.require(record["schema"] == "millefeuille-native-mixed-wave-continuation/v1")
    plan = j.checked(record["diagnosis"])
    if record["mixed_plan"].get("terminal_recovery") is None:
        n.require(record["mixed_plan"] == plan)  # unchanged legacy contract
    else:
        from millefeuille.domain.ordinary_stopped_terminal import (
            materialized_binding_plan,
        )

        source = _source(recipe["execution_source_pins"], (record, *related_records))
        n.require(
            record["mixed_plan"]
            == materialized_binding_plan(record, recipe, guard, source)
        )
    n.require(record["execution_source_pins"] == recipe["execution_source_pins"])
    n.require(record["final_checkpoint"] == plan["checkpoints"])
    n.require(record["passive_items"] == plan["passive_items"])
    n.require(record["intent"] == recipe["original_intent"] == plan["intent"])
    n.require(record["selection"] == recipe["selection"] == plan["selection"])
    intent = j.checked(recipe["original_intent"])
    selected = j.checked(recipe["selection"])
    keys = intent["keys"]
    key = value["item_key"]
    n.require(keys == [row["item_key"] for row in selected["candidates"]])
    n.require(len(keys) == len(set(keys)) and recipe["original_keys"] == keys)
    n.require(
        guard["rows"] == selected["candidates"] and key in recipe["admitted_keys"]
    )
    n.require(record["outcome"] == "MIXED_WAVE_SAME_INTENT")
    n.require(intent["live"] is True and intent["writeback"] is True)
    n.require(
        paper
        == Path(intent["output_dir"]) / ("user-" + intent["library_id"] + "-" + key)
    )
    n.require(
        previous.parent
        == Path(recipe["original_intent"]["path"]).parent / "continuations"
    )
    n.require(set(guard["roots"]) == set(intent["roots"]))
    config = guard["config"]
    for field, name in (
        ("batch_size", "batch_size"),
        ("concurrency", "aggregate_concurrency"),
        ("review_concurrency", "review_concurrency"),
        ("max_revision_rounds", "max_revision_rounds"),
    ):
        n.require(config[field] == recipe[name])
    n.require(
        recipe["publication_policy"] == "only-frozen-final-exact-reviewed-candidate"
    )
    n.require(
        recipe["completed_membership"]
        == "science-preserved-final-only-reclassification"
    )
    n.require(recipe["unknown_policy"] == "excluded-never-retry")
    excluded = set(plan["passive_items"])
    candidates = set(recipe["readmission_candidate_keys"])
    n.require(candidates <= excluded)
    n.require(
        recipe["admitted_keys"] == [k for k in keys if k not in excluded - candidates]
    )
    checkpoint = value["completed_checkpoint"]
    n.require(checkpoint["mode"] == "completed-preserved")
    n.require(checkpoint == record["final_checkpoint"][key])
    n.require(checkpoint == guard["reservation_continuations"][key]["final_checkpoint"])
    n.require(checkpoint["run_dir"] == str(run))
    n.require(checkpoint["science_receipt"] == witness["chain"]["science_receipt"])
    n.require(
        checkpoint["completed_reference"] == _ref(run / "deferred-final-completed.json")
    )
    n.require(
        _completed_reader_source(checkpoint.get("completed_reader"))
        == witness["source_pins"]
    )
    science = j.checked(checkpoint["science_receipt"])
    reservation = _ref(paper / "reservation.json")
    n.require(j.checked(reservation) == witness["binding"] == science["binding"])
    n.require(science["run_dir"] == str(run))
    for relative, digest in science["files"].items():
        n.require(
            relative in witness["paper_files"]
            and witness["paper_files"][relative]["sha256"] == digest
        )
    expected = {
        "schema": "millefeuille-parallel-native-binding/v1",
        "item_key": key,
        "run_dir": str(run),
        "science_receipt": checkpoint["science_receipt"],
        "recipe": value["recipe"],
        "original_intent": recipe["original_intent"],
        "selection": recipe["selection"],
        "reservation": reservation,
        "source_producer_pins": science["source_pins"],
        "execution_source_pins": recipe["execution_source_pins"],
        "root": value["root"],
        "completed_checkpoint": checkpoint,
    }
    n.require(value == expected)
    source = _source(recipe["execution_source_pins"], (record, *related_records))
    return value, record, source


def _live_paths(binding):
    """Registered CURRENT native custody only. Disk proofs do not enter this path."""
    from millefeuille.domain import parallel_stage_receipts as j

    key = binding["item_key"]
    root = Path(binding["root"])
    allowed = set()
    with j._PRODUCER_LOCK:
        producers = tuple(j._PRODUCERS.values())
        authorities = tuple(j._METADATA_AUTHORITIES.values())
    for producer in producers:
        if producer.recipe != binding["recipe"]:
            continue
        j._live_producer(producer)
        n.require(key in producer.entered and key not in producer.custody.failed)
        with producer.custody.lock:
            records = copy.deepcopy(producer.custody.metadata_committed.get(key, {}))
        for path, item in records.items():
            if Path(path).is_relative_to(root):
                pin(item)
                allowed.add(path)
        for entry in authorities:
            if entry["producer"] is not producer or entry["facts"]["item_key"] != key:
                continue
            n.require(entry["actor"] == j._actor())
            n.require(
                entry["state"]
                in {"REGISTERED", "BEFORE_VERIFIED", "AFTER_VERIFIED", "COMMITTED"}
            )
            n.require(n.digest(entry["facts"]) == entry["facts_sha256"])
            n.require(n.digest(entry["records"]) == entry["records_sha256"])
            for path, payload in entry["records"].items():
                if Path(path).is_relative_to(root) and os.path.lexists(path):
                    n.require(
                        n.read_bytes(Path(path)) == b""
                        if payload is None
                        else n.load(Path(path)) == payload
                    )
                    allowed.add(path)
    return allowed


def retention_extension(run, witness, current, base):
    """Closed typed append set; original witness/global pins remain checked outside."""
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.ordinary_continue import _native_entries

    run = n.safe_path(run)
    paper = run.parent.parent
    extra = set(current) - set(base)
    if not extra:
        return set()
    namespace = run / "parallel-native"
    n.require(namespace.is_dir() and not namespace.is_symlink())
    n.require(all((paper / p).is_relative_to(namespace) for p in extra))
    roots = _native_entries(namespace)
    n.require(0 < len(roots) <= 16)
    related = []
    for name, _retained_status in roots:
        n.require(stat.S_ISDIR(_retained_status.st_mode))
        raw = j.checked(_ref(namespace / name / "binding.json"))
        related.append(j.checked(j.checked(raw["recipe"])["current_invocation"]))
    stamp = (str(run), n.digest(current))
    reentrant = stamp in _CLOSURE.get()
    token = _CLOSURE.set((*_CLOSURE.get(), stamp))
    covered = set()
    try:
        for name, _retained_status in roots:
            root = namespace / name
            reference = _ref(root / "binding.json")
            binding, _, _ = binding_metadata(
                reference, run, witness, related_records=related
            )
            n.require(root == Path(binding["root"]))
            files = j.native_files(root)
            live = _live_paths(binding)
            known = {str(root / "binding.json")}
            for child, child_status in _native_entries(root):
                target = root / child
                if child == "binding.json" or str(target) in live:
                    continue
                if child == "item-effect.lock":
                    n.require(
                        stat.S_ISREG(child_status.st_mode)
                        and n.read_bytes(target) == b""
                    )
                    known.add(str(target))
                    continue
                if child in {"provisional-seed.json", "reconciled-seed.json"}:
                    seed = j.checked(_ref(target))
                    n.require(
                        seed["schema"] == "millefeuille-native-stage-seed/v1"
                        and seed["binding"] == reference
                    )
                    phase = child.removesuffix("-seed.json")
                    n.require(
                        seed
                        == {
                            "schema": "millefeuille-native-stage-seed/v1",
                            "binding": reference,
                            "epoch": seed["epoch"],
                            "phase": phase,
                            "revision": 0,
                            "item_key": binding["item_key"],
                            "predecessor": None,
                            "next_stage": "classify_reconciled"
                            if phase == "reconciled"
                            else "classify_provisional",
                        }
                    )
                    from millefeuille.domain.native_epoch_contracts import (
                        epoch_binding_document,
                    )

                    epoch = epoch_binding_document(seed["epoch"], binding)
                    n.require(
                        epoch["kind"]
                        == ("final" if phase == "reconciled" else "provisional")
                    )
                    n.require(
                        any(
                            m["item_key"] == binding["item_key"]
                            and m.get("completed_checkpoint")
                            == binding["completed_checkpoint"]
                            for m in epoch["members"]
                        )
                    )
                    if phase == "reconciled":
                        j.verify_final_selector(seed["epoch"])
                    known.add(str(target))
                    continue
                if child == "epoch-tasks":
                    n.require(stat.S_ISDIR(child_status.st_mode))
                    for task_name, task_status in _native_entries(target):
                        task_root = target / task_name
                        n.require(stat.S_ISDIR(task_status.st_mode))
                        n.require(
                            {name for name, _ in _native_entries(task_root)}
                            == {"effect-scope.json", "task.lock", "settled.json"}
                        )
                        proof_ref = _ref(task_root / "effect-scope.json")
                        proof = j.checked(proof_ref)
                        settled = j.checked(_ref(task_root / "settled.json"))
                        n.require(
                            proof["binding"] == reference
                            and task_name == n.digest(proof["task"])
                        )
                        n.require(
                            settled
                            == {
                                "schema": "millefeuille-native-epoch-task-settled/v1",
                                "proof": proof_ref,
                                "task": proof["task"],
                                "automatic_retry": False,
                            }
                        )
                        n.require(n.read_bytes(task_root / "task.lock") == b"")
                        if not reentrant:
                            j._epoch_task_record(proof_ref)
                        known.update(
                            str(task_root / name)
                            for name in (
                                "effect-scope.json",
                                "task.lock",
                                "settled.json",
                            )
                        )
                    continue
                n.require(stat.S_ISDIR(child_status.st_mode))
                receipt = _ref(
                    target / "completed.json"
                )  # partial STARTED is a rejection
                value = j.checked(receipt)
                n.require(
                    value["binding"] == reference and value["state"] == "COMPLETED"
                )
                n.require(
                    target
                    == j.stage_root(
                        binding, value["phase"], value["revision"], value["stage"]
                    )
                )
                n.require(value["stage"] != "retain")
                n.require(value["native_files"] == j.native_files(target))
                cache = j._VERIFY_CACHE.get()
                pending = (
                    cache is not None and (receipt["path"], receipt["sha256"]) in cache
                )
                # Mutual readback cycles are closed by the EXACT same paper snapshot;
                # native verify itself must finish. No effect authority is returned.
                if not reentrant and not pending:
                    j.verify(receipt, binding_reference=reference)
                known.add(str(target / "completed.json"))
                known.update(
                    str(target / relative) for relative in value["native_files"]
                )
            actual = {str(root / relative) for relative in files}
            n.require(actual <= known | live)
            covered.update(str(Path(path).relative_to(paper)) for path in actual)
        n.require(covered == extra)
        return covered
    finally:
        _CLOSURE.reset(token)


def validate_inert_metadata(value, custody, key):
    """Strict denial-only preflight suffix. Never marks old metadata COMMITTED."""
    from millefeuille.domain import ordinary_mixed_resume as mixed
    from millefeuille.domain.ordinary_mixed_resume import verify_completed_checkpoint
    from millefeuille.domain.ordinary_retained import _historical_adoption

    n.require(key in custody.retired and key not in custody.metadata_pending)
    inert = custody.inert_metadata[key]
    n.require(set(inert) == {"binding", "checkpoint", "files", "directories"})
    adopted = _historical_adoption(value, custody, key)
    n.require(inert["checkpoint"] == adopted["final_checkpoint"])
    cp = inert["checkpoint"]
    run = Path(cp["run_dir"])
    paper = Path(adopted["paper"])
    witness = n.load(run / "07-retention-intent.json")["successor_witness"]
    binding, _, _ = binding_metadata(inert["binding"], run, witness)
    n.require(binding["completed_checkpoint"] == cp)
    root = Path(binding["root"])
    n.require(set(inert["files"]) == {str(root / "binding.json")})
    n.require({name for name, _ in mixed.entries(root)} == {"binding.json"})
    expected_new = {str(run / "parallel-native"), str(root)} - set(
        adopted["directories"]
    )
    n.require(set(inert["directories"]) == expected_new)
    expected_siblings = {
        Path(p).name for p in adopted["directories"] if Path(p).parent == root.parent
    } | {root.name}
    n.require({name for name, _ in mixed.entries(root.parent)} == expected_siblings)
    for item in (*inert["files"].values(), *inert["directories"].values()):
        pin(item)
    current_files, current_dirs = mixed.inventory(paper)
    expected_files = {
        path: item
        for path, item in adopted["files"].items()
        if item.get("kind") != "retired-pdf"
    }
    expected_files.update(inert["files"])
    n.require(current_files == expected_files)
    n.require(current_dirs == {**adopted["directories"], **inert["directories"]})
    n.require(verify_completed_checkpoint(cp)["binding"]["run_id"] == run.name)
    return {"execution_authority": False, "binding": inert["binding"]}
