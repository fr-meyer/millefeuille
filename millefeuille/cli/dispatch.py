"""Explicit ordinary native routes; preserve canonical legacy CLI fallback."""

from importlib import import_module
import os
import sys

ROUTES = {
    "recovery-input": ("protected_recovery", "main"),
    "recovery-status": ("recovery_status", "main"),
    "process": ("standalone", "run_process_cli"),
    "auth": ("auth", "run"),
    "source-pack": ("source_pack", "run_source_pack_cli"),
    "clean-start": ("clean_start", "run_clean_start_cli"),
    "final-classification": ("final_classification", "run_final_classification_cli"),
    "standalone-retention": ("standalone_retention", "run_standalone_retention_cli"),
    "paper-card": ("paper_cards", "run_paper_card_cli"),
    "taxonomy-store": ("taxonomy_store", "run_taxonomy_store_cli"),
    "decisions-classify": (
        "decisions_classification",
        "run_decisions_classification_cli",
    ),
    "standalone-writeback": ("standalone_writeback", "run_standalone_writeback_cli"),
    "standalone-taxonomy-tags": (
        "standalone_taxonomy_tags",
        "run_standalone_taxonomy_tags_cli",
    ),
}


def _observed_process(module, function, argv):
    """Observe the existing direct process call; never control its lifecycle."""
    from millefeuille.utils.progress import native_progress

    native_progress("startup", "started", stage="cli-load")
    try:
        code = getattr(import_module("millefeuille.cli." + module), function)(argv)
    except SystemExit as error:
        code = (
            error.code if type(error.code) is int else (0 if error.code is None else 2)
        )
        native_progress(
            "terminal", "returned" if code == 0 else "stopped", exit_code=code
        )
        raise
    except BaseException as error:
        native_progress(
            "terminal",
            "interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
            exception_class=type(error).__name__,
        )
        raise
    native_progress("terminal", "returned" if code == 0 else "stopped", exit_code=code)
    return code


def _dispatch(args):
    if args and args[0] == "notion-table":
        from millefeuille.cli.notion_table import main

        return main(args[1:])
    if args and args[0] == "batch":
        from millefeuille.cli.batch import main

        return main(args[1:])
    if args and args[0] == "native-sdk":
        from millefeuille.cli.native_sdk import main

        return main(args[1:])
    if args and args[0] in ROUTES:
        # Profile selection is not credential authority. The actual CLI parser
        # still determines operation/stages before command_credential_scope.
        # Let argparse own help, without changing scientific execution state.
        if "--help" not in args[1:] and "-h" not in args[1:]:
            profile = os.environ.setdefault(
                "MILLEFEUILLE_EXECUTION_PROFILE", "native-sdk-bridge/v1"
            )
            if profile != "native-sdk-bridge/v1":
                print("ORDINARY_NATIVE_PROFILE_REQUIRED", file=sys.stderr)
                if args[0] == "process":
                    from millefeuille.utils.progress import native_progress

                    native_progress(
                        "terminal", "stopped", stage="cli-load", exit_code=2
                    )
                return 2
        module, function = ROUTES[args[0]]
        if args[0] == "process" and "--help" not in args[1:] and "-h" not in args[1:]:
            return _observed_process(module, function, args[1:])
        return getattr(import_module("millefeuille.cli." + module), function)(args[1:])
    from millefeuille.cli.main import entrypoint as legacy_entrypoint

    return legacy_entrypoint()


def entrypoint():
    args = sys.argv[1:]
    if not args or args[0] not in ROUTES:
        return _dispatch(args)
    from millefeuille.domain.protected_recovery import (
        ProtectedRecoveryError,
        command_scope,
    )

    try:
        with command_scope(args[1:]) as remaining:
            return _dispatch([args[0], *remaining])
    except ProtectedRecoveryError as exc:
        import json

        result = {
            "status": "blocked-no-retry",
            "stage": "protected-recovery-input",
            "exception_class": type(exc).__name__,
            "execution_authority": False,
        }
        if isinstance(exc, ProtectedRecoveryError):
            result["reason"] = str(exc)
        print(json.dumps(result, sort_keys=True))
        return 2
