"""Private historical adapter data, never an admission or execution grant.

Values are extracted without execution from the COMPLETE immutable generation
already authenticated by ordinary_seeded_prefix_resume.SOURCE. No new hash or
caller-provided identity can authorize a different generation or operation.
The installed public package contains names/validators, not private records.
"""

import argparse
import ast
from contextlib import contextmanager
import copy
import hashlib
import json
import os
from pathlib import Path
import stat
import threading

SCHEMA = "millefeuille-native-protected-recovery-input/v1"
_SLOTS = {
    "PREFIX_EXPECTED_FULL": ("ordinary_metadata_resume", "PREFIX_EXPECTED_FULL"),
    "_INHERITED_BASELINE": ("ordinary_mixed_resume", "_INHERITED_BASELINE"),
    "FROZEN_ROOT": ("ordinary_pre_handoff_prefix", "FROZEN_ROOT"),
    "CURRENT_GUARD_CUSTODY": ("ordinary_recipe_resume", "CURRENT_GUARD_CUSTODY"),
    "SKIPPED_PAPER": ("retained_provenance", "SKIPPED_PAPER"),
    "SKIPPED_ORIGINALS": ("retained_provenance", "SKIPPED_ORIGINALS"),
    "R36_SUCCESSOR_POINTER": ("deferred_final", "R36_SUCCESSOR_POINTER"),
}
_SEAL = object()
_ACTIVE = None
_SCOPE_LOCK = threading.Lock()
_MAX_BYTES = 64 * 1024 * 1024
_MAX_DESCRIPTOR_BYTES = 4 * 1024 * 1024
_MAX_FILES = 4096


class ProtectedRecoveryError(ValueError):
    """Messages contain fixed reason codes only, never input values or paths."""


def _require(value, code):
    if not value:
        raise ProtectedRecoveryError(code)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _digest(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def _identity(status):
    return tuple(
        getattr(status, key)
        for key in (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_gid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
    )


def _path(value):
    _require(type(value) in (str, Path) or isinstance(value, Path), "invalid-path-type")
    path = Path(value)
    _require(".." not in path.parts, "parent-traversal")
    return Path(os.path.abspath(path))


def _open(path, *, directory=False):
    """Pin ancestors with O_PATH; actual content/entries still use O_NOATIME."""
    path = _path(path)
    _require(path != Path("/"), "input-is-filesystem-root")
    traversal = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_DIRECTORY
    content = os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME | os.O_CLOEXEC | os.O_NONBLOCK
    opened, names = [], []
    result = None

    def same(actual, expected):
        return (
            _identity(actual) == _identity(expected)
            and actual.st_atime_ns == expected.st_atime_ns
        )

    def safe_directory(status):
        _require(
            stat.S_ISDIR(status.st_mode)
            and status.st_uid in (0, os.geteuid())
            and not status.st_mode & 0o022,
            "unsafe-input-ancestor",
        )

    try:
        fd = os.open("/", traversal)
        root_status = os.fstat(fd)
        opened.append((fd, root_status))
        safe_directory(root_status)
        for index, part in enumerate(path.parts[1:]):
            last = index == len(path.parts) - 2
            before = os.stat(part, dir_fd=fd, follow_symlinks=False)
            if not last or directory:
                safe_directory(before)
            else:
                _require(
                    stat.S_ISREG(before.st_mode)
                    and before.st_nlink == 1
                    and before.st_uid in (0, os.geteuid())
                    and not before.st_mode & 0o022,
                    "unsafe-input-file",
                )
            next_fd = os.open(
                part,
                (content | (os.O_DIRECTORY if directory else 0)) if last else traversal,
                dir_fd=fd,
            )
            opened.append((next_fd, before))
            names.append((fd, part, before))
            _require(same(os.fstat(next_fd), before), "input-entry-replaced")
            fd = next_fd
        for parent, name, before in names:
            _require(
                same(os.stat(name, dir_fd=parent, follow_symlinks=False), before),
                "input-ancestor-binding-changed",
            )
        _require(
            same(os.stat("/", follow_symlinks=False), root_status),
            "input-root-changed",
        )
        for descriptor, before in opened:
            _require(same(os.fstat(descriptor), before), "input-open-custody-changed")
        result = fd
        return result
    finally:
        for descriptor, _ in reversed(opened):
            if descriptor != result:
                os.close(descriptor)


def _read_fd(fd, *, private=False, limit=_MAX_BYTES):
    before = os.fstat(fd)
    _require(
        stat.S_ISREG(before.st_mode)
        and before.st_nlink == 1
        and before.st_uid in (0, os.geteuid())
        and not before.st_mode & 0o022,
        "unsafe-input-file",
    )
    if private:
        _require(
            before.st_uid == os.geteuid() and not before.st_mode & 0o077,
            "descriptor-not-owner-private",
        )
    _require(0 <= before.st_size <= limit, "input-size-bound")
    chunks = []
    remaining = before.st_size + 1
    while remaining:
        chunk = os.read(fd, min(remaining, 1024 * 1024))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    raw = b"".join(chunks)
    _require(
        len(raw) == before.st_size
        and _identity(os.fstat(fd)) == _identity(before)
        and os.fstat(fd).st_atime_ns == before.st_atime_ns,
        "input-changed-during-read",
    )
    return raw, _identity(before)


def _trusted_generation():
    # Existing historical-source authority, not a newly invented record anchor.
    from millefeuille.domain.ordinary_seeded_prefix_resume import SOURCE

    return SOURCE


def _snapshot(source_root):
    root = _path(source_root)
    package = root / "millefeuille"
    pins, selected, directory_identities, file_identities = {}, {}, [], []
    total = 0
    wanted = {"millefeuille/domain/" + module + ".py" for module, _ in _SLOTS.values()}

    def visit(fd, relative):
        nonlocal total
        status = os.fstat(fd)
        _require(
            stat.S_ISDIR(status.st_mode)
            and status.st_uid in (0, os.geteuid())
            and not status.st_mode & 0o022,
            "unsafe-source-directory",
        )
        directory_identities.append((relative, _identity(status), status.st_atime_ns))
        for name in sorted(os.listdir(fd)):
            if name == "__pycache__":
                continue
            child = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if name.endswith(".pyc") and not stat.S_ISDIR(child.st_mode):
                continue
            rel = relative + "/" + name
            flags = (
                os.O_RDONLY
                | os.O_NOFOLLOW
                | os.O_NOATIME
                | os.O_CLOEXEC
                | os.O_NONBLOCK
            )
            child_fd = os.open(
                name,
                flags | (os.O_DIRECTORY if stat.S_ISDIR(child.st_mode) else 0),
                dir_fd=fd,
            )
            try:
                _require(
                    _identity(os.fstat(child_fd)) == _identity(child),
                    "source-entry-replaced",
                )
                if stat.S_ISDIR(child.st_mode):
                    visit(child_fd, rel)
                else:
                    _require(len(pins) < _MAX_FILES, "source-file-bound")
                    raw, identity = _read_fd(child_fd, limit=_MAX_BYTES - total)
                    total += len(raw)
                    pins[rel] = hashlib.sha256(raw).hexdigest()
                    file_identities.append((rel, identity, child.st_atime_ns))
                    if rel in wanted:
                        selected[rel] = raw
            finally:
                os.close(child_fd)
        _require(
            _identity(os.fstat(fd)) == _identity(status)
            and os.fstat(fd).st_atime_ns == status.st_atime_ns,
            "source-directory-changed",
        )

    fd = _open(package, directory=True)
    try:
        visit(fd, "millefeuille")
    finally:
        os.close(fd)
    _require(
        _digest(pins) == _trusted_generation() and set(selected) == wanted,
        "unqualified-complete-historical-generation",
    )
    # Check named paths again after the complete snapshot: an equal-byte rename
    # is not silently treated as the same physical historical source.
    for relative, identity, atime in directory_identities + file_identities:
        fd = _open(root / relative, directory=stat.S_ISDIR(identity[2]))
        try:
            status = os.fstat(fd)
            _require(
                _identity(status) == identity and status.st_atime_ns == atime,
                "source-identity-drift",
            )
        finally:
            os.close(fd)
    return str(root), pins, selected


def _extract_literal(raw, symbol):
    tree = ast.parse(raw)
    matches = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == symbol
    ]
    _require(len(matches) == 1, "missing-or-ambiguous-historical-slot")
    value = matches[0].value
    if symbol == "SKIPPED_PAPER":
        _require(
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id == "Path"
            and len(value.args) == 1
            and not value.keywords,
            "unsupported-historical-path-constructor",
        )
        value = value.args[0]
    # literal_eval cannot call imports/functions or execute the frozen source.
    result = ast.literal_eval(value)
    _require(
        type(result) is (str if symbol in ("FROZEN_ROOT", "SKIPPED_PAPER") else dict),
        "historical-slot-type",
    )
    return result


def extract(source_root):
    """Build a protected data descriptor; never opens retained paper products."""
    root, pins, modules = _snapshot(source_root)
    values = {
        slot: _extract_literal(modules["millefeuille/domain/" + module + ".py"], symbol)
        for slot, (module, symbol) in _SLOTS.items()
    }
    return {
        "schema": SCHEMA,
        "source_root": root,
        "source_pins": pins,
        "source_pins_sha256": _trusted_generation(),
        "values": values,
        "execution_authority": False,
    }


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "duplicate-json-key")
        result[key] = value
    return result


def load(path):
    """Caller data is never an authority: recompute and compare the WHOLE value."""
    fd = _open(path)
    try:
        raw, _ = _read_fd(fd, private=True, limit=_MAX_DESCRIPTOR_BYTES)
    finally:
        os.close(fd)
    value = json.loads(raw, object_pairs_hook=_no_duplicates)
    _require(
        type(value) is dict
        and set(value)
        == {
            "schema",
            "source_root",
            "source_pins",
            "source_pins_sha256",
            "values",
            "execution_authority",
        },
        "descriptor-fields",
    )
    _require(
        value["schema"] == SCHEMA
        and value["execution_authority"] is False
        and value["source_pins_sha256"] == _trusted_generation(),
        "descriptor-not-authority",
    )
    expected = extract(value["source_root"])
    # Canonical-byte comparison rejects int/bool substitutions Python == accepts.
    _require(
        _canonical(value) == _canonical(expected), "descriptor-not-authentic-extraction"
    )
    return expected


def write_descriptor(source_root, output):
    """Optional native export into an existing owner-private installation dir."""
    value = extract(source_root)
    path = _path(output)
    original_intent = Path(value["values"]["_INHERITED_BASELINE"]["intent"]["path"])
    _require(
        original_intent.parent.parent.name == "ordinary-invocations",
        "unsupported-original-root-layout",
    )
    retained_root = original_intent.parent.parent.parent
    _require(
        not path.is_relative_to(Path(value["source_root"]))
        and not path.is_relative_to(_path(__file__).parents[2])
        and not path.is_relative_to(retained_root)
        and not path.is_relative_to(Path(value["values"]["SKIPPED_PAPER"])),
        "descriptor-output-in-protected-source-or-retained-tree",
    )
    fd = _open(path.parent, directory=True)
    try:
        status = os.fstat(fd)
        _require(
            status.st_uid == os.geteuid() and not status.st_mode & 0o077,
            "output-directory-not-owner-private",
        )
        output_fd = os.open(
            path.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=fd,
        )
        with os.fdopen(output_fd, "wb") as handle:
            handle.write(_canonical(value) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.fsync(fd)
    finally:
        os.close(fd)
    _require(_canonical(load(path)) == _canonical(value), "export-readback-mismatch")
    return path


class _Binding:
    __slots__ = ("seal", "pid", "values")

    def __init__(self, descriptor):
        self.seal = _SEAL
        self.pid = os.getpid()
        self.values = copy.deepcopy(descriptor["values"])


def protected_value(slot):
    """Return exact immutable legacy data to the unchanged role validator.

    This process-local data binding is intentionally available to the native
    bounded worker threads. It grants no stage capability and does not cross a
    fork or outlive the command (whose existing pools join before return).
    """
    binding = _ACTIVE
    _require(
        type(binding) is _Binding
        and binding.seal is _SEAL
        and binding.pid == os.getpid()
        and slot in _SLOTS,
        "native-protected-recovery-input-required",
    )
    return copy.deepcopy(binding.values[slot])


def command_options(argv):
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--protected-recovery-source", type=Path)
    group.add_argument("--protected-recovery-input", type=Path)
    return parser.parse_known_args(argv)


@contextmanager
def command_scope(argv):
    """Native CLI data lifetime; no wrapper, env loader or assistant generator."""
    global _ACTIVE
    args, remaining = command_options(argv)
    source = args.protected_recovery_source
    descriptor = args.protected_recovery_input
    # One console command per process. A concurrent unconfigured command must
    # not accidentally borrow a different command's data binding. Worker threads
    # inside this command require no separate scope or credential capability.
    _require(_SCOPE_LOCK.acquire(blocking=False), "protected-command-already-active")
    try:
        _require(_ACTIVE is None, "protected-binding-already-active")
        # Help must not read a private descriptor or frozen source.
        if (
            source is None
            and descriptor is None
            or "--help" in remaining
            or "-h" in remaining
        ):
            yield remaining
            return
        try:
            value = extract(source) if source is not None else load(descriptor)
        except ProtectedRecoveryError:
            raise
        except (OSError, ValueError, TypeError, KeyError, SyntaxError, RecursionError):
            raise ProtectedRecoveryError(
                "protected-input-qualification-failed"
            ) from None
        _ACTIVE = _Binding(value)
        try:
            yield remaining
        finally:
            _ACTIVE = None
    finally:
        _SCOPE_LOCK.release()
