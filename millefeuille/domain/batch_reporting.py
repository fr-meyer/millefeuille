"""Read genuine whole-paper journals. Missing/malformed responses remain UNKNOWN."""

from pathlib import Path

from millefeuille.domain import standalone_writeback as n

PUBLICATION_SUCCESSES = (
    "scientific-publication-verified-pdf-retained",
    "scientific-publication-verified-no-local-pdf",
    "historical-publication-current-outcome-verified",
)


def publication_success(status):
    """Genuine current publications or independently reconciled accepted history.

    Historical outcome success does not assert a current final epoch.
    """
    return type(status) is str and status in PUBLICATION_SUCCESSES


def cleanup_counts(rows):
    return {
        "source_pdf_retired_items": sum(
            r["status"] == PUBLICATION_SUCCESSES[1] for r in rows
        ),
        "source_pdf_retained_items": sum(
            r["status"] == PUBLICATION_SUCCESSES[0] for r in rows
        ),
    }


def _response(path, response):
    request = n.load(path)
    value = n.parse(n.read_bytes(response, 64 * 1024**2))
    if (
        path.name == "request.json"
        and request.get("questions", [{}])[0].get("name") == "final_category"
    ):
        from millefeuille.domain.final_classification import select

        http = n.load(path.with_name("http.json"))
        n.require(
            http == {"status": 200, "response_sha256": n.sha(n.read_bytes(response))}
        )
        intent = n.load(path.with_name("intent.json"))
        if intent.get("protocol") == "clean-final/v1":
            binding = intent
        else:
            binding = intent["binding"]
            n.require(binding["protocol"] == "final-category/v1")
        n.require(binding["request_sha256"] == n.digest(request))
        select(n.read_bytes(response), {"binding": binding})
    else:
        from millefeuille.clients.direct_generation import validate_response

        validate_response(request=request, response=value)
    evidence = value.get("transport_evidence", {})
    usage = (
        evidence.get("sdk_result", {})
        .get("message", {})
        .get("usage", evidence.get("sdk_result", {}).get("usage", value.get("usage")))
    )
    return usage if type(usage) is dict else "UNKNOWN"


def paper(run, *, store=None):
    run = n.safe_path(run)
    root = run.parent.parent
    attempts, responses, no_effect, reservations = [], [], [], []
    from millefeuille.domain.pipeline_receipts import (
        admission_records,
        proven_not_started,
    )

    def ref(path):
        return str(path.relative_to(root))

    for path in sorted(root.rglob("*.json")):
        name = path.name
        note = name == "standalone-writeback-NOTE.json" and path.parent == root
        tag = name == "intent.json" and path.parent.name == "tag-writeback"
        model = name.endswith("-request.json") or name == "request.json"
        ocr = name in {"upload-started.json", "ocr-started.json"}
        if name == "reservation.json":
            reservations.append(ref(path))
        if not (note or tag or model or ocr):
            continue
        # A read-only categorization bootstrap is not a transport dispatch.
        if (
            model
            and name == "request.json"
            and path.with_name("bootstrap.json").exists()
        ):
            reservations.append(ref(path))
            continue
        kind = (
            "note"
            if note
            else "taxonomy-tag"
            if tag
            else "ocr-upload"
            if name == "upload-started.json"
            else "ocr"
            if ocr
            else "model"
        )
        effect, response, usage = "unknown", None, "UNKNOWN"
        not_started = proven_not_started(path)
        note_outcome = note and any(
            path.with_name(name).exists()
            for name in (
                "standalone-writeback-NOTE-ack.json",
                "standalone-writeback-NOTE-result.json",
            )
        )
        if not_started and not note_outcome:
            effect = "not-started"
            no_effect.append(
                {
                    "request": ref(path),
                    "state": "NOT_STARTED",
                    "admission": admission_records(path)[-1],
                }
            )
        elif note:
            result_path = path.with_name("standalone-writeback-NOTE-result.json")
            try:
                n.require(not not_started)
                intent, result = n.load(path), n.load(result_path)
                ack = n.load(path.with_name("standalone-writeback-NOTE-ack.json"))
                n.require(intent["schema"] == "millefeuille-standalone-note-journal/v1")
                n.require(intent["status"] == "mutation-intent")
                n.require(set(ack.get("successful", {})) == {"0"})
                n.require(not ack.get("unchanged") and not ack.get("failed"))
                acknowledged = ack["successful"]["0"]
                n.require(acknowledged["key"] == result["note_key"])
                n.require(type(acknowledged["version"]) is int)
                n.require(acknowledged["version"] == result["note_version"])
                n.require(type(result["post_attempts"]) is int)
                n.require(result["post_attempts"] == 1)
                payload = intent["payload"]
                n.require(type(payload) is list and len(payload) == 1)
                library = str(intent["parent_before"]["library"]["id"])
                n.verify_note(result["note"], {"library": library, "payload": payload})
                n.require(result["note"]["version"] == result["note_version"])
                n.require(
                    result["status"] == "written-verified"
                    and result["binding"] == intent["binding"]
                )
                n.require(result["note_key"] == result["note"]["key"])
                n.require(
                    result["note"]["data"]["parentItem"] == root.name.rsplit("-", 1)[1]
                )
                effect, response = "definitive-publication", ref(result_path)
            except Exception:
                pass
        elif tag:
            verified = path.with_name("verified.json")
            try:
                intent, result, after = (
                    n.load(path),
                    n.load(verified),
                    n.load(path.with_name("after.json")),
                )
                n.require(
                    result
                    == {
                        "status": "verified",
                        "binding": intent["binding"],
                        "after_sha256": n.digest(after),
                    }
                )
                from millefeuille.domain.clean_writeback import validate

                before = n.load(path.with_name("before.json"))
                binding = intent["binding"]
                validate(
                    before,
                    after,
                    intent["tags"],
                    binding["item_key"],
                    str(binding["library_id"]),
                    binding["library_type"],
                )
                effect, response = "definitive-publication", ref(verified)
            except Exception:
                pass
        elif model:
            candidate = path.with_name(name.replace("request.json", "response.json"))
            if candidate.exists():
                try:
                    usage = _response(path, candidate)
                    effect, response = "definitive-response", ref(candidate)
                except Exception:
                    pass
        elif ocr:
            candidate = path.with_name(
                "upload.json" if kind == "ocr-upload" else "provider-response.json"
            )
            try:
                cleanup = n.load(path.with_name("cleanup.json"))
                if candidate.exists() and cleanup["status"] == "deleted":
                    value = n.parse(n.read_bytes(candidate, 64 * 1024**2))
                    if kind == "ocr-upload":
                        n.require(value["file_id"] == cleanup["file_id"])
                    else:
                        n.require(type(value["pages"]) is list and bool(value["model"]))
                        usage = value.get("usage_info") or "UNKNOWN"
                    effect, response = "definitive-response", ref(candidate)
                elif path.with_name("DOCUMENT-FAILURE.json").exists():
                    failure = n.load(path.with_name("DOCUMENT-FAILURE.json"))
                    n.require(
                        failure["cleanup_settled"] is True
                        and failure["scope"] == "individual_document"
                    )
                    effect, response = (
                        "definitive-document-failure",
                        ref(path.with_name("DOCUMENT-FAILURE.json")),
                    )
            except Exception:
                pass
        attempts.append(
            {
                "intent": ref(path),
                "kind": kind,
                "effect": effect,
                "response": response,
                "admission": admission_records(path),
            }
        )
        if response is not None:
            responses.append({"path": response, "usage": usage})
    # Ordinary note ACK/result is publication evidence even if its intent is lost.
    note_records = [
        p
        for p in (
            root / "standalone-writeback-NOTE-ack.json",
            root / "standalone-writeback-NOTE-result.json",
        )
        if p.exists()
    ]
    if any("ack" in p.name or "result" in p.name for p in note_records) and not any(
        a["kind"] == "note" for a in attempts
    ):
        attempts.append(
            {
                "intent": ref(note_records[0]),
                "kind": "note",
                "effect": "unknown",
                "response": None,
            }
        )
    observations = [
        n.load(p) for p in sorted((root / "pipeline-observations").glob("*.json"))
    ]
    lane = []
    if store is not None:
        for path in sorted((Path(store) / "pipeline-lane-observations").glob("*.json")):
            value = n.load(path)
            if value.get("run_dir") == str(run):
                lane.append(value)
    completed = (run / "06-completed.json").exists()
    readback = False
    for publication in run.rglob("PUBLICATION.json"):
        value = n.load(publication)
        if value.get("status") != "publication-verified-pdf-retained" or value.get(
            "run_dir"
        ) != str(run):
            continue
        fresh_path = publication.parent / "FRESH-WRITEBACK.json"
        note_path = root / "standalone-writeback-NOTE-result.json"
        if not fresh_path.exists() or not note_path.exists():
            continue
        fresh, note = n.load(fresh_path), n.load(note_path)
        matches = [v for v in fresh["children"] if v["key"] == value["note_key"]]
        n.require(note["note_key"] == value["note_key"] and len(matches) == 1)
        n.require(matches[0]["data"] == note["note"]["data"])
        readback = True
    revisions = list((run / "revisions").glob("*"))
    return {
        "request_intents": [a["intent"] for a in attempts],
        "attempts": attempts,
        "attempt_count": sum(a["effect"] != "not-started" for a in attempts),
        "attempt_count_kind": "durable-transport-intents-not-claimed-success",
        "reservations": reservations,
        "not_started_reservations": no_effect,
        "not_started_transport_count": len(no_effect),
        "definitive_response_count": sum(
            a["effect"].startswith("definitive") for a in attempts
        ),
        "unknown_effect_count": sum(a["effect"] == "unknown" for a in attempts),
        "revision_candidates_reserved": len(revisions),
        "revision_rounds_attempted": sum("correction" in a["intent"] for a in attempts),
        "corrected": any((run / "revisions").glob("*/scientific.json")),
        "responses": responses,
        "actual_usage": [r["usage"] for r in responses] or "UNKNOWN",
        "actual_cost": "UNKNOWN",
        "stage_observations": observations,
        "lane_observations": lane,
        "processed": completed,
        "published": any(
            n.load(p).get("status") == "written-verified"
            for p in note_records
            if p.name.endswith("result.json")
        ),
        "independently_verified": readback,
    }


def aggregate_outcomes(rows, observations):
    unknown = {
        k: v["unknown_effect_count"]
        for k, v in observations.items()
        if v.get("unknown_effect_count", 0)
    }
    return {
        **cleanup_counts(rows),
        "unresolved_items": sum(not publication_success(r["status"]) for r in rows),
        "unknown_provider_items": len(unknown),
        "unknown_provider_effects": sum(unknown.values()),
        "processed_items": sum(v["processed"] for v in observations.values()),
        "published_items": sum(v["published"] for v in observations.values()),
        "independently_verified_items": sum(
            v["independently_verified"] for v in observations.values()
        ),
        "actual_usage": {k: v["actual_usage"] for k, v in observations.items()},
        "actual_cost": "UNKNOWN",
    }


def exception_locations(error):
    """Only safe class/basename/line/function, including suppressed contexts.

    Never exception messages, absolute paths, URLs, locals, arguments or repr.
    """
    from pathlib import PurePath
    import re

    result, seen = [], set()
    current = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        name = type(current).__name__
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            name = "Exception"
        frames = []
        tb = current.__traceback__
        while tb is not None:
            code = tb.tb_frame.f_code
            filename = PurePath(code.co_filename).name
            if not re.fullmatch(r"[A-Za-z0-9_.-]+[.]py", filename):
                filename = "<native>"
            function = code.co_name
            if not re.fullmatch(r"[A-Za-z0-9_<>]+", function):
                function = "<native>"
            frames.append(
                {"file": filename, "line": tb.tb_lineno, "function": function}
            )
            tb = tb.tb_next
        result.append({"exception_class": name, "locations": frames})
        # Native settlement attaches only already-sanitized class/locations.
        # Revalidate metadata here: never serialize arbitrary exception data.
        for extra in getattr(current, "_millefeuille_settlement_locations", ()):
            if not isinstance(extra, dict):
                continue
            kind = extra.get("exception_class")
            locations = extra.get("locations")
            if not isinstance(kind, str) or not re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]*", kind
            ):
                continue
            if not isinstance(locations, list):
                continue
            clean = []
            for frame in locations:
                if not isinstance(frame, dict):
                    continue
                file, line, function = (
                    frame.get("file"),
                    frame.get("line"),
                    frame.get("function"),
                )
                if (
                    isinstance(file, str)
                    and (
                        file == "<native>"
                        or re.fullmatch(r"[A-Za-z0-9_.-]+[.]py", file)
                    )
                    and type(line) is int
                    and line > 0
                    and isinstance(function, str)
                    and re.fullmatch(r"[A-Za-z0-9_<>]+", function)
                ):
                    clean.append({"file": file, "line": line, "function": function})
            result.append({"exception_class": kind, "locations": clean})
        cause = current.__cause__
        current = cause if cause is not None else current.__context__
    return result


def native_paper(reference, *, store=None):
    """Report the actual typed native chain, never old clean-final witnesses."""
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.parallel_native_stages import verify_native_readback
    from millefeuille.domain.pipeline_receipts import admission_records
    from millefeuille.domain.postrun_reuse import _ref

    value = j.verify(reference)
    bound = j.verify_binding(value["binding"])
    result = paper(n.safe_path(bound["run_dir"]), store=store)
    native_root = Path(bound["root"])
    paper_root = Path(bound["run_dir"]).parent.parent
    prefix = str(native_root.relative_to(paper_root)) + "/"
    # Generic old reporter cannot parse epoch decision/provider protocol. Replace
    # only its own native-stage entries after exact typed chain authentication.
    attempts = [a for a in result["attempts"] if not a["intent"].startswith(prefix)]
    responses = [r for r in result["responses"] if not r["path"].startswith(prefix)]
    for path in sorted(native_root.rglob("*-request.json")):
        _retained_root = path.parent
        name = path.name
        response_path = path.with_name(name.replace("-request.json", "-response.json"))
        finished = path.with_name(name.replace("-request.json", "-finished.json"))
        effect, usage, response_ref = "unknown", "UNKNOWN", None
        if finished.exists():
            f = n.load(finished)
            n.require(f["response"] == _ref(response_path))
            n.require(
                n.load(f["intent"]["path"])["request_sha256"]
                == n.sha(n.read_bytes(path))
            )
            # c._epoch_verify_proposal/real predecessor verification above has
            # already authenticated the exact Decision/category output protocol.
            effect, response_ref = (
                "definitive-response",
                str(response_path.relative_to(paper_root)),
            )
        elif response_path.exists():
            usage = _response(path, response_path)
            effect, response_ref = (
                "definitive-response",
                str(response_path.relative_to(paper_root)),
            )
        attempts.append(
            {
                "intent": str(path.relative_to(paper_root)),
                "kind": "model",
                "effect": effect,
                "response": response_ref,
                "admission": admission_records(path),
            }
        )
        if response_ref is not None:
            responses.append({"path": response_ref, "usage": usage})
    published = value["stage"] in {"retain", "readback"} and value["next_stage"] is None
    if published:
        readback = (
            value if value["stage"] == "readback" else j.verify(value["predecessor"])
        )
        verify_native_readback(
            readback["evidence"]["publication"], readback["evidence"]["readback"]
        )
        _retained_p = j.checked(readback["evidence"]["publication"])
        directory = Path(readback["evidence"]["publication"]["path"]).parent
        for filename, kind in [
            ("standalone-writeback-NOTE.json", "note"),
            ("tag-intent.json", "taxonomy-tag"),
        ]:
            path = directory / filename
            n.require(path.exists())
            # ExactItemWriter and typed independent readback establish the
            # definitive effect/no-op; no nonexistent legacy note root is used.
            attempts.append(
                {
                    "intent": str(path.relative_to(paper_root)),
                    "kind": kind,
                    "effect": "definitive-publication",
                    "response": str(
                        Path(readback["evidence"]["publication"]["path"]).relative_to(
                            paper_root
                        )
                    ),
                    "admission": admission_records(path),
                }
            )
    result.update(
        attempts=attempts,
        request_intents=[a["intent"] for a in attempts],
        responses=responses,
        actual_usage=[r["usage"] for r in responses] or "UNKNOWN",
        attempt_count=sum(a["effect"] != "not-started" for a in attempts),
        definitive_response_count=sum(
            a["effect"].startswith("definitive") for a in attempts
        ),
        unknown_effect_count=sum(a["effect"] == "unknown" for a in attempts),
        processed=True,
        published=published,
        independently_verified=published,
        native_stage_receipt=reference,
        legacy_final_chain_claimed=False,
        actual_cost="UNKNOWN",
    )
    return result
