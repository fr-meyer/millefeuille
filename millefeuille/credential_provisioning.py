"""Native configured acquisition using the byte-identical qualified core.

No workspace script, subprocess, gcloud fallback, env export or provider call.
One generation per native projection: renewal is only before a new owner scope.
"""

from contextlib import contextmanager as _exact_contextmanager
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import time

from millefeuille.credentials import (
    _SCOPE,
    PRINCIPAL,
    SOURCES,
    CredentialError,
    CredentialSession,
    credential_scope,
)


@_exact_contextmanager
def _suppress_matching(exception_type):
    """Match one except type exactly; never split a BaseExceptionGroup."""
    try:
        yield
    except exception_type:
        return


_SCHEMA = "millefeuille-native-auth-config/v1"
_CORE_SHA256 = "e901ce7b29e3ecd0188b9523fa6c74f8323c6ff35bf3273e01d91eab70967e47"
_FIELDS = {
    "schema",
    "allowlist",
    "principal",
    "runtime_root",
    "ownership_profile",
    "transport",
    "http_timeout_seconds",
    "allowlist_sha256",
}


def _fail(code):
    raise CredentialError(code) from None


def _strict(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                _fail("CREDENTIAL_AUTH_CONFIG_INVALID")
            result[key] = value
        return result

    try:
        return json.loads(
            raw,
            object_pairs_hook=pairs,
            parse_constant=lambda _: _fail("CREDENTIAL_AUTH_CONFIG_INVALID"),
        )
    except CredentialError:
        raise
    except Exception:
        pass
    _fail("CREDENTIAL_AUTH_CONFIG_INVALID")


def _absolute(value):
    if (
        type(value) is not str
        or not value.startswith("/")
        or "\x00" in value
        or any(part in ("", ".", "..") for part in value.split("/")[1:])
    ):
        _fail("CREDENTIAL_AUTH_CONFIG_INVALID")
    return Path(value)


def _safe(info, *, directory=False):
    expected = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (
        not expected
        or info.st_uid not in (0, 1000)
        or info.st_mode & 0o022
        or (not directory and (info.st_nlink != 1 or info.st_mode & 0o111))
    ):
        _fail("CREDENTIAL_AUTH_CONFIG_UNSAFE")


def _protected(path, limit=65536):
    """Pin every directory and a protected, nonsecret config/manifest file."""
    path = _absolute(os.fspath(path))
    fd = None
    try:
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        _safe(os.fstat(fd), directory=True)
        for part in path.parts[1:-1]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = child
            _safe(os.fstat(fd), directory=True)
        filefd = os.open(
            path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
        )
        try:
            before = os.fstat(filefd)
            _safe(before)
            if not 0 < before.st_size <= limit:
                _fail("CREDENTIAL_AUTH_CONFIG_INVALID")
            parts = []
            left = limit + 1
            while left:
                block = os.read(filefd, min(65536, left))
                if not block:
                    break
                parts.append(block)
                left -= len(block)
            raw = b"".join(parts)
            after = os.fstat(filefd)
            linked = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
            attributes = (
                "st_dev",
                "st_ino",
                "st_mode",
                "st_nlink",
                "st_uid",
                "st_gid",
                "st_size",
                "st_mtime_ns",
                "st_ctime_ns",
            )
            if len(raw) > limit or any(
                getattr(before, field) != getattr(after, field)
                or getattr(before, field) != getattr(linked, field)
                for field in attributes
            ):
                _fail("CREDENTIAL_AUTH_CONFIG_UNSAFE")
            return raw
        finally:
            os.close(filefd)
    except CredentialError:
        raise
    except Exception:
        pass
    finally:
        if fd is not None:
            os.close(fd)
    _fail("CREDENTIAL_AUTH_CONFIG_UNSAFE")


@dataclass(frozen=True)
class AuthConfig:
    allowlist: Path
    runtime_root: Path
    principal: str
    ownership_profile: str
    allowlist_sha256: str | None


def load_config(path):
    return _config_from_bytes(_protected(path))


def _config_from_bytes(raw):
    """Identical native config validation for a protected no-atime snapshot."""
    value = _strict(raw)
    required = _FIELDS - {"allowlist_sha256"}
    if (
        type(value) is not dict
        or set(value) - _FIELDS
        or not required <= set(value)
        or value["schema"] != _SCHEMA
        or value["transport"] != "metadata-rest"
        or value["principal"] != PRINCIPAL
        or value["ownership_profile"] != "container-local"
        or type(value["http_timeout_seconds"]) not in (int, float)
        or value["http_timeout_seconds"] != 10
    ):
        _fail("CREDENTIAL_AUTH_CONFIG_INVALID")
    digest = value.get("allowlist_sha256")
    if digest is not None and (
        type(digest) is not str
        or len(digest) != 64
        or any(char not in "0123456789abcdef" for char in digest)
    ):
        _fail("CREDENTIAL_AUTH_CONFIG_INVALID")
    return AuthConfig(
        _absolute(value["allowlist"]),
        _absolute(value["runtime_root"]),
        value["principal"],
        value["ownership_profile"],
        digest,
    )


class _PinnedManifest:
    """Real protected bytes implementing the qualified load_allowlist read API."""

    def __init__(self, raw):
        self.raw = raw

    def read_text(self):
        return self.raw.decode("utf-8")


def _manifest(config, core):
    return _manifest_from_bytes(config, core, _protected(config.allowlist))


def _manifest_from_bytes(config, core, raw):
    """Same qualified manifest validation, without another filesystem read."""
    _strict(raw)  # Reject ambiguous duplicate-key JSON before qualified validation.
    if (
        config.allowlist_sha256 is not None
        and hashlib.sha256(raw).hexdigest() != config.allowlist_sha256
    ):
        _fail("CREDENTIAL_AUTH_CONFIG_UNSAFE")
    try:
        result = core.load_allowlist(_PinnedManifest(raw))
        expected = {
            "litellm-mistral-api-key": "latest",
            "zotero-millefeuille-read-key": "latest",
            "litellm-openai-images-api-key": "1",
            "zotero-millefeuille-write-key": None,
        }
        for secret, version in expected.items():
            spec = result[secret]
            actual = str(spec.get("version", "latest"))
            if (
                spec["gcp_secret"] != secret
                or spec.get("project")
                not in ("openclaw-family-gateway", "1046324571444")
                or (version is not None and actual != version)
                or (
                    version is None
                    and (
                        not actual.isascii()
                        or not actual.isdecimal()
                        or int(actual) <= 0
                        or str(int(actual)) != actual
                    )
                )
            ):
                _fail("CREDENTIAL_AUTH_CONFIG_INVALID")
        return result
    except CredentialError:
        raise
    except Exception:
        pass
    _fail("CREDENTIAL_AUTH_CONFIG_INVALID")


def status(config):
    """Config/manifest/metadata validation only: no stage secret files or network."""
    if _SCOPE.get() is not None:
        _fail("CREDENTIAL_SCOPE_DENIED")
    from millefeuille._vendor import qualified_gcp_sm as core

    manifest = _manifest(config, core)  # Pure protected validation, never a reader.
    session = CredentialSession(
        runtime_root=config.runtime_root,
        ownership_profile=config.ownership_profile,
        allowed_stages=frozenset(),
        library_id="",
    )
    with credential_scope(session):
        session.prepare_generation()
        for logical, _requested in SOURCES.values():
            entry = session._metadata["entries"].get(logical)
            if type(entry) is not dict:
                _fail("CREDENTIAL_MISSING")
            requested = str(manifest[logical].get("version", "latest"))
            prefix = "projects/1046324571444/secrets/" + logical + "/versions/"
            resolved = entry.get("resolved_version", "")
            if (
                entry.get("state") != "ENABLED"
                or type(resolved) is not str
                or not resolved.startswith(prefix)
                or not re.fullmatch(r"[1-9][0-9]*", resolved[len(prefix) :])
                or entry.get("requested_version") != requested
                or (requested != "latest" and resolved != prefix + requested)
            ):
                _fail("CREDENTIAL_INVALID")
        now = time.time()
        created = session._metadata["created_at_unix"]
        expires = session.pinned_expiry()
        if not math.isfinite(now) or now < created - 30 or now >= expires:
            _fail("CREDENTIAL_GENERATION_EXPIRED")
        return {
            "schema": "millefeuille-native-auth-status/v1",
            "status": "ready",
            "transport": "metadata-rest",
            "ownership_profile": config.ownership_profile,
            "first_open_max_age_seconds": 300,
            "generation_lifetime_seconds": 18000,
            "generation_age_seconds": max(0, int(now - created)),
            "remaining_seconds": max(0, int(expires - now)),
            "stage_values_read": False,
        }


def refresh(config, *, legacy_transition=None):
    """Acquire one fresh generation before a projection, never rotate its owner."""
    if _SCOPE.get() is not None:
        _fail("CREDENTIAL_SCOPE_DENIED")
    from millefeuille._vendor import qualified_gcp_sm as core
    from millefeuille.utils.progress import native_progress

    # Vendored code is normal packaged Python; no workspace executable is invoked.
    allowlist = _manifest(config, core)
    transition = None
    if legacy_transition is not None:
        with _suppress_matching(Exception):
            transition = core.load_legacy_transition(
                _absolute(os.fspath(legacy_transition))
            )
        if transition is None:
            _fail("CREDENTIAL_GENERATION_UNSAFE")
    native_progress("startup", "started", stage="credential-provisioning")
    failed = False
    reason = "CREDENTIAL_REFRESH_FAILED"
    stdout_buffer, stderr_buffer = io.StringIO(), io.StringIO()
    try:
        reader = core.MetadataRestReader(config.principal, 10.0)
        # The qualified API prints only a count/fixed diagnostics. Discard both;
        # our public interface never forwards provisioner output or exception text.
        with redirect_stdout(stdout_buffer), redirect_stderr(stderr_buffer):
            result = core.materialize(
                allowlist,
                reader.read_value,
                config.runtime_root,
                transport="metadata-rest",
                principal=config.principal,
                ownership_profile_name=config.ownership_profile,
                legacy_transition=transition,
            )
        failed = result != 0
        diagnostic = stderr_buffer.getvalue().strip()
        if diagnostic in {
            "CREDENTIAL_GENERATION_UNSAFE",
            "CREDENTIAL_INVALID",
            "CREDENTIAL_REFRESH_FAILED",
            "CREDENTIAL_RUNTIME_UNAVAILABLE",
        }:
            reason = diagnostic  # Exact public code only, never arbitrary output.
    except Exception:
        failed = True
    finally:
        stdout_buffer.close()
        stderr_buffer.close()
    if failed:
        native_progress("startup", "failed", stage="credential-provisioning")
        _fail(reason)
    try:
        result = status(config)
    except CredentialError:
        native_progress("startup", "failed", stage="credential-provisioning")
        raise
    native_progress("startup", "returned", stage="credential-provisioning")
    return result


_PUBLIC_CODES = frozenset(
    {
        "CREDENTIAL_AUTH_CONFIG_REQUIRED",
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
)


def public_failure(error):
    """Fixed safe code/action only; no exception message or configuration values."""
    if not isinstance(error, CredentialError) or error.code not in _PUBLIC_CODES:
        return {}
    action = (
        (
            "Supply --credential-config with a protected native auth co"
            "nfig; use millefeuille auth status --config to inspect it."
        )
        if error.code == "CREDENTIAL_AUTH_CONFIG_REQUIRED"
        else (
            "Correct protected auth config/runtime ownership; only conf"
            "igured metadata-rest is supported."
        )
        if error.code
        in {
            "CREDENTIAL_AUTH_CONFIG_INVALID",
            "CREDENTIAL_AUTH_CONFIG_UNSAFE",
            "CREDENTIAL_GENERATION_UNSAFE",
        }
        else (
            "Inspect native auth status and refresh with the same confi"
            "g outside an active projection; reconcile native failures "
            "before resuming."
        )
    )
    return {"credential_error_code": error.code, "credential_action": action}
