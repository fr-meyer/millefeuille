"""Success-only source-PDF retirement; no replay/processing authority.

Clean artifact semantics reuse the accepted pure historical validator, while
actual disposal always uses the original immutable07/08 retention transaction.
"""

from pathlib import Path

from millefeuille.domain import standalone_writeback as n


class LocalReader:
    """Real bounded private reads for existing semantic validators, not a stub."""

    def __init__(self, paper):
        self.paper = paper

    def read(self, path):
        path = n.safe_path(path)
        n.require(self.paper in path.parents)
        raw = n.read_bytes(path)
        return {"sha256": n.sha(raw)}, n.parse(raw) if path.suffix == ".json" else raw


def clean_binding(run, manifest, done, selected):
    from millefeuille.domain.retained_provenance import CLEAN, COMMON, FINAL, _clean

    paper = run.parent.parent
    reader = LocalReader(paper)
    root = paper / "decisions/clean-final-v1"
    names = COMMON | CLEAN | {str(root / name) for name in FINAL}
    pins = {
        name: reader.read(Path(name) if Path(name).is_absolute() else run / name)[0][
            "sha256"
        ]
        for name in names
    }
    n.require(len(pins) == 20)
    from millefeuille.domain.clean_completion import _inputs

    validated, binding = _inputs(run, retention_binding=True)
    n.require(validated == manifest)
    n.require(all(manifest[k] == done[k] == v for k, v in binding.items()))
    _clean(reader, paper, run, manifest["source"], pins, manifest["item_key"])
    return {
        "run_dir": str(run),
        "manifest_sha256": n.sha(n.read_bytes(paper / "manifest.json")),
        "reservation_sha256": n.sha(n.read_bytes(paper / "reservation.json")),
        "artifacts": pins,
        "source": manifest["source"],
        **{
            k: manifest[k]
            for k in ("library_type", "library_id", "item_key", "attachment_key")
        },
        "attachment_md5": selected["attachment"]["data"]["md5"],
    }


SUCCESSOR = "millefeuille-current-retention-successor/v2"


def _canonical_chain(run, kind, receipt_path, result, max_revision_rounds):
    from millefeuille.domain.deferred_final import (
        completion_chain,
        publication_chain,
        source_pins,
    )

    if kind in ("deferred-completion", "deferred-local"):
        from millefeuille.domain.deferred_final import RECEIPT

        n.require(receipt_path == str(run / RECEIPT))
        return completion_chain(
            receipt_path,
            writeback=kind == "deferred-completion",
            max_revision_rounds=max_revision_rounds,
        )
    if kind == "publication":
        return publication_chain(
            run,
            n.load(run.parent.parent / "reservation.json"),
            max_revision_rounds=max_revision_rounds,
            require_admissions=True,
        )
    n.require(kind == "local-clean")
    return {
        "card": result["card"],
        "card_revision": result.get("revision", 0),
        "taxonomy_store": result["taxonomy_store"],
        "source_pins": source_pins(),
        "execution_authority": False,
    }


def _verification_refs(chain):
    """Exact refs from the computed canonical chain and its declared inputs."""
    refs = dict(chain.get("refs", {}))

    def visit(value):
        if isinstance(value, dict):
            if "path" in value and "sha256" in value:
                path, sha = value["path"], value["sha256"]
                n.require(path not in refs or refs[path] == sha)
                refs[path] = sha
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(chain)
    for path in list(refs):
        if Path(path).name == "EFFECTIVE-LINEAGE.json":
            provenance = n.load(path)
            for name, sha in provenance.get(
                "input_sha256", provenance.get("approved_input_sha256", {})
            ).items():
                n.require(name not in refs or refs[name] == sha)
                refs[name] = sha
            paths = provenance["effective_chain_paths"]
            for name in paths.values() if isinstance(paths, dict) else paths:
                path = n.safe_path(name)
                sha = n.sha(n.read_bytes(path))
                n.require(str(path) not in refs or refs[str(path)] == sha)
                refs[str(path)] = sha
    return refs


def _external_pins(run, chain, paper_files):
    from millefeuille.domain.category_recovery import _pin
    from millefeuille.domain.standalone_retention import _pdf_paths

    paper = run.parent.parent
    pdfs = set(_pdf_paths(run))
    source = n.load(paper / "manifest.json")["source"]
    pins = {}
    for name, sha in _verification_refs(chain).items():
        path = n.safe_path(name)
        if paper in path.parents:
            # Full _snapshot already used nofollow/private/single-link/stable
            # identity + streaming SHA. Both callers revalidate that snapshot.
            ref = paper_files[str(path.relative_to(paper))]
            n.require(ref["sha256"] == sha)
            size = ref["identity"]["st_size"]
            if path in pdfs:
                n.require(size == source["byte_size"])
                n.require(sha == source["sha256"])
                # Original retain._pdf independently rechecks SHA/MD5/size and
                # five-field identity before exclusive07 and each unlink.
        else:
            # Preserve existing external private metadata reader and technical
            # pin contract; no internal PDF is reclassified as external input.
            n.require(n.sha(n.read_bytes(path)) == sha)
            pins[str(path)] = _pin(path, private=False)
    return pins


def admit_tail_capacity(run, successor, intent, done):
    """Legacy name: serialize actual outputs before unlink, without quotas.

    No predicted census phases, file/byte limits or capacity admission. Complete
    snapshots and real data/custody checks are validated by the existing caller.
    """
    from millefeuille.domain.deferred_final import completion_value

    n.canonical(intent)
    n.canonical(done)
    if successor["kind"] in ("deferred-completion", "deferred-local"):
        completed = completion_value(
            successor["chain"], keep_pdf=False, successor=successor
        )
        n.canonical(completed)


def validate_preunlink(run, successor):
    """Recompute the real canonical chain BEFORE exclusive07 and any unlink."""
    from millefeuille.domain.clean_cards import validate_export
    from millefeuille.domain.clean_completion import _snapshot
    from millefeuille.domain.clean_final import prepare, verify
    from millefeuille.domain.deferred_final import RECEIPT, source_pins

    run = n.safe_path(run)
    n.require(
        set(successor)
        == {
            "schema",
            "run_dir",
            "binding",
            "source_pins",
            "kind",
            "receipt_path",
            "result_inputs",
            "max_revision_rounds",
            "paper_files",
            "chain",
            "external_pins",
            "execution_authority",
        }
    )
    n.require(successor["schema"] == SUCCESSOR)
    n.require(successor["execution_authority"] is False)
    n.require(successor["run_dir"] == str(run))
    n.require(successor["binding"] == n.load(run.parent.parent / "reservation.json"))
    n.require(successor["source_pins"] == source_pins())
    n.require(type(successor["max_revision_rounds"]) is int)
    n.require(successor["max_revision_rounds"] in (0, 1))
    n.require(
        successor["receipt_path"]
        == (
            str(run / RECEIPT)
            if successor["kind"] in ("deferred-completion", "deferred-local")
            else None
        )
    )
    for name in (
        "07-retention-intent.json",
        "08-retention-completed.json",
        "deferred-final-completed.json",
    ):
        path = run / name
        n.require(not path.exists() and not path.is_symlink())
    n.require(_snapshot(run.parent.parent) == successor["paper_files"])
    result = successor["result_inputs"]
    n.require(set(result) == {"card", "revision", "taxonomy_store"})
    context = prepare(run, result["taxonomy_store"], revision=result["revision"])
    verify(context)
    n.require(
        validate_export(context, Path(result["card"]["path"]).parents[2])
        == result["card"]
    )
    actual = _canonical_chain(
        run,
        successor["kind"],
        successor["receipt_path"],
        result,
        successor["max_revision_rounds"],
    )
    n.require(actual == successor["chain"])
    if successor["kind"] in ("deferred-completion", "publication"):
        n.require(actual["admissions_verified"] is True)
        n.require(actual["fresh_independent_readback"] is True)
        n.require(actual["execution_authority"] is False)
    if successor["kind"] in ("deferred-completion", "deferred-local"):
        n.require(actual["card"] == result["card"])
        n.require(actual["card_revision"] == result["revision"])
    elif successor["kind"] == "publication":
        n.require(actual["revision"] == result["revision"])
    n.require(
        _external_pins(run, actual, successor["paper_files"])
        == successor["external_pins"]
    )
    # No mutation or unadmitted addition during the verification itself.
    n.require(_snapshot(run.parent.parent) == successor["paper_files"])


def finish(
    run_dir,
    result,
    *,
    keep_pdf=False,
    publication=False,
    max_revision_rounds=1,
    completion_receipt=None,
    keep_reason="explicit-keep",
):
    from millefeuille.domain.clean_completion import _snapshot
    from millefeuille.domain.deferred_execution import retention_preflight, retiring
    from millefeuille.domain.deferred_final import RECEIPT, source_pins
    from millefeuille.domain.standalone_retention import retain

    retention_preflight(keep_pdf)
    n.require(keep_reason in ("explicit-keep", "legacy-strict-managed"))
    run = n.safe_path(run_dir)
    if keep_pdf:
        return {**result, "retention": {"status": "kept", "reason": keep_reason}}
    kind = (
        ("deferred-completion" if publication else "deferred-local")
        if completion_receipt is not None
        else "publication"
        if publication
        else "local-clean"
    )
    n.require(
        completion_receipt is None
        or (str(n.safe_path(completion_receipt)) == str(run / RECEIPT))
    )
    with retiring(run):
        inputs = {
            "card": result["card"],
            "revision": result.get("revision", 0),
            "taxonomy_store": result["taxonomy_store"],
        }
        paper_files = _snapshot(run.parent.parent)
        chain = _canonical_chain(
            run,
            kind,
            None if completion_receipt is None else str(completion_receipt),
            inputs,
            max_revision_rounds,
        )
        if completion_receipt is not None:
            from millefeuille.domain.deferred_final import completion_value

            expected = completion_value(chain, keep_pdf=True)
            n.require(result["status"] == expected["status"])
            if publication:
                n.require(result["publication"]["note_key"] == expected["note_key"])
        successor = {
            "schema": SUCCESSOR,
            "run_dir": str(run),
            "binding": n.load(run.parent.parent / "reservation.json"),
            "source_pins": source_pins(),
            "kind": kind,
            "receipt_path": None
            if completion_receipt is None
            else str(completion_receipt),
            "result_inputs": inputs,
            "max_revision_rounds": max_revision_rounds,
            "paper_files": paper_files,
            "chain": chain,
            "external_pins": _external_pins(run, chain, paper_files),
            "execution_authority": False,
        }
        validate_preunlink(run, successor)
        retention = retain(run, live=True, successor_witness=successor)
    return {
        **result,
        "status": result["status"].replace("pdf-retained", "no-local-pdf"),
        "retention": retention,
        "retention_witness": successor,
    }


def verify_witness(run, successor, *, completed_reader_pins=None):
    """Exact original commitment from07, durable08, and CLOSED current custody."""
    from millefeuille.domain.category_recovery import _pin
    from millefeuille.domain.clean_completion import _snapshot
    from millefeuille.domain.deferred_final import _completed_reader_source
    from millefeuille.domain.standalone_retention import (
        _pdf_paths,
        validate_completed_retention,
    )

    binding = validate_completed_retention(run)
    intent = n.load(run / "07-retention-intent.json")
    committed = intent["successor_witness"]
    n.require(committed == successor and committed["schema"] == SUCCESSOR)
    n.require(intent["successor_witness_sha256"] == n.digest(committed))
    n.require(committed["execution_authority"] is False)
    n.require(committed["run_dir"] == str(run))
    n.require(committed["binding"] == n.load(run.parent.parent / "reservation.json"))
    if (
        isinstance(completed_reader_pins, dict)
        and completed_reader_pins.get("schema")
        == "millefeuille-qualified-standalone-publication-reader/v1"
    ):
        from millefeuille.domain.postrun_reuse import _ref

        n.require(
            completed_reader_pins["witness"] == _ref(run / "07-retention-intent.json")
        )
    if committed["source_pins"] != _completed_reader_source(completed_reader_pins):
        from millefeuille.domain.deferred_final import (
            RETIREMENT_INPUT,
            retirement_reader_pins,
        )
        from millefeuille.domain.postrun_reuse import _ref, read_role

        marker = _ref(run / RETIREMENT_INPUT)
        historical = read_role(marker)
        n.require(committed["kind"] == "deferred-completion")
        n.require(committed["chain"]["retirement_execution"] == marker)
        n.require(
            committed["source_pins"]
            == retirement_reader_pins(
                run, historical, completed_reader_pins=completed_reader_pins
            )
        )
    paper = run.parent.parent
    witness = committed["paper_files"]
    deleted = {str(path.relative_to(paper)) for path in _pdf_paths(run)}
    n.require(deleted <= set(witness))
    current = _snapshot(paper)
    tails = {
        str((run / name).relative_to(paper))
        for name in (
            "07-retention-intent.json",
            "08-retention-completed.json",
        )
    }
    completed = str((run / "deferred-final-completed.json").relative_to(paper))
    if completed in current:
        n.require(committed["kind"] in ("deferred-completion", "deferred-local"))
        tails.add(completed)
    n.require(not (set(witness) & tails))
    from millefeuille.domain.retained_native_metadata import retention_extension

    base = (set(witness) - deleted) | tails
    extension = retention_extension(run, committed, current, base)
    n.require(set(current) == base | extension)
    for ref, expected in witness.items():
        path = n.safe_path(paper / ref)
        n.require(paper in path.parents)
        if ref in deleted:
            n.require(not path.exists() and not path.is_symlink())
            n.require(expected["sha256"] == binding["source"]["sha256"])
            original = intent["files"][str(path)]
            n.require(original["size"] == binding["source"]["byte_size"])
        else:
            n.require(current[ref] == expected)
    for path, expected in committed["external_pins"].items():
        n.require(_pin(n.safe_path(path), private=False) == expected)
    return binding


def committed_chain(run, *, completed_reader_pins=None):
    """Independent original07 canonical commitment, never caller-selected refs."""
    from millefeuille.domain.deferred_final import (
        RECEIPT,
        _completion_shape,
        read_sealed,
        source_pins,
    )
    from millefeuille.domain.postrun_reuse import _ref

    run = n.safe_path(run)
    successor = n.load(run / "07-retention-intent.json")["successor_witness"]
    verify_witness(run, successor, completed_reader_pins=completed_reader_pins)
    # This is independently loaded from the pre-unlink original transaction,
    # not taken from value.chain and not a post-hoc completion commitment.
    committed = n.load(run / "07-retention-intent.json")["successor_witness"]
    n.require(committed["kind"] == "deferred-completion")
    n.require(committed["receipt_path"] == str(run / RECEIPT))
    chain = committed["chain"]
    n.require(chain["execution_authority"] is False)
    n.require(chain["admissions_verified"] is True)
    n.require(chain["fresh_independent_readback"] is True)
    _completion_shape(chain)
    n.require(chain["writeback"] is True)
    n.require(chain["science_receipt"] == _ref(run / RECEIPT))
    science = read_sealed(
        chain["science_receipt"], completed_reader_pins=completed_reader_pins
    )
    # Producer provenance is the immutable sealed science map; the current
    # reader/witness map was independently checked by verify_witness above.
    n.require(chain["source_pins"] == science["source_pins"])
    from millefeuille.domain.deferred_final import (
        FINAL_TAIL_PRODUCER,
        R29_EXECUTION,
        RETIREMENT_INPUT,
        final_tail_execution,
        retirement_execution,
    )

    if "mixed_wave_execution" in chain:
        from millefeuille.domain.ordinary_mixed_resume import validate_execution

        validate_execution(chain["mixed_wave_execution"], science)
    elif chain["source_pins"] != source_pins():
        from millefeuille.domain.deferred_final import _completed_reader_source

        qualified_historical = (
            isinstance(completed_reader_pins, dict)
            and completed_reader_pins.get("schema")
            == "millefeuille-qualified-completed-reader/v1"
            and chain["source_pins"] == _completed_reader_source(completed_reader_pins)
        )
        if not qualified_historical:
            n.require(n.sha(n.canonical(chain["source_pins"])) == FINAL_TAIL_PRODUCER)
            n.require(
                chain["final_tail_execution"]
                == final_tail_execution(
                    run, science, completed_reader_pins=completed_reader_pins
                )
            )
    marker = chain.get("retirement_execution")
    if chain.get("final_tail_execution", {}).get("sha256") == R29_EXECUTION:
        n.require(marker is not None)
    prefix = {k: v for k, v in chain.items() if k != "retirement_execution"}
    n.require(marker == retirement_execution(run, science, prefix))
    n.require((run / RETIREMENT_INPUT).exists() is (marker is not None))
    n.require(chain["binding"] == science["binding"] == committed["binding"])
    refs = _verification_refs(chain)
    from millefeuille.domain.standalone_retention import _pdf_paths

    deleted = {str(path) for path in _pdf_paths(run)}
    for path, sha in refs.items():
        if path in deleted:
            relative = str(Path(path).relative_to(run.parent.parent))
            n.require(sha == committed["paper_files"][relative]["sha256"])
        else:
            n.require(n.sha(n.read_bytes(n.safe_path(path))) == sha)
    return chain


def retained_chain(value, *, completed_reader_pins=None):
    """A stored completion must equal the original07 canonical projection."""
    from millefeuille.domain.deferred_final import completion_value

    run = n.safe_path(value["science_receipt"]["path"]).parent
    chain = committed_chain(run, completed_reader_pins=completed_reader_pins)
    successor = n.load(run / "07-retention-intent.json")["successor_witness"]
    n.require(value == completion_value(chain, keep_pdf=False, successor=successor))
    n.require(n.load(run / "deferred-final-completed.json") == value)
    return chain
