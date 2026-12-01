"""Authenticated isolated suffix of the original paper/run, not a second queue."""

from pathlib import Path
from millefeuille.domain import standalone_writeback as n


def admission(run):
    from millefeuille.domain.parallel_stage_receipts import (
        checked,
        verify_pdf_readmission_adjudication,
    )
    from millefeuille.domain.postrun_reuse import _ref

    run = n.safe_path(run)
    parent = run / "document-readmissions"
    if not parent.exists():
        return None
    from millefeuille.domain.ordinary_continue import _native_entries

    entries = _native_entries(parent)
    n.require(len(entries) == 1)
    namespace = parent / entries[0][0]
    reference = _ref(namespace / "ADMISSION-STARTED.json")
    n.require(
        verify_pdf_readmission_adjudication(reference["path"], reference["sha256"])
        is True
    )
    started = checked(reference)
    record = checked(started["adjudication"])
    n.require(
        record["original_run"] == str(run) and record["stage_root"] == str(namespace)
    )
    return record


def stage_root(run):
    record = admission(run)
    return Path(record["stage_root"]) if record is not None else n.safe_path(run)


def stage_path(run, name):
    n.require(
        type(name) is str
        and not Path(name).is_absolute()
        and ".." not in Path(name).parts
    )
    return stage_root(run) / name


def analysis_root(run):
    record = admission(run)
    return (
        Path(record["stage_root"]) / "science"
        if record is not None
        else n.safe_path(run) / "analysis"
    )


def final_root(run):
    record = admission(run)
    return (
        Path(record["stage_root"]) / "final" if record is not None else n.safe_path(run)
    )


def readmission_extract(args, context):
    """Same direct_mistral/native analyze_paper connectors; no download/replay.

    Starts only after actual adjudication and native authenticated item scope.
    Original reservation/manifest/selected/refusal and old stage paths are read
    only. Every new provider/start/response belongs to the isolated suffix.
    """
    from millefeuille.domain.parallel_stage_receipts import (
        checked,
        verify_pdf_readmission_adjudication,
    )
    from millefeuille.domain.parallel_item_scope import require_current
    from millefeuille.domain.pdf_refusal_readmission import fresh_intake_refs
    from millefeuille.domain.paper_intake import _artifact, _save
    from millefeuille.clients.direct_mistral import extract_pdf
    from millefeuille.domain.clean_evidence import analyze as analyze_paper
    from millefeuille.domain.pipeline_resources import admit
    from millefeuille.domain.pipeline_guards import stage
    from millefeuille.domain.deferred_final import seal

    refs = context["pdf_readmission"]
    n.require(
        verify_pdf_readmission_adjudication(
            refs["admission"]["path"], refs["admission"]["sha256"]
        )
    )
    run = n.safe_path(refs["original_run"])
    root = n.safe_path(refs["stage_root"])
    manifest = n.load(run.parent.parent / "manifest.json")
    selected = n.load(run / "00-selected.json")
    binding = n.load(run.parent.parent / "reservation.json")
    n.require(binding == n.load(run / "01-download-started.json"))
    require_current(root, role="ocr")
    n.require(
        refs["chunk_resume"] is False
        and refs["completed_ocr"] is None
        and refs["redownload"] is False
    )
    n.require(
        args.defer_final is True
        and args.item_key == binding["item_key"] == refs["item_key"]
    )
    n.require(
        not any(
            (root / name).exists()
            for name in (
                "02-ocr-started.json",
                "03-ocr-completed.json",
                "04-analysis-started.json",
                "05-analysis-completed.json",
            )
        )
    )
    source = n.safe_path(refs["original_source"]["path"])
    # Real same original retained source, qualified fixed planner before spend.
    n.require(n.sha(n.read_bytes(source)) == manifest["source"]["sha256"])
    _save(
        root / "02-ocr-started.json",
        {
            **binding,
            "source_sha256": manifest["source"]["sha256"],
            "model": "mistral-ocr-latest",
        },
    )
    admit(run, n.safe_path(args.taxonomy_store))
    with stage(run, "ocr"):
        ocr = extract_pdf(
            source,
            root / "ocr",
            model="mistral-ocr-latest",
            timeout_seconds=180.0,
            max_pages=250,
            max_input_bytes=100 * 1024 * 1024,
            admission=lambda: admit(run, n.safe_path(args.taxonomy_store)),
            resume_chunks=False,
            max_ocr_requests=getattr(args, "max_ocr_requests", 64),
        )
    n.require(ocr["requested_model"] == "mistral-ocr-latest" and ocr["returned_model"])
    files = {
        name: _artifact(ocr, name, root)
        for name in ("fulltext_path", "evidence_path", "raw_response_path")
    }
    _save(root / "03-ocr-completed.json", {"files": files, "result": ocr})
    _save(
        root / "04-analysis-started.json",
        {**binding, "model": "openai/gpt-6-astra", "reasoning": "xhigh"},
    )
    require_current(root, role="science")
    admit(run, n.safe_path(args.taxonomy_store))
    with stage(run, "science"):
        result = analyze_paper(
            ocr["fulltext_path"],
            root / "science",
            title=selected["item"]["data"].get("title", ""),
            paper_id="zotero-" + binding["item_key"],
            executor_argv=None,
            model="openai/gpt-6-astra",
            reasoning="xhigh",
            timeout_seconds=300,
            taxonomy_path=None,
        )
    n.require(
        result["model"] == "openai/gpt-6-astra" and result["reasoning"] == "xhigh"
    )
    files = {
        name: _artifact(result, name, root)
        for name in ("summary_path", "evidence_path")
    }
    _save(root / "05-analysis-completed.json", {"files": files, "result": result})
    return seal(run)
