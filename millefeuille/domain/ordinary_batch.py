"""Ordinary explicit CLI intent -> existing selected-paper/full-final engine.

No legacy permit compilation, fabricated owner approval, or second executor.
"""

import asyncio
from contextlib import ExitStack, contextmanager
import fcntl
import os
from pathlib import Path
import re
import threading
import time
import uuid

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.batch_reporting import cleanup_counts, publication_success
from millefeuille.domain.evidence_reads import evidence_reads
from millefeuille.utils.progress import native_progress


def verify_reported_publications(items, continuation):
    """Independently verify reported receipts with their authenticated readers."""
    from millefeuille.domain.deferred_final import verify_completed
    from millefeuille.domain.ordinary_mixed_resume import verify_completed_checkpoint

    checkpoints = (
        {} if continuation is None else continuation.get("final_checkpoint", {})
    )
    for item in items:
        if not publication_success(item["status"]):
            continue
        checkpoint = checkpoints.get(item["item_key"])
        if item.get("current_outcome_receipt") is not None:
            from millefeuille.domain.native_prior_publication import (
                verify_current_outcome,
            )

            verify_current_outcome(item["current_outcome_receipt"])
        elif item.get("native_stage_receipt") is not None:
            from millefeuille.domain.parallel_native_stages import (
                verify_native_readback,
            )
            from millefeuille.domain.parallel_stage_receipts import verify

            receipt = verify(item["native_stage_receipt"])
            n.require(
                receipt["item_key"] == item["item_key"]
                and receipt["next_stage"] is None
            )
            readback = (
                receipt
                if receipt["stage"] == "readback"
                else verify(receipt["predecessor"])
            )
            n.require(readback["stage"] == "readback")
            verify_native_readback(
                readback["evidence"]["publication"], readback["evidence"]["readback"]
            )
            if (
                checkpoint is not None
                and checkpoint.get("mode") == "completed-preserved"
            ):
                n.require(checkpoint["science_receipt"] == item["science_receipt"])
                verify_completed_checkpoint(checkpoint)
        elif checkpoint is not None and checkpoint.get("mode") == "completed-preserved":
            n.require(checkpoint["completed_reference"] == item["final_receipt"])
            verify_completed_checkpoint(checkpoint)
        else:
            verify_completed(item["final_receipt"])


def validate_options(args):
    for name, upper in (("max_items", 1000), ("batch_size", 1000), ("concurrency", 4)):
        value = getattr(args, name)
        n.require(type(value) is int and 1 <= value <= upper)
    n.require(args.concurrency <= args.batch_size <= args.max_items)
    n.require(args.library_type == "user" and args.taxonomy_store)
    if getattr(args, "scope_manifest", None) is not None:
        n.require(
            args.tag is None
            and not getattr(args, "exclude_tags", ())
            and getattr(args, "item_key", None) is None
            and getattr(args, "attachment_key", None) is None
        )
    else:
        n.require(type(args.tag) is str and 0 < len(args.tag) <= 128)
        n.require(not any(ord(c) < 32 for c in args.tag))
    n.require(not args.writeback or args.live)
    n.require(not args.live or args.writeback)
    n.require(not getattr(args, "legacy_analysis_only", False))
    n.require(not getattr(args, "defer_final", False))
    from millefeuille.cli.batch_process import (
        pre_handoff_denial_request,
        terminal_readonly_plan_request,
    )

    if any(
        getattr(args, name, None) is not None
        for name in ("resume_pre_handoff_denial", "resume_pre_handoff_denial_sha256")
    ):
        n.require(pre_handoff_denial_request(args))
    terminal_readonly = terminal_readonly_plan_request(args)
    metadata = getattr(args, "resume_metadata_only", False)
    metadata_details = [
        getattr(args, name, None)
        for name in (
            "resume_metadata_guard_sha256",
            "resume_metadata_record_sha256",
            "resume_metadata_recipe_sha256",
            "resume_metadata_source",
        )
    ]
    n.require(type(metadata) is bool)
    if not terminal_readonly:
        n.require(
            all(value is not None for value in metadata_details)
            if metadata
            else all(value is None for value in metadata_details)
        )
    if metadata:
        n.require(args.continue_invocation is not None)
        n.require(
            not getattr(args, "resume_recipe_before_metadata", False)
            and not getattr(args, "resume_bootstrap_before_metadata", False)
        )
        n.require(
            all(
                type(value) is str
                and len(value) == 64
                and all(c in "0123456789abcdef" for c in value)
                for value in metadata_details[:3]
            )
        )
        n.require(
            getattr(args, "resume_baseline_input", None) is None
            and getattr(args, "resume_baseline_sha256", None) is None
        )
    custody_input = getattr(args, "resume_metadata_custody_input", None)
    custody_digest = getattr(args, "resume_metadata_custody_sha256", None)
    n.require(
        (
            custody_input is not None
            and type(custody_digest) is str
            and len(custody_digest) == 64
            and all(c in "0123456789abcdef" for c in custody_digest)
        )
        if metadata
        else custody_input is None and custody_digest is None
    )
    recipe_recovery = getattr(args, "resume_recipe_before_metadata", False)
    recipe_detail = [
        getattr(args, name, None)
        for name in (
            "resume_recipe_guard_sha256",
            "resume_recipe_record_sha256",
            "resume_recipe_sha256",
            "resume_recipe_source",
        )
    ]
    n.require(type(recipe_recovery) is bool)
    n.require(
        all(value is not None for value in recipe_detail)
        if recipe_recovery
        else all(value is None for value in recipe_detail)
    )
    if recipe_recovery:
        n.require(not getattr(args, "resume_bootstrap_before_metadata", False))
        n.require(args.continue_invocation is not None)
        digest = getattr(args, "resume_source_sha256", None)
        n.require(
            type(digest) is str
            and len(digest) == 64
            and all(c in "0123456789abcdef" for c in digest)
        )
        n.require(
            getattr(args, "resume_baseline_input", None) is None
            and getattr(args, "resume_baseline_sha256", None) is None
        )
    bootstrap = getattr(args, "resume_bootstrap_before_metadata", False)
    detail = [
        getattr(args, name, None)
        for name in (
            "resume_bootstrap_guard_sha256",
            "resume_bootstrap_record_sha256",
            "resume_bootstrap_source",
        )
    ]
    n.require(type(bootstrap) is bool)
    n.require(
        all(value is not None for value in detail)
        if bootstrap
        else all(value is None for value in detail)
    )
    if bootstrap:
        n.require(args.continue_invocation is not None)
        digest = getattr(args, "resume_source_sha256", None)
        n.require(
            type(digest) is str
            and len(digest) == 64
            and all(c in "0123456789abcdef" for c in digest)
        )
        n.require(
            getattr(args, "resume_baseline_input", None) is None
            and getattr(args, "resume_baseline_sha256", None) is None
        )
    n.require(
        not any(
            getattr(args, key, None)
            for key in ("taxonomy", "final_taxonomy", "executor_command", "item_key")
        )
    )
    revisions = getattr(args, "max_revision_rounds", 1)
    n.require(type(revisions) is int and revisions in (0, 1))
    n.require(getattr(args, "memory_project_comment", None) is None)
    library = os.environ.get("ZOTERO_LIBRARY_ID", "")
    n.require(re.fullmatch(r"[1-9][0-9]{0,19}", library) is not None)
    return library


def declared_roots(args, library):
    """Only explicit roots plus roots indexed by the explicit owned store."""
    roots = {str(n.safe_path(args.output_dir))}
    roots.update(str(n.safe_path(p)) for p in getattr(args, "retained_roots", ()) or ())
    namespace = n.safe_path(args.taxonomy_store) / "paper-lifecycle-ownership"
    for path in namespace.glob(library + "-*.json"):
        entry = n.load(path)
        n.require(entry["library_id"] == library)
        roots.add(str(n.safe_path(entry["output_dir"])))
        for successor_path in (namespace / (path.stem + ".successors")).glob("*.json"):
            successor = n.load(successor_path)["successor"]
            n.require(successor["library_id"] == library)
            roots.add(str(n.safe_path(successor["output_dir"])))
    n.require(len(roots) <= 128)
    return tuple(sorted(roots))


def selection_bounds(args, library, retained):
    if getattr(args, "scope_manifest", None) is not None:
        from millefeuille.domain.full_scope_selection import load_scope_manifest
        from millefeuille.domain.native_full_scope_campaign import (
            selection_bounds as explicit_bounds,
        )

        return explicit_bounds(
            load_scope_manifest(args.scope_manifest), library, args.max_items
        )
    # This is the selector's existing bounded scan cap, not a new grant/cost limit.
    scan_limit = getattr(args, "scan_limit", 10000)
    n.require(type(scan_limit) is int and args.max_items <= scan_limit <= 100000)
    return {
        "tag": args.tag,
        "library_id": library,
        "selection_limit": args.max_items,
        "scan_limit": scan_limit,
        "retained_scope": retained,
        "exclude_tags": tuple(getattr(args, "exclude_tags", ()) or ()),
    }


def operator_config(args, library):
    result = {
        "tag": args.tag,
        "library_id": library,
        "output_dir": str(n.safe_path(args.output_dir)),
        "taxonomy_store": str(n.safe_path(args.taxonomy_store)),
        "shared_stop": str(
            n.safe_path(
                getattr(args, "shared_stop", None) or (Path(args.output_dir) / "PAUSE")
            )
        ),
        "writeback": True,
        "keep_pdf": getattr(args, "keep_pdf", False),
        "memory_dir": None
        if getattr(args, "memory_dir", None) is None
        else str(n.safe_path(args.memory_dir)),
        "memory_project_comment": getattr(args, "memory_project_comment", None),
        "max_revision_rounds": getattr(args, "max_revision_rounds", 1),
        "historical_taxonomy": [
            str(n.safe_path(p)) for p in getattr(args, "historical_taxonomy", ())
        ],
    }
    if getattr(args, "scope_manifest", None) is not None:
        from millefeuille.domain.full_scope_selection import reference

        result.update(
            selection_mode="explicit-scope",
            scope_manifest=reference(args.scope_manifest),
            prior_results=[reference(p) for p in getattr(args, "prior_results", ())],
        )
    return result


def runtime_config(args, library, *, intent=None):
    """Project validated ORIGINAL-intent runtime bounds before guard capture."""
    config = operator_config(args, library)
    for field in ("batch_size", "concurrency"):
        value = getattr(args, field)
        n.require(type(value) is int and value > 0)
        if intent is not None:
            n.require(intent[field] == value)
    n.require(args.concurrency <= args.batch_size <= args.max_items)
    return {
        **config,
        "batch_size": args.batch_size,
        "concurrency": args.concurrency,
        "stage_scheduler": "parallel-eventual-taxonomy/v1",
        "review_concurrency": args.concurrency,
    }


def native_pdf_inputs(
    args, intent_ref, selection_ref, passive, *, terminal_observation=None
):
    """Authenticate actual immutable PDF input before an irreversible handoff."""
    from millefeuille.domain.parallel_stage_receipts import checked

    path = getattr(args, "pdf_readmission_plan", None)
    digest = getattr(args, "pdf_readmission_plan_sha256", None)
    n.require((path is None) == (digest is None))
    if path is None:
        return None, set()
    n.require(
        type(digest) is str
        and len(digest) == 64
        and all(c in "0123456789abcdef" for c in digest)
    )
    reference = {"path": str(n.safe_path(path)), "sha256": digest}
    proposed = checked(reference)  # actual fixed0600 reader; never relax it
    n.require(
        proposed["intent"] == intent_ref and proposed["selection"] == selection_ref
    )
    if terminal_observation is not None:
        from millefeuille.domain.ordinary_stopped_terminal import revalidate

        revalidate(terminal_observation)
        facts = terminal_observation.facts
        n.require(
            facts["pdf_plan"] == reference
            and facts["intent"] == intent_ref
            and facts["selection"] == selection_ref
        )
        n.require(
            set(proposed["required_admission_keys"])
            == set(facts["historical_admissions"])
            <= set(facts["passive_keys"])
        )
        return reference, set()
    candidates = proposed["required_admission_keys"]
    n.require(type(candidates) is list and all(type(key) is str for key in candidates))
    n.require(
        len(candidates) == len(set(candidates)) and set(candidates) <= set(passive)
    )
    n.require(
        all(
            passive[key]["status"] == "ineligible-before-provider"
            and passive[key].get("outcome") != "UNKNOWN"
            for key in candidates
        )
    )
    return reference, set(candidates)


def invocation_integrity(
    config,
    rows,
    roots,
    refs,
    intent_ref,
    workers,
    retained=None,
    custody=None,
    current_key=None,
    entered=None,
):
    """Validate real input custody and held/completed ownership, not a grant."""
    from millefeuille.cli.deferred_batch import checked, state_ref
    from millefeuille.domain.pipeline_guards import check_pause
    from millefeuille.domain.pipeline_resources import check

    if retained is not None:
        from millefeuille.domain.ordinary_retained import validate

        native_progress(
            "admission", "started", stage="admission-custody", item_key=current_key
        )
        validate(retained, custody, current_key, entered)
        native_progress(
            "admission", "completed", stage="admission-custody", item_key=current_key
        )
    for reference in refs:
        n.require(state_ref(reference["path"]) == reference)
        checked(reference)
    check_pause(Path(config["shared_stop"]))
    check_pause(Path(config["output_dir"]) / "PAUSE")
    check(config["output_dir"], config["taxonomy_store"], workers, 1)
    for row in rows:
        key = row["item_key"]
        if retained is not None and key in retained.get("campaign_passive", ()):
            n.require(
                config.get("selection_mode") == "explicit-scope" and current_key != key
            )
            passive_fence = retained.get("campaign_passive_fences", {}).get(key)
            path = (
                Path(config["taxonomy_store"])
                / "paper-lifecycle-ownership"
                / (config["library_id"] + "-" + key + ".json")
            )
            if passive_fence is None:
                n.require(not path.exists() and not path.is_symlink())
            else:
                n.require(state_ref(path) == passive_fence)
            continue
        for root in roots:
            if (
                root != config["output_dir"]
                and config.get("selection_mode") != "explicit-scope"
            ):
                n.require(
                    not (
                        Path(root) / ("user-" + config["library_id"] + "-" + key)
                    ).exists()
                )
        namespace = Path(config["taxonomy_store"]) / "paper-lifecycle-ownership"
        fence = namespace / (config["library_id"] + "-" + key + ".json")
        n.require(fence.exists())
        if config.get("selection_mode") == "explicit-scope":
            from millefeuille.domain.native_full_scope_campaign import effective_fence

            actual, successor_refs = effective_fence(config, key, intent_ref)
            for successor_ref in successor_refs:
                n.require(state_ref(successor_ref["path"]) == successor_ref)
        else:
            actual = n.load(fence)
        n.require(actual["output_dir"] == config["output_dir"])
        n.require(actual["authority_sha256"] == intent_ref["sha256"])


def invocation_admission(
    config,
    rows,
    roots,
    refs,
    deadline,
    intent_ref,
    workers,
    retained=None,
    custody=None,
    current_key=None,
    entered=None,
):
    from millefeuille.domain.native_credential_epochs import (
        CredentialEpochBoundaryRequired,
        NativeCredentialEpochs,
    )
    from millefeuille.domain.pipeline_guards import Paused, check_pause

    def expiry():
        return (
            deadline.pinned_expiry()
            if type(deadline) is NativeCredentialEpochs
            else deadline
        )

    if time.time() >= expiry():
        if type(deadline) is NativeCredentialEpochs:
            deadline.request()
            raise CredentialEpochBoundaryRequired()
        raise Paused(
            "ordinary credential epoch expired before admission",
            reason="CREDENTIAL_GENERATION_EXPIRED",
        )
    check_pause(Path(config["shared_stop"]))
    check_pause(Path(config["output_dir"]) / "PAUSE")
    invocation_integrity(
        config,
        rows,
        roots,
        refs,
        intent_ref,
        workers,
        retained,
        custody,
        current_key,
        entered,
    )
    if time.time() >= expiry():
        if type(deadline) is NativeCredentialEpochs:
            deadline.request()
            raise CredentialEpochBoundaryRequired()
        raise Paused(
            "ordinary credential epoch expired during admission",
            reason="CREDENTIAL_GENERATION_EXPIRED",
        )


_NATIVE_ROOT_LOCKS = {}


def _native_lock_custody(info):
    # This fixed-operation observation includes atime as well as native FULL9.
    fields = (
        "dev",
        "ino",
        "mode",
        "nlink",
        "uid",
        "gid",
        "size",
        "atime_ns",
        "mtime_ns",
        "ctime_ns",
    )
    return {field: str(getattr(info, "st_" + field)) for field in fields}


def native_root_lock_identity(fd, root):
    import stat

    from millefeuille.domain.parallel_stage_receipts import _actor

    n.require(type(fd) is int and fd in _NATIVE_ROOT_LOCKS)
    value = _NATIVE_ROOT_LOCKS[fd]
    path = Path(root) / "parallel-stage-owner.lock"
    n.require(value["root"] == str(Path(root)) and value["actor"] == _actor())
    info, named = os.fstat(fd), os.lstat(path)
    n.require(
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_size == 0
    )
    n.require(
        _native_lock_custody(info) == _native_lock_custody(named) == value["custody"]
    )
    detail = Path("/proc/self/fdinfo/" + str(fd)).read_text()
    n.require(
        any(
            "FLOCK" in line and "WRITE" in line and str(os.getpid()) in line.split()
            for line in detail.splitlines()
            if line.startswith("lock:")
        )
    )
    return {
        "dev": value["custody"]["dev"],
        "ino": value["custody"]["ino"],
        "actor": dict(value["actor"]),
        "path": str(path),
        "custody": dict(value["custody"]),
        "observational": value["observational"],
    }


@contextmanager
def root_lock(root, *, create=True):
    """Same native owner lock. create=False NEVER creates or repairs a control.

    Capture before open, compare named path/fd/full10 after acquisition, each
    identity call, and release. Missing, replaced, linked or changed denies.
    Normal live creation is a separate explicit branch, not an exists fallback.
    """
    n.require(type(create) is bool)
    root = Path(root)
    path = root / "parallel-stage-owner.lock"
    before = None if create else _native_lock_custody(os.lstat(path))
    flags = os.O_NOFOLLOW | os.O_NOATIME | os.O_CLOEXEC | os.O_NONBLOCK
    if create:
        fd = os.open(path, flags | os.O_CREAT | os.O_RDWR, 0o600)
    else:
        fd = os.open(path, flags | os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        from millefeuille.domain.parallel_stage_receipts import _actor

        custody = _native_lock_custody(os.fstat(fd))
        if not create:
            n.require(custody == before)
        _NATIVE_ROOT_LOCKS[fd] = {
            "root": str(root),
            "custody": custody,
            "actor": _actor(),
            "observational": not create,
        }
        native_root_lock_identity(fd, root)
        try:
            yield fd
        finally:
            native_root_lock_identity(fd, root)
    finally:
        _NATIVE_ROOT_LOCKS.pop(fd, None)
        os.close(fd)


def full_report(config, items, report_module):
    observations, errors = {}, {}
    for item in items:
        key = item["item_key"]
        try:
            paper = Path(config["output_dir"]) / (
                "user-" + config["library_id"] + "-" + key
            )
            if item.get("current_outcome_receipt") is not None:
                from millefeuille.domain.native_prior_publication import (
                    verify_current_outcome,
                )

                verify_current_outcome(item["current_outcome_receipt"])
                observations[key] = {
                    "processed": True,
                    "published": True,
                    "independently_verified": True,
                    "unknown_effect_count": 0,
                    "actual_usage": {},
                    "current_provider_calls": 0,
                    "historical_success_validated": True,
                    "current_final_epoch_complete": False,
                }
                continue
            runs = list((paper / "runs").glob("*"))
            if not runs:
                continue
            n.require(len(runs) == 1)
            observations[key] = (
                report_module.native_paper(
                    item["native_stage_receipt"], store=Path(config["taxonomy_store"])
                )
                if item.get("native_stage_receipt") is not None
                else report_module.paper(runs[0], store=Path(config["taxonomy_store"]))
            )
        except Exception as error:
            errors[key] = {
                "status": "reporting-unavailable",
                "unknown_effect_count": "UNKNOWN",
                "exception_locations": report_module.exception_locations(error),
            }
    aggregation_error = None
    try:
        totals = report_module.aggregate_outcomes(items, observations)
    except Exception as error:
        aggregation_error = report_module.exception_locations(error)
        totals = {
            "processed_items": sum(
                v["processed"] is True for v in observations.values()
            ),
            "published_items": sum(
                v["published"] is True for v in observations.values()
            ),
            "independently_verified_items": sum(
                v["independently_verified"] is True for v in observations.values()
            ),
            "actual_usage": {k: v["actual_usage"] for k, v in observations.items()},
            "actual_cost": "UNKNOWN",
        }
    if errors or aggregation_error is not None:
        totals["unknown_provider_items"] = "UNKNOWN"
        totals["unknown_provider_effects"] = "UNKNOWN"
        totals["actual_usage"].update(dict.fromkeys(errors, "UNKNOWN"))
    return dict(
        per_item_observations=observations,
        per_item_reporting_errors=errors,
        reporting_aggregation_error=aggregation_error,
        reporting_complete=not errors and aggregation_error is None,
        **totals,
    )


@evidence_reads
def execute(args):
    """Own one invocation credential scope, discovery through all final readback."""
    from millefeuille.credentials import command_credential_scope

    native_progress("startup", "started", stage="option-validation")
    library = validate_options(args)
    native_progress("startup", "completed", stage="option-validation")
    from millefeuille.domain.request_recovery import _normal_stage_scope, _root
    from millefeuille.domain.tag_selection import (
        capture_retained_scope,
        select_tagged,
        validate_selection,
    )

    _normal_stage_scope(_root(n.safe_path(args.output_dir)))
    roots = declared_roots(args, library)
    if getattr(args, "resume_plan", None) is not None:
        native_progress("startup", "started", stage="readonly-plan")
        from millefeuille.domain.ordinary_mixed_resume import plan

        root = n.safe_path(args.output_dir)
        n.require((root / "parallel-stage-owner.lock").is_file())
        with root_lock(root, create=False) as root_owner_fd:
            from millefeuille.cli.batch_process import terminal_readonly_plan_request
            from millefeuille.domain.ordinary_stopped_terminal import (
                plan as terminal_plan,
            )
            from millefeuille.domain.ordinary_stopped_terminal import (
                terminal_plan_candidate,
            )

            if terminal_readonly_plan_request(args):
                n.require(
                    terminal_plan_candidate(args)
                )  # mismatched source NEVER falls through
                return terminal_plan(args, library, roots, root_owner_fd=root_owner_fd)
            return plan(args, library, roots, root_owner_fd=root_owner_fd)
    with ExitStack() as ownership:
        root_owner_fd = None
        if args.live:
            root = n.safe_path(args.output_dir)
            n.require(root.exists() or root.parent.exists())
            if getattr(args, "continue_invocation", None) is not None:
                n.require(root.is_dir() and not root.is_symlink())
                n.require((root / "parallel-stage-owner.lock").is_file())
            else:
                root.mkdir(mode=0o700, parents=True, exist_ok=True)
            # Own namespace creation precedes the ONE original selection census.
            # Keep this lock through credential closure, worker drain and finals.
            native_progress("startup", "started", stage="root-lock")
            root_owner_fd = ownership.enter_context(
                root_lock(
                    root,
                    create=(
                        getattr(args, "continue_invocation", None) is None
                        and not (
                            getattr(args, "scope_manifest", None) is not None
                            and (root / "parallel-stage-owner.lock").exists()
                        )
                    ),
                )
            )
            native_progress("startup", "completed", stage="root-lock")
        if getattr(args, "scope_manifest", None) is not None:
            from millefeuille.domain.native_full_scope_campaign import execute_locked

            with command_credential_scope(args, "process") as owner:
                return execute_locked(args, library, owner, roots, root_owner_fd)
        from millefeuille.domain import ordinary_nested_binding_resume as nested

        if nested.candidate(args):
            nested.prepare_inputs(args)
            if not args.pre_effect_reconciliation:
                nested.prepare_live_plan(
                    args, library, roots, root_owner_fd=root_owner_fd
                )
        requested = getattr(args, "continue_invocation", None) is not None
        n.require(
            requested == (getattr(args, "pre_effect_reconciliation", None) is not None)
        )
        if requested:
            n.require(args.live and args.writeback)
            from millefeuille.domain.ordinary_continue import (
                json_reference,
                reconcile,
                state_ref,
            )
            from millefeuille.domain.pipeline_guards import (
                create_pause,
                marker_identity,
            )

            owner = None
            if getattr(args, "resume_metadata_only", False) or nested.candidate(args):
                early_plan = json_reference(state_ref(args.pre_effect_reconciliation))
                if early_plan.get("metadata_only_recovery", {}).get("schema") in (
                    "millefeuille-native-stopped-six-seed-recovery/v1",
                    "millefeuille-native-nested-first-binding-recovery/v1",
                ):
                    # This lane already has an exact native stop. The schema only
                    # selects metadata preparation, never cold-proof acceptance.
                    n.require(marker_identity(root / "PAUSE") == early_plan["pause"])
                    owner = ownership.enter_context(
                        command_credential_scope(
                            args, "process", _defer_metadata_pin=True
                        )
                    )
                    n.require(owner is not None)
                    native_progress("startup", "started", stage="credential-metadata")
                    owner.prepare_generation()  # Metadata/FDs only, no stage values.
                    native_progress("startup", "completed", stage="credential-metadata")
            native_progress("startup", "started", stage="reconciliation")
            continuation = reconcile(args, library, roots, root_owner_fd=root_owner_fd)
            native_progress("startup", "completed", stage="reconciliation")
            if continuation.get("mixed_plan", {}).get("terminal_recovery") is not None:
                from millefeuille.domain.retained_native_metadata import (
                    historical_sources,
                )

                ownership.enter_context(
                    historical_sources(
                        continuation["mixed_plan"]["terminal_recovery"]["facts"][
                            "reader_descriptors"
                        ]
                    )
                )
            if getattr(args, "resume_metadata_only", False) or nested.candidate(args):
                from millefeuille.domain.ordinary_metadata_resume import normalize_stop
                from millefeuille.domain.retained_native_metadata import (
                    historical_sources,
                )

                recovery = continuation["mixed_plan"]["metadata_only_recovery"]
                if recovery["schema"] not in (
                    "millefeuille-native-nested-first-binding-recovery/v1",
                    "millefeuille-native-post-first-binding-recovery/v1",
                    "millefeuille-native-stopped-six-seed-recovery/v1",
                ):
                    ownership.enter_context(
                        historical_sources([recovery["historical_source"]])
                    )
                # Post-binding keeps the authenticated full terminal reader chain
                # already installed above, not the historical F7 singleton.
                native_progress("startup", "started", stage="stop-normalization")
                normalize_stop(
                    continuation
                )  # AFTER full cold proof, BEFORE stage secrets
                native_progress("startup", "completed", stage="stop-normalization")
            from millefeuille.domain.ordinary_mixed_resume import (
                validate_passive_context,
            )

            native_progress("startup", "started", stage="passive-validation")
            validate_passive_context(continuation)
            native_progress("startup", "completed", stage="passive-validation")
            from millefeuille.domain.ordinary_mixed_resume import (
                baseline_admission_lock,
            )

            native_progress("startup", "started", stage="baseline-admission")
            with baseline_admission_lock(continuation) as baseline_lease:
                native_progress("startup", "completed", stage="baseline-admission")
                if owner is None:
                    owner = ownership.enter_context(
                        command_credential_scope(args, "process")
                    )
                try:
                    return execute_selected(
                        args,
                        library,
                        owner,
                        roots,
                        continuation["snapshot"],
                        continuation["bounds"],
                        continuation=continuation,
                        baseline_lease=baseline_lease,
                    )
                except BaseException:
                    create_pause(Path(args.output_dir) / "PAUSE")
                    raise
        owner = ownership.enter_context(command_credential_scope(args, "process"))
        native_progress("startup", "started", stage="retained-scope")
        retained = capture_retained_scope(
            library_id=library, roots=roots, taxonomy_store=args.taxonomy_store
        )
        native_progress("startup", "completed", stage="retained-scope")
        n.require(retained["alias_eligibility_complete"] is True)
        bounds = selection_bounds(args, library, retained)
        snapshot = asyncio.run(select_tagged(**bounds))
        if snapshot["complete"] is not True:
            return {
                "status": "selection-incomplete-no-execution",
                "selection_counts": snapshot["counts"],
                "exit_code": 2,
            }
        validate_selection(snapshot, **bounds)
        if not args.live:
            return {
                "status": "planned-not-executed"
                if snapshot["candidates"]
                else "empty-selection",
                "selection_counts": snapshot["counts"],
                "selected_count": len(snapshot["candidates"]),
                "provider_calls": 0,
                "pdf_downloads": 0,
                "writeback_calls": 0,
                "runtime_acceptance": "not-claimed",
                "exit_code": 0 if snapshot["candidates"] else 1,
            }
        if not snapshot["candidates"]:
            return {"status": "empty-selection", "selected_count": 0, "exit_code": 1}
        return execute_selected(args, library, owner, roots, snapshot, bounds)


def adopted_custody(downloads):
    """Same actual initial custody state, no actor/admission capability minted."""
    from millefeuille.domain.ordinary_retained import Custody

    custody = Custody()
    entered = set()
    for key, value in downloads.items():
        custody[key] = {**value["files"], **value["directories"]}
        entered.add(key)
        if "passive_checkpoint" in value:
            custody.frozen.add(key)
        if value.get("final_checkpoint", {}).get("mode") in (
            "retirement-complete-final-pending",
            "completed-preserved",
        ):
            custody.retired.add(key)
    return custody, entered


def execute_selected(
    args,
    library,
    owner,
    roots,
    snapshot,
    bounds,
    *,
    continuation=None,
    baseline_lease=None,
    campaign=None,
    cold=None,
):
    """Shared engine adapter; execute() owns credentials AND the output lock."""
    from functools import partial

    from millefeuille.cli.deferred_batch import (
        coordinate,
        coordinator_membership,
        observed_overlap,
        process_args,
        science_observations,
        state_ref,
    )
    from millefeuille.cli.standalone import writeback_preflight
    from millefeuille.credentials import credential_value
    from millefeuille.domain import batch_reporting
    from millefeuille.domain import native_sdk_bridge as bridge
    from millefeuille.domain.deferred_execution import callback_scope

    if campaign is not None:
        campaign.revalidate()
    from millefeuille.domain.native_credential_epochs import NativeCredentialEpochs
    from millefeuille.domain.pipeline_guards import check_pause, fence
    from millefeuille.domain.pipeline_resources import check
    from millefeuille.domain.tag_selection import (
        capture_retained_scope,
        ordinary_bindings,
        save_selection,
        validate_selection,
    )

    # A pinned native generation is the actual expiry source; never make up a grant.
    n.require(owner is not None)
    epochs = NativeCredentialEpochs(args, owner, Path(args.output_dir))
    native_progress("startup", "started", stage="stage-credentials")
    credential_value("ZOTERO_READ_KEY", stage="discovery")
    n.require(bool(credential_value("MISTRAL_API_KEY", stage="ocr")))
    n.require(bool(credential_value("OPENAI_API_KEY", stage="decisions")))
    deadline = epochs.pinned_expiry()
    native_progress("startup", "completed", stage="stage-credentials")
    config = runtime_config(
        args, library, intent=None if continuation is None else continuation["intent"]
    )
    root, store = Path(config["output_dir"]), Path(config["taxonomy_store"])
    rows = snapshot["candidates"]
    explicit = getattr(args, "scope_manifest", None) is not None
    if explicit:
        from millefeuille.domain.full_scope_selection import bindings_for_row
        from millefeuille.domain.native_full_scope_campaign import (
            save_snapshot,
            validate_snapshot,
        )

        def ordinary_bindings(selected, *, tag, library_id):
            n.require(tag is None)
            matches = [r for r in rows if r["selected"] == selected]
            n.require(len(matches) == 1)
            return bindings_for_row(matches[0], library_id)

        save_selection, validate_selection = save_snapshot, validate_snapshot
    for row in rows:
        binding = ordinary_bindings(row["selected"], tag=args.tag, library_id=library)
        n.require(binding["item_key"] == row["item_key"])
        if explicit:
            n.require(
                binding["selection_mode"] == "explicit-scope"
                and binding["source_kind"] == row["source_kind"]
                and "tag" not in binding
            )
        else:
            for key, value in row["identity"].items():
                n.require(binding[key] == value)
            for key in (
                "item_key",
                "attachment_key",
                "tag",
                "library_type",
                "max_items",
            ):
                n.require(binding[key] == row[key])
    for path in (root, store):
        n.require(path.exists() or path.parent.exists())
    if cold is None:
        native_progress("startup", "started", stage="retained-scope")
        current = capture_retained_scope(
            library_id=library, roots=roots, taxonomy_store=store
        )
        native_progress("startup", "completed", stage="retained-scope")
        if continuation is None:
            validate_selection(snapshot, **{**bounds, "retained_scope": current})
            if campaign is None or campaign.observation is None:
                check_pause(Path(config["shared_stop"]))
            else:
                from millefeuille.domain.pipeline_guards import marker_identity

                # The old root remains separately locked/read-only. Its PAUSE is
                # never moved to the NEW campaign or exempted there.
                campaign.revalidate()
                check_pause(root / "PAUSE")
                check_pause(Path(config["shared_stop"]))
        else:
            from millefeuille.domain.ordinary_continue import current_scope

            current_scope(continuation, current)
        if continuation is None:
            check(
                root,
                store,
                args.concurrency,
                1,
                ignore_pause=False,
            )
        else:
            # Only this reconciled old stop is exempt during read-only disk preflight.
            # begin() must still archive that exact marker; later checks stay normal.
            from millefeuille.domain.pipeline_guards import marker_identity

            n.require(marker_identity(root / "PAUSE") == continuation["pause"])
            check(root, store, args.concurrency, 1, ignore_pause=True)
            n.require(marker_identity(root / "PAUSE") == continuation["pause"])
        for row in rows:
            writeback_preflight(process_args(config, row, deferred=False))
        role_refs = [state_ref(store / "initialization.json")]
        role_refs.extend(state_ref(path) for path in config["historical_taxonomy"])
        if continuation is None:
            invocation = root / "ordinary-invocations" / uuid.uuid4().hex
            invocation.mkdir(mode=0o700, parents=True)
            saved = save_selection(invocation / "selection.json", snapshot)
            selection_ref = state_ref(saved["path"])
            intent = {
                "schema": "millefeuille-ordinary-cli-intent/v1",
                "operation": "process-full",
                "live": args.live,
                "writeback": args.writeback,
                "tag": args.tag,
                "selection": selection_ref,
                "keys": [r["item_key"] for r in rows],
                "library_id": library,
                "output_dir": config["output_dir"],
                "taxonomy_store": config["taxonomy_store"],
                "roots": roots,
                "max_items": args.max_items,
                "batch_size": args.batch_size,
                "concurrency": args.concurrency,
                "expires_at": deadline,
                "role_inputs": role_refs,
                "keep_pdf": config["keep_pdf"],
                "memory_dir": config.get("memory_dir"),
                "memory_project_comment": config.get("memory_project_comment"),
                "max_revision_rounds": config["max_revision_rounds"],
            }
            if explicit:
                intent.update(
                    selection_mode="explicit-scope",
                    scope_manifest=config["scope_manifest"],
                    prior_results=config["prior_results"],
                )
            n.save_new(invocation / "intent.json", intent)
            intent_ref = state_ref(invocation / "intent.json")
        else:
            invocation = continuation["invocation"] / "continuations" / uuid.uuid4().hex
            selection_ref, intent_ref = (
                continuation["selection_ref"],
                continuation["intent_ref"],
            )
            n.require(role_refs == continuation["intent"]["role_inputs"])
        passive = (
            campaign.passive_items()
            if campaign is not None
            else {}
            if continuation is None
            else continuation.get("passive_items", {})
        )
        pdf_plan, candidates = native_pdf_inputs(
            args,
            intent_ref,
            selection_ref,
            passive,
            terminal_observation=None
            if continuation is None
            else continuation.get("_native_terminal_observation"),
        )
        # Validate the SAME coordinator contract before consuming a native handoff.
        native_progress("startup", "started", stage="coordinator-membership")
        active_passive, membership = coordinator_membership(
            {**config, "invocation_intent": intent_ref, "selection_ref": selection_ref},
            rows,
            passive,
            campaign.checkpoints()
            if campaign is not None
            else {}
            if continuation is None
            else continuation.get("final_checkpoint", {}),
            pdf_readmission_plan=pdf_plan,
            terminal_observation=None
            if continuation is None
            else continuation.get("_native_terminal_observation"),
        )
        n.require(set(membership["candidate_keys"]) == candidates)
        native_progress("startup", "completed", stage="coordinator-membership")
        from millefeuille.domain.parallel_stage_receipts import (
            historical_binding_preflight,
        )

        historical_binding_preflight(
            rows,
            campaign.checkpoints()
            if campaign is not None
            else {}
            if continuation is None
            else continuation.get("final_checkpoint", {}),
            campaign.original_args.resume_producer_source
            if campaign is not None and campaign.observation is not None
            else args.resume_producer_source
            if continuation is not None
            else Path(__file__).resolve().parents[2],
        )
        # Existing ownership fences record real invocation provenance, NOT approval.
        execution_policy = {
            "concurrency": args.concurrency,
            "max_revision_rounds": config["max_revision_rounds"],
            "selected_keys": [row["item_key"] for row in rows],
            "max_papers": len(rows),
        }
        if continuation is None:
            if campaign is None:
                fence(
                    store,
                    intent_ref["path"],
                    execution_policy["selected_keys"],
                    execution_policy,
                )
            else:
                campaign.birth(invocation, intent_ref, rows, config)
        else:
            for original_fence in continuation["fences"].values():
                n.require(state_ref(original_fence["path"]) == original_fence)
        policy = root / "PIPELINE-POLICY.json"
        # Preserve historical policy artifacts; their former controller fields are
        # not a prerequisite or permission gate for ordinary native processing.
        if not policy.exists():
            n.save_new(
                policy,
                {
                    "concurrency": args.concurrency,
                    "max_revision_rounds": config["max_revision_rounds"],
                },
            )
        if continuation is not None:
            from millefeuille.domain.ordinary_continue import FINAL_TAIL_STATE, begin

            previous_fences = {
                row["item_key"]: state_ref(
                    store
                    / "paper-lifecycle-ownership"
                    / (library + "-" + row["item_key"] + ".json")
                )
                for row in rows
            }
            n.require(previous_fences == continuation["fences"])
            native_progress("startup", "started", stage="handoff")
            begin(
                continuation,
                invocation,
                deadline,
                previous_fences,
                baseline_lease=baseline_lease,
            )
            native_progress("startup", "completed", stage="handoff")
            current = capture_retained_scope(
                library_id=library, roots=roots, taxonomy_store=store
            )
            config["held_output_dir"] = str(invocation / "held")
            Path(config["held_output_dir"]).mkdir(mode=0o700)
        events = invocation / "events"
        events.mkdir(mode=0o700)
        config["invocation_intent"] = intent_ref
        config["selection_ref"] = selection_ref
        from millefeuille.domain.ordinary_retained import (
            capture as capture_guard,
        )
        from millefeuille.domain.ordinary_retained import publishing, retiring
        from millefeuille.domain.ordinary_retained import (
            validate as settle_custody,
        )

        downloads = (
            campaign.downloads()
            if campaign is not None
            else continuation.get("downloads", {})
            if continuation is not None
            else {}
        )
        guard_scope = current
        if downloads:
            owned_papers = [Path(value["paper"]) for value in downloads.values()]
            guard_scope = {
                **current,
                "records": [
                    record
                    for record in current["records"]
                    if not any(
                        Path(record["path"]).is_relative_to(paper)
                        for paper in owned_papers
                    )
                ],
            }
        native_progress("startup", "started", stage="retained-guard")
        retained_guard = capture_guard(guard_scope, config, rows, events)
        native_progress("startup", "completed", stage="retained-guard")
        if continuation is not None:
            retained_guard["reconciled_holds"] = continuation["holds"]
            from millefeuille.domain.ordinary_retained import ref as custody_ref

            record_name = continuation.get("record_name", "not-started.json")
            field = (
                "continuation_record"
                if downloads
                or continuation.get("checkpoint") == "MIXED_WAVE_SAME_INTENT"
                else "not_started"
            )
            retained_guard[field] = custody_ref(invocation / record_name)
            if continuation.get("checkpoint") == FINAL_TAIL_STATE:
                # Original native empty directories remain immutable at every later
                # admission, settlement and PDF-retirement validation.
                retained_guard["dirs"].extend(
                    continuation["native_empty_directories"].values()
                )
                if "native_final_failure" in continuation:
                    failure = continuation["native_final_failure"]
                    retained_guard["native_final_failure"] = failure
                    retained_guard["dirs"].append(failure["directory"])
            if downloads:
                retained_guard["reservation_continuations"] = downloads
                retained_guard["continuation_history"] = [
                    *continuation["history"],
                    custody_ref(invocation / "original-PAUSE"),
                ]
        if continuation is not None and "baseline_receipt" in continuation:
            proof = continuation["mixed_plan"]["prospective_baseline"]
            from millefeuille.domain.ordinary_mixed_resume import validate_baseline

            validate_baseline(proof)
            retained_guard["pins"].extend(
                [*proof["pins"], continuation["baseline_receipt"]]
            )
            retained_guard["dirs"].extend(proof["directories"])
            retained_guard["prospective_baseline"] = continuation["baseline_receipt"]
        if (
            continuation is not None
            and "baseline_receipt" not in continuation
            and continuation.get("mixed_plan", {})
            .get("metadata_only_recovery", {})
            .get("schema")
            == "millefeuille-native-metadata-only-preserved-seed-prefix-recovery/v2"
        ):
            # Carry ONLY the SAME already-established immutable proof into this NEW
            # guard. No approve/establish call, consumed approval, old pointer pin,
            # old guard edit, old producer restoration, or prospective adoption.
            from millefeuille.domain.ordinary_mixed_resume import (
                inherited_established_baseline,
            )

            retained_guard["prospective_baseline"] = inherited_established_baseline(
                retained_guard
            )
        if (
            continuation is not None
            and continuation.get("mixed_plan", {}).get("terminal_recovery") is not None
        ):
            from millefeuille.domain.ordinary_stopped_terminal import projection

            closure = continuation["mixed_plan"]["terminal_recovery"]["closure"]
            facts = projection(closure, rows=rows, current_invocation=invocation)
            retained_guard["stopped_terminal_closure"] = closure
            retained_guard["prospective_baseline"] = facts["original_baseline_full"]
        if campaign is not None:
            campaign.decorate_guard(retained_guard, None, None)
        n.save_new(invocation / "retained-guard.json", retained_guard)
        retained_guard_ref = state_ref(
            invocation / "retained-guard.json"
        )  # canonical wire pair
        from millefeuille.domain.ordinary_retained import ref as custody_ref

        retained_guard_custody_ref = custody_ref(
            invocation / "retained-guard.json"
        )  # captured at birth
        if baseline_lease is not None:
            # Exact pointer and authority inputs are now native admission pins.
            baseline_lease.close()
        custody, entered = adopted_custody(downloads)
    else:
        # The capsule was observed under the current native owner before any
        # credential/effect admission. Never create a new intent/selection.
        from millefeuille.domain.native_campaign_checkpoint import begin

        n.require(campaign is not None and continuation is None)
        invocation = cold["invocation"]
        retained_guard = cold["guard"]
        retained_guard_custody_ref = cold["guard_ref"]
        retained_guard_ref = state_ref(invocation / "retained-guard.json")
        intent_ref = cold["value"]["intent"]
        selection_ref = cold["value"]["selection"]
        intent = n.load(intent_ref["path"])
        role_refs = intent["role_inputs"]
        expected = {
            **config,
            "invocation_intent": intent_ref,
            "selection_ref": selection_ref,
        }
        n.require(retained_guard["config"] == expected)
        config = dict(retained_guard["config"])
        custody, entered = cold["custody"], cold["entered"]
        downloads = retained_guard.get("reservation_continuations", {})
        pdf_plan = n.load(invocation / "native-stage-recipe.json").get(
            "pdf_readmission_plan"
        )
        active_passive = campaign.passive_items()
        events = Path(retained_guard["events"])
        from millefeuille.domain.ordinary_retained import publishing, retiring
        from millefeuille.domain.ordinary_retained import ref as custody_ref
        from millefeuille.domain.ordinary_retained import validate as settle_custody

        begin(cold, campaign)
    stages = (
        "discovery",
        "ocr",
        "science",
        "classification",
        "finalize",
        "review",
        "note",
        "taxonomy-tag",
        "readback",
        "retention",
    )
    fence_refs = {
        row["item_key"]: state_ref(
            store
            / "paper-lifecycle-ownership"
            / (library + "-" + row["item_key"] + ".json")
        )
        for row in rows
        if campaign is None
        or (
            store
            / "paper-lifecycle-ownership"
            / (library + "-" + row["item_key"] + ".json")
        ).exists()
    }
    refs = (selection_ref, intent_ref, *role_refs, *fence_refs.values())
    admission = partial(
        invocation_admission,
        config,
        rows,
        roots,
        refs,
        epochs,
        intent_ref,
        args.concurrency,
        retained=retained_guard,
        custody=custody,
        entered=entered,
    )
    from millefeuille.domain.deferred_final import source_pins

    wire = {
        "source_root": str(Path(__file__).resolve().parents[2]),
        "source_pins": source_pins(),
        "expires": deadline,
        "allowed_stages": stages,
        "stop_paths": [str(root / "PAUSE"), config["shared_stop"]],
        "references": (selection_ref, intent_ref, *role_refs, retained_guard_ref),
        "retained_guard": retained_guard_ref,
        "role_inputs": role_refs,
        "memory_dir": config.get("memory_dir"),
        "memory_project_comment": config.get("memory_project_comment"),
        "max_revision_rounds": config["max_revision_rounds"],
    }

    integrity = partial(
        invocation_integrity,
        config,
        rows,
        roots,
        refs,
        intent_ref,
        args.concurrency,
        retained=retained_guard,
        custody=custody,
        entered=entered,
    )

    def scope(row):
        key = row["item_key"]
        n.require(key not in custody.frozen)
        paper = root / ("user-" + library + "-" + key)
        if key in downloads:
            started = events / (key + "-start.json")
            if started.exists():
                with custody.lock:
                    custody[key].setdefault(str(started), custody_ref(started))
        if key not in entered:
            # Runs must be created by THIS actual worker after its first
            # scope entry, never adopted from a newly appeared namespace.
            n.require(not paper.exists() and not paper.is_symlink())
            entered.add(key)

        completion_only = key in custody.retired
        row_stages = ("finalize",) if completion_only else stages

        def check_admission():
            with custody.lock:
                n.require(key not in custody.retired or completion_only)
            return admission(current_key=row["item_key"])

        return callback_scope(
            check_admission,
            expires_at=epochs.pinned_expiry(),
            paper=root / ("user-" + library + "-" + row["item_key"]),
            stages=row_stages,
            roots=roots,
            wire_callback=partial(custody.wire_refs, retained_guard, entered, key),
            publish_callback=partial(publishing, retained_guard, custody, entered, key),
            retire_callback=partial(retiring, retained_guard, custody, entered, key),
            settle_callback=partial(
                settle_custody, retained_guard, custody, key, entered
            ),
            wire_bindings={
                **wire,
                "allowed_stages": row_stages,
                "references": (*wire["references"], fence_refs[row["item_key"]]),
            },
            download_context=downloads.get(key),
        )

    prior = os.environ.get(bridge.ENV)
    n.require(prior in (None, bridge.PROFILE))
    os.environ[bridge.ENV] = bridge.PROFILE
    stopped = threading.Event()
    final_record = None
    if continuation is not None and "final_checkpoint" in continuation:
        from millefeuille.domain.postrun_reuse import _ref

        final_record = _ref(invocation / continuation["record_name"])
    try:
        from millefeuille.domain.parallel_native_coordinator import NativeCoordinator
        from millefeuille.domain.parallel_native_stages import NativeStageDriver
        from millefeuille.domain.parallel_stage_receipts import (
            close_producer,
            open_producer,
            recipe,
        )

        checkpoints = (
            campaign.checkpoints()
            if campaign is not None
            else {}
            if continuation is None
            else continuation.get("final_checkpoint", {})
        )
        active_rows = [row for row in rows if row["item_key"] not in active_passive]
        native_progress(
            "startup",
            "started",
            stage="coordinator",
            selected=len(rows),
            eligible=len(active_rows),
            passive=len(active_passive),
        )
        native_recipe = (
            cold["value"]["recipe"]
            if cold is not None
            else recipe(
                invocation / "native-stage-recipe.json",
                config,
                active_rows,
                original_intent=intent_ref,
                selection=selection_ref,
                producer_source=args.resume_producer_source
                if continuation is not None
                else Path(__file__).resolve().parents[2],
                current_invocation=state_ref(invocation / "intent.json")
                if (invocation / "intent.json").exists()
                else state_ref(invocation / continuation["record_name"]),
                pdf_readmission_plan=pdf_plan,
                stopped_terminal_closure=retained_guard.get("stopped_terminal_closure"),
            )
        )
        custody.enable_parallel()
        producer = open_producer(
            retained_guard_custody_ref, custody, entered, native_recipe
        )
        try:
            with epochs.workers_scope(producer, integrity) as borrow:
                driver = NativeStageDriver(
                    producer,
                    borrow=borrow,
                    admission=admission,
                    wire=wire,
                    roots=roots,
                    deadline=deadline,
                )
                factory = NativeCoordinator(
                    producer,
                    driver,
                    active_rows,
                    checkpoints=checkpoints,
                    continuation=final_record,
                    readmission_plan=pdf_plan,
                )
                epochs.driver = driver
                if cold is not None:
                    epochs.restore_cold(cold)
                    factory.restore_cold(cold["value"]["coordinator"])
                staged = factory.callbacks()
                staged["credential_boundary"] = epochs.boundary
                staged["credential_cut_due"] = epochs.due
                native_progress("startup", "completed", stage="coordinator")
                # Establish the actual current transport epoch before either
                # independent prior GETs or the first C4 intake admission.
                epochs.boundary()
                prior_outcomes = {}
                if campaign is not None:
                    from millefeuille.domain.native_prior_publication import reconcile

                    prior_outcomes = asyncio.run(
                        reconcile(
                            campaign,
                            invocation,
                            roots,
                            admit=integrity,
                            sequence=0
                            if cold is None
                            else cold["value"]["sequence"] + 1,
                            producer=producer,
                        )
                    )
                items = coordinate(
                    config,
                    rows,
                    workers=args.concurrency,
                    wave_size=args.batch_size,
                    borrow=borrow,
                    scope=scope,
                    admission=admission,
                    events=events,
                    stopped=stopped,
                    final_checkpoints=checkpoints,
                    continuation_record=final_record,
                    passive_items=active_passive,
                    pdf_readmission_plan=pdf_plan,
                    staged=staged,
                    review_workers=args.concurrency,
                )
                items = [prior_outcomes.get(item["item_key"], item) for item in items]
        finally:
            n.require(epochs.workers == 0)
        reporting_error = None
        reporting_error_locations = []
        try:
            from millefeuille.cli.deferred_batch import preserve_prior_final_membership

            items = preserve_prior_final_membership(items, checkpoints)
            native_progress("result", "started", stage="independent-readback")
            verify_reported_publications(items, continuation)
            usage = full_report(config, items, batch_reporting)
            observations = science_observations(
                items, completed_checkpoints=checkpoints, preserved_items=active_passive
            )
            usage["science_stage_observations"] = observations
            usage["observed_parallel_science_stage"] = observed_overlap(
                [item for item in observations if item["current_paid_pair_count"] == 1]
            )
            usage["physical_sdk_request_overlap"] = "UNKNOWN"
            native_progress(
                "result",
                "completed" if usage.get("reporting_complete") is True else "failed",
                stage="independent-readback",
                verified=usage.get("independently_verified_items"),
            )
        except Exception as error:
            stopped.set()
            from millefeuille.domain.pipeline_guards import create_pause

            create_pause(root / "PAUSE")
            reporting_error = type(error).__name__
            native_progress(
                "result",
                "failed",
                stage="independent-readback",
                exception_class=reporting_error,
            )
            reporting_error_locations = batch_reporting.exception_locations(error)
            usage = {
                "per_item_observations": {},
                "actual_usage": "UNKNOWN",
                "actual_cost": "UNKNOWN",
                "independently_verified_items": 0,
                "unknown_provider_effects": "UNKNOWN",
            }
        complete = not stopped.is_set() and all(
            publication_success(i["status"]) for i in items
        )
        complete = (
            complete
            and usage["independently_verified_items"] == len(rows)
            and usage["unknown_provider_effects"] == 0
        )
        isolated_only = (
            not stopped.is_set()
            and all(
                publication_success(item["status"])
                or item.get("isolated_document_refusal") is True
                for item in items
            )
            and usage["unknown_provider_effects"] == 0
        )
        report = {
            "cleanup": bool(cleanup_counts(items)["source_pdf_retired_items"]),
            **cleanup_counts(items),
            "schema": "millefeuille-ordinary-full-batch-result/v1",
            "status": "all-completed"
            if complete
            else "completed-with-isolated-refusals"
            if isolated_only
            else "stopped-with-unresolved",
            "intent": intent_ref,
            "selection": selection_ref,
            "selection_counts": snapshot["counts"],
            "selected_count": len(rows),
            "prior_final_published_keys": sorted(
                item["item_key"]
                for item in items
                if item.get("prior_final_published") is True
            ),
            "prior_final_membership_is_current_epoch_success": False,
            "batch_size": args.batch_size,
            "concurrency": args.concurrency,
            "items": items,
            **usage,
            "automatic_retry": False,
            "pre_stage_admission_refusals": {
                reason: sum(item.get("reason") == reason for item in items)
                for reason in (
                    "CREDENTIAL_GENERATION_EXPIRED",
                    "PIPELINE_PAUSED",
                    "WORKER_GROUP_STOPPED",
                )
            },
            "admission_refusal_is_prior_effect_reconciliation": False,
            "reporting_error_class": reporting_error,
            "reporting_error_locations": reporting_error_locations,
            "runtime_acceptance": "actual-local-and-independent-readback"
            if complete
            else "not-claimed",
            "exit_code": 0 if complete else 1 if isolated_only else 2,
        }
        if campaign is not None:
            report["explicit_scope"] = {
                "parents": len(campaign.scope["input"]["parents"]),
                "scope_reference": campaign.scope["input_ref"],
                "prior_provenance": campaign.prior_payload(),
                "historical_publication_is_new_epoch_success": False,
                "cold_continuation": cold is not None,
            }
        result_path = invocation / (
            "result.json"
            if cold is None
            else "cold-result-" + str(cold["value"]["sequence"] + 1).zfill(6) + ".json"
        )
        n.save_new(result_path, report)
        if campaign is not None:
            from millefeuille.domain.native_campaign_checkpoint import emit

            report["native_cold_checkpoint"] = emit(factory, epochs)
        native_progress(
            "result",
            "returned",
            status=report["status"],
            exit_code=report["exit_code"],
            selected=len(rows),
            verified=usage.get("independently_verified_items"),
            held=sum(item.get("status") == "held-do-not-replay" for item in items),
        )
        return report
    finally:
        if "producer" in locals():
            close_producer(producer)
        if prior is None:
            os.environ.pop(bridge.ENV, None)
        else:
            os.environ[bridge.ENV] = prior
