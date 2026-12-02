"""Ordinary process option normalization, separate from strict recovery permits.

The existing deferred coordinator owns science waves and serial full finals.
This frontend must not grow a second executor or manufacture owner approvals.
"""

import argparse
import logging
from pathlib import Path


def bounded_int(lower, upper):
    def parse(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise argparse.ArgumentTypeError("expected an integer") from None
        if not lower <= number <= upper:
            raise argparse.ArgumentTypeError(f"must be between {lower} and {upper}")
        return number

    return parse


def add_batch_options(parser):
    parser.add_argument(
        "--scope-manifest",
        type=Path,
        help=(
            "Explicit parent, attachment and reading-group scope instead of --tag; "
            "native discovery refreshes complete identities before execution"
        ),
    )
    parser.add_argument(
        "--prior-result",
        dest="prior_results",
        type=Path,
        action="append",
        default=[],
        help=(
            "Genuine prior native result to authenticate and preserve in a new "
            "explicit-scope campaign (repeatable; never retry authority)"
        ),
    )
    # Console dispatch owns this data-only lifetime; these declarations expose
    # the supported options in process help, not a second data-binding route.
    protected = parser.add_mutually_exclusive_group()
    protected.add_argument(
        "--protected-recovery-source",
        type=Path,
        help=(
            "Complete private immutable historically qualified source a"
            "rchive; native extracts exact adapter data without executi"
            "ng it"
        ),
    )
    protected.add_argument(
        "--protected-recovery-input",
        type=Path,
        help=(
            "Owner-private descriptor exported by native recovery-input"
            " extract; re-authenticated against its original archive"
        ),
    )
    parser.add_argument(
        "--recover-stopped-launch",
        type=Path,
        help=(
            "Existing immutable legacy launch receipt for a closed nest"
            "ed first-binding cut; native derives custody/source inputs"
            ", never executes launcher"
        ),
    )
    parser.add_argument(
        "--recover-source",
        type=Path,
        action="append",
        default=[],
        help=(
            "Complete immutable historical source archive (repeatable);"
            " exact native recipe pins select it"
        ),
    )
    parser.add_argument(
        "--recovery-plan-dir",
        type=Path,
        help=(
            "Existing outside-output directory for native auto-generate"
            "d recovery plans; required for direct live recovery withou"
            "t --pre-effect-reconciliation"
        ),
    )
    parser.add_argument(
        "--resume-pre-handoff-denial",
        type=Path,
        help=(
            "Exact versioned denial-only original-launch/F3 two-file pr"
            "efix input; never execution authority"
        ),
    )
    parser.add_argument(
        "--resume-pre-handoff-denial-sha256",
        help="Exact SHA256 of the immutable denial descriptor",
    )
    parser.add_argument(
        "--resume-metadata-only",
        action="store_true",
        help=(
            "Explicit closed first-binding-only interrupted handoff; ne"
            "ver automatic stage retry"
        ),
    )
    parser.add_argument("--resume-metadata-guard-sha256")
    parser.add_argument("--resume-metadata-record-sha256")
    parser.add_argument("--resume-metadata-recipe-sha256")
    parser.add_argument(
        "--resume-metadata-source",
        type=Path,
        help="Complete immutable interrupted metadata producer source",
    )
    parser.add_argument(
        "--resume-metadata-custody-input",
        type=Path,
        help=(
            "Exact physical custody constraints only, never observer dispatch authority"
        ),
    )
    parser.add_argument("--resume-metadata-custody-sha256")
    parser.add_argument(
        "--resume-recipe-before-metadata",
        action="store_true",
        help=(
            "Exact 05bc pre-producer guard-shape boundary with fixed13e"
            "6/C0ef/C219 ancestry; never general retry"
        ),
    )
    parser.add_argument(
        "--resume-recipe-guard-sha256",
        help="Exact current recipe-boundary guard SHA256",
    )
    parser.add_argument(
        "--resume-recipe-record-sha256",
        help="Exact current recipe-boundary record SHA256",
    )
    parser.add_argument(
        "--resume-recipe-sha256", help="Exact current immutable recipe SHA256"
    )
    parser.add_argument(
        "--resume-recipe-source",
        type=Path,
        help="Frozen complete failed recipe-only source package",
    )
    parser.add_argument(
        "--resume-bootstrap-before-metadata",
        action="store_true",
        help=(
            "Native exact interrupted handoff before recipe/executor on"
            "ly; never arbitrary retry"
        ),
    )
    parser.add_argument(
        "--resume-bootstrap-guard-sha256",
        help="Exact actual interrupted retained-guard SHA256",
    )
    parser.add_argument(
        "--resume-bootstrap-record-sha256",
        help="Exact actual interrupted mixed-wave record SHA256",
    )
    parser.add_argument(
        "--resume-bootstrap-source",
        type=Path,
        help=(
            "Frozen exact failed bootstrap source, distinct from histor"
            "ical science producer root"
        ),
    )
    parser.add_argument(
        "--resume-plan",
        type=Path,
        help=(
            "Write a read-only mixed-wave recovery plan outside output,"
            " without live credentials/effects"
        ),
    )
    parser.add_argument(
        "--resume-source-sha256",
        help=(
            "Explicit SHA256 of current package source map for this sam"
            "e-intent successor"
        ),
    )
    parser.add_argument(
        "--resume-producer-source",
        type=Path,
        help=(
            "Frozen source root authenticating original science produce"
            "r hashes (read-only)"
        ),
    )
    parser.add_argument(
        "--resume-baseline-input",
        type=Path,
        help="Exact owner-approved prospective baseline; not historical CAS proof",
    )
    parser.add_argument(
        "--resume-baseline-sha256",
        help="Exact SHA256 of explicit prospective baseline input",
    )
    parser.add_argument(
        "--continue-invocation",
        type=Path,
        help=(
            "Continue this exact invocation or reserved download attempt after "
            "factual checkpoint reconciliation"
        ),
    )
    parser.add_argument(
        "--pre-effect-reconciliation",
        type=Path,
        help=(
            "Factual pre-provider observations with original artifact "
            "and failed-source references"
        ),
    )
    parser.add_argument(
        "--batch-size",
        type=bounded_int(1, 1000),
        default=None,
        help="Maximum items in one finite wave (distinct from total/workers)",
    )
    parser.add_argument(
        "--concurrency",
        type=bounded_int(1, 4),
        default=None,
        help="Actual concurrent science workers, 1..4; finals stay serial",
    )
    parser.add_argument(
        "--retained-root",
        dest="retained_roots",
        type=Path,
        action="append",
        default=[],
        help="Retained root to exclude (repeatable; owned store roots included)",
    )
    parser.add_argument(
        "--scan-limit",
        type=bounded_int(1, 100000),
        default=None,
        help="Discovery scan cap (default 10000; incomplete cannot execute)",
    )
    parser.add_argument(
        "--exclude-tag",
        dest="exclude_tags",
        action="append",
        default=[],
        help="Skip parents with this exact input tag (repeatable)",
    )


def _tag(parser, value, option):
    if not value or len(value) > 128 or any(ord(c) < 32 for c in value):
        parser.error(f"{option} must be nonempty, at most 128 printable characters")


def terminal_readonly_plan_request(args):
    """Pure bounded option-shape admission, NEVER native/provenance authority.

    Shared by actual CLI normalization, native validation and dispatch. All
    old metadata-only rules still govern every request outside this shape.
    """
    digest = getattr(args, "resume_source_sha256", None)
    flags = (
        "resume_metadata_only",
        "resume_recipe_before_metadata",
        "resume_bootstrap_before_metadata",
        "legacy_analysis_only",
        "defer_final",
    )
    forbidden = (
        "pre_effect_reconciliation",
        "resume_baseline_input",
        "resume_baseline_sha256",
        "resume_metadata_guard_sha256",
        "resume_metadata_record_sha256",
        "resume_metadata_recipe_sha256",
        "resume_metadata_custody_input",
        "resume_metadata_custody_sha256",
        "resume_recipe_guard_sha256",
        "resume_recipe_record_sha256",
        "resume_recipe_sha256",
        "resume_recipe_source",
        "resume_bootstrap_guard_sha256",
        "resume_bootstrap_record_sha256",
        "resume_bootstrap_source",
    )
    return (
        getattr(args, "resume_plan", None) is not None
        and bool(getattr(args, "continue_invocation", None))
        and bool(getattr(args, "resume_producer_source", None))
        and bool(getattr(args, "resume_metadata_source", None))
        and getattr(args, "live", None) is False
        and getattr(args, "writeback", None) is False
        and type(digest) is str
        and len(digest) == 64
        and all(c in "0123456789abcdef" for c in digest)
        and all(getattr(args, name, False) is False for name in flags)
        and all(getattr(args, name, None) is None for name in forbidden)
    )


def pre_handoff_denial_request(args):
    """Pure shape; real native qualifier independently authenticates all data."""
    path = getattr(args, "resume_pre_handoff_denial", None)
    digest = getattr(args, "resume_pre_handoff_denial_sha256", None)
    if path is None or not (
        type(digest) is str
        and len(digest) == 64
        and all(c in "0123456789abcdef" for c in digest)
    ):
        return False
    forbidden = (
        "resume_metadata_guard_sha256",
        "resume_metadata_record_sha256",
        "resume_metadata_recipe_sha256",
        "resume_metadata_custody_input",
        "resume_metadata_custody_sha256",
        "resume_recipe_guard_sha256",
        "resume_recipe_record_sha256",
        "resume_recipe_sha256",
        "resume_recipe_source",
        "resume_bootstrap_guard_sha256",
        "resume_bootstrap_record_sha256",
        "resume_bootstrap_source",
        "resume_baseline_input",
        "resume_baseline_sha256",
    )
    if any(getattr(args, name, None) is not None for name in forbidden) or any(
        getattr(args, name, False) is not False
        for name in (
            "resume_metadata_only",
            "resume_recipe_before_metadata",
            "resume_bootstrap_before_metadata",
            "legacy_analysis_only",
            "defer_final",
        )
    ):
        return False
    source = getattr(args, "resume_source_sha256", None)
    qualified = (
        bool(getattr(args, "continue_invocation", None))
        and bool(getattr(args, "resume_producer_source", None))
        and type(source) is str
        and len(source) == 64
        and all(c in "0123456789abcdef" for c in source)
    )
    live = (
        getattr(args, "live", None) is True
        and getattr(args, "writeback", None) is True
        and getattr(args, "resume_plan", None) is None
        and getattr(args, "pre_effect_reconciliation", None) is not None
        and getattr(args, "resume_metadata_source", None) is None
    )
    return qualified and (terminal_readonly_plan_request(args) or live)


def normalize_process_options(parser, args):
    """Validate parsed arguments before credential resolution or any I/O."""
    explicit_scope = getattr(args, "scope_manifest", None) is not None
    if explicit_scope:
        if args.tag is not None or args.exclude_tags:
            parser.error("--scope-manifest replaces --tag and --exclude-tag")
        if any(
            getattr(args, name, None)
            for name in (
                "continue_invocation",
                "pre_effect_reconciliation",
                "recover_stopped_launch",
                "resume_plan",
                "resume_pre_handoff_denial",
                "resume_metadata_only",
                "resume_recipe_before_metadata",
                "resume_bootstrap_before_metadata",
            )
        ):
            parser.error(
                "explicit scope is a new campaign with authenticated prior results, "
                "not a changed membership for an old invocation"
            )
        if args.max_items is None:
            parser.error("--scope-manifest requires an explicit --max-items bound")
    elif getattr(args, "prior_results", None):
        parser.error("--prior-result requires --scope-manifest")
    native_recover = getattr(args, "recover_stopped_launch", None) is not None
    if native_recover:
        forbidden = (
            "resume_metadata_only",
            "resume_metadata_source",
            "resume_metadata_guard_sha256",
            "resume_metadata_record_sha256",
            "resume_metadata_recipe_sha256",
            "resume_metadata_custody_input",
            "resume_metadata_custody_sha256",
            "resume_pre_handoff_denial",
            "resume_pre_handoff_denial_sha256",
            "resume_recipe_before_metadata",
            "resume_recipe_guard_sha256",
            "resume_recipe_record_sha256",
            "resume_recipe_sha256",
            "resume_recipe_source",
            "resume_bootstrap_before_metadata",
            "resume_bootstrap_guard_sha256",
            "resume_bootstrap_record_sha256",
            "resume_bootstrap_source",
            "resume_source_sha256",
            "resume_producer_source",
            "resume_baseline_input",
            "resume_baseline_sha256",
        )
        if not args.continue_invocation or any(
            getattr(args, name, None) for name in forbidden
        ):
            parser.error(
                "--recover-stopped-launch needs the actual stopped --contin"
                "ue-invocation and forbids caller-generated recovery pins/d"
                "escriptors or another recovery mode"
            )
        if (
            args.resume_plan is None
            and not args.pre_effect_reconciliation
            and not args.recovery_plan_dir
        ):
            parser.error(
                "direct stopped recovery needs --recovery-plan-dir (or an e"
                "xisting native --pre-effect-reconciliation plan)"
            )
        if args.resume_plan is None and not (args.live and args.writeback):
            parser.error(
                "stopped recovery requires --resume-plan or --live --writeback"
            )
    elif getattr(args, "recover_source", None) or getattr(
        args, "recovery_plan_dir", None
    ):
        parser.error(
            "--recover-source/--recovery-plan-dir require --recover-stopped-launch"
        )
    if any(
        getattr(args, name, None) is not None
        for name in ("resume_pre_handoff_denial", "resume_pre_handoff_denial_sha256")
    ) and not pre_handoff_denial_request(args):
        parser.error(
            "pre-handoff denial requires paired exact descriptor and st"
            "rict terminal readonly or current plan-bound live shape"
        )
    terminal_readonly = terminal_readonly_plan_request(args)
    metadata = args.resume_metadata_only
    details = [
        args.resume_metadata_guard_sha256,
        args.resume_metadata_record_sha256,
        args.resume_metadata_recipe_sha256,
        args.resume_metadata_source,
    ]
    if not terminal_readonly and (
        metadata or any(value is not None for value in details)
    ):
        import re

        if (
            not metadata
            or not args.continue_invocation
            or not args.resume_metadata_source
            or args.resume_recipe_before_metadata
            or args.resume_bootstrap_before_metadata
            or not all(
                re.fullmatch("[a-f0-9]{64}", value or "") for value in details[:3]
            )
        ):
            parser.error(
                "metadata-only requires exact current guard/record/recipe/f"
                "ull-source and excludes old recovery modes"
            )
        if (
            args.resume_baseline_input is not None
            or args.resume_baseline_sha256 is not None
        ):
            parser.error("metadata-only never rewrites a consumed baseline")
    if (
        metadata
        or args.resume_metadata_custody_input is not None
        or args.resume_metadata_custody_sha256 is not None
    ):
        import re

        if (
            not metadata
            or args.resume_metadata_custody_input is None
            or not re.fullmatch(
                "[a-f0-9]{64}", args.resume_metadata_custody_sha256 or ""
            )
        ):
            parser.error(
                "metadata-only requires exact immutable custody constraints"
                "; observations grant no authority"
            )
    if args.resume_plan is not None and (
        args.live
        or args.writeback
        or (not args.continue_invocation)
        or args.pre_effect_reconciliation
    ):
        parser.error(

                '--resume-plan requires --continue-invocation without --live/--writ'
                'eback/--pre-effect-reconciliation'

        )
    if not native_recover and (
        args.resume_plan is not None
        or args.resume_source_sha256 is not None
        or args.resume_producer_source is not None
    ):
        import re

        if (
            not args.continue_invocation
            or not args.resume_producer_source
            or not re.fullmatch("[a-f0-9]{64}", args.resume_source_sha256 or "")
        ):
            parser.error(
                "mixed-wave recovery requires --continue-invocation, --resu"
                "me-producer-source and exact --resume-source-sha256"
            )
    if (args.resume_baseline_input is None) != (args.resume_baseline_sha256 is None):
        parser.error("prospective baseline requires exact input and SHA256")
    if args.resume_baseline_input is not None:
        import re

        if (
            not args.continue_invocation
            or not args.resume_producer_source
            or not re.fullmatch("[a-f0-9]{64}", args.resume_baseline_sha256 or "")
            or not re.fullmatch("[a-f0-9]{64}", args.resume_source_sha256 or "")
        ):
            parser.error(
                "prospective baseline requires explicit same-intent source "
                "qualification"
            )
    requested_wave = args.batch_size
    requested_workers = args.concurrency
    args.max_items = (
        args.max_items if args.max_items is not None else requested_wave or 1
    )
    args.batch_size = requested_wave or args.max_items
    args.concurrency = requested_workers or min(args.batch_size, 2)
    if args.batch_size > args.max_items:
        parser.error("--batch-size cannot exceed --max-items")
    if args.concurrency > args.batch_size:
        parser.error("--concurrency cannot exceed --batch-size")
    args.bulk_process = (
        explicit_scope
        or args.max_items > 1
        or args.continue_invocation is not None
        or args.resume_plan is not None
        or requested_wave is not None
        or requested_workers is not None
        or bool(args.retained_roots)
        or bool(args.exclude_tags)
        or args.scan_limit is not None
    )
    args.scan_limit = args.scan_limit if args.scan_limit is not None else 10000
    if args.max_items > args.scan_limit:
        parser.error("--scan-limit cannot be smaller than --max-items")
    if args.bulk_process and args.tag is None and not explicit_scope:
        parser.error("bulk processing requires --tag or --scope-manifest")
    if args.tag is None and not explicit_scope:
        args.tag = "millefeuille"
    if args.tag is not None:
        _tag(parser, args.tag, "--tag")
    for tag in args.exclude_tags:
        _tag(parser, tag, "--exclude-tag")
    if args.tag in args.exclude_tags:
        parser.error("the input --tag cannot also be an --exclude-tag")
    if not args.bulk_process:
        return args
    if args.status:
        parser.error("--status remains the local exact-item retained-data command")
    if any(
        getattr(args, field) is not None
        for field in (
            "item_key",
            "attachment_key",
            "expected_item_version",
            "expected_attachment_version",
            "expected_pdf_size",
            "expected_pdf_md5",
        )
    ):
        parser.error(
            "exact-item identity options cannot be combined with bulk selection"
        )
    if args.legacy_analysis_only or args.defer_final:
        parser.error(
            "bulk process runs the full pipeline; no analysis-only/deferred stop"
        )
    if args.taxonomy or args.final_taxonomy or args.executor_command:
        parser.error(
            "bulk process uses the ordinary native SDK and clean taxonomy store"
        )
    if not args.taxonomy_store:
        parser.error("bulk process requires --taxonomy-store")
    if args.library_type != "user":
        parser.error("full bulk publication supports user libraries")
    if args.live and not args.writeback:
        parser.error("full bulk processing requires both --live and --writeback")
    if args.writeback and not args.live:
        parser.error("--writeback requires --live")
    # Existing --keep-pdf is explicit opt-in; defaults remain space-saving.
    return args


def run_batch_process(args):
    """Delegate only to the existing coordinator ordinary-core extraction.

    No alternate executor, synthetic permit compiler or private CLI fallback.
    The released API owns one credential scope for discovery through readback.
    """
    from millefeuille.cli.deferred_batch import execute_ordinary

    # The coordinator owns credentials. Never log authenticated redirect URLs.
    logger = logging.getLogger("httpx")
    previous = logger.level
    logger.setLevel(logging.WARNING)
    try:
        return execute_ordinary(args)
    finally:
        logger.setLevel(previous)
