"""Reviewed additive taxonomy tag, using ordinary public writeback credentials."""

import argparse
import asyncio
import json
import sys


def run_standalone_taxonomy_tags_cli(argv=None):
    parser = argparse.ArgumentParser(prog="millefeuille standalone-taxonomy-tags")
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--item-key", required=True)
    parser.add_argument("--library-id", required=True)
    parser.add_argument("--approval-manifest", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)
    try:
        from millefeuille.domain.standalone_taxonomy_tags import execute, prepare

        c = prepare(
            args.run_dir,
            args.item_key,
            args.library_id,
            args.approval_manifest,
            args.tag,
        )
        if args.live:
            from millefeuille.credentials import command_credential_scope

            # The existing writeback command's exact Zotero stage allowlist.
            with command_credential_scope(args, "standalone-writeback"):
                result = asyncio.run(execute(c, live=True))
        else:
            result = asyncio.run(execute(c))
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {"status": "needs-review", "exception_class": type(exc).__name__}
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(run_standalone_taxonomy_tags_cli())
