"""Positive document-local failures, never a generic exception retry policy.

A closed incomplete acquisition may be observed read-only, but only a current
exception with the actual native producer frames can isolate a new attempt.
Historical UNKNOWN rows are not inputs to this classifier and remain untouched.
"""

from pathlib import Path
import re
import stat

from millefeuille.domain import standalone_writeback as n

SCHEMA = "millefeuille-isolated-document-failure/v1"
DOWNLOAD_SCHEMA = "millefeuille-pre-provider-download-boundary/v1"


def observe_download(paper, *, library_id, item_key):
    """Authenticate the literal fresh download graph; grant no replay authority."""
    from millefeuille.domain.ordinary_continue import _native_entries
    from millefeuille.domain.ordinary_retained import directory_ref, ref

    paper = n.safe_path(paper)
    n.require(re.fullmatch(r"[1-9][0-9]*", library_id))
    n.require(re.fullmatch(r"[A-Z0-9]{8}", item_key))
    n.require(paper.name == f"user-{library_id}-{item_key}")
    files, directories = {}, {}

    def walk(path):
        directories[str(path)] = directory_ref(path)
        for name, metadata in _native_entries(path):
            child = path / name
            if stat.S_ISDIR(metadata.st_mode):
                # Exactly paper/runs/<one-run>; never follow arbitrary trees.
                n.require(child.parent in {paper, paper / "runs"})
                walk(child)
            else:
                n.require(len(files) < 3)
                files[str(child)] = ref(child)

    walk(paper)
    binding = n.load(paper / "reservation.json")
    run_id = binding["run_id"]
    n.require(type(run_id) is str and re.fullmatch(r"[a-f0-9]{32}", run_id))
    run = paper / "runs" / run_id
    expected = {
        str(paper / "reservation.json"),
        str(run / "00-selected.json"),
        str(run / "01-download-started.json"),
    }
    n.require(set(files) == expected)
    n.require(set(directories) == {str(paper), str(paper / "runs"), str(run)})
    n.require(binding == n.load(run / "01-download-started.json"))
    n.require(
        binding["library_type"] == "user"
        and binding["library_id"] == library_id
        and binding["item_key"] == item_key
        and binding["zotero_writeback"] == "none"
        and binding["max_items"] == 1
    )
    selected = n.load(run / "00-selected.json")
    item, attachment = selected["item"], selected["attachment"]
    n.item_identity(item, item_key, library_id)
    n.item_identity(attachment, binding["attachment_key"], library_id)
    n.require(attachment["data"]["parentItem"] == item_key)
    n.require(binding["item_version"] == item["version"])
    n.require(binding["attachment_version"] == attachment["version"])
    # Check all pinned named descriptors and the namespace once more. These
    # refs are evidence of the read-only graph, not a substituted custody root.
    for value in files.values():
        n.require(ref(value["path"]) == value)
    for path, value in directories.items():
        n.require(directory_ref(path) == value)
    n.require(
        {name for name, _ in _native_entries(paper)} == {"reservation.json", "runs"}
    )
    n.require({name for name, _ in _native_entries(paper / "runs")} == {run_id})
    n.require(
        {name for name, _ in _native_entries(run)}
        == {"00-selected.json", "01-download-started.json"}
    )
    return {
        "schema": DOWNLOAD_SCHEMA,
        "item_key": item_key,
        "binding": binding,
        "run": str(run),
        "files": files,
        "directories": directories,
        "provider_dispatch": "NOT_STARTED",
        "zotero_mutation": "NOT_STARTED",
        "execution_authority": False,
        "automatic_retry": False,
        "historical_outcome_not_reclassified": True,
    }


def _live_download(exc, config, key):
    import httpx

    from millefeuille.domain import paper_intake

    # Pool exhaustion, transport/protocol errors, credentials, resource failures,
    # provider timeouts and cancellation are deliberately NOT this type set.
    if type(exc) not in {TimeoutError, httpx.ConnectTimeout, httpx.ReadTimeout}:
        return None
    producer = transport = None
    trace = exc.__traceback__
    while trace is not None:
        frame = trace.tb_frame
        if frame.f_code is paper_intake.extract_and_analyze.__code__:
            producer = frame.f_locals
        if frame.f_code is paper_intake._get.__code__:
            transport = frame.f_locals
        trace = trace.tb_next
    if producer is None or transport is None or transport.get("pdf") is not True:
        return None
    # Only the initial, non-resumed selected-PDF GET. Never adopt a historical
    # download, completed OCR, chunk continuation or earlier paid reservation.
    n.require(producer.get("continuation") is None)
    n.require(producer.get("ocr_continuation") is False)
    n.require(producer.get("chunk_resume") is False)
    n.require(producer["key"] == key)
    n.require(producer["library"] == config["library_id"])
    paper = Path(config["output_dir"]) / f"user-{config['library_id']}-{key}"
    n.require(producer["paper"] == paper)
    evidence = observe_download(paper, library_id=config["library_id"], item_key=key)
    n.require(producer["binding"] == evidence["binding"])
    n.require(str(producer["run"]) == evidence["run"])
    return {
        "item_key": key,
        # Compatibility envelope consumed by native close(): this attempt is
        # excluded, not a claim that the document is inherently ineligible.
        "status": "ineligible-before-provider",
        "provider_dispatch": "NOT_STARTED",
        "document_eligibility": "NOT_DETERMINED",
        "failure_kind": "selected-pdf-read-timeout",
        "download_boundary": evidence,
    }


def isolate_exception(exc, config, key, *, stage, phase, input_refusal):
    """Return a positive settled outcome or None; never infer safety by absence."""
    if stage != "science" or phase != "provisional":
        return None
    # callback_scope preserves its primary exception when custody settlement
    # fails. Never hide that shared integrity failure behind a local timeout.
    if hasattr(exc, "_millefeuille_settlement_locations") or getattr(
        exc, "__notes__", None
    ):
        return None
    refusal = input_refusal(exc, config, key)
    if refusal is None:
        refusal = _live_download(exc, config, key)
    if refusal is None:
        return None
    return {
        **refusal,
        "failure_schema": SCHEMA,
        "isolated_document_refusal": True,
        "scope": "individual_document",
        "outcome": "SETTLED_PRE_PROVIDER_NONMUTATING_FAILURE",
        "failed_stage": stage,
        "phase": phase,
        "exception_class": type(exc).__name__,
        "new_provider_or_writeback_effects": "NOT_STARTED",
        "prior_effects": "not-reclassified",
        "automatic_retry": False,
        "requires_document_reconciliation": True,
    }
