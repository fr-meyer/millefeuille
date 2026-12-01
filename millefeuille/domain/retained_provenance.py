"""Historical retention evidence for deny-only alias custody, never an effect grant.

No retention execution, PDF restoration, cloud read, credential or network route.
All I/O is delegated to the selector's shared-budget anchored private reader.
"""

from millefeuille.domain.protected_recovery import protected_value

from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
import re

from millefeuille.domain import standalone_retention as retention
from millefeuille.domain import standalone_writeback as n

FIELDS = (
    "run_id",
    "library_type",
    "library_id",
    "item_key",
    "attachment_key",
    "item_version",
    "attachment_version",
    "tag",
    "max_items",
    "zotero_writeback",
)
COMMON = {
    "00-selected.json",
    "01-download-started.json",
    "02-ocr-started.json",
    "03-ocr-completed.json",
    "04-analysis-started.json",
    "05-analysis-completed.json",
    "06-completed.json",
    "ocr/direct-mistral/fulltext.md",
    "ocr/direct-mistral/evidence.json",
    "ocr/direct-mistral/provider-response.json",
    "ocr/direct-mistral/reservation.json",
    "ocr/direct-mistral/cleanup.json",
}
LEGACY = {
    "analysis/summary.json",
    "analysis/classification.json",
    "analysis/evidence.json",
    "taxonomy.json",
    "analysis/taxonomy-lock.json",
}
CLEAN = {
    "analysis/fulltext.txt",
    "analysis/scientific.json",
    "analysis/summary-request.json",
    "analysis/summary-response.json",
}
FINAL = {
    "final.json",
    "installation.json",
    "selected-taxonomy.json",
    "taxonomy-lock.json",
}


class UnprovedError(ValueError):
    """Genuine evidence is absent/unsupported/inconsistent; never admit an alias."""


def need(condition, message):
    if not condition:
        raise UnprovedError(message)


def historical_receipt(receipt, binding):
    """Validate original qualified receipts; never rewrite their binding/digest."""
    if "source_md5" in binding:
        retention._receipt(receipt, binding)
        return
    need("attachment_md5" in binding, "unsupported receipt binding contract")
    expected = {
        "method": "fresh-zotero-metadata-and-bounded-download/v1",
        "binding_sha256": n.digest(binding),
        "pdf_md5": binding["attachment_md5"],
        "pdf_sha256": binding["source"]["sha256"],
        "byte_size": binding["source"]["byte_size"],
    }
    need(
        isinstance(receipt, dict)
        and set(receipt)
        == set(expected)
        | {
            "verified_at",
            "parent_version",
            "attachment_version",
            "parent_sha256",
            "attachment_sha256",
        },
        "legacy receipt shape",
    )
    need(
        all(
            receipt[k] == v and type(receipt[k]) is type(v) for k, v in expected.items()
        ),
        "original legacy cloud receipt binding",
    )
    need(
        all(
            type(receipt[k]) is int and receipt[k] > 0
            for k in ("parent_version", "attachment_version")
        ),
        "legacy receipt versions",
    )
    need(
        all(
            isinstance(receipt[k], str) and re.fullmatch(r"[0-9a-f]{64}", receipt[k])
            for k in ("parent_sha256", "attachment_sha256")
        ),
        "legacy fresh metadata commitments",
    )
    try:
        date = datetime.fromisoformat(receipt["verified_at"])
        need(
            date.tzinfo is not None and date.timestamp() > 0,
            "legacy readback timestamp",
        )
    except (ValueError, TypeError) as error:
        raise UnprovedError("legacy readback timestamp") from error


def alias_key(selected_sha, binding, library_id):
    return (
        selected_sha,
        library_id,
        *(
            binding[k]
            for k in (
                "item_key",
                "attachment_key",
                "expected_item_version",
                "expected_attachment_version",
                "expected_pdf_md5",
                "expected_pdf_size",
            )
        ),
    )


class Reader:
    def __init__(self, api, fd, paper, entries, budget, seeds):
        self.api, self.paper, self.budget = api, paper, budget
        self.dirs = {paper: (fd, entries)}
        self.cache = dict(seeds)
        self.stack = ExitStack()

    def directory(self, path):
        need(
            path == self.paper or self.paper in path.parents,
            "artifact escapes paper custody",
        )
        if path not in self.dirs:
            fd, entries = self.directory(path.parent)
            need(path.name in entries, "missing artifact directory: " + str(path))
            handle = self.stack.enter_context(
                self.api._directory(
                    path,
                    self.budget,
                    parent=fd,
                    name=path.name,
                    expected=entries[path.name],
                )
            )
            self.dirs[path] = (handle, self.api._entries(handle, self.budget))
        return self.dirs[path]

    def read(self, path):
        need(
            path == self.paper or self.paper in path.parents,
            "artifact outside declared paper",
        )
        if path not in self.cache:
            fd, entries = self.directory(path.parent)
            need(path.name in entries, "missing original artifact: " + str(path))
            record, raw = self.api._file(
                fd, path.name, path, entries[path.name], self.budget
            )
            try:
                value = n.parse(raw) if path.suffix == ".json" else raw
            except ValueError as error:
                raise UnprovedError("invalid original JSON: " + str(path)) from error
            self.cache[path] = (record, value)
        return self.cache[path]

    def absent(self, path):
        fd, entries = self.directory(path.parent)
        need(path.name not in entries, "expected retained PDF absence: " + str(path))
        # Parent membership was completely enumerated, anchored and committed.
        return str(path)


def _stage(reader, run, record, names):
    need(
        isinstance(record, dict) and set(record) == {"files", "result"},
        "unknown stage shape",
    )
    need(set(record["files"]) == set(names), "stage artifact name mismatch")
    for name in names:
        item = record["files"][name]
        need(
            isinstance(item, dict) and set(item) == {"ref", "sha256"},
            "stage reference shape",
        )
        path = run / item["ref"]
        need(
            not Path(item["ref"]).is_absolute() and ".." not in Path(item["ref"]).parts,
            "stage path not relative",
        )
        actual, _ = reader.read(path)
        need(
            actual["sha256"] == item["sha256"] and record["result"][name] == str(path),
            "stage original artifact linkage",
        )


def _clean(reader, paper, run, source, pins, key):
    from millefeuille.domain.clean_taxonomy import validate

    root = paper / "decisions/clean-final-v1"
    final, installation, selected, lock = (
        reader.read(root / name)[1]
        for name in (
            "final.json",
            "installation.json",
            "selected-taxonomy.json",
            "taxonomy-lock.json",
        )
    )
    scientific = reader.read(run / "analysis/scientific.json")[1]
    need(scientific["paper_id"] == "zotero-" + key, "clean paper identity")
    need(
        set(scientific)
        == {"paper_id", "source_sha256", "summary", "source_spans", "provenance"},
        "unsupported scientific shape",
    )
    text_record, _ = reader.read(run / "analysis/fulltext.txt")
    need(
        scientific["source_sha256"] == "sha256:" + text_record["sha256"],
        "scientific fulltext identity, not original PDF SHA",
    )
    need(
        reader.read(run / "ocr/direct-mistral/evidence.json")[1]["source_sha256"]
        == source["sha256"],
        "OCR original PDF identity",
    )
    request = reader.read(run / "analysis/summary-request.json")[1]
    response = reader.read(run / "analysis/summary-response.json")[1]
    from millefeuille.clients.direct_generation import validate_response

    validate_response(request, response)  # Pure contract; no generation.
    need(
        scientific["summary"] == response["output"]["summary"]
        and request["input"]["source_spans"] == scientific["source_spans"]
        and request["input"]["paper_id"] == scientific["paper_id"]
        and request["input"]["source_sha256"] == scientific["source_sha256"]
        and request["task"] == "summary"
        and "registry" not in request["input"]
        and "transport_evidence" in response,
        "clean request/response identity",
    )
    lines = reader.read(run / "analysis/fulltext.txt")[1].decode("utf-8").splitlines()
    spans = [
        {
            "locator": f"fulltext:L{i + 1}-L{min(i + 40, len(lines))}",
            "text": chr(10).join(lines[i : i + 40]),
        }
        for i in range(0, len(lines), 40)
    ]
    need(
        scientific["source_spans"] == spans
        and scientific["provenance"]
        == {
            "kind": "taxonomy-free-scientific-analysis",
            "response_sha256": n.digest(response),
        },
        "original clean fulltext/provenance identity",
    )
    binding = final["binding"]
    need(
        final["schema_version"] == "millefeuille-clean-final/v1"
        and binding["protocol"] == "clean-final/v1"
        and binding["paper_id"] == scientific["paper_id"]
        and binding["source_sha256"] == scientific["source_sha256"]
        and binding["evidence_sha256"] == n.digest(scientific)
        and binding["provenance"] == scientific["provenance"],
        "clean source/evidence binding",
    )
    registry = validate(lock["registry_snapshot"])
    initial = validate(selected)
    need(
        lock["schema_version"] == "millefeuille-clean-paper-lock/v1"
        and lock["binding_sha256"] == n.digest(binding)
        and binding["root_id"] == initial["registry_id"] == registry["registry_id"]
        and binding["registry_identity"] == initial["content_identity"],
        "clean registry binding",
    )
    need(
        final["final_lock_identity"] == "sha256:" + n.digest(lock)
        and final["scientific_acceptance"] == "not-claimed",
        "clean final lock",
    )
    matches = [
        row for row in registry["entries"] if row["entry_id"] == final["chosen_id"]
    ]
    need(
        len(matches) == 1 and final["label"] == matches[0]["label"],
        "clean chosen identity",
    )
    need(
        installation["binding_sha256"] == n.digest(binding)
        and installation["predecessor"] == initial["content_identity"]
        and installation["successor"] == registry["content_identity"]
        and installation["final_sha256"] == n.digest(final)
        and installation["lock_sha256"] == n.digest(lock),
        "clean installation linkage",
    )
    need(all(str(root / name) in pins for name in FINAL), "clean bound final set")


# Exact existing failed/skipped records, classified before this amendment.
# NOT a successful-retention schema adapter or processing/replay authority.
# Private historical data is supplied only by the native protected-input scope.
SKIPPED_RUN = "1a63a7570abc44bf975cde3904d166ad"
SKIPPED_MANIFEST_SHA256 = (
    "5afb0f2b5ef6fec9b654fae1aa413c32eca80e3b0e3778eb6f41c5815771fe72"
)
# Private historical data is supplied only by the native protected-input scope.


def _named_skipped(reader, path):
    """Read ONLY a whitelisted original, under normal anchored custody/budgets."""
    import os

    expected = protected_value("SKIPPED_ORIGINALS")[str(path)]
    fd = reader.stack.enter_context(reader.api._directory(path.parent, reader.budget))
    entries = reader.api._entries(fd, reader.budget)
    need(path.name in entries, "missing exact named skipped record")
    need(entries[path.name] == expected["custody"], "named skipped identity drift")
    before_atime = os.stat(path.name, dir_fd=fd, follow_symlinks=False).st_atime_ns
    record, raw = reader.api._file(
        fd, path.name, path, entries[path.name], reader.budget
    )
    need(record["sha256"] == expected["sha256"], "named skipped original SHA drift")
    need(
        os.stat(path.name, dir_fd=fd, follow_symlinks=False).st_atime_ns
        == before_atime,
        "named skipped atime changed",
    )
    return record, n.parse(raw)


def _prove_skipped(reader, manifest, reservation, selected):
    """Exact 8BQ absence/asset DENY equivalence; outcome stays UNKNOWN."""
    paper, run = reader.paper, reader.paper / "runs" / SKIPPED_RUN
    need(
        paper == Path(protected_value("SKIPPED_PAPER"))
        and manifest["run_id"] == SKIPPED_RUN,
        "not exact skipped original paper/run",
    )
    mr, original_manifest = reader.read(paper / "manifest.json")
    need(
        mr["sha256"] == SKIPPED_MANIFEST_SHA256 and original_manifest == manifest,
        "skipped original manifest hash/binding",
    )
    need(
        set(reservation) == set(FIELDS)
        and reservation == {key: manifest[key] for key in FIELDS},
        "skipped original reservation binding",
    )
    need(
        manifest["library_type"] == "user"
        and manifest["library_id"] == "16110807"
        and manifest["item_key"] == "8BQVVN4S"
        and manifest["max_items"] == 1
        and manifest["zotero_writeback"] == "none",
        "skipped original identity, no writeback",
    )
    sr, sv = reader.read(run / "00-selected.json")
    need(
        sv == selected["selected"] and sr["sha256"] == selected["selected_sha256"],
        "skipped original selection bytes",
    )
    need(
        reader.read(run / "01-download-started.json")[1] == reservation,
        "skipped download original binding",
    )
    binding = selected["binding"]
    need(
        all(
            manifest[name] == binding[field]
            for name, field in (
                ("item_key", "item_key"),
                ("attachment_key", "attachment_key"),
                ("item_version", "expected_item_version"),
                ("attachment_version", "expected_attachment_version"),
            )
        ),
        "skipped selection versions",
    )
    need(
        manifest["provenance"]["selection_ref"]
        == "runs/" + SKIPPED_RUN + "/00-selected.json",
        "skipped manifest selection reference",
    )
    paths = [Path(name) for name in protected_value("SKIPPED_ORIGINALS")]
    ir, intent = _named_skipped(reader, paths[0])
    rr, result = _named_skipped(reader, paths[1])
    source = manifest["source"]
    expected = {
        "item_key": manifest["item_key"],
        "attachment_key": manifest["attachment_key"],
        "attachment_md5": binding["expected_pdf_md5"],
        "manifest_sha256": mr["sha256"],
        "source": source,
    }
    need(
        intent["schema"] == "millefeuille-skipped-pdf-cleanup/v1"
        and intent["binding"] == expected
        and source["ref"] == "source.pdf"
        and type(source["byte_size"]) is int
        and source["byte_size"] == binding["expected_pdf_size"],
        "exact skipped source/binding",
    )
    need(
        result["intent_sha256"] == ir["sha256"]
        and result["cloud_readback"] == intent["cloud_readback"],
        "original skipped result/intent/readback link",
    )
    historical_receipt(intent["cloud_readback"], expected)
    need(
        intent["cloud_readback"]["attachment_version"] == manifest["attachment_version"]
        and intent["cloud_readback"]["parent_version"] >= manifest["item_version"],
        "skipped original cloud version binding",
    )
    pdfs = [paper / "source.pdf", run / "ocr/direct-mistral/original.pdf"]
    need(
        set(intent["files"]) == {str(p) for p in pdfs}
        and result["removed"] == [str(p) for p in pdfs]
        and result["copiesRemoved"] == 2
        and result["bytesReclaimed"] == 2 * source["byte_size"],
        "exact skipped two-PDF removal set",
    )
    for identity in intent["files"].values():
        need(
            set(identity) == {"dev", "ino", "size", "mtime_ns", "ctime_ns"}
            and all(type(v) is int and v >= 0 for v in identity.values())
            and identity["size"] == source["byte_size"],
            "original skipped five-field PDF descriptor",
        )
    need(
        intent["item_key"] == result["item_key"] == manifest["item_key"]
        and intent["processingStatus"]
        == "SKIPPED_NEW_CATEGORY_GENERATION_FAILURE_NO_RETRY"
        and intent["noFinalOrTaxonomyAdoption"] is True
        and intent["retry"] is False
        and intent["zoteroMutation"] is False
        and result["zoteroMutation"] is False
        and result["processingCompletionClaimed"] is False
        and result["status"] == "skipped-local-pdfs-removed-cloud-original-verified",
        "skipped is DENY-only, NEVER processing success",
    )
    absences = [reader.absent(path) for path in pdfs]
    # No successful historical records may be manufactured or silently preferred.
    for name in (
        "06-completed.json",
        "07-retention-intent.json",
        "08-retention-completed.json",
    ):
        reader.absent(run / name)
    return {
        "kind": "historical-skipped-retention-DENY-only/v1",
        "paper": str(paper),
        "run_id": SKIPPED_RUN,
        "library_id": manifest["library_id"],
        "item_key": manifest["item_key"],
        "selected_sha256": sr["sha256"],
        "asset_identity": selected["pdf_id"],
        "source_sha256": source["sha256"],
        "alias_key": list(alias_key(sr["sha256"], binding, manifest["library_id"])),
        "original_artifact_pins": {
            str(paths[0]): ir["sha256"],
            str(paths[1]): rr["sha256"],
        },
        "intent_sha256": ir["sha256"],
        "result_sha256": rr["sha256"],
        "absent_pdf_paths": absences,
        "current_pdf_custody": False,
        "processing_completed": False,
        "replay_eligible": False,
        "effect_settlement": (
            "UNKNOWN-held; DENY asset/parent/alias only; never admission"
        ),
    }


def prove(api, fd, paper, entries, budget, seeds, manifest, reservation, selected):
    """Validate original historical receipts and EVERY exact qualified artifact pin."""
    run = paper / "runs" / manifest["run_id"]
    reader = Reader(api, fd, paper, entries, budget, seeds)
    try:
        if paper == Path(protected_value("SKIPPED_PAPER")):
            return _prove_skipped(reader, manifest, reservation, selected)
        intent_record, intent = reader.read(run / "07-retention-intent.json")
        _, completed = reader.read(run / "08-retention-completed.json")
        done = reader.read(run / "06-completed.json")[1]
        need(
            set(reservation) == set(FIELDS)
            and reservation == {k: manifest[k] for k in FIELDS},
            "reservation/manifest identity",
        )
        need(
            manifest["max_items"] == 1
            and manifest["zotero_writeback"] == "none"
            and manifest["verification"]
            in (
                "locally-hashed-live-download-not-independent-checksum",
                "download-size-and-md5-match-fresh-zotero-metadata",
            ),
            "manifest original download contract",
        )
        need(
            all(
                type(manifest[k]) is int and manifest[k] > 0
                for k in ("item_version", "attachment_version", "max_items")
            ),
            "original manifest integer versions",
        )
        need(
            done["status"] == "local-processing-complete"
            and all(done[k] == manifest[k] for k in FIELDS)
            and done["run_dir"] == str(run)
            and done["source_sha256"] == manifest["source"]["sha256"],
            "06 original source identity",
        )
        need(
            re.fullmatch(r"[0-9a-f]{64}", manifest["source"]["sha256"]) is not None,
            "historical source SHA shape",
        )
        need(
            intent["schema"] == completed["schema"] == retention.SCHEMA
            and completed["status"] == "no-local-pdf"
            and completed["intent_sha256"] == intent_record["sha256"],
            "08 original07 hash linkage",
        )
        pins = intent["binding"]["artifacts"]
        clean = (
            COMMON
            | CLEAN
            | {str(paper / "decisions/clean-final-v1" / name) for name in FINAL}
        )
        need(
            set(pins) in (COMMON | LEGACY, clean), "unsupported retention artifact set"
        )
        originals = {}
        for name in sorted(pins):
            path = Path(name) if Path(name).is_absolute() else run / name
            need(
                ".." not in path.parts and path.suffix != ".pdf",
                "unqualified artifact path",
            )
            original, _ = reader.read(path)
            need(
                original["sha256"] == pins[name],
                "original artifact pin mismatch: " + str(path),
            )
            originals[name] = original["sha256"]
        selected_record, original_selected = reader.read(run / "00-selected.json")
        need(original_selected == selected["selected"], "selected original identity")
        need(
            reader.read(run / "01-download-started.json")[1] == reservation,
            "original download start binding",
        )
        source = manifest["source"]
        need(
            source["ref"] == "source.pdf"
            and source["byte_size"] == selected["binding"]["expected_pdf_size"],
            "retained source size/ref",
        )
        binding = {
            "run_dir": str(run),
            "manifest_sha256": reader.read(paper / "manifest.json")[0]["sha256"],
            "reservation_sha256": reader.read(paper / "reservation.json")[0]["sha256"],
            "artifacts": originals,
            "source": source,
            **{
                k: manifest[k]
                for k in ("library_type", "library_id", "item_key", "attachment_key")
            },
            (
                "attachment_md5"
                if "attachment_md5" in intent["binding"]
                else "source_md5"
            ): selected["binding"]["expected_pdf_md5"],
        }
        need(
            intent["binding"] == binding
            and completed["binding_sha256"] == n.digest(binding),
            "full original retention binding",
        )
        for receipt in (intent["cloud_readback"], completed["cloud_readback"]):
            try:
                # Validate the original receipt contract without rewriting its
                # historical binding/digest or claiming current PDF custody.
                historical_receipt(receipt, binding)
            except (ValueError, KeyError, TypeError) as error:
                raise UnprovedError("cloud receipt source binding") from error
            need(
                receipt["attachment_version"] == manifest["attachment_version"]
                and receipt["parent_version"] >= manifest["item_version"],
                "cloud version binding",
            )
        pdfs = [paper / "source.pdf", run / "ocr/direct-mistral/original.pdf"]
        need(
            set(intent["files"]) == {str(p) for p in pdfs},
            "exact historical deletion set",
        )
        for value in intent["files"].values():
            need(
                set(value) == {"dev", "ino", "size", "mtime_ns", "ctime_ns"}
                and all(type(v) is int and v > 0 for v in value.values())
                and value["size"] == source["byte_size"],
                "historical deletion identity",
            )
        absences = [reader.absent(p) for p in pdfs]
        ocr = reader.read(run / "03-ocr-completed.json")[1]
        _stage(
            reader, run, ocr, ("fulltext_path", "evidence_path", "raw_response_path")
        )
        need(
            reader.read(run / "ocr/direct-mistral/evidence.json")[1]["source_sha256"]
            == source["sha256"],
            "OCR completion original PDF identity",
        )
        evidence = reader.read(run / "ocr/direct-mistral/evidence.json")[1]
        response = reader.read(run / "ocr/direct-mistral/provider-response.json")[1]
        from millefeuille.domain.pdf_chunks import PDFChunkError, verify_chunked

        try:
            verify_chunked(
                run / "ocr/direct-mistral", evidence, response, reader=reader
            )
        except PDFChunkError as error:
            raise UnprovedError("chunked original custody: " + str(error)) from error
        journal = reader.read(run / "ocr/direct-mistral/reservation.json")[1]
        need(
            all(evidence[k] == v for k, v in journal.items())
            and evidence["schema_version"] == "millefeuille-direct-ocr/v1"
            and evidence["provider"] == "mistral"
            and evidence["requested_model"]
            == ocr["result"]["requested_model"]
            == "mistral-ocr-latest"
            and bool(evidence["returned_model"])
            and evidence["returned_model"]
            == response["model"]
            == ocr["result"]["returned_model"]
            and evidence["page_count"]
            == ocr["result"]["page_count"]
            == len(response["pages"])
            == journal["input_page_count"],
            "original OCR provenance",
        )
        need(
            all(
                type(page["index"]) is int
                and page["index"] == i
                and isinstance(page["markdown"], str)
                for i, page in enumerate(response["pages"])
            ),
            "original OCR page identity",
        )
        text = (
            (chr(10) * 2)
            .join(
                f"<!-- page {i + 1} -->" + chr(10) + page["markdown"]
                for i, page in enumerate(response["pages"])
            )
            .encode("utf-8")
        )
        need(
            text == reader.read(run / "ocr/direct-mistral/fulltext.md")[1]
            and evidence["input_bytes"] == source["byte_size"]
            and evidence["raw_response_sha256"]
            == ocr["files"]["raw_response_path"]["sha256"]
            and evidence["fulltext_sha256"] == ocr["files"]["fulltext_path"]["sha256"]
            and evidence["original_pdf_path"]
            == str(run / "ocr/direct-mistral/original.pdf")
            and evidence["cleanup"]
            == reader.read(run / "ocr/direct-mistral/cleanup.json")[1]["status"]
            == "deleted",
            "original OCR response/text/cleanup linkage",
        )
        analysis = reader.read(run / "05-analysis-completed.json")[1]
        is_clean = set(pins) == clean
        _stage(
            reader,
            run,
            analysis,
            ("summary_path", "evidence_path")
            if is_clean
            else ("summary_path", "classification_path", "evidence_path"),
        )
        need(
            reader.read(run / "02-ocr-started.json")[1]
            == {
                **reservation,
                "source_sha256": source["sha256"],
                "model": "mistral-ocr-latest",
            },
            "OCR original source/start binding",
        )
        need(
            reader.read(run / "04-analysis-started.json")[1]
            == {
                **reservation,
                "model": analysis["result"]["model"],
                "reasoning": analysis["result"]["reasoning"],
            },
            "analysis original start binding",
        )
        text_record, _ = reader.read(
            run
            / (
                "analysis/fulltext.txt"
                if is_clean
                else ocr["files"]["fulltext_path"]["ref"]
            )
        )
        need(
            text_record["sha256"]
            == reader.read(run / ocr["files"]["fulltext_path"]["ref"])[0]["sha256"],
            "analysis and actual OCR text linkage",
        )
        if is_clean:
            try:
                _clean(reader, paper, run, source, pins, manifest["item_key"])
            except reader.api.ProcessError:
                raise
            except ValueError as error:
                raise UnprovedError(
                    "original clean semantics: " + str(error)
                ) from error
        else:
            summary = reader.read(run / "analysis/summary.json")[1]
            classification = reader.read(run / "analysis/classification.json")[1]
            evidence = reader.read(run / "analysis/evidence.json")[1]
            need(
                summary["paper_id"]
                == classification["paper_id"]
                == evidence["paper_id"]
                == "zotero-" + manifest["item_key"]
                and evidence["source_sha256"]
                == classification["source_hash"]
                == "sha256:" + text_record["sha256"]
                and evidence["source_hash_kind"] == "selected-fulltext-not-original-pdf"
                and evidence["summary_sha256"] == "sha256:" + n.digest(summary)
                and evidence["classification_sha256"]
                == "sha256:" + n.digest(classification),
                "legacy original scientific/source identity",
            )
        return {
            "kind": "historical-completed-retention/v1",
            "paper": str(paper),
            "run_id": manifest["run_id"],
            "selected_sha256": selected_record["sha256"],
            "asset_identity": selected["pdf_id"],
            "source_sha256": source["sha256"],
            "alias_key": list(
                alias_key(
                    selected_record["sha256"],
                    selected["binding"],
                    manifest["library_id"],
                )
            ),
            "library_id": manifest["library_id"],
            "item_key": manifest["item_key"],
            "artifact_shape": "clean" if is_clean else "legacy",
            "binding_contract": "historical-attachment-md5/v1"
            if "attachment_md5" in binding
            else "source-md5/v1",
            "original_artifact_pins": originals,
            "intent_sha256": intent_record["sha256"],
            "binding_sha256": n.digest(binding),
            "absent_pdf_paths": absences,
            "current_pdf_custody": False,
            "effect_settlement": "not-assessed; all parent/alias denials remain",
        }
    except (KeyError, TypeError, AttributeError) as error:
        raise UnprovedError(
            "unsupported/incomplete original retention semantics"
        ) from error
    finally:
        reader.stack.close()


def cover_unknown(pending, proven, unresolved, budget):
    """Second pass: asset aliases only, never settle UNKNOWN effects/downloads."""
    index = {}
    for proof in proven:
        key = tuple(proof["alias_key"])
        previous = index.get(key)
        need(
            previous is None or previous["source_sha256"] == proof["source_sha256"],
            "conflicting full-SHA historical assets",
        )
        index[key] = proof
    covered = []
    for attempt in pending:
        proof = index.get(tuple(attempt["alias_key"]))
        if proof is None:
            continue
        removable = {"missing-or-malformed-manifest", "selected-source-pdf-unavailable"}
        own = [r for r in unresolved if r.get("path") == attempt["paper"]]
        if not own or any(r["reason"] not in removable for r in own):
            continue
        budget.reserve(attempt["paper"])
        unresolved[:] = [r for r in unresolved if r not in own]
        observation = {
            **attempt,
            "kind": "UNKNOWN-asset-alias-covered/v1",
            "status": "UNKNOWN-held",
            "source_sha256": proof["source_sha256"],
            "qualified_asset_paper": proof["paper"],
            "download_occurrence": "not-asserted",
            "effect_settlement": "UNKNOWN; never replay/admission authority",
        }
        budget.evidence(observation)
        covered.append(observation)
    return covered
