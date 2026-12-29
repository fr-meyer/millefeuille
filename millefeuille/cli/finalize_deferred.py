"""Verify retained science, or explicitly finalize once; no historical permits."""

import argparse
import json
import logging
import os
from pathlib import Path
import sys

from millefeuille.domain.deferred_final import finalize, process_args, verify


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--taxonomy-store", type=Path, required=True)
    parser.add_argument("--memory-dir", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--writeback",
        action="store_true",
        help="Explicitly include ordinary review/note/tag publication",
    )
    parser.add_argument("--historical-taxonomy", type=Path, action="append", default=[])
    parser.add_argument("--max-revision-rounds", type=int, choices=(0, 1), default=1)
    args = parser.parse_args(argv)
    try:
        if not args.live:
            if args.writeback:
                raise ValueError("writeback requires live")
            receipt = verify(args.receipt)
            print(
                json.dumps(
                    {
                        "status": "verified-science-ready-not-final",
                        "provider_calls": 0,
                        "files_written": 0,
                        "execution_authority": False,
                        "source_bound": receipt["schema_version"].endswith("/v2"),
                    }
                )
            )
            return 0
        receipt = verify(args.receipt)
        if receipt["schema_version"] != "millefeuille-deferred-science/v2":
            raise ValueError("historical receipt is not ordinary execution authority")
        from millefeuille.domain.request_recovery import _normal_stage_scope, _root

        _normal_stage_scope(_root(args.receipt.parent))
        # Native selection only. Never silently fall back to another backend.
        from millefeuille.domain.native_sdk_bridge import ENV, PROFILE

        if os.environ.get(ENV, PROFILE) != PROFILE:
            raise ValueError("ordinary native profile required")
        prior = os.environ.get(ENV)
        os.environ[ENV] = PROFILE
        level = logging.getLogger("httpx").level
        logging.getLogger("httpx").setLevel(logging.WARNING)
        try:
            from millefeuille.credentials import command_credential_scope

            scope_args = process_args(
                receipt, args.taxonomy_store, writeback=args.writeback
            )
            with command_credential_scope(scope_args, "process"):
                result = finalize(
                    args.receipt,
                    args.taxonomy_store,
                    writeback=args.writeback,
                    historical=args.historical_taxonomy,
                    memory_dir=args.memory_dir,
                    max_revision_rounds=args.max_revision_rounds,
                )
            print(
                json.dumps(
                    {
                        "status": result["status"],
                        "writeback": args.writeback,
                        "local_pdfs_retained": True,
                        "automatic_retry": False,
                    }
                )
            )
            return 0
        finally:
            logging.getLogger("httpx").setLevel(level)
            if prior is None:
                os.environ.pop(ENV, None)
            else:
                os.environ[ENV] = prior
    except Exception as exc:
        print(
            json.dumps(
                {"status": "blocked-no-retry", "exception_class": type(exc).__name__}
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
