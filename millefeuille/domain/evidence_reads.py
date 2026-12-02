"""Invocation-local reuse of already-read bytes, never cached admission decisions.

Every hit still requires a freshly opened, ownership-checked descriptor, identical
full custody, and the caller's same-descriptor/named-path postcheck. Namespace,
source-map, receipt, signature and retained-denial validation remain the callers'
responsibility. No TTL, persisted cache, credential values or execution grants.
"""

from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import hashlib
import os
import threading

_FIELDS = (
    "st_dev",
    "st_ino",
    "st_mode",
    "st_uid",
    "st_gid",
    "st_nlink",
    "st_size",
    "st_atime_ns",
    "st_mtime_ns",
    "st_ctime_ns",
)
_CACHE = ContextVar("millefeuille_evidence_reads", default=None)
_MAX_BYTES = 32 * 1024**2
_MAX_ENTRY_BYTES = 2 * 1024**2
_MAX_ENTRIES = 2048
# Closed campaign evidence exceeds the raw-byte LRU. Digest entries contain no
# paper text or authority, still require same-fd/full10 and named-path checks,
# and die with this invocation. Keep raw-byte bounds unchanged.
_MAX_DIGESTS = 32768


def identity(info):
    return tuple(getattr(info, field) for field in _FIELDS)


class EvidenceChangedError(ValueError):
    """A descriptor changed while its evidence was being read."""


class _Reads:
    def __init__(self):
        self.raw = OrderedDict()
        self.digests = OrderedDict()
        self.size = 0
        self.lock = threading.RLock()

    def get(self, table, key):
        with self.lock:
            value = table.get(key)
            if value is not None:
                table.move_to_end(key)
            return value

    def remember(self, key, *, raw=None, digest=None):
        with self.lock:
            if digest is not None:
                self.digests[key] = digest
                self.digests.move_to_end(key)
                while len(self.digests) > _MAX_DIGESTS:
                    self.digests.popitem(last=False)
            if raw is not None and len(raw) <= _MAX_ENTRY_BYTES:
                old = self.raw.pop(key, None)
                self.size -= len(old) if old is not None else 0
                self.raw[key] = raw
                self.size += len(raw)
                while self.size > _MAX_BYTES or len(self.raw) > _MAX_ENTRIES:
                    _, old = self.raw.popitem(last=False)
                    self.size -= len(old)


@contextmanager
def evidence_scope():
    """Bound memory/lifetime to one native command or worker stage."""
    if _CACHE.get() is not None:
        yield
        return
    token = _CACHE.set(_Reads())
    try:
        yield
    finally:
        _CACHE.reset(token)


def evidence_reads(function):
    @wraps(function)
    def observed(*args, **kwargs):
        with evidence_scope():
            return function(*args, **kwargs)

    return observed


def _unchanged(fd, expected):
    if identity(os.fstat(fd)) != expected:
        raise EvidenceChangedError("evidence descriptor changed")


def read_bytes(stream, before):
    """Read once per exact full10, but never omit the caller's path postcheck."""
    cache = _CACHE.get()
    key = identity(before)
    raw = None if cache is None else cache.get(cache.raw, key)
    if raw is None:
        # Never follow an actively growing evidence file past its observed size.
        raw = stream.read(before.st_size + 1)
    _unchanged(stream.fileno(), key)
    if len(raw) != before.st_size:
        raise EvidenceChangedError("evidence size changed")
    if cache is not None:
        cache.remember(key, raw=raw)
    return raw


def sha256(stream, before):
    """Reuse only the digest of the exact same descriptor custody and bytes."""
    cache = _CACHE.get()
    key = identity(before)
    digest = None if cache is None else cache.get(cache.digests, key)
    if digest is None:
        raw = None if cache is None else cache.get(cache.raw, key)
        if raw is not None:
            digest = hashlib.sha256(raw).hexdigest()
        else:
            hasher = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise EvidenceChangedError("evidence size changed")
                remaining -= len(chunk)
                hasher.update(chunk)
            digest = hasher.hexdigest()
    _unchanged(stream.fileno(), key)
    if cache is not None:
        cache.remember(key, digest=digest)
    return digest
