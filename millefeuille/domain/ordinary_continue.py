"""Native continuation at two exact preserved checkpoints.

The original diagnosed import failure remains a separate NOT_STARTED case.
A reserved-download continuation instead requires the real native three-file
checkpoint, complete immutable bindings and factual current census. Raw PDF GET
is not asserted unstarted and may repeat; no paid/provider stage is resumed.
"""

import io
import os
from pathlib import Path
import stat
import zipfile

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.ordinary_retained import pin, ref
from millefeuille.domain.pipeline_guards import check_pause, marker_identity
from millefeuille.domain.postrun_reuse import _ref as state_ref

# Diagnostic fingerprints of the actual old import bug, NOT requirements on
# today's installed application. Historical wheel + frozen files remain proof
# after a normal application upgrade. Never execute that old code here.
FAILED_FILES = dict(
    zip(
        (
            "millefeuille/domain/paper_intake.py",
            "millefeuille/domain/clean_final.py",
            "millefeuille/cli/standalone.py",
            "millefeuille/cli/deferred_batch.py",
            "millefeuille/clients/subscription_adapter.py",
            "millefeuille/clients/direct_generation.py",
        ),
        (
            "c5c1f61e64b0383c142a2a3c76f0df8c4dc7210a56ad0e66e56d661adf6b38c7",
            "7e117ab17d5e0ed22558e4e6d1bcfc13747e6718607eed2b0480a0a5c6aaea94",
            "30b3b185ba74ff8215ce2da796b5e2a1815bd21e25334b181a5960db3389ab4c",
            "69f50d0bba4dad7f394e33f6d76b1b105b5bcfc69d3951947a412b67c97010df",
            "24fc865234019f4b3db9c2763ce7e84a5cf98f19288cfff8f1c2ac46459b3e0c",
            "d5423a76296240ab933dba51083391a328b45d6d2f4b9cd8b909ea25a1e838e1",
        ),
        strict=True,
    )
)
FAILED_WHEEL = "2f8e00e4d75e6674dd8833c3a15c51cbecb6d6cf652b1266310cbac07dd41115"


def read_reference(reference):
    path = n.safe_path(reference["path"])
    raw = n.read_bytes(path)
    n.require(n.sha(raw) == reference["sha256"])
    if "bytes" in reference:
        n.require(len(raw) == reference["bytes"])
    return raw


def json_reference(reference):
    read_reference(reference)
    value = n.load(reference["path"])
    read_reference(reference)
    return value


def _native_entries(path):
    """Read one stable native directory without changing its access time."""
    from millefeuille.domain.ordinary_retained import attributes

    path = n.safe_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME)
    try:
        before = os.fstat(fd)
        n.require(stat.S_ISDIR(before.st_mode))
        with os.scandir(fd) as entries:
            records = [
                (entry.name, entry.stat(follow_symlinks=False)) for entry in entries
            ]
        n.require(
            attributes(before) == attributes(os.fstat(fd)) == attributes(path.lstat())
        )
        n.require(
            before.st_atime_ns == os.fstat(fd).st_atime_ns == path.lstat().st_atime_ns
        )
        return sorted(records)
    finally:
        os.close(fd)


def _census_directories(root):
    root = n.safe_path(root)
    pending, result = [root], set()
    while pending:
        directory = pending.pop()
        for name, status in _native_entries(directory):
            path = directory / name
            if stat.S_ISDIR(status.st_mode):
                result.add(str(path.relative_to(root)))
                pending.append(path)
            else:
                n.require(stat.S_ISREG(status.st_mode))
    return result


def census(root):
    """Exact regular-file census, no links, no directory/file atime changes."""
    root = n.safe_path(root)
    records, pending = [], [root]
    while pending:
        directory = pending.pop()
        for name, status in _native_entries(directory):
            path = directory / name
            if stat.S_ISDIR(status.st_mode):
                pending.append(path)
            else:
                n.require(stat.S_ISREG(status.st_mode))
                observed = ref(path)
                records.append(
                    {
                        "path": str(path.relative_to(root)),
                        "bytes": int(observed["custody"]["size"]),
                        "sha256": observed["sha256"],
                    }
                )
    return sorted(records, key=lambda row: row["path"])


def no_papers(roots, library, keys):
    for root in roots:
        for key in keys:
            paper = Path(root) / ("user-" + library + "-" + key)
            n.require(not os.path.lexists(paper))


def exact_census(root, original, *, final_tail=None):
    n.require(census(root) == sorted(original, key=lambda row: row["path"]))
    expected_dirs = set()
    for row in original:
        relative = Path(row["path"])
        n.require(not relative.is_absolute() and ".." not in relative.parts)
        expected_dirs.update(
            str(parent) for parent in relative.parents if str(parent) != "."
        )
    actual_dirs = _census_directories(root)
    if final_tail is not None:
        n.require(n.safe_path(root) == n.safe_path(final_tail["root"]))
        n.require(original == final_tail["census"])
        records = _final_tail_empty_directories(final_tail)
        allowed = {
            str(Path(record["path"]).relative_to(root)) for record in records.values()
        }
        n.require(
            len(allowed) == len(records) and not allowed.intersection(expected_dirs)
        )
        expected_dirs.update(allowed)
    n.require(actual_dirs == expected_dirs)


def failed_boundary(evidence):
    failure = evidence["import_failure"]
    n.require(failure["module"] == "millefeuille.clients.subscription_adapter")
    n.require(failure["exception_class"] == "ImportError")
    n.require(
        failure["missing_import"] == "millefeuille.clients.direct_generation.MAX_IO"
    )
    n.require(failure["observed_process_exit"] is True)
    source = evidence["failed_source"]
    wheel = source["installed_wheel"]
    n.require(wheel["sha256"] == FAILED_WHEEL)
    files = source["files"]
    n.require(len(files) == len(FAILED_FILES))
    n.require({row["relative_path"] for row in files} == set(FAILED_FILES))
    with zipfile.ZipFile(io.BytesIO(read_reference(wheel))) as archive:
        for row in files:
            name = row["relative_path"]
            frozen = row["frozen"]
            n.require(Path(frozen["path"]) == Path(source["root"]) / name)
            n.require(frozen["sha256"] == FAILED_FILES[name])
            n.require(row["installed"]["sha256"] == frozen["sha256"])
            raw = read_reference(frozen)
            n.require(archive.read(name) == raw)
    # Exact old bytes above establish the unconditional import before discovery,
    # download or provider stages. Exception class/counters/absence alone do not.


def reconcile(args, library, roots, *, root_owner_fd=None):
    """Read only, while caller owns the actual nonblocking native root lock."""
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    report_ref = state_ref(args.pre_effect_reconciliation)
    report = json_reference(report_ref)
    if any(
        getattr(args, name, None) is not None
        for name in ("resume_pre_handoff_denial", "resume_pre_handoff_denial_sha256")
    ):
        n.require(
            type(report.get("terminal_recovery")) is dict
            and report["terminal_recovery"].get("schema")
            == "millefeuille-native-stopped-terminal-plan/v1"
        )
    if (report.get("metadata_only_recovery") or {}).get(
        "schema"
    ) == "millefeuille-native-nested-first-binding-recovery/v1":
        from millefeuille.domain.ordinary_nested_binding_resume import (
            reconcile as nested_reconcile,
        )

        return nested_reconcile(
            report, args, library, roots, report_ref, root_owner_fd=root_owner_fd
        )
    if (
        report.get("metadata_only_recovery", {}).get("schema")
        == "millefeuille-native-stopped-six-seed-recovery/v1"
    ):
        from millefeuille.domain import ordinary_seeded_prefix_resume as seeded

        return seeded.reconcile(
            report, args, library, roots, report_ref, root_owner_fd=root_owner_fd
        )
    if (
        report.get("metadata_only_recovery", {}).get("schema")
        == "millefeuille-native-post-first-binding-recovery/v1"
    ):
        from millefeuille.domain import ordinary_post_binding_resume as post_binding

        return post_binding.reconcile(
            report, args, library, roots, report_ref, root_owner_fd=root_owner_fd
        )
    if (
        report.get("terminal_recovery", {}).get("schema")
        == "millefeuille-native-stopped-terminal-plan/v1"
    ):
        from millefeuille.domain.ordinary_stopped_terminal import (
            reconcile as terminal_reconcile,
        )

        return terminal_reconcile(args, library, roots, root_owner_fd=root_owner_fd)
    if report.get("state") == "MIXED_WAVE_SAME_INTENT":
        from millefeuille.domain.ordinary_mixed_resume import (
            reconcile as mixed_reconcile,
        )

        return mixed_reconcile(args, library, roots, report_ref, report)
    if report.get("state") == FINAL_TAIL_STATE:
        return _reconcile_final_tail(args, library, roots, report_ref, report)
    if report.get("state") == "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED":
        from millefeuille.domain.ordinary_ocr_continue import reconcile as reconcile_ocr

        return reconcile_ocr(args, library, roots, report, report_ref)
    if report.get("state") == "RESERVED_NO_PROVIDER_ARTIFACTS_OBSERVED":
        return _reconcile_reserved(args, library, roots, report, report_ref)
    invocation = n.safe_path(args.continue_invocation)
    root = n.safe_path(args.output_dir)
    n.require(invocation.parent == root / "ordinary-invocations")
    report_ref = state_ref(args.pre_effect_reconciliation)
    report = json_reference(report_ref)
    n.require(report["classification"] == "PROVABLY_UNSTARTED")
    n.require(report["originalMarkersAltered"] is False)
    n.require(report["newRunOrReplay"] is False)
    evidence = report["evidence"]
    n.require(Path(evidence["invocation"]) == invocation)
    n.require(Path(evidence["output_root"]) == root)
    for name in ("intent", "selection", "result"):
        n.require(Path(evidence[name]["path"]) == invocation / (name + ".json"))
    intent = json_reference(evidence["intent"])
    snapshot = json_reference(evidence["selection"])
    result = json_reference(evidence["result"])
    intent_ref = state_ref(invocation / "intent.json")
    selection_ref = state_ref(invocation / "selection.json")
    n.require(intent["selection"] == selection_ref)
    n.require(result["intent"] == intent_ref)
    n.require(result["selection"] == selection_ref)
    config = operator_config(args, library)
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["library_id"] == library)
    n.require(intent["roots"] == list(roots))
    original_guard = n.load(invocation / "retained-guard.json")
    n.require({k: original_guard["config"][k] for k in config} == config)
    n.require(original_guard["config"]["invocation_intent"] == intent_ref)
    n.require(original_guard["config"]["selection_ref"] == selection_ref)
    n.require(intent["max_items"] == args.max_items)
    n.require(intent["batch_size"] == args.batch_size)
    n.require(intent["concurrency"] == args.concurrency)
    keys = intent["keys"]
    n.require(len(keys) == 2 and len(set(keys)) == 2)
    n.require(sorted(report["keys"]) == sorted(keys))
    n.require([row["item_key"] for row in snapshot["candidates"]] == keys)
    bounds = selection_bounds(args, library, snapshot["retained_scope"])
    _validate_frozen_selection(snapshot, **bounds)
    rows = snapshot["candidates"]
    expected_errors = []
    original_holds = []
    original_fences = {}
    for row in rows:
        key = row["item_key"]
        actor = n.load(invocation / "events" / (key + "-start.json"))
        ended = n.load(invocation / "events" / (key + "-end.json"))
        n.require(actor["item_key"] == key and actor["library_id"] == library)
        n.require(actor["intent"] == intent_ref and actor["selection"] == selection_ref)
        n.require(ended["started"] == actor["monotonic"])
        n.require(ended["ended"] >= ended["started"])
        held_path = root / ("HELD-" + key + ".json")
        held = n.load(held_path)
        n.require(held["item_key"] == key and held["outcome"] == "UNKNOWN")
        n.require(held["status"] == "held-do-not-replay")
        n.require(next(r for r in result["items"] if r["item_key"] == key) == held)
        expected_errors.append(held["exception_class"])
        original_holds.append(ref(held_path))
        fence = (
            Path(config["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (library + "-" + key + ".json")
        )
        owner = n.load(fence)
        n.require(owner["authority_sha256"] == intent_ref["sha256"])
        n.require(owner["output_dir"] == str(root))
        original_fences[key] = state_ref(fence)
    n.require(sorted(expected_errors) == ["ImportError", "WritebackError"])
    n.require(
        result["status"] == "stopped-with-unresolved"
        and len(result["items"]) == len(keys)
    )
    original = json_reference(evidence["original_output_census"])
    exact_census(root, original)
    # Every file must be one of the native pre-effect artifacts, not merely a
    # fabricated census omitting provider/download/paper journals.
    prefix = str(invocation.relative_to(root)) + "/"
    expected = {"parallel-stage-owner.lock", "PIPELINE-POLICY.json", "PAUSE"}
    expected.update("HELD-" + key + ".json" for key in keys)
    expected.update(
        prefix + name
        for name in (
            "intent.json",
            "selection.json",
            "result.json",
            "retained-guard.json",
        )
    )
    expected.update(
        prefix + "events/" + key + "-" + end + ".json"
        for key in keys
        for end in ("start", "end")
    )
    n.require({row["path"] for row in original} == expected)
    no_papers(roots, library, keys)
    failed_boundary(evidence)
    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    pause = marker_identity(root / "PAUSE")
    return {
        "invocation": invocation,
        "root": root,
        "intent": intent,
        "intent_ref": intent_ref,
        "selection_ref": selection_ref,
        "snapshot": snapshot,
        "bounds": bounds,
        "report_ref": report_ref,
        "census": original,
        "holds": original_holds,
        "pause": pause,
        "config": config,
        "fences": original_fences,
    }


def current_scope(context, current):
    """All prior DENY stays; only this invocation's own unstarted custody adds."""
    if context.get("checkpoint") == "MIXED_WAVE_SAME_INTENT":
        from millefeuille.domain.ordinary_mixed_resume import (
            current_scope as mixed_scope,
        )

        return mixed_scope(context, current)
    if context.get("checkpoint") == FINAL_TAIL_STATE:
        _check_final_tail(context)
        _final_tail_scope(context, current)
        n.require(current == context["retained_scope"])
        return
    if "downloads" in context:
        return reserved_scope(context, current)
    before = context["snapshot"]["retained_scope"]
    keys = set(context["intent"]["keys"])
    n.require(before["alias_eligibility_complete"] is True)
    for name in (
        "roots",
        "taxonomy_store",
        "taxonomy_stores",
        "excluded_keys",
        "pdf_identities",
        "paper_directories",
        "historical_retention",
        "unknown_attempts",
    ):
        n.require(current[name] == before[name])
    n.require(set(current["blocked_keys"]) == set(before["blocked_keys"]) | keys)
    n.require(not (set(before["blocked_keys"]) & keys))
    extra = [
        {"item_key": key, "reason": "retained-custody-reference-without-paper"}
        for key in keys
    ]

    def order(items):
        return sorted(n.canonical(item) for item in items)

    n.require(
        order(current["unresolved_holds"]) == order(before["unresolved_holds"] + extra)
    )
    # Pin the original witnesses. Only own root/store ownership directory entries
    # changed by the original native admission; no other past artifact may drift.
    config = context["config"]
    mutable = {
        str(context["root"]),
        config["taxonomy_store"],
        str(Path(config["taxonomy_store"]) / "paper-lifecycle-ownership"),
    }
    observed = {(r["path"], r["kind"]): r for r in current["records"]}
    for record in before["records"]:
        now = observed[(record["path"], record["kind"])]
        if record["kind"] == "directory" and record["path"] in mutable:
            for field in ("dev", "ino", "mode", "uid", "gid"):
                n.require(now["custody"][field] == record["custody"][field])
        else:
            n.require(now == record)


def begin(context, child, deadline, fences, *, baseline_lease=None):
    """Append reconciliation and a same-intent handoff; archive only OWN stop.

    Archival preserves the old marker itself rather than ignoring PAUSE: a new
    PAUSE at the canonical root path immediately blocks normal workers again.
    """
    root = context["root"]
    mixed = context.get("checkpoint") == "MIXED_WAVE_SAME_INTENT"
    final_tail = context.get("checkpoint") == FINAL_TAIL_STATE
    if mixed:
        n.require(census(root) == context["census"])
        n.require(
            _census_directories(root)
            == {
                str(Path(path).relative_to(root))
                for path in context["mixed_plan"]["output_directories"]
                if Path(path) != root
            }
        )
        for record in context["mixed_plan"]["output_directories"].values():
            pin(record)
    else:
        exact_census(
            root, context["census"], final_tail=context if final_tail else None
        )
    for held in context["holds"]:
        pin(held)
    n.require(marker_identity(root / "PAUSE") == context["pause"])
    if final_tail:
        _check_final_tail(context)
        for value in context["downloads"].values():
            for record in (*value["files"].values(), *value["directories"].values()):
                pin(record)
    elif mixed:
        from millefeuille.domain.deferred_final import source_pins

        n.require(source_pins() == context["mixed_plan"]["execution_source_pins"])
        for value in context["downloads"].values():
            for record in (*value["files"].values(), *value["directories"].values()):
                pin(record)
    else:
        for value in context.get("downloads", {}).values():
            check_download(value)
    for record in context.get("history", ()):
        pin(record)
    record_name = context.get("record_name", "not-started.json")
    ocr_complete = context.get("checkpoint") == "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED"
    terminal_observation = context.get("_native_terminal_observation")
    if terminal_observation is not None:
        from millefeuille.domain.ordinary_stopped_terminal import (
            materialize,
            revalidate,
        )

        revalidate(terminal_observation)
    child.mkdir(mode=0o700, parents=True, exist_ok=False)
    if terminal_observation is not None:
        closure = materialize(terminal_observation, child)
        context["mixed_plan"]["terminal_recovery"]["closure"] = closure
    if mixed:
        from millefeuille.domain.ordinary_mixed_resume import establish_baseline

        baseline_receipt = establish_baseline(context, child, baseline_lease)
        if baseline_receipt is not None:
            context["baseline_receipt"] = baseline_receipt
    n.save_new(
        child / record_name,
        {
            "schema": (
                "millefeuille-native-mixed-wave-continuation/v1"
                if mixed
                else "millefeuille-native-final-tail-continuation/v1"
                if final_tail
                else "millefeuille-native-ocr-continuation/v1"
                if ocr_complete
                else "millefeuille-native-download-continuation/v1"
                if "downloads" in context
                else "millefeuille-native-not-started/v1"
            ),
            **(
                {
                    "mixed_plan": context["mixed_plan"],
                    "execution_source_pins": context["mixed_plan"][
                        "execution_source_pins"
                    ],
                    "final_checkpoint": context["final_checkpoint"],
                    "passive_items": context.get("passive_items", {}),
                }
                if mixed
                else {}
            ),
            "outcome": (
                "MIXED_WAVE_SAME_INTENT"
                if mixed
                else FINAL_TAIL_STATE
                if final_tail
                else "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED"
                if ocr_complete
                else "RESERVED_NO_PROVIDER_ARTIFACTS_OBSERVED"
                if "downloads" in context
                else "NOT_STARTED"
            ),
            "intent": context["intent_ref"],
            "selection": context["selection_ref"],
            "diagnosis": context["report_ref"],
            "original_holds": context["holds"],
            "original_pause": context["pause"],
            "original_census": context["census"],
            "download_checkpoint": None
            if ocr_complete or final_tail or mixed
            else context.get("downloads"),
            **(
                {
                    "final_checkpoint": context["final_checkpoint"],
                    "native_empty_directories": context["native_empty_directories"],
                    **(
                        {"native_final_failure": context["native_final_failure"]}
                        if "native_final_failure" in context
                        else {}
                    ),
                    "taxonomy_noop_cas": context["taxonomy_noop_cas"],
                    "execution_source_pins": json_reference(context["report_ref"])[
                        "execution_source_pins"
                    ],
                }
                if final_tail
                else {}
            ),
            "ocr_checkpoint": context.get("downloads") if ocr_complete else None,
            "previous_attempt": context.get("previous_attempt"),
            "raw_pdf_get": "sealed science preserved; only untouched items may start"
            if mixed
            else "preserved; download/OCR/science must not repeat"
            if final_tail
            else "verified existing manifest/source/02; must not repeat"
            if ocr_complete
            else "not asserted; read may repeat"
            if "downloads" in context
            else None,
            "basis": (
                "canonical completed reuse and immutable terminal denials; "
                "only original untouched items may start; UNKNOWN is not adjudicated"
                if mixed
                else (
                    "verified completed science; completed Decision reused; "
                    "exact no-review boundary"
                )
                if final_tail
                else (
                    "authenticated paid OCR + exact native summary "
                    "pre-dispatch boundary"
                )
                if ocr_complete
                else "exact native reservation checkpoint before persisted PDF/OCR; "
                "GET not asserted"
                if "downloads" in context
                else "exact native failed-source boundary plus reconciled "
                "journals/namespaces"
            ),
        },
    )
    for value in context.get("downloads", {}).values():
        value["active_continuation"] = str(child)
    n.save_new(
        child / "handoff-intent.json",
        {
            "same_invocation": context["intent_ref"],
            "fences": fences,
            "prior_workers_drained": True,
            "credential_expires_at": deadline,
            "archive_pause_to": str(child / "original-PAUSE"),
        },
    )
    n.require(marker_identity(root / "PAUSE") == context["pause"])
    os.rename(root / "PAUSE", child / "original-PAUSE")
    for directory in (root, child):
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    archived_stat = (child / "original-PAUSE").stat(follow_symlinks=False)
    original = context["pause"]
    n.require(
        (
            archived_stat.st_dev,
            archived_stat.st_ino,
            archived_stat.st_size,
            stat.S_IMODE(archived_stat.st_mode),
            archived_stat.st_mtime_ns,
        )
        == (
            original["device"],
            original["inode"],
            original["size"],
            original["mode"],
            original["mtime_ns"],
        )
    )
    check_pause(root / "PAUSE")
    archived = ref(child / "original-PAUSE")
    n.save_new(
        child / "handoff-completed.json",
        {
            "same_invocation": context["intent_ref"],
            "fences": fences,
            "archived_pause": archived,
            (
                "final_tail"
                if final_tail
                else "ocr_continuation"
                if ocr_complete
                else (
                    "download_continuation" if "downloads" in context else "not_started"
                )
            ): state_ref(child / record_name),
        },
    )
    # No original intent/selection/result/HELD is overwritten or unlinked.
    return archived


def check_download(value):
    """Positive native reservation checkpoint, exactly BEFORE persisted PDF/OCR.

    This does NOT assert whether a raw PDF GET happened. It may be repeated.
    Any verified download/PDF/manifest/OCR/provider/science/mutation artifact or
    second run makes this checkpoint ineligible, without inspecting counters.
    """
    if value.get("checkpoint") == "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED":
        from millefeuille.domain.ordinary_ocr_continue import check_checkpoint

        return check_checkpoint(value)
    paper, run = Path(value["paper"]), Path(value["run"])
    n.require(run == paper / "runs" / value["run_id"])
    expected = {
        "reservation.json",
        "runs/" + value["run_id"] + "/00-selected.json",
        "runs/" + value["run_id"] + "/01-download-started.json",
    }
    n.require({row["path"] for row in value["census"]} == expected)
    exact_census(paper, value["census"])
    for record in value["files"].values():
        pin(record)
    for record in value["directories"].values():
        pin(record)
    n.require(n.load(paper / "reservation.json") == value["binding"])
    n.require(n.load(run / "01-download-started.json") == value["binding"])


def compare_selected(observed, frozen, *, tag, library):
    if (
        observed.get("selection_mode") == "explicit-scope"
        or frozen.get("selection_mode") == "explicit-scope"
    ):
        n.require(
            tag is None
            and observed.get("selection_mode")
            == frozen.get("selection_mode")
            == "explicit-scope"
        )
        from millefeuille.domain.paper_intake import compare_explicit_selected

        return compare_explicit_selected(observed, frozen, library=library)
    from millefeuille.domain.tag_selection import children_records, ordinary_bindings

    n.require(
        ordinary_bindings(observed, tag=tag, library_id=library)
        == ordinary_bindings(frozen, tag=tag, library_id=library)
    )
    for field in ("item", "attachment"):
        n.require(observed[field]["data"] == frozen[field]["data"])
    n.require(
        {row["key"]: row["data"] for row in children_records(observed)}
        == {row["key"]: row["data"] for row in children_records(frozen)}
    )


def _reconcile_reserved(args, library, roots, report, report_ref):
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.ordinary_retained import directory_ref
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    root = n.safe_path(args.output_dir)
    previous = n.safe_path(args.continue_invocation)
    n.require(Path(report["continuation"]) == previous)
    intent = json_reference(report["intent"])
    snapshot = json_reference(report["selection"])
    original = Path(report["intent"]["path"]).parent
    n.require(original.parent == root / "ordinary-invocations")
    n.require(previous.parent == original / "continuations")
    n.require(Path(report["intent"]["path"]) == original / "intent.json")
    n.require(Path(report["selection"]["path"]) == original / "selection.json")
    intent_ref, selection_ref = (
        state_ref(original / "intent.json"),
        state_ref(original / "selection.json"),
    )
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["selection"] == selection_ref and intent["roots"] == list(roots))
    config = operator_config(args, library)
    guard = n.load(previous / "retained-guard.json")
    n.require({key: guard["config"][key] for key in config} == config)
    n.require(guard["config"]["invocation_intent"] == intent_ref)
    n.require(guard["config"]["selection_ref"] == selection_ref)
    n.require(intent["library_id"] == library and intent["output_dir"] == str(root))
    for field in ("max_items", "batch_size", "concurrency"):
        n.require(intent[field] == getattr(args, field))
    bounds = selection_bounds(args, library, snapshot["retained_scope"])
    _validate_frozen_selection(snapshot, **bounds)
    rows, keys = snapshot["candidates"], intent["keys"]
    n.require([row["item_key"] for row in rows] == keys)
    n.require(len(set(keys)) == len(keys))
    n.require(Path(report["continuation_result"]["path"]) == previous / "result.json")
    result = json_reference(report["continuation_result"])
    n.require(result["intent"] == intent_ref and result["selection"] == selection_ref)
    n.require(result["status"] == "stopped-with-unresolved")
    n.require(sorted(row["item_key"] for row in result["items"]) == sorted(keys))
    checkpoint = (
        "download_continuation"
        if "download_continuation" in report["original_handoff"]
        else "not_started"
    )
    checkpoint_file = (
        "download-continuation.json"
        if checkpoint == "download_continuation"
        else "not-started.json"
    )
    n.require(
        not (
            {"download_continuation", "not_started"} <= set(report["original_handoff"])
        )
    )
    for field, filename in (
        (checkpoint, checkpoint_file),
        ("intent", "handoff-intent.json"),
        ("completed", "handoff-completed.json"),
    ):
        reference = report["original_handoff"][field]
        n.require(Path(reference["path"]) == previous / filename)
        value = json_reference(reference)
        if field == checkpoint:
            n.require(
                value["intent"] == intent_ref and value["selection"] == selection_ref
            )
        else:
            n.require(value["same_invocation"] == intent_ref)
    completed = n.load(previous / "handoff-completed.json")
    n.require(completed[checkpoint] == state_ref(previous / checkpoint_file))
    pin(completed["archived_pause"])
    downloads, holds, fences = {}, [], {}
    n.require(sorted(p["item_key"] for p in report["papers"]) == sorted(keys))
    for row in rows:
        key, selected = row["item_key"], row["selected"]
        observation = next(p for p in report["papers"] if p["item_key"] == key)
        paper = root / ("user-" + library + "-" + key)
        run_id = observation["run_id"]
        n.require(len(run_id) == 32 and all(c in "0123456789abcdef" for c in run_id))
        run = paper / "runs" / run_id
        n.require(
            Path(observation["paper_dir"]) == paper
            and Path(observation["run_dir"]) == run
        )
        binding = {
            "run_id": run_id,
            "library_type": "user",
            "library_id": library,
            "item_key": key,
            "item_version": selected["item"]["version"],
            "attachment_key": selected["attachment"]["key"],
            "attachment_version": selected["attachment"]["version"],
            "tag": config["tag"],
            "max_items": 1,
            "zotero_writeback": "none",
        }
        n.require(
            {record["path"] for record in observation["census"]}
            == {
                "reservation.json",
                "runs/" + run_id + "/00-selected.json",
                "runs/" + run_id + "/01-download-started.json",
            }
        )
        files = {
            str(paper / record["path"]): ref(paper / record["path"])
            for record in observation["census"]
        }
        value = {
            "paper": str(paper),
            "run": str(run),
            "run_id": run_id,
            "binding": binding,
            "census": observation["census"],
            "files": files,
            "directories": {
                str(p): directory_ref(p) for p in (paper, paper / "runs", run)
            },
        }
        check_download(value)
        compare_selected(
            n.load(run / "00-selected.json"),
            selected,
            tag=config["tag"],
            library=library,
        )
        for field, suffix in (
            ("continuation_start", "-start.json"),
            ("continuation_end", "-end.json"),
        ):
            n.require(
                Path(observation[field]["path"]) == previous / "events" / (key + suffix)
            )
        actor, ended = (
            json_reference(observation["continuation_start"]),
            json_reference(observation["continuation_end"]),
        )
        n.require(actor["item_key"] == key and actor["library_id"] == library)
        n.require(actor["intent"] == intent_ref and actor["selection"] == selection_ref)
        n.require(
            ended["started"] == actor["monotonic"]
            and ended["ended"] >= ended["started"]
        )
        value["previous_start"] = ref(previous / "events" / (key + "-start.json"))
        value["previous_end"] = ref(previous / "events" / (key + "-end.json"))
        held_ref = observation["continuation_held"]
        n.require(
            Path(held_ref["path"]) == previous / "held" / ("HELD-" + key + ".json")
        )
        held = json_reference(held_ref)
        n.require(held["item_key"] == key and held["outcome"] == "UNKNOWN")
        n.require(held["status"] == "held-do-not-replay")
        n.require(
            next(item for item in result["items"] if item["item_key"] == key) == held
        )
        original_held = n.load(root / ("HELD-" + key + ".json"))
        n.require(original_held["item_key"] == key)
        n.require(original_held["outcome"] == "UNKNOWN")
        n.require(original_held["status"] == "held-do-not-replay")
        holds.extend((ref(root / ("HELD-" + key + ".json")), ref(held_ref["path"])))
        fence = (
            Path(config["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (library + "-" + key + ".json")
        )
        owner = n.load(fence)
        n.require(
            owner["authority_sha256"] == intent_ref["sha256"]
            and owner["output_dir"] == str(root)
        )
        fences[key] = state_ref(fence)
        n.require(completed["fences"][key] == fences[key])
        downloads[key] = value
        for other_root in roots:
            if Path(other_root) != root:
                n.require(not os.path.lexists(Path(other_root) / paper.name))
    exact_census(root, report["output_census"])
    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    paper_paths = [Path(value["paper"]) for value in downloads.values()]
    history = [
        ref(root / record["path"])
        for record in report["output_census"]
        if record["path"] != "PAUSE"
        and not any((root / record["path"]).is_relative_to(p) for p in paper_paths)
    ]
    return {
        "invocation": original,
        "root": root,
        "intent": intent,
        "intent_ref": intent_ref,
        "selection_ref": selection_ref,
        "snapshot": snapshot,
        "bounds": bounds,
        "report_ref": report_ref,
        "census": report["output_census"],
        "holds": holds,
        "fences": fences,
        "pause": marker_identity(root / "PAUSE"),
        "config": config,
        "downloads": downloads,
        "history": history,
        "record_name": "download-continuation.json",
        "previous_attempt": str(previous),
    }


def reserved_scope(context, current):
    """Only the exact three-file own reservations differ from original DENY."""
    before, keys = context["snapshot"]["retained_scope"], set(context["intent"]["keys"])
    n.require(before["alias_eligibility_complete"] is True)
    for name in (
        "roots",
        "taxonomy_store",
        "taxonomy_stores",
        "excluded_keys",
        "historical_retention",
        "unknown_attempts",
    ):
        n.require(current[name] == before[name])
    papers = sorted(value["paper"] for value in context["downloads"].values())
    n.require(
        current["paper_directories"] == sorted(before["paper_directories"] + papers)
    )
    n.require(set(current["blocked_keys"]) == set(before["blocked_keys"]) | keys)
    n.require(not (keys & set(before["blocked_keys"])))
    expected_pdf = dict(before["pdf_identities"])
    expected_holds = list(before["unresolved_holds"])
    for key, value in context["downloads"].items():
        check_download(value)
        selected = n.load(Path(value["run"]) / "00-selected.json")
        from millefeuille.domain.tag_selection import ordinary_bindings

        binding = ordinary_bindings(
            selected,
            tag=value["binding"]["tag"],
            library_id=value["binding"]["library_id"],
        )
        alias = (
            binding["expected_pdf_md5"].lower()
            + ":"
            + str(binding["expected_pdf_size"])
        )
        n.require(alias not in expected_pdf)
        ocr_complete = value.get("checkpoint") == "OCR_COMPLETE_SUMMARY_NOT_DISPATCHED"
        expected_pdf[alias] = (
            value["manifest"]["source"]["sha256"] if ocr_complete else None
        )  # Exact source SHA only for authenticated completed OCR.
        reasons = (
            ()
            if ocr_complete
            else ("missing-or-malformed-manifest", "selected-source-pdf-unavailable")
        )
        expected_holds.extend(
            {"item_key": key, "path": value["paper"], "reason": reason}
            for reason in reasons
        )
    n.require(current["pdf_identities"] == expected_pdf)
    n.require(
        sorted(n.canonical(r) for r in current["unresolved_holds"])
        == sorted(n.canonical(r) for r in expected_holds)
    )
    config = context["config"]
    mutable = {
        str(context["root"]),
        config["taxonomy_store"],
        str(Path(config["taxonomy_store"]) / "paper-lifecycle-ownership"),
    }
    observed = {(r["path"], r["kind"]): r for r in current["records"]}
    for record in before["records"]:
        now = observed[(record["path"], record["kind"])]
        if record["kind"] == "directory" and record["path"] in mutable:
            for field in ("dev", "ino", "mode", "uid", "gid"):
                n.require(now["custody"][field] == record["custody"][field])
        else:
            n.require(now == record)


FINAL_TAIL_STATE = "SCIENCE_COMPLETE_FINAL_TAIL_NOT_DISPATCHED"


def _noop_pointer(report, guard, checkpoint, store):
    """Receipt-bound one-pointer custody succession, never a generic re-pin."""
    from millefeuille.domain.clean_final import directory, prepare, verify
    from millefeuille.domain.clean_taxonomy import current

    proof = report["taxonomy_noop_cas"]
    n.require(proof["schema"] == "millefeuille-native-noop-cas-custody/v1")
    old, new = proof["old_pointer"], proof["new_pointer"]
    pointer = Path(store) / "current.json"
    n.require(old["path"] == new["path"] == str(pointer))
    n.require(sum(record == old for record in guard["pins"]) == 1)
    n.require(ref(pointer) == new)
    # Only inode and its replacement timestamps may differ. Bytes, device,
    # owner, permissions, size and every other custody attribute remain exact.
    n.require(set(old) == set(new))
    n.require(
        {k: v for k, v in old.items() if k not in ("ino", "custody")}
        == {k: v for k, v in new.items() if k not in ("ino", "custody")}
    )
    n.require(set(old["custody"]) == set(new["custody"]))
    changed = {k for k in old["custody"] if old["custody"][k] != new["custody"][k]}
    n.require(changed == {"ino", "mtime_ns", "ctime_ns"})
    n.require(old["ino"] != new["ino"])
    n.require(checkpoint["mode"] == "classified-pre-review")
    run = Path(checkpoint["run_dir"])
    context = prepare(run, store)
    verify(context)
    root = directory(run)
    n.require(proof["transition"] == state_ref(root / "transition.json"))
    n.require(proof["installation"] == state_ref(root / "installation.json"))
    transition = json_reference(proof["transition"])
    n.require(json_reference(proof["installation"]) == transition)
    n.require(transition["binding_sha256"] == context["binding_sha256"])
    registry = current(store)
    n.require(
        transition["predecessor"]
        == transition["successor"]
        == registry["content_identity"]
    )
    n.require(
        n.load(pointer)
        == {
            "taxonomy_version": registry["taxonomy_version"],
            "content_identity": registry["content_identity"],
        }
    )
    n.require(
        n.load(Path(store) / (".adoption-" + context["binding_sha256"] + ".json"))
        == transition
    )
    n.require(n.sha(n.read_bytes(pointer)) == old["sha256"] == new["sha256"])
    return proof


def _empty_native_directory(path):
    """Read an exact native 0700 empty directory without changing its atime."""
    from millefeuille.domain.ordinary_retained import attributes, retained_directory

    path = n.safe_path(path)
    fd = os.open(
        path,
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME,
    )
    try:
        before = os.fstat(fd)
        n.require(stat.S_ISDIR(before.st_mode) and before.st_uid == os.getuid())
        n.require(stat.S_IMODE(before.st_mode) == 0o700)
        with os.scandir(fd) as entries:
            n.require(next(entries, None) is None)
        n.require(
            attributes(before) == attributes(os.fstat(fd)) == attributes(path.lstat())
        )
        return retained_directory(path, attributes(before), mutable=False)
    finally:
        os.close(fd)


def _pin_native_final_failure(failure):
    """Exact populated native journal, immutable alongside the old empty slots."""
    from millefeuille.domain.ordinary_retained import attributes, pin_directory

    directory = failure["directory"]
    held = n.safe_path(directory["path"])
    marker, result = failure["marker"], failure["result"]
    n.require(
        set(failure)
        == {
            "directory",
            "directory_atime_ns",
            "marker",
            "marker_atime_ns",
            "result",
        }
    )
    n.require(
        held.name == "held" and result["path"] == str(held.parent / "result.json")
    )
    pin_directory(directory)
    pin(marker)
    pin(result)
    value, completed = n.load(marker["path"]), n.load(result["path"])
    key = value["item_key"]
    n.require(isinstance(key, str) and n.KEY.fullmatch(key) is not None)
    n.require(marker["path"] == str(held / ("FINAL-HELD-" + key + ".json")))
    n.require(value["status"] == "held-do-not-replay" and value["outcome"] == "UNKNOWN")
    n.require(value["science_reused"] is True)
    n.require(completed["status"] == "stopped-with-unresolved")
    n.require([row for row in completed["items"] if row["item_key"] == key] == [value])
    n.require(stat.S_IMODE(int(marker["custody"]["mode"])) == 0o600)
    fd = os.open(held, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME)
    try:
        before = os.fstat(fd)
        n.require(stat.S_ISDIR(before.st_mode) and before.st_uid == os.getuid())
        n.require(stat.S_IMODE(before.st_mode) == 0o700)
        with os.scandir(fd) as entries:
            n.require(
                sorted(entry.name for entry in entries) == [Path(marker["path"]).name]
            )
        n.require(attributes(before) == directory["immutable_custody"])
        n.require(
            attributes(before) == attributes(os.fstat(fd)) == attributes(held.lstat())
        )
        n.require(str(before.st_atime_ns) == failure["directory_atime_ns"])
        n.require(
            os.fstat(fd).st_atime_ns == held.lstat().st_atime_ns == before.st_atime_ns
        )
        n.require(
            str(Path(marker["path"]).lstat().st_atime_ns) == failure["marker_atime_ns"]
        )
        pin(marker)
        pin(result)
        pin_directory(directory)
    finally:
        os.close(fd)


def _native_final_failure(context):
    """Derive latest failure from the qualified native guard/result, not diagnostics."""
    from millefeuille.domain.ordinary_retained import attributes, retained_directory

    report = json_reference(context["report_ref"])
    previous = n.safe_path(context["previous_attempt"])
    n.require(report["retained_guard"] == state_ref(previous / "retained-guard.json"))
    guard = json_reference(report["retained_guard"])
    held = previous / "held"
    n.require(guard["config"]["held_output_dir"] == str(held))
    n.require(report["result"] == state_ref(previous / "result.json"))
    completed = json_reference(report["result"])
    n.require(completed["intent"] == context["intent_ref"])
    n.require(completed["selection"] == context["selection_ref"])
    candidates = [
        k for k, c in context["final_checkpoint"].items() if c.get("prior_execution")
    ]
    n.require(len(candidates) <= 1)
    key = candidates[0] if candidates else min(context["intent"]["keys"])
    checkpoint = context["final_checkpoint"][key]
    n.require(
        bool(candidates)
        or checkpoint["mode"]
        in (
            "publication-complete-retirement-pending",
            "retirement-complete-final-pending",
            "completed-preserved",
        )
    )
    marker = ref(held / ("FINAL-HELD-" + key + ".json"))
    value = n.load(marker["path"])
    n.require(value["run_dir"] == checkpoint["run_dir"])
    n.require(value["science_receipt"] == checkpoint["science_receipt"])
    n.require(marker in context["holds"] and marker in context["history"])
    result = ref(report["result"]["path"])
    n.require(result in context["history"])
    # The stale root marker is separately authenticated old history, not the
    # latest failed actor. Never substitute, rewrite or clear either UNKNOWN.
    root_hold = str(Path(context["root"]) / ("FINAL-HELD-" + key + ".json"))
    old_holds = [r for r in guard["reconciled_holds"] if r["path"] == root_hold]
    if candidates:
        from millefeuille.domain.deferred_final import R36_GUARD

        n.require(report["retained_guard"]["sha256"] == R36_GUARD)
        n.require(checkpoint["mode"] == "classified-pre-review" and not old_holds)
    else:
        n.require(len(old_holds) == 1 and old_holds[0] in context["holds"])
        pin(old_holds[0])
    before = held.lstat()
    failure = {
        "directory": retained_directory(held, attributes(before), mutable=False),
        "directory_atime_ns": str(before.st_atime_ns),
        "marker": marker,
        "marker_atime_ns": str(Path(marker["path"]).lstat().st_atime_ns),
        "result": result,
    }
    _pin_native_final_failure(failure)
    return failure


def _final_tail_empty_directories(context):
    """Branch-specific genuinely empty native slots, never a populated journal."""
    from millefeuille.domain import decisions_classification as legacy
    from millefeuille.domain.clean_final import directory

    n.require(context["checkpoint"] == FINAL_TAIL_STATE)
    keys = context["intent"]["keys"]
    n.require(len(keys) == len(set(keys)) == 2)
    n.require(set(context["final_checkpoint"]) == set(keys))
    modes = {key: c["mode"] for key, c in context["final_checkpoint"].items()}
    n.require(
        modes
        in (
            {min(keys): "classified-pre-review", max(keys): "science-ready"},
            {
                min(keys): "publication-complete-retirement-pending",
                max(keys): "science-ready",
            },
            {
                min(keys): "retirement-complete-final-pending",
                max(keys): "science-ready",
            },
            {min(keys): "completed-preserved", max(keys): "classified-pre-review"},
        )
    )
    # Authenticate the R19 seals, completed native Decision0/final lock and 06
    # receipt, original guard, history, and exact no-op CAS before any exception.
    _check_final_tail(context)
    report = json_reference(context["report_ref"])
    previous = n.safe_path(context["previous_attempt"])
    n.require(report["retained_guard"] == state_ref(previous / "retained-guard.json"))
    guard = json_reference(report["retained_guard"])
    n.require(guard["config"]["invocation_intent"] == context["intent_ref"])
    n.require(guard["config"]["selection_ref"] == context["selection_ref"])
    held = previous / "held"
    n.require(guard["config"]["held_output_dir"] == str(held))
    published = [
        c
        for c in context["final_checkpoint"].values()
        if c["mode"]
        in (
            "publication-complete-retirement-pending",
            "retirement-complete-final-pending",
            "completed-preserved",
        )
    ]
    classified = [
        c for c in context["final_checkpoint"].values() if c.get("prior_execution")
    ]
    if published and classified:
        from millefeuille.domain.deferred_final import r36_classified_history
        from millefeuille.domain.ordinary_retained import pin_directory

        n.require(len(published) == len(classified) == 1)
        proof = r36_classified_history(
            Path(classified[0]["run_dir"]), current=True, boundary=True
        )
        old = json_reference(proof["handoff"])
        records = dict(old["native_empty_directories"])
        for record in records.values():
            pin_directory(record)
            n.require(record == _empty_native_directory(Path(record["path"])))
        for name in ("category-attempt", "supplemental-category-v1"):
            candidates = [
                r for r in proof["directories"].values() if Path(r["path"]).name == name
            ]
            n.require(len(candidates) == 1)
            records["second-" + name] = _empty_native_directory(
                Path(candidates[0]["path"])
            )
        if "native_empty_directories" in context:
            n.require(records == context["native_empty_directories"])
        return records
    if published:
        from millefeuille.domain.deferred_final import _r29_handoff
        from millefeuille.domain.ordinary_retained import pin_directory

        n.require(len(published) == 1)
        old = _r29_handoff(published[0]["original_handoff"])
        failure = context["native_final_failure"]
        n.require(failure["directory"]["path"] == str(held))
        n.require(failure["result"] == ref(report["result"]["path"]))
        _pin_native_final_failure(failure)
        records = {}
        for role, record in old["native_empty_directories"].items():
            pin_directory(record)
            n.require(record == _empty_native_directory(Path(record["path"])))
            records["original-" + role] = record
        if "native_empty_directories" in context:
            n.require(records == context["native_empty_directories"])
        return records
    checkpoint = context["final_checkpoint"][min(keys)]
    run = n.safe_path(checkpoint["run_dir"])
    n.require(checkpoint["classification"] == state_ref(run / "06-completed.json"))
    supplemental = legacy.reservation_path(run)
    n.require(supplemental.parent == directory(run).parent)
    paths = {"previous-held": held, "classified-supplemental": supplemental}
    n.require(len(set(paths.values())) == 2)
    root = n.safe_path(context["root"])
    n.require(all(path.is_relative_to(root) for path in paths.values()))
    records = {role: _empty_native_directory(path) for role, path in paths.items()}
    if "native_empty_directories" in context:
        # Preserve original observed custody; never bless a replacement directory.
        n.require(records == context["native_empty_directories"])
    return records


def _final_tail_scope(context, current):
    """Original whole-history DENY plus authenticated two-paper/pointer deltas."""
    from millefeuille.domain.clean_final import directory, prepare
    from millefeuille.domain.ordinary_retained import (
        attributes,
        canonical_custody,
        pin_directory,
    )
    from millefeuille.domain.tag_selection import _checked, ordinary_bindings

    before = context["snapshot"]["retained_scope"]
    _checked(before, "scope_sha256")
    _checked(current, "scope_sha256")
    n.require(set(current) == set(before))
    n.require(before["alias_eligibility_complete"] is True)
    for name in (
        "schema",
        "library_type",
        "library_id",
        "roots",
        "taxonomy_store",
        "taxonomy_stores",
        "excluded_keys",
        "unknown_attempts",
        "alias_eligibility_complete",
    ):
        n.require(current[name] == before[name])
    keys = set(context["intent"]["keys"])
    n.require(len(keys) == 2 and set(context["downloads"]) == keys)
    n.require(not keys.intersection(before["blocked_keys"]))
    n.require(set(current["blocked_keys"]) == set(before["blocked_keys"]) | keys)
    papers = [value["paper"] for value in context["downloads"].values()]
    n.require(
        current["paper_directories"] == sorted(before["paper_directories"] + papers)
    )
    n.require(
        sorted(n.canonical(r) for r in current["unresolved_holds"])
        == sorted(n.canonical(r) for r in before["unresolved_holds"])
    )
    retired = [
        c
        for c in context["final_checkpoint"].values()
        if c["mode"] in ("retirement-complete-final-pending", "completed-preserved")
    ]
    if retired:
        n.require(len(retired) == 1)
        checkpoint = retired[0]
        from millefeuille.domain.clean_retention import committed_chain
        from millefeuille.domain.standalone_retention import (
            validate_completed_retention,
        )

        run = n.safe_path(checkpoint["run_dir"])
        chain = committed_chain(run)
        binding = validate_completed_retention(run)
        fresh = [
            r
            for r in current["historical_retention"]
            if r["paper"] == str(run.parent.parent)
        ]
        n.require(len(fresh) == 1)
        retained = fresh[0]
        n.require(retained["kind"] == "historical-completed-retention/v1")
        n.require(retained["item_key"] == binding["item_key"] == min(keys))
        n.require(retained["library_id"] == binding["library_id"])
        n.require(retained["run_id"] == run.name)
        n.require(retained["intent_sha256"] == checkpoint["retention_intent"]["sha256"])
        n.require(retained["binding_sha256"] == n.digest(binding))
        done_rows = [
            r
            for r in current["records"]
            if r["path"] == checkpoint["retention_completed"]["path"]
        ]
        n.require(len(done_rows) == 1 and done_rows[0]["kind"] == "json")
        n.require(done_rows[0]["sha256"] == checkpoint["retention_completed"]["sha256"])
        n.require(retained["original_artifact_pins"] == binding["artifacts"])
        n.require(retained["current_pdf_custody"] is False)
        n.require(
            retained["effect_settlement"]
            == "not-assessed; all parent/alias denials remain"
        )
        n.require(retained["source_sha256"] == binding["source"]["sha256"])
        n.require(
            set(retained["absent_pdf_paths"])
            == set(n.load(run / "07-retention-intent.json")["files"])
        )
        n.require(chain["retirement_execution"] == checkpoint["retirement_execution"])
        n.require(
            sorted(n.canonical(r) for r in current["historical_retention"])
            == sorted(
                n.canonical(r) for r in [*before["historical_retention"], retained]
            )
        )
    else:
        n.require(current["historical_retention"] == before["historical_retention"])
    expected_pdf = dict(before["pdf_identities"])
    authenticated_files, authenticated_dirs = {}, set()
    config = context["config"]
    store = Path(config["taxonomy_store"])
    original_guard = json_reference(
        json_reference(context["report_ref"])["retained_guard"]
    )
    for record in context["native_empty_directories"].values():
        pin_directory(record)
        authenticated_dirs.add(record["path"])
    if "native_final_failure" in context:
        failure = context["native_final_failure"]
        _pin_native_final_failure(failure)
        authenticated_dirs.add(failure["directory"]["path"])
        for name in ("marker", "result"):
            record = failure[name]
            authenticated_files[record["path"]] = record
    for key, value in context["downloads"].items():
        run, paper = Path(value["run"]), Path(value["paper"])
        checkpoint = context["final_checkpoint"][key]
        receipt = json_reference(checkpoint["science_receipt"])
        prior = original_guard["reservation_continuations"][key]
        n.require(prior["paper"] == str(paper) and prior["run"] == str(run))
        for record in prior["directories"].values():
            n.require(Path(record["path"]).is_relative_to(paper))
            pin(record)
            authenticated_dirs.add(record["path"])
        binding = ordinary_bindings(
            n.load(run / "00-selected.json"),
            tag=config["tag"],
            library_id=config["library_id"],
        )
        alias = (
            binding["expected_pdf_md5"].lower()
            + ":"
            + str(binding["expected_pdf_size"])
        )
        n.require(alias not in expected_pdf)
        expected_pdf[alias] = n.load(paper / "manifest.json")["source"]["sha256"]
        retired_paths, retired_refs = set(), {}
        if checkpoint["mode"] in (
            "retirement-complete-final-pending",
            "completed-preserved",
        ):
            from millefeuille.domain.clean_retention import (
                _verification_refs,
                committed_chain,
            )
            from millefeuille.domain.deferred_final import (
                RETIREMENT_INPUT,
                completion_value,
                verify_completed,
            )

            chain = committed_chain(run)
            n.require(chain["science_receipt"] == checkpoint["science_receipt"])
            n.require(chain["writeback"] is True)
            n.require(chain["max_revision_rounds"] == checkpoint["max_revision_rounds"])
            n.require(
                chain["retirement_execution"] == checkpoint["retirement_execution"]
            )
            n.require(
                checkpoint["publication_prefix"]
                == {k: v for k, v in chain.items() if k != "retirement_execution"}
            )
            for role, name in (
                ("retention_intent", "07-retention-intent.json"),
                ("retention_completed", "08-retention-completed.json"),
                ("retirement_execution", RETIREMENT_INPUT),
            ):
                reference = checkpoint[role]
                n.require(reference == state_ref(run / name))
                retired_refs[reference["path"]] = reference["sha256"]
            intent = json_reference(checkpoint["retention_intent"])
            successor = intent["successor_witness"]
            retired_paths = set(intent["files"])
            n.require(len(retired_paths) == 2)
            for path in retired_paths:
                record = value["files"][path]
                n.require(record["kind"] == "retired-pdf")
                n.require(record["run_dir"] == str(run))
                pin(record)
            retired_refs.update(_verification_refs(chain))
            for relative, expected in successor["paper_files"].items():
                path = Path(relative)
                n.require(
                    not path.is_absolute()
                    and ".." not in path.parts
                    and str(path) == relative
                )
                absolute = n.safe_path(paper / path)
                n.require(absolute.is_relative_to(paper) and absolute != paper)
                path = str(absolute)
                n.require(
                    path not in retired_refs or retired_refs[path] == expected["sha256"]
                )
                retired_refs[path] = expected["sha256"]
            completed = run / "deferred-final-completed.json"
            if completed.exists():
                reference = state_ref(completed)
                expected = completion_value(chain, keep_pdf=False, successor=successor)
                n.require(verify_completed(reference) == expected)
                retired_refs[reference["path"]] = reference["sha256"]
            else:
                n.require(not completed.is_symlink())
        if checkpoint.get("prior_execution"):
            from millefeuille.domain.deferred_final import r36_classified_history

            history = r36_classified_history(run, current=True, boundary=True)
            n.require(checkpoint["prior_execution"] == history["execution"])
            for path, record in history["files"].items():
                pin(record)
                n.require(
                    path not in authenticated_files
                    or authenticated_files[path] == record
                )
                authenticated_files[path] = record
            authenticated_dirs.update(history["directories"])
        # Scope records may add only original sealed source/selection/download
        # files. Merely finding an extra file under an owned paper proves nothing.
        for path, sha in receipt["files"].items():
            n.require(isinstance(path, str) and path != "")
            relative = Path(path)
            n.require(not relative.is_absolute() and ".." not in relative.parts)
            n.require(str(relative) == path and len(relative.parts) > 0)
            absolute = n.safe_path(paper / relative)
            n.require(absolute.is_relative_to(paper) and absolute != paper)
            canonical = str(absolute)
            original = value["files"][canonical]
            n.require(original["path"] == canonical and original["sha256"] == sha)
            if canonical in retired_paths:
                # Original custody remains in the validated retired wrapper;
                # only witnessed PDF absences leave the physical inventory.
                pin(original)
                continue
            n.require(canonical not in authenticated_files)
            authenticated_files[canonical] = original
            # Add only exact parents of authenticated original sealed files.
            parent = absolute.parent
            while parent.is_relative_to(paper):
                authenticated_dirs.add(str(parent))
                parent = parent.parent
        authenticated_dirs.update(str(p) for p in (paper, paper / "runs", run))
        if checkpoint["mode"] in (
            "publication-complete-retirement-pending",
            "retirement-complete-final-pending",
            "completed-preserved",
        ):
            from millefeuille.domain.clean_retention import _verification_refs

            authorized = (
                retired_refs
                if retired_paths
                else _verification_refs(checkpoint["publication_prefix"])
            )
            for path, digest in authorized.items():
                if path in retired_paths:
                    n.require(value["files"][path]["sha256"] == digest)
                    continue
                record = value["files"].get(path) or ref(path)
                n.require(record["sha256"] == digest)
                pin(record)
                if path in authenticated_files:
                    n.require(authenticated_files[path] == record)
                else:
                    authenticated_files[path] = record
                parent = Path(path).parent
                if parent.is_relative_to(paper):
                    while parent.is_relative_to(paper):
                        authenticated_dirs.add(str(parent))
                        parent = parent.parent
        fence = context["fences"][key]
        authenticated_files[fence["path"]] = ref(fence["path"])
        n.require(state_ref(fence["path"]) == fence)
        if checkpoint["mode"] in (
            "classified-pre-review",
            "publication-complete-retirement-pending",
            "retirement-complete-final-pending",
            "completed-preserved",
        ):
            decision = prepare(run, store)
            # _check_final_tail verified this exact completed native Decision0.
            authenticated_dirs.update(
                str(p) for p in (directory(run), directory(run).parent)
            )
            adoption = store / (".adoption-" + decision["binding_sha256"] + ".json")
            n.require(n.load(adoption) == n.load(directory(run) / "transition.json"))
            authenticated_files[str(adoption)] = ref(adoption)
    for hold_ref in context["holds"]:
        pin(hold_ref)
        hold_path = hold_ref["path"]
        if hold_path in authenticated_files:
            n.require(
                n.canonical(authenticated_files[hold_path]) == n.canonical(hold_ref)
            )
        else:
            authenticated_files[hold_path] = hold_ref
    n.require(current["pdf_identities"] == expected_pdf)
    authenticated_dirs.add(str(store / "paper-lifecycle-ownership"))
    proof = context["taxonomy_noop_cas"]
    pointer = proof["old_pointer"]["path"]
    original_records, observed = {}, {}
    for records, groups in (
        (before["records"], original_records),
        (current["records"], observed),
    ):
        for record in records:
            identity = (record["path"], record["kind"])
            group = groups.setdefault(identity, [])
            if group:
                n.require(record["kind"] == "directory")
                n.require(n.canonical(record) == n.canonical(group[0]))
            group.append(record)
        n.require(sum(len(group) for group in groups.values()) == len(records))
    mutable_dirs = {
        str(context["root"]),
        str(store),
        str(store / "paper-lifecycle-ownership"),
    }
    for identity, originals in original_records.items():
        current_records = observed[identity]
        n.require(len(current_records) == len(originals))
        for index, record in enumerate(originals):
            now = current_records[index]
            if record["path"] == pointer:
                n.require(record["kind"] == "json")
                n.require(record["sha256"] == proof["old_pointer"]["sha256"])
                n.require(
                    canonical_custody(record["custody"])
                    == proof["old_pointer"]["custody"]
                )
                n.require(
                    canonical_custody(now["custody"]) == proof["new_pointer"]["custody"]
                )
                expected = dict(record)
                if proof["schema"] == "millefeuille-r36-classified-own-cas-history/v1":
                    expected["sha256"] = proof["new_pointer"]["sha256"]
                    expected["byte_size"] = int(proof["new_pointer"]["custody"]["size"])
                n.require(
                    {k: v for k, v in now.items() if k != "custody"}
                    == {k: v for k, v in expected.items() if k != "custody"}
                )
            elif record["kind"] == "directory" and record["path"] in mutable_dirs:
                n.require(set(now) == set(record))
                for field in ("dev", "ino", "mode", "uid", "gid"):
                    n.require(now["custody"][field] == record["custody"][field])
                n.require(
                    now["path"] == record["path"] and now["kind"] == record["kind"]
                )
            else:
                n.require(now == record)
    n.require((pointer, "json") in original_records)
    for identity, records in observed.items():
        if identity in original_records:
            continue
        record = records[0]
        # Closed-retention proof reopens exactly these two native directories.
        # Keep both identical raw observations; never deduplicate the census.
        repeated_retired_directory = (
            retired
            and record["kind"] == "directory"
            and record["path"]
            in {
                retired[0]["run_dir"],
                str(Path(retired[0]["run_dir"]).parent),
            }
        )
        n.require(len(records) == (2 if repeated_retired_directory else 1))
        if record["kind"] == "directory":
            n.require(record["path"] in authenticated_dirs)
            # Full current inventory is bound by its factual report/census; no
            # old directory or UNKNOWN record is replaced by this observation.
            path = n.safe_path(record["path"])
            n.require(path.is_dir() and not path.is_symlink())
            n.require(
                record["custody"]
                == {field: int(v) for field, v in attributes(path.lstat()).items()}
            )
        else:
            original = authenticated_files[record["path"]]
            n.require(record["sha256"] == original["sha256"])
            n.require(canonical_custody(record["custody"]) == original["custody"])
            n.require(record["byte_size"] == int(original["custody"]["size"]))
            pin(original)


def _check_final_tail(context):
    from millefeuille.domain.deferred_final import final_tail_checkpoint, source_pins
    from millefeuille.domain.ordinary_retained import pin_directory

    report = json_reference(context["report_ref"])
    n.require(report["execution_source_pins"] == source_pins())
    guard = json_reference(report["retained_guard"])
    store = context["config"]["taxonomy_store"]
    for _key, checkpoint in context["final_checkpoint"].items():
        n.require(
            final_tail_checkpoint(
                checkpoint["science_receipt"],
                store,
                mode=checkpoint["mode"],
                memory_dir=context["config"]["memory_dir"],
                max_revision_rounds=context["config"]["max_revision_rounds"],
            )
            == checkpoint
        )
    classified = [
        c
        for c in context["final_checkpoint"].values()
        if c["mode"] == "classified-pre-review"
    ]
    published = [
        c
        for c in context["final_checkpoint"].values()
        if c["mode"]
        in (
            "publication-complete-retirement-pending",
            "retirement-complete-final-pending",
            "completed-preserved",
        )
    ]
    if published and classified:
        from millefeuille.domain.deferred_final import R36_GUARD, r36_classified_history

        n.require(len(published) == len(classified) == 1)
        n.require(published[0]["mode"] == "completed-preserved")
        n.require(report["retained_guard"]["sha256"] == R36_GUARD)
        proof = r36_classified_history(
            Path(classified[0]["run_dir"]), current=True, boundary=True
        )
        n.require(proof["guard"] == report["retained_guard"])
        n.require(classified[0]["prior_execution"] == proof["execution"])
        n.require(report["taxonomy_noop_cas"] == proof)
        _pin_native_final_failure(guard["native_final_failure"])
    elif published:
        from millefeuille.domain.deferred_final import (
            R29_GUARD,
            R33_GUARD,
            _r29_handoff,
        )

        n.require(not classified and len(published) == 1)
        n.require(
            report["retained_guard"]["sha256"]
            == (
                R33_GUARD
                if published[0]["mode"] == "retirement-complete-final-pending"
                else R29_GUARD
            )
        )
        checkpoint = published[0]
        if checkpoint["mode"] in (
            "retirement-complete-final-pending",
            "completed-preserved",
        ):
            _pin_native_final_failure(guard["native_final_failure"])
        old = _r29_handoff(checkpoint["original_handoff"])
        n.require(report["taxonomy_noop_cas"] == old["taxonomy_noop_cas"])
        old_report = json_reference(old["diagnosis"])
        old_guard = json_reference(old_report["retained_guard"])
        old_checkpoint = old["final_checkpoint"][min(context["intent"]["keys"])]
        proof = _noop_pointer(old_report, old_guard, old_checkpoint, store)
        n.require(proof == old["taxonomy_noop_cas"])
        n.require(sum(p == proof["new_pointer"] for p in guard["pins"]) == 1)
    else:
        n.require(len(classified) == 1)
        proof = _noop_pointer(report, guard, classified[0], store)
    for expected in guard["pins"]:
        if expected not in (proof["old_pointer"], proof.get("predecessor_pointer")):
            pin(expected)
    for expected in guard["dirs"]:
        pin_directory(expected)
    for expected in guard.get("continuation_history", []):
        if expected not in (proof["old_pointer"], proof.get("predecessor_pointer")):
            pin(expected)
    if "continuation_record" in guard:
        pin(guard["continuation_record"])
    for key, checkpoint in context["final_checkpoint"].items():
        previous_start, previous_end = _final_tail_previous_events(
            report, guard, key, checkpoint, context["config"]["library_id"]
        )
        n.require(context["downloads"][key]["previous_start"] == previous_start)
        n.require(context["downloads"][key]["previous_end"] == previous_end)
    for key, prior in guard.get("reservation_continuations", {}).items():
        checkpoint = context["final_checkpoint"][key]
        if checkpoint["mode"] in (
            "retirement-complete-final-pending",
            "completed-preserved",
        ):
            files, directories = _final_tail_authenticated_files(checkpoint, prior)
        else:
            files, directories = prior["files"], prior["directories"]
        for record in (*files.values(), *directories.values()):
            pin(record)
        pin(prior["previous_start"])
        pin(prior["previous_end"])
    return proof


def _final_tail_previous_events(report, guard, key, checkpoint, library):
    """Bind settled event evidence; an unentered final has no current pair."""
    from millefeuille.domain.deferred_final import (
        R29_GUARD,
        R33_GUARD,
        R33_HANDOFF,
        R33_SOURCE,
        _native_final_handoff,
        _r29_handoff,
    )

    previous = n.safe_path(report["previous_attempt"])
    events = previous / "events"
    root = n.safe_path(guard["config"]["output_dir"])
    n.require(guard["events"] == str(events))
    n.require(guard["config"]["library_id"] == library)
    n.require(report["retained_guard"] == state_ref(previous / "retained-guard.json"))
    keys = sorted(row["item_key"] for row in guard["rows"])
    n.require(len(keys) == 2 and len(set(keys)) == 2 and key in keys)
    n.require(len(report["papers"]) == 2)
    modes = {paper["item_key"]: paper["mode"] for paper in report["papers"]}
    retired = modes == {
        keys[0]: "retirement-complete-final-pending",
        keys[1]: "science-ready",
    }
    mixed = retired or modes == {
        keys[0]: "publication-complete-retirement-pending",
        keys[1]: "science-ready",
    }
    classified_mixed = modes == {
        keys[0]: "completed-preserved",
        keys[1]: "classified-pre-review",
    }
    if classified_mixed:
        from millefeuille.domain.deferred_final import (
            R36_GUARD,
            R36_HANDOFF,
            R36_SOURCE,
        )

        n.require(report["retained_guard"]["sha256"] == R36_GUARD)
        handoff_ref = state_ref(previous / "final-tail-continuation.json")
        n.require(handoff_ref["sha256"] == R36_HANDOFF)
        handoff = _native_final_handoff(handoff_ref)
        n.require(n.digest(handoff["execution_source_pins"]) == R36_SOURCE)
        n.require(
            handoff["intent"] == report["intent"]
            and handoff["selection"] == report["selection"]
        )
        n.require(
            guard["reservation_continuations"][key]["final_checkpoint"]
            == handoff["final_checkpoint"][key]
        )
        pin(guard["continuation_record"])
        n.require(
            all(
                guard["continuation_record"][field] == handoff_ref[field]
                for field in ("path", "sha256")
            )
        )
    census_events = {
        str(root / row["path"]): row
        for row in report["output_census"]
        if (root / row["path"]).parent == events
    }
    paths = [events / (key + suffix) for suffix in ("-start.json", "-end.json")]
    present = [str(path) in census_events for path in paths]
    # A one-member settled pair is never an unstarted-final case.
    n.require(present in ([True, True], [False, False]))
    items = json_reference(report["result"])["items"]
    n.require(len(items) == 2)
    prior = {item["item_key"]: item for item in items}
    n.require(set(prior) == set(keys))
    inherited = not any(present)
    if classified_mixed:
        n.require(not inherited)
        n.require(
            set(census_events)
            == {
                str(events / (item + suffix))
                for item in keys
                for suffix in ("-start.json", "-end.json")
            }
        )
        n.require(
            prior[keys[0]]["status"] == "scientific-publication-verified-no-local-pdf"
        )
        n.require(
            prior[keys[1]]["status"] == "held-do-not-replay"
            and prior[keys[1]]["outcome"] == "UNKNOWN"
        )
        n.require(all(prior[item]["science_reused"] is True for item in keys))
    if mixed:
        n.require(
            report["retained_guard"]["sha256"] == (R33_GUARD if retired else R29_GUARD)
        )
        n.require(
            set(census_events)
            == {
                str(events / (keys[0] + suffix))
                for suffix in ("-start.json", "-end.json")
            }
        )
        n.require(prior[keys[0]]["status"] == "held-do-not-replay")
        n.require(prior[keys[0]]["outcome"] == "UNKNOWN")
        n.require(prior[keys[1]]["status"] == "science-ready-not-final")
        n.require(all(prior[item]["science_reused"] is True for item in keys))
        n.require(guard["config"]["invocation_intent"] == report["intent"])
        n.require(guard["config"]["selection_ref"] == report["selection"])
        handoff_ref = state_ref(previous / "final-tail-continuation.json")
        pin(guard["continuation_record"])
        n.require(
            all(
                guard["continuation_record"][field] == handoff_ref[field]
                for field in ("path", "sha256")
            )
        )
        if retired:
            n.require(handoff_ref["sha256"] == R33_HANDOFF)
            handoff = _native_final_handoff(handoff_ref)
            n.require(
                n.sha(n.canonical(handoff["execution_source_pins"])) == R33_SOURCE
            )
        else:
            handoff = _r29_handoff(handoff_ref)
        n.require(handoff["intent"] == report["intent"])
        n.require(handoff["selection"] == report["selection"])
        n.require(set(handoff["final_checkpoint"]) == set(keys))
        original = guard["reservation_continuations"][key]
        n.require(original["checkpoint"] == FINAL_TAIL_STATE)
        n.require(original["final_checkpoint"] == handoff["final_checkpoint"][key])
        n.require(
            original["final_checkpoint"]["science_receipt"]
            == checkpoint["science_receipt"]
        )
        n.require(original["run"] == checkpoint["run_dir"])
        run = n.safe_path(checkpoint["run_dir"])
        paper = run.parent.parent
        n.require(run.parent.name == "runs")
        n.require(paper == root / f"user-{library}-{key}")
        n.require(original["paper"] == str(paper))
        n.require(prior[key]["science_receipt"] == checkpoint["science_receipt"])
        n.require(prior[key]["run_dir"] == checkpoint["run_dir"])
        n.require(inherited == (key == keys[1]))
    if inherited:
        # Only the exact published-first/unentered-second native branch may
        # retain its already frozen predecessor SCIENCE pair as history.
        n.require(mixed and key == keys[1] and checkpoint["mode"] == "science-ready")
        predecessor = n.safe_path(handoff["previous_attempt"])
        if retired:
            # Exactly the authenticated R33 -> R29 -> original-science pair.
            # No ancestor search, latest-event rule or fabricated current pair.
            first = guard["reservation_continuations"][keys[0]]["final_checkpoint"]
            old = _r29_handoff(first["original_handoff"])
            n.require(
                n.safe_path(first["original_handoff"]["path"]).parent == predecessor
            )
            old_report = json_reference(handoff["diagnosis"])
            n.require(old_report["retained_guard"]["sha256"] == R29_GUARD)
            old_guard = json_reference(old_report["retained_guard"])
            frozen = old_guard["reservation_continuations"][key]
            n.require(original["previous_start"] == frozen["previous_start"])
            n.require(original["previous_end"] == frozen["previous_end"])
            predecessor = n.safe_path(old["previous_attempt"])
        n.require(predecessor.parent == previous.parent and predecessor != previous)
        records = [original["previous_start"], original["previous_end"]]
        n.require(
            [record["path"] for record in records]
            == [
                str(predecessor / "events" / (key + suffix))
                for suffix in ("-start.json", "-end.json")
            ]
        )
    else:
        records = [ref(path) for path in paths]
        for record in records:
            frozen = census_events[record["path"]]
            n.require(record["sha256"] == frozen["sha256"])
            n.require(int(record["custody"]["size"]) == frozen["bytes"])
    for record in records:
        pin(record)
    actor, ended = (json_reference(record) for record in records)
    n.require(actor["item_key"] == key)
    n.require(actor["library_id"] == library)
    n.require(
        actor["intent"] == report["intent"]
        and actor["selection"] == report["selection"]
    )
    if "monotonic" in actor:
        n.require(not mixed or inherited)
        n.require(ended["started"] == actor["monotonic"])
    else:
        n.require(not inherited and actor["phase"] == "final-only")
        n.require(actor["science_reused"] is True and ended["science_reused"] is True)
        n.require(actor["science_receipt"] == checkpoint["science_receipt"])
        n.require(
            actor["checkpoint"]
            == guard["reservation_continuations"][key]["final_checkpoint"]
        )
        pin(guard["continuation_record"])
        n.require(
            actor["continuation_record"]
            == state_ref(guard["continuation_record"]["path"])
        )
        n.require(ended["item_key"] == key)
        n.require(ended["library_id"] == actor["library_id"])
        n.require(
            ended["phase"] == "final-only" and ended["status"] == prior[key]["status"]
        )
        n.require(ended["started"] == actor["started"])
    n.require(ended["ended"] >= ended["started"])
    return tuple(records)


def _reconcile_final_tail(args, library, roots, report_ref, report):
    """Exact completed-science checkpoint under the existing root-owned CLI."""
    from millefeuille.domain.deferred_final import final_tail_checkpoint
    from millefeuille.domain.ordinary_batch import operator_config, selection_bounds
    from millefeuille.domain.tag_selection import _checked, _validate_frozen_selection

    n.require(report["schema"] == "millefeuille-native-final-tail-reconciliation/v1")
    root, previous = n.safe_path(args.output_dir), n.safe_path(args.continue_invocation)
    n.require(Path(report["previous_attempt"]) == previous)
    n.require(not Path(report_ref["path"]).is_relative_to(root))
    intent_ref, selection_ref = report["intent"], report["selection"]
    original = Path(intent_ref["path"]).parent
    n.require(original.parent == root / "ordinary-invocations")
    n.require(previous.parent == original / "continuations")
    n.require(intent_ref == state_ref(original / "intent.json"))
    n.require(selection_ref == state_ref(original / "selection.json"))
    intent, snapshot = json_reference(intent_ref), json_reference(selection_ref)
    n.require(intent["schema"] == "millefeuille-ordinary-cli-intent/v1")
    n.require(intent["selection"] == selection_ref and intent["roots"] == list(roots))
    n.require(intent["library_id"] == library and intent["output_dir"] == str(root))
    for field in ("max_items", "batch_size", "concurrency"):
        n.require(intent[field] == getattr(args, field))
    config = operator_config(args, library)
    n.require(config["writeback"] is True)
    bounds = selection_bounds(args, library, snapshot["retained_scope"])
    _validate_frozen_selection(snapshot, **bounds)
    keys = intent["keys"]
    n.require(
        len(keys) == 2 and [row["item_key"] for row in snapshot["candidates"]] == keys
    )
    n.require(report["retained_guard"] == state_ref(previous / "retained-guard.json"))
    guard = json_reference(report["retained_guard"])
    n.require({key: guard["config"][key] for key in config} == config)
    n.require(guard["config"]["invocation_intent"] == intent_ref)
    n.require(guard["config"]["selection_ref"] == selection_ref)
    n.require(report["result"] == state_ref(previous / "result.json"))
    result = json_reference(report["result"])
    n.require(result["intent"] == intent_ref and result["selection"] == selection_ref)
    n.require(result["status"] == "stopped-with-unresolved")
    n.require(sorted(row["item_key"] for row in result["items"]) == sorted(keys))
    n.require(guard["rows"] == snapshot["candidates"])
    completed = n.load(previous / "handoff-completed.json")
    n.require(completed["same_invocation"] == intent_ref)
    pin(completed["archived_pause"])
    # Keep exact file equality before authenticating either native empty path.
    # Complete directory equality follows the producer/receipt proofs below.
    n.require(
        census(root) == sorted(report["output_census"], key=lambda row: row["path"])
    )
    retained = json_reference(report["retained_scope"])
    _checked(retained, "scope_sha256")
    n.require(retained["library_id"] == library and retained["roots"] == list(roots))
    n.require(str(n.safe_path(config["taxonomy_store"])) in retained["taxonomy_stores"])
    n.require(sorted(p["item_key"] for p in report["papers"]) == sorted(keys))
    checkpoints, adopted, fences, holds = {}, {}, {}, {}
    for row in snapshot["candidates"]:
        key = row["item_key"]
        supplied = next(p for p in report["papers"] if p["item_key"] == key)
        checkpoint = final_tail_checkpoint(
            supplied["science_receipt"],
            config["taxonomy_store"],
            mode=supplied["mode"],
            memory_dir=config["memory_dir"],
            max_revision_rounds=config["max_revision_rounds"],
        )
        run = Path(checkpoint["run_dir"])
        paper = root / ("user-" + library + "-" + key)
        n.require(run.parent.parent == paper and run.parent.name == "runs")
        n.require(
            len(run.name) == 32 and all(c in "0123456789abcdef" for c in run.name)
        )
        receipt = n.load(checkpoint["science_receipt"]["path"])
        n.require(
            receipt["binding"]["library_id"] == library
            and receipt["binding"]["item_key"] == key
        )
        compare_selected(
            row["selected"],
            n.load(run / "00-selected.json"),
            tag=config["tag"],
            library=library,
        )
        prior = next(item for item in result["items"] if item["item_key"] == key)
        n.require(prior["science_receipt"] == checkpoint["science_receipt"])
        if checkpoint["mode"] == "completed-preserved":
            n.require(prior["status"] == "scientific-publication-verified-no-local-pdf")
            n.require(prior["final_receipt"] == checkpoint["completed_reference"])
        elif checkpoint["mode"] in (
            "classified-pre-review",
            "publication-complete-retirement-pending",
            "retirement-complete-final-pending",
        ):
            n.require(
                prior["status"] == "held-do-not-replay"
                and prior["outcome"] == "UNKNOWN"
            )
            held = (
                previous / "held" / ("FINAL-HELD-" + key + ".json")
                if checkpoint.get("prior_execution")
                or checkpoint["mode"]
                in (
                    "publication-complete-retirement-pending",
                    "retirement-complete-final-pending",
                    "completed-preserved",
                )
                else root / ("FINAL-HELD-" + key + ".json")
            )
            n.require(n.load(held) == prior)
            holds[str(held)] = ref(held)
        else:
            n.require(prior["status"] == "science-ready-not-final")
        previous_start, previous_end = _final_tail_previous_events(
            report, guard, key, checkpoint, library
        )
        original_adoption = guard["reservation_continuations"][key]
        files, directories = _final_tail_authenticated_files(
            checkpoint, original_adoption
        )
        adopted[key] = {
            **original_adoption,
            "checkpoint": FINAL_TAIL_STATE,
            "final_checkpoint": checkpoint,
            "paper": str(paper),
            "run": str(run),
            "files": files,
            "directories": directories,
            "previous_start": previous_start,
            "previous_end": previous_end,
        }
        checkpoints[key] = checkpoint
        fence = (
            Path(config["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (library + "-" + key + ".json")
        )
        owner = n.load(fence)
        n.require(
            owner["output_dir"] == str(root)
            and owner["authority_sha256"] == intent_ref["sha256"]
        )
        fences[key] = state_ref(fence)
        n.require(completed["fences"][key] == fences[key])
    for expected in guard.get("reconciled_holds", []):
        pin(expected)
        if expected["path"] in holds:
            n.require(holds[expected["path"]] == expected)
        holds[expected["path"]] = expected
    context = {
        "invocation": original,
        "root": root,
        "intent": intent,
        "intent_ref": intent_ref,
        "selection_ref": selection_ref,
        "snapshot": snapshot,
        "bounds": bounds,
        "report_ref": report_ref,
        "census": report["output_census"],
        "holds": list(holds.values()),
        "fences": fences,
        "pause": marker_identity(root / "PAUSE"),
        "config": config,
        "downloads": adopted,
        "final_checkpoint": checkpoints,
        "history": [
            ref(root / rec["path"])
            for rec in report["output_census"]
            if rec["path"] != "PAUSE"
            and (
                not any(
                    (root / rec["path"]).is_relative_to(Path(v["paper"]))
                    for v in adopted.values()
                )
            )
        ],
        "record_name": "final-tail-continuation.json",
        "previous_attempt": str(previous),
        "checkpoint": FINAL_TAIL_STATE,
    }
    modes = {key: checkpoints[key]["mode"] for key in keys}
    n.require(
        modes
        in (
            {min(keys): "classified-pre-review", max(keys): "science-ready"},
            {
                min(keys): "publication-complete-retirement-pending",
                max(keys): "science-ready",
            },
            {
                min(keys): "retirement-complete-final-pending",
                max(keys): "science-ready",
            },
            {min(keys): "completed-preserved", max(keys): "classified-pre-review"},
        )
    )
    if modes[min(keys)] in (
        "publication-complete-retirement-pending",
        "retirement-complete-final-pending",
        "completed-preserved",
    ):
        n.require(config["keep_pdf"] is False and config["max_revision_rounds"] == 1)
    context["history"].extend(
        (ref(report_ref["path"]), ref(report["retained_scope"]["path"]))
    )
    context["history"].extend(
        expected
        for expected in guard.get("continuation_history", [])
        if expected
        not in (
            report["taxonomy_noop_cas"]["old_pointer"],
            report["taxonomy_noop_cas"].get("predecessor_pointer"),
        )
    )
    if "continuation_record" in guard:
        context["history"].append(guard["continuation_record"])
    context["history"].extend(
        ref(checkpoint["card_ref"]["path"])
        for checkpoint in checkpoints.values()
        if checkpoint["mode"] == "classified-pre-review"
    )
    context["taxonomy_noop_cas"] = _check_final_tail(context)
    if modes[min(keys)] in (
        "publication-complete-retirement-pending",
        "retirement-complete-final-pending",
    ):
        context["native_final_failure"] = _native_final_failure(context)
    context["native_empty_directories"] = _final_tail_empty_directories(context)
    exact_census(root, context["census"], final_tail=context)
    _final_tail_scope(context, retained)
    context["retained_scope"] = retained
    if Path(config["shared_stop"]) != root / "PAUSE":
        check_pause(config["shared_stop"])
    return context


def _final_tail_authenticated_files(checkpoint, original):
    from millefeuille.domain.clean_retention import _verification_refs
    from millefeuille.domain.ordinary_retained import directory_ref

    paper = Path(original["paper"])
    files = dict(original["files"])
    directories = dict(original["directories"])
    retired = checkpoint["mode"] in (
        "retirement-complete-final-pending",
        "completed-preserved",
    )
    if retired:
        from millefeuille.domain.clean_retention import committed_chain

        run = n.safe_path(checkpoint["run_dir"])
        chain = committed_chain(run)
        n.require(chain["retirement_execution"] == checkpoint["retirement_execution"])
        intent_ref, done_ref = (
            ref(run / "07-retention-intent.json"),
            ref(run / "08-retention-completed.json"),
        )
        n.require(state_ref(intent_ref["path"]) == checkpoint["retention_intent"])
        n.require(state_ref(done_ref["path"]) == checkpoint["retention_completed"])
        intent = json_reference(intent_ref)
        witness = intent["successor_witness"]["paper_files"]
        n.require(len(intent["files"]) == 2 and set(intent["files"]) <= set(files))
        for path, identity in intent["files"].items():
            source = files[path]
            if source.get("kind") == "retired-pdf":
                pin(source)
                n.require(source["run_dir"] == str(run))
                source = source["original"]
            pin_in_witness = witness[str(Path(path).relative_to(paper))]
            n.require(source["sha256"] == pin_in_witness["sha256"])
            n.require(
                pin_in_witness["identity"]
                == {"st_" + k: int(v) for k, v in source["custody"].items()}
            )
            n.require(identity == {k: int(source["custody"][k]) for k in identity})
            files[path] = {
                **source,
                "kind": "retired-pdf",
                "original": source,
                "run_dir": str(run),
                "retirement_refs": [intent_ref, done_ref],
            }
    if checkpoint.get("prior_execution"):
        from millefeuille.domain.deferred_final import r36_classified_history

        history = r36_classified_history(
            Path(checkpoint["run_dir"]), current=True, boundary=True
        )
        n.require(checkpoint["prior_execution"] == history["execution"])
        for path, record in history["files"].items():
            n.require(path not in files or files[path] == record)
            files[path] = record
        for path, record in history["directories"].items():
            n.require(path not in directories or directories[path] == record)
            directories[path] = record
    for record in (*files.values(), *directories.values()):
        pin(record)
    receipt = json_reference(checkpoint["science_receipt"])
    authorized = {}
    for relative, digest in receipt["files"].items():
        path = Path(relative)
        n.require(
            not path.is_absolute() and ".." not in path.parts and str(path) == relative
        )
        absolute = n.safe_path(paper / path)
        n.require(absolute.is_relative_to(paper) and absolute != paper)
        authorized[str(absolute)] = digest
    if checkpoint["mode"] in (
        "publication-complete-retirement-pending",
        "retirement-complete-final-pending",
        "completed-preserved",
    ):
        authorized.update(_verification_refs(checkpoint["publication_prefix"]))
    if retired:
        for relative, expected in intent["successor_witness"]["paper_files"].items():
            path = Path(relative)
            n.require(
                not path.is_absolute()
                and ".." not in path.parts
                and str(path) == relative
            )
            absolute = n.safe_path(paper / path)
            n.require(absolute.is_relative_to(paper) and absolute != paper)
            path = str(absolute)
            n.require(path not in authorized or authorized[path] == expected["sha256"])
            authorized[path] = expected["sha256"]
        for name in (
            "07-retention-intent.json",
            "08-retention-completed.json",
            "deferred-retirement-execution.json",
        ):
            record = ref(run / name)
            authorized[record["path"]] = record["sha256"]
        completed = run / "deferred-final-completed.json"
        if completed.exists():
            record = ref(completed)
            authorized[record["path"]] = record["sha256"]
    for path, digest in authorized.items():
        absolute = n.safe_path(path)
        if not absolute.is_relative_to(paper):
            continue
        expected = files.get(path)
        if expected is not None:
            n.require(expected["sha256"] == digest)
            pin(expected)
        else:
            record = ref(absolute)
            n.require(record["sha256"] == digest)
            files[path] = record
        parent = absolute.parent
        while parent.is_relative_to(paper):
            if str(parent) in directories:
                pin(directories[str(parent)])
            else:
                directories[str(parent)] = directory_ref(parent)
            parent = parent.parent
    return files, directories
