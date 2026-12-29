"""Invocation-local prospective admission; never gate post-dispatch settlement."""

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import time
from types import MappingProxyType

from millefeuille.domain import standalone_writeback as n

_SCOPE = ContextVar("ordinary_batch_execution", default=None)
_ITEM = ContextVar("ordinary_batch_item", default=None)
CHILD_EXPIRY = "MILLEFEUILLE_BATCH_PROSPECTIVE_EXPIRES_UNIX"


@contextmanager
def execution_scope(manifest, authority, references, roots, source_paths):
    from millefeuille.domain.batch_policy import state_ref

    n.require(_SCOPE.get() is None)
    state = MappingProxyType(
        {
            "root": str(n.safe_path(manifest["output_dir"])),
            "historical_roots": tuple(roots),
            "library": manifest["library_id"],
            "keys": tuple(manifest["keys"]),
            "expires": authority["expires_unix"],
            "references": tuple(
                (r["path"], r["sha256"], r["path"] in source_paths) for r in references
            ),
            "manifest": state_ref(manifest["authority"]),
            "source_refs": tuple(
                (r["path"], r["sha256"])
                for r in references
                if r["path"] in source_paths
            ),
        }
    )
    token = _SCOPE.set(state)
    try:
        yield
    finally:
        _SCOPE.reset(token)


@contextmanager
def item_scope(key):
    state = _SCOPE.get()
    n.require(state is not None and key in state["keys"] and _ITEM.get() is None)
    token = _ITEM.set(key)
    try:
        yield
    finally:
        _ITEM.reset(token)


def admit_path(path=None):
    """Before NEW dispatch only. GET settlement/cleanup never calls this hook."""
    state = _SCOPE.get()
    if state is None:
        return
    from millefeuille.domain.batch_policy import checked, checked_source
    from millefeuille.domain.pipeline_guards import Paused

    if time.time() >= state["expires"]:
        raise Paused("prospective batch authority expired; settle dispatched work")
    key = _ITEM.get()
    n.require(key in state["keys"])
    if path is not None:
        expected = Path(state["root"]) / ("user-" + state["library"] + "-" + key)
        actual = n.safe_path(path)
        n.require(actual == expected or actual.is_relative_to(expected))
    for p, sha, source in state["references"]:
        (checked_source if source else checked)({"path": p, "sha256": sha})
    # Revalidate actual exact package membership/bytes, not only receipt hashes.
    from millefeuille.domain.batch_policy import validate_source

    source, acceptance = state["source_refs"]
    validate_source(
        {"path": source[0], "sha256": source[1]},
        {"path": acceptance[0], "sha256": acceptance[1]},
    )
    from millefeuille.domain.pipeline_guards import check_pause

    check_pause(Path(state["root"]) / "PAUSE")


def child_expiry():
    state = _SCOPE.get()
    admit_path()
    return None if state is None else str(state["expires"])


def declared_roots():
    state = _SCOPE.get()
    return () if state is None else state["historical_roots"]
