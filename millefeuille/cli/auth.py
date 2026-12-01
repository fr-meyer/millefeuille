"""Native, explicit configuration/status/refresh interface; no secret output."""

import argparse
import json
from pathlib import Path

from millefeuille.credential_provisioning import load_config, refresh, status
from millefeuille.credentials import CredentialError


def run(argv):
    parser = argparse.ArgumentParser(
        prog="millefeuille auth",
        description=(
            "Inspect generation metadata without secret reads, or expli"
            "citly refresh through configured metadata-rest."
        ),
    )
    commands = parser.add_subparsers(dest="operation", required=True)
    inspect = commands.add_parser(
        "status",
        help="Read-only metadata/FD validation; no network or stage secret values",
    )
    inspect.add_argument(
        "--config", type=Path, required=True, help="Protected native auth configuration"
    )
    acquire = commands.add_parser(
        "refresh", help="Provision through the configured qualified metadata-rest route"
    )
    acquire.add_argument(
        "--config", type=Path, required=True, help="Protected native auth configuration"
    )
    acquire.add_argument(
        "--legacy-transition",
        type=Path,
        help=(
            "Explicit previously approved protected transition; never a"
            "pplied automatically"
        ),
    )
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        result = (
            status(config)
            if args.operation == "status"
            else refresh(config, legacy_transition=args.legacy_transition)
        )
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 0
    except CredentialError as error:
        code = error.code
    except Exception:
        code = "CREDENTIAL_AUTH_UNAVAILABLE"
    # Only fixed product codes, never chained OS/HTTP/config/provider exception text.
    allowed = {
        "CREDENTIAL_AUTH_CONFIG_INVALID",
        "CREDENTIAL_AUTH_CONFIG_UNSAFE",
        "CREDENTIAL_AUTH_UNAVAILABLE",
        "CREDENTIAL_SCOPE_DENIED",
        "CREDENTIAL_RUNTIME_UNAVAILABLE",
        "CREDENTIAL_GENERATION_UNSAFE",
        "CREDENTIAL_GENERATION_INCOMPLETE",
        "CREDENTIAL_GENERATION_EXPIRED",
        "CREDENTIAL_REFRESH_FAILED",
        "CREDENTIAL_INVALID",
        "CREDENTIAL_MISSING",
    }
    if code not in allowed:
        code = "CREDENTIAL_AUTH_UNAVAILABLE"
    action = (
        (
            "Correct the protected native config or runtime installatio"
            "n; only the configured metadata-rest route is supported."
        )
        if code
        in {
            "CREDENTIAL_AUTH_CONFIG_INVALID",
            "CREDENTIAL_AUTH_CONFIG_UNSAFE",
            "CREDENTIAL_GENERATION_UNSAFE",
        }
        else (
            "Use native auth refresh with the same protected config out"
            "side an active projection; reconcile native failures befor"
            "e resuming."
        )
    )
    print(
        json.dumps(
            {
                "schema": "millefeuille-native-auth-status/v1",
                "status": "not-ready",
                "reason": code,
                "action": action,
                "stage_values_read": False,
            },
            ensure_ascii=True,
            allow_nan=False,
        )
    )
    return 2
