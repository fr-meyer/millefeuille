"""Explicit native SDK metadata inventory, without auth or provider imports."""

import argparse
import json
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="millefeuille native-sdk")
    commands = parser.add_subparsers(dest="operation", required=True)
    command = commands.add_parser(
        "inventory",
        help="Inventory public SDK and worker bytes; no auth or qualification",
    )
    command.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        from millefeuille.domain.native_sdk_inventory import inventory

        result = inventory(args.output)
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "INVENTORY_BLOCKED_NOT_QUALIFIED",
                    "exception_class": type(exc).__name__,
                }
            ),
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
