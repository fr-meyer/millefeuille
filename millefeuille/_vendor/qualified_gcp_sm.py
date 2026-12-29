#!/usr/bin/env python3
"""Allowlisted GCP Secret Manager resolver for OpenClaw.

Speaks the OpenClaw exec SecretRef protocol on stdin/stdout, or materializes
owner-only files for host consumers. Never prints secret values.
"""

from __future__ import annotations

import argparse
import base64
from collections.abc import Callable
from contextlib import contextmanager as _exact_contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import urllib.request


@_exact_contextmanager
def _suppress_matching(exception_type):
    """Match one except type exactly; never split a BaseExceptionGroup."""
    try:
        yield
    except exception_type:
        return


PROTOCOL_VERSION = 1
DEFAULT_IMPERSONATE_SA = (
    os.environ.get("OPENCLAW_GCP_SECRET_IMPERSONATE_SA")
    or "openclaw-secret-resolver@openclaw-family-gateway.iam.gserviceaccount.com"
)
MAX_IDS = 32
MAX_STDIN_BYTES = 65536
ALLOWED_SPEC_FIELDS = {"gcp_secret", "project", "version"}
ID_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._:/#-")
OWNER_UID = 1000
OWNER_GID = 1003
# Exact named profiles, no UID/GID wildcard. Root is never re-owned on adoption.
OWNERSHIP_PROFILES = {
    "host-1003": (1000, 1003, 1003),
    "container-local": (1000, 1003, 1000),
}


def ownership_profile(name):
    if name not in OWNERSHIP_PROFILES:
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    return OWNERSHIP_PROFILES[name]


MAX_SECRET_BYTES = 4096
METADATA_MAX_BYTES = 65536
GENERATION_METADATA = ".millefeuille-generation.json"
REFRESH_STATUS = ".millefeuille-refresh.json"
PROJECT_NUMBERS = {"openclaw-family-gateway": "1046324571444"}


class SecretValue:
    """Internal structured result. Never disclose payload through repr/str."""

    __slots__ = ("value", "version_name", "checked_at")

    def __init__(self, value, version_name, checked_at):
        self.value = value
        self.version_name = version_name
        self.checked_at = checked_at

    def __repr__(self):
        return "SecretValue(<redacted>)"

    __str__ = __repr__


def validate_spec(spec):
    if not isinstance(spec, dict) or set(spec) - ALLOWED_SPEC_FIELDS:
        raise ValueError("CREDENTIAL_INVALID")
    project, secret, version = (
        spec.get("project"),
        spec.get("gcp_secret"),
        spec.get("version", "latest"),
    )
    if not isinstance(project, str) or not re.fullmatch(
        r"(?:[1-9][0-9]{0,29}|[a-z][a-z0-9-]{4,61}[a-z0-9])", project
    ):
        raise ValueError("CREDENTIAL_INVALID")
    if not isinstance(secret, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", secret):
        raise ValueError("CREDENTIAL_INVALID")
    if not isinstance(version, str) or not re.fullmatch(
        r"(?:latest|[1-9][0-9]*)", version
    ):
        raise ValueError("CREDENTIAL_INVALID")


def validated_value(value):
    if not isinstance(value, str):
        raise ValueError("CREDENTIAL_INVALID")
    raw = value.encode("utf-8", errors="strict")
    if len(raw) > MAX_SECRET_BYTES:
        raise ValueError("CREDENTIAL_INVALID")
    value = value.rstrip("\r\n")
    if not value or any(
        c.isspace() or unicodedata.category(c).startswith("C") for c in value
    ):
        raise ValueError("CREDENTIAL_INVALID")
    return value


def crc32c(raw):
    crc = 0xFFFFFFFF
    for byte in raw:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def validated_resource(spec, name):
    validate_spec(spec)
    project = PROJECT_NUMBERS.get(spec["project"], spec["project"])
    if not project.isdigit() or not isinstance(name, str):
        raise ValueError("CREDENTIAL_INVALID")
    prefix = f"projects/{project}/secrets/{spec['gcp_secret']}/versions/"
    if not name.startswith(prefix) or not re.fullmatch(
        r"[1-9][0-9]*", name[len(prefix) :]
    ):
        raise ValueError("CREDENTIAL_INVALID")
    requested = spec.get("version", "latest")
    if requested != "latest" and name[len(prefix) :] != requested:
        raise ValueError("CREDENTIAL_INVALID")
    return name


MAX_HTTP_BYTES = 1024 * 1024
METADATA_TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/"
    "service-accounts/default/token"
)
IAM_CREDENTIALS_URL = (
    "https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/"
    "{service_account}:generateAccessToken"
)
SECRET_ACCESS_URL = (
    "https://secretmanager.googleapis.com/v1/projects/{project}/secrets/"
    "{secret}/versions/{version}:access"
)


def fail(message: str, code: int = 3) -> int:
    print(message, file=sys.stderr)
    return code


def validate_id(secret_id: str) -> str | None:
    if not secret_id or len(secret_id) > 256:
        return "invalid id"
    if (
        secret_id[0]
        not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    ):
        return "invalid id"
    if any(ch not in ID_CHARS for ch in secret_id):
        return "invalid id"
    parts = secret_id.split("/")
    if any(part in (".", "..") for part in parts):
        return "invalid id"
    return None


def load_allowlist(path: Path) -> dict:
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or any(not isinstance(k, str) for k in data):
        raise ValueError("invalid allowlist")
    for key, spec in data.items():
        err = validate_id(key)
        if err:
            raise ValueError(err)
        if not isinstance(spec, dict) or set(spec) - ALLOWED_SPEC_FIELDS:
            raise ValueError("invalid allowlist entry")
        validate_spec(spec)
    return data


def read_gcp_secret_gcloud(spec: dict, gcloud: Path, impersonate_sa: str) -> str:
    try:
        return _read_gcp_secret_gcloud(spec, gcloud, impersonate_sa)
    except Exception:
        raise ValueError("CREDENTIAL_RUNTIME_UNAVAILABLE") from None


def _read_gcp_secret_gcloud(spec: dict, gcloud: Path, impersonate_sa: str) -> str:
    if not impersonate_sa:
        raise ValueError("missing impersonation sa")
    result = subprocess.run(
        [
            str(gcloud),
            "secrets",
            "versions",
            "access",
            spec.get("version", "latest"),
            "--secret",
            spec["gcp_secret"],
            "--project",
            spec["project"],
            "--quiet",
            "--impersonate-service-account",
            impersonate_sa,
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError("gcloud access failed")
    value = result.stdout.rstrip("\r\n")
    if not value:
        raise ValueError("empty gcp secret value")
    return value


def read_json_url(request: urllib.request.Request, timeout: float) -> dict:
    try:
        return _read_json_url(request, timeout)
    except Exception:
        pass
    # Construct outside the handler: suppression alone retains __context__.
    raise ValueError("CREDENTIAL_RUNTIME_UNAVAILABLE")


def _read_json_url(request: urllib.request.Request, timeout: float) -> dict:
    # Never forward credentials through environment proxies or HTTP redirects.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_args, **_kwargs):
            raise ValueError("CREDENTIAL_RUNTIME_UNAVAILABLE")

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        raw = response.read(MAX_HTTP_BYTES + 1)
    if len(raw) > MAX_HTTP_BYTES:
        raise ValueError("gcp response too large")
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("invalid gcp response")
    return payload


class MetadataRestReader:
    """Read Secret Manager through VM identity and short-lived SA impersonation."""

    def __init__(
        self,
        impersonate_sa: str,
        timeout: float,
        *,
        read_json_url=None,
        clock=time.time,
    ):
        if not isinstance(impersonate_sa, str) or not re.fullmatch(
            r"[a-zA-Z0-9._-]+@[a-zA-Z0-9.-]+", impersonate_sa
        ):
            raise ValueError("CREDENTIAL_INVALID")
        if not 0 < timeout <= 30:
            raise ValueError("CREDENTIAL_INVALID")
        self._read_json_url = read_json_url or globals()["read_json_url"]
        self.clock = clock
        self._token_checked_at = None
        self.impersonate_sa = impersonate_sa
        self.timeout = timeout
        self._access_token: str | None = None

    def _get_access_token(self) -> str:
        if self._access_token and 0 <= self.clock() - self._token_checked_at < 240:
            return self._access_token
        metadata_request = urllib.request.Request(
            METADATA_TOKEN_URL,
            headers={"Metadata-Flavor": "Google"},
        )
        metadata = self._read_json_url(metadata_request, self.timeout)
        source_token = metadata.get("access_token")
        if not isinstance(source_token, str) or not source_token:
            raise ValueError("metadata token unavailable")
        iam_url = IAM_CREDENTIALS_URL.format(
            service_account=urllib.parse.quote(self.impersonate_sa, safe="")
        )
        iam_request = urllib.request.Request(
            iam_url,
            data=json.dumps(
                {
                    "scope": ["https://www.googleapis.com/auth/cloud-platform"],
                    "lifetime": "300s",
                },
                separators=(",", ":"),
            ).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {source_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        impersonated = self._read_json_url(iam_request, self.timeout)
        access_token = impersonated.get("accessToken")
        if not isinstance(access_token, str) or not access_token:
            raise ValueError("impersonated token unavailable")
        self._access_token = access_token
        self._token_checked_at = self.clock()
        return access_token

    def read(self, spec: dict) -> str:
        # Historical public string-reader interface remains intact.
        return self.read_value(spec).value

    def read_value(self, spec: dict) -> SecretValue:
        try:
            return self._read_value(spec)
        except Exception:
            pass
        # Raise outside the handler: no hidden payload-bearing __context__.
        raise ValueError("CREDENTIAL_INVALID")

    def _read_value(self, spec: dict) -> SecretValue:
        validate_spec(spec)
        secret_url = SECRET_ACCESS_URL.format(
            project=urllib.parse.quote(spec["project"], safe=""),
            secret=urllib.parse.quote(spec["gcp_secret"], safe=""),
            version=urllib.parse.quote(spec.get("version", "latest"), safe=""),
        )
        secret_request = urllib.request.Request(
            secret_url,
            headers={"Authorization": f"Bearer {self._get_access_token()}"},
        )
        response = self._read_json_url(secret_request, self.timeout)
        version_name = validated_resource(spec, response.get("name"))
        payload = response.get("payload")
        if not isinstance(payload, dict):
            raise ValueError("CREDENTIAL_INVALID")
        encoded, checksum = payload.get("data"), payload.get("dataCrc32c")
        if not isinstance(encoded, str) or len(encoded) > 4 * (
            (MAX_SECRET_BYTES + 2) // 3
        ):
            raise ValueError("CREDENTIAL_INVALID")
        if (
            isinstance(checksum, bool)
            or not isinstance(checksum, (str, int))
            or not re.fullmatch(r"(?:0|[1-9][0-9]*)", str(checksum))
        ):
            raise ValueError("CREDENTIAL_INVALID")
        raw = base64.b64decode(encoded, validate=True)
        if (
            base64.b64encode(raw).decode("ascii") != encoded
            or len(raw) > MAX_SECRET_BYTES
            or not 0 <= int(checksum) <= 0xFFFFFFFF
            or crc32c(raw) != int(checksum)
        ):
            raise ValueError("CREDENTIAL_INVALID")
        value = validated_value(raw.decode("utf-8", errors="strict"))
        return SecretValue(value, version_name, self.clock())


def protocol_response(values: dict, errors: dict) -> dict:
    payload = {"protocolVersion": PROTOCOL_VERSION, "values": values}
    if errors:
        payload["errors"] = errors
    return payload


def handle_protocol(allowlist: dict, read_secret: Callable[[dict], str]) -> int:
    raw = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
    if len(raw) > MAX_STDIN_BYTES:
        return fail("stdin too large")
    try:
        request = json.loads(raw.decode("utf-8"))
    except Exception:
        return fail("invalid request json")
    if not isinstance(request, dict):
        return fail("invalid request json")
    if request.get("protocolVersion") != PROTOCOL_VERSION:
        return fail("unsupported protocolVersion")
    ids = request.get("ids")
    if not isinstance(ids, list) or not ids or len(ids) > MAX_IDS:
        return fail("invalid ids")
    if any(not isinstance(item, str) for item in ids):
        return fail("invalid ids")
    values: dict[str, str] = {}
    errors: dict[str, dict[str, str]] = {}
    for secret_id in ids:
        if validate_id(secret_id) or secret_id not in allowlist:
            errors[secret_id] = {"code": "NOT_FOUND"}
            continue
        try:
            result = read_secret(allowlist[secret_id])
            values[secret_id] = (
                result.value if isinstance(result, SecretValue) else result
            )
        except Exception:
            errors[secret_id] = {"code": "NOT_FOUND"}
    json.dump(protocol_response(values, errors), sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")
    return 0 if not errors else 2


def _open_directory_tree(path):
    text = os.fspath(path)
    if (
        not isinstance(text, str)
        or not Path(text).is_absolute()
        or any(part in (".", "..") for part in text.split("/"))
    ):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in Path(text).parts[1:]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = child
        result, fd = fd, None
        return result
    finally:
        if fd is not None:
            os.close(fd)


def _safe_stat(
    st, *, directory=False, mode=0o400, owner_uid=OWNER_UID, owner_gid=OWNER_GID
):
    valid_type = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)
    if (
        not valid_type
        or stat.S_IMODE(st.st_mode) != mode
        or st.st_uid != owner_uid
        or st.st_gid != owner_gid
        or (not directory and st.st_nlink != 1)
    ):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")


def _same_inode(a, b):
    return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


def _write_file(
    directory_fd, name, raw, *, owner_uid, owner_gid, mode=0o400, retain_fd=False
):
    fd = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600,
        dir_fd=directory_fd,
    )
    try:
        os.fchown(fd, owner_uid, owner_gid)
        os.fchmod(fd, mode)
        with os.fdopen(os.dup(fd), "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        return (os.fstat(fd), os.dup(fd)) if retain_fd else os.fstat(fd)
    except Exception:
        try:
            if _same_inode(
                os.fstat(fd), os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            ):
                os.unlink(name, dir_fd=directory_fd)
        except OSError:
            pass
        raise
    finally:
        os.close(fd)


def _identity(st):
    return {
        "dev": st.st_dev,
        "ino": st.st_ino,
        "uid": st.st_uid,
        "gid": st.st_gid,
        "mode": stat.S_IMODE(st.st_mode),
        "ctime_ns": st.st_ctime_ns,
    }


def _manifest_digest(allowlist):
    # Only public allowlist names/resource/version metadata, never payload bytes.
    return hashlib.sha256(
        json.dumps(allowlist, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def validate_legacy_transition(document, allowlist, runtime_root, profile, now):
    fields = {
        "schema",
        "runtime_root",
        "ownership_profile",
        "manifest_sha256",
        "root",
        "current",
        "target",
        "entries",
        "expires_at_unix",
    }
    if not isinstance(document, dict) or set(document) != fields:
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    if (
        document["schema"] != "millefeuille-legacy-transition/v1"
        or profile != "container-local"
        or document["ownership_profile"] != profile
        or document["runtime_root"] != str(runtime_root)
        or document["manifest_sha256"] != _manifest_digest(allowlist)
    ):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    expires = document["expires_at_unix"]
    if (
        isinstance(expires, bool)
        or not isinstance(expires, (int, float))
        or not math.isfinite(expires)
        or not now < expires <= now + 1800
    ):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    identity_fields = {"dev", "ino", "uid", "gid", "mode", "ctime_ns"}
    for name in ("root", "current", "target"):
        item = document[name]
        expected = identity_fields | ({"target"} if name == "current" else set())
        if (
            not isinstance(item, dict)
            or set(item) != expected
            or any(
                type(item[key]) is not int or item[key] < 0 for key in identity_fields
            )
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        if (
            item["uid"] != 1000
            or item["gid"] != 1003
            or item["mode"] != (0o777 if name == "current" else 0o700)
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        if item["ino"] == 0 or item["ctime_ns"] == 0:
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    if not isinstance(document["current"]["target"], str) or not re.fullmatch(
        r"\.generation-[a-f0-9]+", document["current"]["target"]
    ):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    entries = document["entries"]
    if (
        not isinstance(entries, list)
        or not entries
        or any(not isinstance(name, str) for name in entries)
        or entries != sorted(set(entries))
        or not set(entries) <= set(allowlist)
    ):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    return document


def load_legacy_transition(path, owner_uid=1000, owner_gid=1000):
    """Explicit protected metadata file only; never read a runtime credential."""
    parentfd = fd = None
    parsed = None
    try:
        parentfd = _open_directory_tree(path.parent)
        fd = os.open(
            path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parentfd
        )
        before = os.fstat(fd)
        _safe_stat(before, mode=0o600, owner_uid=owner_uid, owner_gid=owner_gid)
        if before.st_size > METADATA_MAX_BYTES:
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        raw = os.read(fd, METADATA_MAX_BYTES + 1)
        if len(raw) > METADATA_MAX_BYTES or _identity(os.fstat(fd)) != _identity(
            before
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")

        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
                result[key] = value
            return result

        parsed = json.loads(raw, object_pairs_hook=unique)
    except Exception:
        pass
    finally:
        if fd is not None:
            os.close(fd)
        if parentfd is not None:
            os.close(parentfd)
    if not isinstance(parsed, dict):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE") from None
    return parsed


def _check_legacy_entries(fd, expected):
    if set(os.listdir(fd)) != set(expected):
        raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    for name in expected:
        _safe_stat(
            os.stat(name, dir_fd=fd, follow_symlinks=False),
            owner_uid=1000,
            owner_gid=1003,
        )


def _pin_current(rootfd, uidgid, transition=None):
    """Read directory/entry metadata only, before creating any resolver files."""
    fd = None
    try:
        link = os.stat("current", dir_fd=rootfd, follow_symlinks=False)
    except FileNotFoundError:
        if transition is not None:
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE") from None
        return None
    try:
        linkowners = {"owner_uid": 1000, "owner_gid": 1003} if transition else uidgid
        if (
            not stat.S_ISLNK(link.st_mode)
            or stat.S_IMODE(link.st_mode) != 0o777
            or link.st_nlink != 1
            or link.st_uid != linkowners["owner_uid"]
            or link.st_gid != linkowners["owner_gid"]
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        name = os.readlink("current", dir_fd=rootfd)
        if not re.fullmatch(r"\.generation-[a-f0-9]+", name):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=rootfd)
        target = os.fstat(fd)
        _safe_stat(target, directory=True, mode=0o700, **linkowners)
        if transition:
            if (
                _identity(link)
                != {
                    key: value
                    for key, value in transition["current"].items()
                    if key != "target"
                }
                or name != transition["current"]["target"]
                or _identity(target) != transition["target"]
            ):
                raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
            _check_legacy_entries(fd, transition["entries"])
        else:
            # Legacy/profile mismatch is never discovered after fetching credentials.
            metadata = os.stat(GENERATION_METADATA, dir_fd=fd, follow_symlinks=False)
            _safe_stat(metadata, **uidgid)
            if metadata.st_size > METADATA_MAX_BYTES:
                raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        result, fd = (
            {
                "fd": fd,
                "link": _identity(link),
                "target": _identity(target),
                "name": name,
            },
            None,
        )
        return result
    finally:
        if fd is not None:
            os.close(fd)


def _revalidate_current(rootfd, pinned, uidgid, transition=None):
    check = _pin_current(rootfd, uidgid, transition)
    try:
        if (check is None) != (pinned is None) or (
            check is not None
            and (
                check["link"] != pinned["link"]
                or check["target"] != pinned["target"]
                or check["name"] != pinned["name"]
                or _identity(os.fstat(pinned["fd"])) != pinned["target"]
            )
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
    finally:
        if check is not None:
            os.close(check["fd"])


def materialize(
    allowlist: dict,
    read_secret: Callable,
    runtime_root: Path,
    *,
    clock=time.time,
    transport=None,
    principal=DEFAULT_IMPERSONATE_SA,
    owner_uid=OWNER_UID,
    owner_gid=OWNER_GID,
    ownership_profile_name="host-1003",
    legacy_transition=None,
) -> int:
    """Publish one descriptor-pinned generation. Hooks are for offline tests only.

    A structured injected reader is trusted by the caller as an internal transport
    dependency. Plain string readers (including historical gcloud) can never
    produce metadata-rest provenance. No prior generation is deleted.
    """
    if legacy_transition is not None and (
        transport != "metadata-rest"
        or principal
        != "openclaw-secret-resolver@openclaw-family-gateway.iam.gserviceaccount.com"
    ):
        return fail("CREDENTIAL_GENERATION_UNSAFE")
    rootfd = lockfd = genfd = None
    pinned_current = None
    preflight_complete = False
    owned = {}  # root basename -> exact own inode; never remove someone else's path
    gen_owned = {}
    # hold original inodes against unlink/reuse until cleanup ends
    generation_file_fds = []
    published = False
    locked = False
    generation = ".generation-" + os.urandom(16).hex()
    profile_uid, root_gid, generation_gid = ownership_profile(ownership_profile_name)
    # Retain historical Python-only controlled sentinel hooks, never CLI UID/GID flags.
    if ownership_profile_name == "host-1003":
        root_gid = owner_gid
        generation_gid = owner_gid
    else:
        owner_uid, owner_gid = profile_uid, generation_gid
    uidgid = {"owner_uid": owner_uid, "owner_gid": generation_gid}
    rootowners = {"owner_uid": owner_uid, "owner_gid": root_gid}
    bound_reader = getattr(read_secret, "__self__", None)
    if (
        isinstance(bound_reader, MetadataRestReader)
        and getattr(read_secret, "__func__", None) is MetadataRestReader.read
    ):
        read_secret = bound_reader.read_value
        if transport is None:
            transport = "metadata-rest"
        principal = bound_reader.impersonate_sa
    if (
        legacy_transition is not None
        and principal
        != "openclaw-secret-resolver@openclaw-family-gateway.iam.gserviceaccount.com"
    ):
        return fail("CREDENTIAL_GENERATION_UNSAFE")

    def own_unlink(fd, name, expected):
        try:
            st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if (
                _same_inode(st, expected)
                and st.st_ctime_ns == expected.st_ctime_ns
                and st.st_mtime_ns == expected.st_mtime_ns
            ):
                os.unlink(name, dir_fd=fd)
        except OSError:
            pass

    def status(state, code=None, name=None):
        document = {
            "schema": "millefeuille-credential-refresh/v1",
            "status": state,
            "generation": name,
            "checked_at_unix": clock(),
            "error_code": code,
        }
        temp = ".refresh-" + os.urandom(16).hex()
        st = _write_file(
            rootfd, temp, json.dumps(document, separators=(",", ":")).encode(), **uidgid
        )
        owned[temp] = st
        try:
            prior = os.stat(REFRESH_STATUS, dir_fd=rootfd, follow_symlinks=False)
            _safe_stat(prior, **uidgid)
        except FileNotFoundError:
            pass
        os.replace(temp, REFRESH_STATUS, src_dir_fd=rootfd, dst_dir_fd=rootfd)
        owned.pop(temp)
        os.fsync(rootfd)

    try:
        for name, spec in allowlist.items():
            if (
                validate_id(name)
                or "/" in name
                or "#" in name
                or ":" in name
                or name.startswith(".")
            ):
                raise ValueError("CREDENTIAL_INVALID")
            validate_spec(spec)
        root_text = os.fspath(runtime_root)
        if not Path(root_text).is_absolute() or any(
            part in (".", "..") for part in root_text.split("/")
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        runtime_root = Path(root_text)
        parentfd = _open_directory_tree(runtime_root.parent)
        try:
            if ownership_profile_name == "host-1003":
                try:
                    os.mkdir(runtime_root.name, 0o700, dir_fd=parentfd)
                    os.chown(
                        runtime_root.name,
                        owner_uid,
                        root_gid,
                        dir_fd=parentfd,
                        follow_symlinks=False,
                    )
                except FileExistsError:
                    pass
            # container-local adopts an existing exact root, never chgrp/create it.
            rootfd = os.open(
                runtime_root.name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=parentfd,
            )
        finally:
            os.close(parentfd)
        _safe_stat(os.fstat(rootfd), directory=True, mode=0o700, **rootowners)
        if legacy_transition is not None:
            legacy_transition = validate_legacy_transition(
                legacy_transition,
                allowlist,
                runtime_root,
                ownership_profile_name,
                clock(),
            )
            if (
                transport != "metadata-rest"
                or principal
                != (
                    "openclaw-secret-resolver@openclaw-family-gateway.iam.gserv"
                    "iceaccount.com"
                )
                or _identity(os.fstat(rootfd)) != legacy_transition["root"]
            ):
                raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        # All foreign/legacy metadata is refused before the first runtime write
        # and, critically, before invoking the first credential reader.
        for existing, expected_mode in (
            (".materialize.lock", 0o600),
            (REFRESH_STATUS, 0o400),
        ):
            try:
                observed = os.stat(existing, dir_fd=rootfd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            _safe_stat(observed, mode=expected_mode, **uidgid)
            if legacy_transition is not None:
                raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        pinned_current = _pin_current(rootfd, uidgid, legacy_transition)
        try:
            lockfd = os.open(
                ".materialize.lock",
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=rootfd,
            )
            os.fchown(lockfd, owner_uid, owner_gid)
            os.fchmod(lockfd, 0o600)
        except FileExistsError:
            lockfd = os.open(
                ".materialize.lock",
                os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=rootfd,
            )
        _safe_stat(os.fstat(lockfd), mode=0o600, **uidgid)
        try:
            fcntl.flock(lockfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return fail("CREDENTIAL_RUNTIME_UNAVAILABLE")
        locked = True
        if not _same_inode(
            os.fstat(lockfd),
            os.stat(".materialize.lock", dir_fd=rootfd, follow_symlinks=False),
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        _revalidate_current(rootfd, pinned_current, uidgid, legacy_transition)
        preflight_complete = True
        # A reader observing any in-progress/failing refresh must fail closed.
        status("failed", "CREDENTIAL_REFRESH_FAILED")
        os.mkdir(generation, 0o700, dir_fd=rootfd)
        owned[generation] = os.stat(generation, dir_fd=rootfd, follow_symlinks=False)
        genfd = os.open(
            generation, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=rootfd
        )
        if not _same_inode(os.fstat(genfd), owned[generation]):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        os.fchown(genfd, owner_uid, owner_gid)
        _safe_stat(os.fstat(genfd), directory=True, mode=0o700, **uidgid)
        entries = {}
        checked_times = []
        structured = True
        for name, spec in allowlist.items():
            result = read_secret(spec)
            if isinstance(result, SecretValue):
                version = validated_resource(spec, result.version_name)
                now = clock()
                if (
                    isinstance(result.checked_at, bool)
                    or not isinstance(result.checked_at, (int, float))
                    or not math.isfinite(result.checked_at)
                    or not -30 <= now - result.checked_at <= 300
                ):
                    raise ValueError("CREDENTIAL_INVALID")
                checked_times.append(result.checked_at)
                value = validated_value(result.value)
            else:
                structured = False
                version = None
                value = validated_value(result)
            encoded_value = value.encode("utf-8")
            file_value = (
                encoded_value + b"\n"
                if len(encoded_value) < MAX_SECRET_BYTES
                else encoded_value
            )
            gen_owned[name], held_fd = _write_file(
                genfd, name, file_value, retain_fd=True, **uidgid
            )
            generation_file_fds.append(held_fd)
            entries[name] = {
                "requested_version": spec.get("version", "latest"),
                "resolved_version": version,
                "state": "ENABLED" if version else "UNVERIFIED",
            }
        actual_transport = transport or (
            "metadata-rest" if structured and entries else "gcloud"
        )
        trusted = structured and bool(entries) and actual_transport == "metadata-rest"
        if actual_transport == "metadata-rest" and not trusted:
            raise ValueError("CREDENTIAL_INVALID")
        created = clock()
        if (
            isinstance(created, bool)
            or not isinstance(created, (int, float))
            or not math.isfinite(created)
        ):
            raise ValueError("CREDENTIAL_INVALID")
        if trusted and any(
            not -30 <= created - checked <= 300 for checked in checked_times
        ):
            raise ValueError("CREDENTIAL_INVALID")
        metadata = {
            "schema": "millefeuille-credential-generation/v1",
            "generation": generation,
            "created_at_unix": created,
            "expires_at_unix": created + 18000,
            "transport": actual_transport,
            "principal": principal,
            "complete": trusted,
            "entries": entries,
        }
        raw = json.dumps(metadata, separators=(",", ":")).encode()
        if len(raw) > METADATA_MAX_BYTES:
            raise ValueError("CREDENTIAL_INVALID")
        gen_owned[GENERATION_METADATA], held_fd = _write_file(
            genfd, GENERATION_METADATA, raw, retain_fd=True, **uidgid
        )
        generation_file_fds.append(held_fd)
        if set(os.listdir(genfd)) != set(gen_owned):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        for (name, expected), held_fd in zip(
            gen_owned.items(), generation_file_fds, strict=False
        ):
            observed = os.stat(name, dir_fd=genfd, follow_symlinks=False)
            _safe_stat(observed, **uidgid)
            _safe_stat(os.fstat(held_fd), **uidgid)
            if (
                not _same_inode(observed, expected)
                or observed.st_ctime_ns != expected.st_ctime_ns
                or observed.st_mtime_ns != expected.st_mtime_ns
            ):
                raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        os.fsync(genfd)
        if not _same_inode(
            os.fstat(genfd), os.stat(generation, dir_fd=rootfd, follow_symlinks=False)
        ):
            raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        # Recheck the actual directory path and descriptor-pinned preimage.
        # Never adopt or read old credential payloads.
        fresh_rootfd = _open_directory_tree(runtime_root)
        try:
            _safe_stat(os.fstat(rootfd), directory=True, mode=0o700, **rootowners)
            _safe_stat(os.fstat(fresh_rootfd), directory=True, mode=0o700, **rootowners)
            if not _same_inode(os.fstat(rootfd), os.fstat(fresh_rootfd)):
                raise ValueError("CREDENTIAL_GENERATION_UNSAFE")
        finally:
            os.close(fresh_rootfd)
        if legacy_transition is not None:
            validate_legacy_transition(
                legacy_transition,
                allowlist,
                runtime_root,
                ownership_profile_name,
                clock(),
            )
        temporary = ".current-" + os.urandom(16).hex()
        os.symlink(generation, temporary, dir_fd=rootfd)
        owned[temporary] = os.stat(temporary, dir_fd=rootfd, follow_symlinks=False)
        _revalidate_current(rootfd, pinned_current, uidgid, legacy_transition)
        os.replace(temporary, "current", src_dir_fd=rootfd, dst_dir_fd=rootfd)
        owned.pop(temporary)
        published = True
        os.fsync(rootfd)
        status("ok", name=generation)
    except Exception:
        if locked and preflight_complete:
            with _suppress_matching(Exception):
                status("failed", "CREDENTIAL_REFRESH_FAILED")
        return fail("CREDENTIAL_REFRESH_FAILED")
    finally:
        if rootfd is not None:
            if genfd is not None and not published:
                for name, st in gen_owned.items():
                    own_unlink(genfd, name, st)
            for name, st in owned.items():
                if name == generation:
                    if not published:
                        try:
                            if _same_inode(
                                os.stat(name, dir_fd=rootfd, follow_symlinks=False), st
                            ):
                                os.rmdir(name, dir_fd=rootfd)
                        except OSError:
                            pass
                else:
                    own_unlink(rootfd, name, st)
        if pinned_current is not None:
            os.close(pinned_current["fd"])
        for held_fd in generation_file_fds:
            os.close(held_fd)
        if genfd is not None:
            os.close(genfd)
        if lockfd is not None:
            os.close(lockfd)
        if rootfd is not None:
            os.close(rootfd)
    print("MATERIALIZED", len(allowlist), "mode 0400")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--allowlist",
        type=Path,
        default=Path(__file__).with_name("openclaw-secret-manifest.json"),
    )
    parser.add_argument("--gcloud", type=Path, default=Path("/usr/bin/gcloud"))
    parser.add_argument("--impersonate-sa", default=DEFAULT_IMPERSONATE_SA)
    parser.add_argument(
        "--transport",
        choices=("gcloud", "metadata-rest"),
        default="gcloud",
    )
    parser.add_argument("--http-timeout", type=float, default=10.0)
    parser.add_argument("--materialize", action="store_true")
    parser.add_argument(
        "--runtime-root",
        type=Path,
        default=Path("/run/openclaw-gateway-secrets"),
    )
    parser.add_argument(
        "--ownership-profile", choices=tuple(OWNERSHIP_PROFILES), default="host-1003"
    )
    parser.add_argument(
        "--legacy-transition",
        type=Path,
        help=(
            "explicit reviewed metadata-only legacy preimage permission"
            "; materialize only"
        ),
    )
    args = parser.parse_args(argv)
    if args.legacy_transition is not None and (
        not args.materialize
        or args.transport != "metadata-rest"
        or args.impersonate_sa
        != "openclaw-secret-resolver@openclaw-family-gateway.iam.gserviceaccount.com"
    ):
        return fail("CREDENTIAL_GENERATION_UNSAFE")
    try:
        allowlist = load_allowlist(args.allowlist)
    except Exception:
        return fail("invalid allowlist")
    if args.transport == "gcloud":
        gcloud = args.gcloud
        try:
            st = gcloud.stat()
        except OSError:
            return fail("gcloud missing")
        if not stat.S_ISREG(st.st_mode) or not os.access(gcloud, os.X_OK):
            return fail("gcloud not executable")

        def read_secret(spec):
            return read_gcp_secret_gcloud(spec, gcloud, args.impersonate_sa)
    else:
        if args.http_timeout <= 0 or args.http_timeout > 30:
            return fail("invalid http timeout")
        try:
            rest_reader = MetadataRestReader(args.impersonate_sa, args.http_timeout)
        except Exception:
            return fail("invalid metadata rest configuration")
        read_secret = rest_reader.read_value
    if args.materialize:
        try:
            transition = (
                load_legacy_transition(args.legacy_transition)
                if args.legacy_transition is not None
                else None
            )
        except Exception:
            return fail("CREDENTIAL_GENERATION_UNSAFE")
        return materialize(
            allowlist,
            read_secret,
            args.runtime_root,
            transport=args.transport,
            principal=args.impersonate_sa,
            ownership_profile_name=args.ownership_profile,
            legacy_transition=transition,
        )
    return handle_protocol(allowlist, read_secret)


if __name__ == "__main__":
    raise SystemExit(main())
