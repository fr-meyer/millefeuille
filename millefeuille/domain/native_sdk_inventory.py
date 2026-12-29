"""Metadata-only inventory of the ordinary native SDK route, never qualification."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys

SDK_ROOT = Path("/app")  # Matches native_sdk_worker.mjs createRequire anchor.
SDK_EXPORTS = ("runtime-config-snapshot", "simple-completion-runtime")


def _require(value):
    if not value:
        raise ValueError("native-sdk-inventory-precondition")


def _safe(path):
    path = Path(os.path.abspath(path))
    for part in (*reversed(path.parents), path):
        _require(not part.is_symlink())
    return path


def _reference(path):
    path = _safe(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        _require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o022)
        _require(info.st_uid in (0, os.geteuid()) and info.st_size <= 256 * 1024**2)
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(524288), b""):
            digest.update(chunk)
    return {"path": str(path), "sha256": digest.hexdigest()}


def _save(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _selection():
    """Preserve explicit selection, never consult runtime config or auth stores."""
    agent = os.environ.get("MILLEFEUILLE_OPENCLAW_AGENT")
    profile = os.environ.get("MILLEFEUILLE_OPENCLAW_PROFILE")
    execution = os.environ.get("MILLEFEUILLE_EXECUTION_PROFILE")
    _require(agent is None or re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", agent))
    _require(
        profile is None or re.fullmatch(r"openai:[A-Za-z0-9._+@-]{1,240}", profile)
    )
    _require(execution in (None, "strict-sdk/v1", "native-sdk-bridge/v1"))
    return {
        "agent": agent,
        "profile": profile,
        "execution_profile": execution,
        "runtime_configuration_verified": False,
        "default_selection_used": False,
    }


def inventory(output):
    """Hash only fixed public SDK entries, worker sources and executable bytes.

    The old three receipt filenames remain readable, with explicit new schema
    versions where the private qualification/execution contract no longer applies.
    An exclusive reservation is kept on failure; no output is replaced or deleted.
    """
    output = _safe(output)
    parent = output.parent.stat()
    _require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == os.geteuid())
    _require(parent.st_mode & 0o077 == 0)
    execution = output.with_name(output.name + ".execution.json")
    runtime = output.with_name(output.name + ".runtime.json")
    reservation = output.with_name(output.name + ".reservation.json")
    for path in (output, execution, runtime, reservation):
        _safe(path)
        _require(not os.path.lexists(path))
    selection = _selection()
    package_path = SDK_ROOT / "package.json"
    package_ref = _reference(package_path)
    with package_path.open(encoding="utf-8") as stream:
        package = json.load(stream)
    _require(package.get("name") == "openclaw")
    entries = {str(package_path): package_ref["sha256"]}
    for name in SDK_EXPORTS:
        target = package["exports"]["./plugin-sdk/" + name]
        if isinstance(target, dict):
            target = target.get("default")
        _require(type(target) is str and target.startswith("./dist/plugin-sdk/"))
        relative = Path(target)
        _require(not relative.is_absolute() and ".." not in relative.parts)
        ref = _reference(SDK_ROOT / relative)
        entries[ref["path"]] = ref["sha256"]
    clients = Path(__file__).parents[1] / "clients"
    worker = _reference(clients / "native_sdk_worker.mjs")
    sources = {
        name: _reference(clients / name)
        for name in ("native_sdk_worker.mjs", "sdk_science.mjs", "native_profile.mjs")
    }
    node = shutil.which("node")
    _require(node is not None)
    executables = {
        "python": _reference(Path(sys.executable).resolve()),
        "node": _reference(Path(node).resolve()),
    }
    # Re-read the export authority after hashing selected entries.
    _require(_reference(package_path) == package_ref)
    _save(
        reservation,
        {
            "schema": "millefeuille-native-sdk-inventory-reservation/v1",
            "status": "INVENTORY_RESERVED_NOT_QUALIFIED",
        },
    )
    _save(
        execution,
        {
            "schema": "millefeuille-native-sdk-process-inventory/v2",
            "worker": worker,
            "worker_source_closure": sources,
            "selection": selection,
            "subprocess_started": False,
            "qualification_or_execution_authority": False,
        },
    )
    _save(
        runtime,
        {
            "schema": "millefeuille-native-sdk-inventory-runtime/v2",
            "executables": executables,
            "execution": _reference(execution),
            "sdk_imported": False,
            "credentials_resolved": False,
        },
    )
    _save(
        output,
        {
            "schema": "millefeuille-installed-native-sdk/v1",
            "root": str(SDK_ROOT),
            "files": entries,
            "identity_limitations": (
                "SELECTED_PUBLIC_ENTRIES_NOT_FROZEN_AUTH_OR_DEPENDENCY_CLOSURE"
            ),
            "status": "INVENTORIED_NOT_QUALIFIED",
            "runtime": _reference(runtime),
            "execution": _reference(execution),
        },
    )
    return {
        "status": "INVENTORIED_NOT_QUALIFIED",
        "sdk_imported": False,
        "credentials_resolved": False,
        "provider_calls": 0,
        "subprocess_started": False,
        "qualification_or_execution_authority": False,
    }
