"""Product-native export of protected historical data; no credential access."""

import argparse
import json
from pathlib import Path


def main(argv=None):
    from millefeuille.domain.protected_recovery import (
        write_descriptor,
        SCHEMA,
        ProtectedRecoveryError,
    )

    parser = argparse.ArgumentParser(prog="millefeuille recovery-input")
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser(
        "extract",
        help=(
            'Extract authenticated private adapter data without executi'
            'ng historical code'
        ),
    )
    export.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Complete private immutable historically qualified source archive",
    )
    export.add_argument(
        "--output",
        type=Path,
        required=True,
        help=(
            'New descriptor in an existing owner-private directory (nev'
            'er the source/public package)'
        ),
    )
    args = parser.parse_args(argv)
    try:
        path = write_descriptor(args.source, args.output)
        print(
            json.dumps(
                {
                    "status": "protected-recovery-input-written",
                    "schema": SCHEMA,
                    "path": str(path),
                    "execution_authority": False,
                },
                sort_keys=True,
            )
        )
        return 0
    except (
        ProtectedRecoveryError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        SyntaxError,
        RecursionError,
    ) as exc:
        value = {
            "status": "blocked-no-retry",
            "stage": "protected-recovery-input",
            "exception_class": type(exc).__name__,
            "execution_authority": False,
        }
        if isinstance(exc, ProtectedRecoveryError):
            value["reason"] = str(exc)
        print(json.dumps(value, sort_keys=True))
        return 2
