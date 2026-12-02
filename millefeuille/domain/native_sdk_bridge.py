"""Ordinary native routing; historical budget and qualification routes are excluded."""

from contextvars import ContextVar
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from millefeuille.domain import standalone_writeback as n

PROFILE = "native-sdk-bridge/v1"
STRICT = "strict-sdk/v1"
ENV = "MILLEFEUILLE_EXECUTION_PROFILE"
_QUALIFICATION = ContextVar("native_sdk_explicit_qualification", default=None)


def selected():
    value = os.environ.get(ENV, STRICT)
    n.require(value in (STRICT, PROFILE))
    return value == PROFILE


class NativeInstallationError(RuntimeError):
    """Fixed, credential-free installation refusal before SDK dispatch."""


def _python_prerequisites():
    if (
        sys.platform != "linux"
        or platform.machine() != "x86_64"
        or not hasattr(os, "memfd_create")
        or not hasattr(os, "O_NOFOLLOW")
        or os.open not in os.supports_dir_fd
    ):
        raise NativeInstallationError("NATIVE_LINUX_X86_64_REQUIRED")
    if any(
        os.environ.get(key)
        for key in ("NODE_OPTIONS", "NODE_PATH", "LD_PRELOAD", "LD_AUDIT")
    ):
        raise NativeInstallationError("NATIVE_STARTUP_LOADER_FORBIDDEN")
    try:
        import fcntl

        from PyPDF2 import PdfReader
        from PyPDF2.generic import ContentStream, FloatObject, NumberObject

        version = importlib.metadata.version("PyPDF2")
        parts = tuple(int(value) for value in version.split("."))
        if not (parts >= (3, 0, 1) and parts < (4,)):
            raise ValueError("version")
        if not all(
            callable(value)
            for value in (PdfReader, ContentStream, FloatObject, NumberObject)
        ):
            raise ValueError("capability")
    except (ImportError, ValueError, importlib.metadata.PackageNotFoundError):
        raise NativeInstallationError("NATIVE_EXTRA_REQUIRED_INSTALL_NATIVE") from None
    if not hasattr(fcntl, "F_ADD_SEALS"):
        raise NativeInstallationError("NATIVE_LINUX_X86_64_REQUIRED")
    if shutil.which("node") is None:
        raise NativeInstallationError("NATIVE_NODE_REQUIRED")
    return version


def worker_argv():
    # Python/PDF/platform readiness precedes every ordinary native SDK dispatch.
    # The owned Node worker validates the actual public SDK before model prepare.
    _python_prerequisites()
    return [
        "node",
        str(Path(__file__).parents[1] / "clients" / "native_sdk_worker.mjs"),
    ]


def installation_preflight():
    """Import public SDK capabilities only. No config/auth load or model prepare."""
    pdf_version = _python_prerequisites()
    env = {
        key: value
        for key, value in os.environ.items()
        if not any(
            marker in key.upper()
            for marker in ("TOKEN", "SECRET", "API_KEY", "PASSWORD")
        )
        and key not in (
            "MILLEFEUILLE_CHATGPT_ACCOUNT_ID",
            "ZOTERO_READ_KEY",
            "ZOTERO_WRITE_KEY",
        )
    }
    try:
        result = subprocess.run(
            [*worker_argv(), "--preflight"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
            check=False,
            env=env,
        )
        if result.returncode != 0 or len(result.stdout) > 65536:
            raise ValueError("worker")
        readiness = json.loads(result.stdout)
        if (
            readiness.get("schema") != "millefeuille-native-sdk-installation/v1"
            or readiness.get("ready") is not True
            or readiness.get("authentication_checked") is not False
            or readiness.get("provider_called") is not False
        ):
            raise ValueError("readiness")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        raise NativeInstallationError("NATIVE_PUBLIC_OPENCLAW_SDK_REQUIRED") from None
    return {**readiness, "pypdf2": pdf_version, "platform": "linux-x86_64"}


def _main():
    import argparse

    parser = argparse.ArgumentParser(
        description=(
            "Read-only native installation check, "
            "no authentication or provider calls."
        )
    )
    parser.add_argument("--preflight", action="store_true", required=True)
    parser.parse_args()
    try:
        result = installation_preflight()
    except NativeInstallationError as error:
        result = {
            "ready": False,
            "code": str(error),
            "action": "See docs/native-installation.md; no fallback was attempted.",
        }
        print(json.dumps(result, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


def qualification_state():
    return _QUALIFICATION.get()


if __name__ == "__main__":
    raise SystemExit(_main())
