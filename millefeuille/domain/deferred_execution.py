"""Deny-only per-thread invocation checks. No scope means no policy change."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from millefeuille.domain import standalone_writeback as n

CHILD_EXPIRY = "MILLEFEUILLE_DEFERRED_PROSPECTIVE_EXPIRES_UNIX"
CHILD_SCOPE = "MILLEFEUILLE_DEFERRED_DENY_SCOPE_JSON"
_ACTIVE = ContextVar("ordinary_deferred_admitted_window", default=None)
_ROLE = ContextVar("ordinary_deferred_stage", default=None)


@dataclass(frozen=True)
class Scope:
    callback: object
    expiry: float
    paper: str
    stages: tuple
    roots: tuple
    child_scope: bytes
    wire_callback: object = None
    publish_callback: object = None
    retire_callback: object = None
    download_context: dict | None = None


@contextmanager
def admitted_scope(callback, permit, key, roots, reference_bytes):
    n.require(_ACTIVE.get() is None)
    from millefeuille.domain.postrun_reuse import read_role

    authority = read_role(permit["authority"])
    references = [
        n.parse(reference_bytes),
        permit["authority"],
        authority["owner_approval"],
        permit["queue_snapshot"],
        permit["taxonomy_snapshot"],
        permit["inventory"],
    ]
    inventory = read_role(permit["inventory"])
    references.extend([*inventory["roots"].values(), *inventory["stores"].values()])
    references.extend(
        {"path": p, "sha256": pin} for p, pin in permit["historical_sha256"].items()
    )
    pins = permit["source_pins"]
    child = n.canonical(
        {
            "expires": permit["expires_at"],
            "stop_paths": [
                str(Path(permit["output_dir"]) / "PAUSE"),
                permit["shared_stop"],
            ],
            "allowed_stages": authority["allowed_stages"],
            "references": references,
            "source_root": str(Path(__file__).resolve().parents[2]),
            "source_pins": {k: v for k, v in pins.items() if not k.startswith("__")},
        }
    )
    state = Scope(
        callback,
        permit["expires_at"],
        str(Path(permit["output_dir"]) / ("user-" + permit["library_id"] + "-" + key)),
        tuple(read_role(permit["authority"])["allowed_stages"]),
        tuple(roots),
        child,
    )
    token = _ACTIVE.set(state)
    try:
        admit_path()
        yield
    finally:
        _ACTIVE.reset(token)


def admit_path(path=None, role=None):
    state = _ACTIVE.get()
    if state is None:
        return
    import time

    from millefeuille.domain.pipeline_guards import Paused

    if time.time() >= state.expiry:
        raise Paused("prospective deferred authority expired; drain dispatched work")
    effect = role or _ROLE.get()
    if effect is not None:
        n.require(effect in state.stages)
    if path is not None:
        actual = n.safe_path(path)
        expected = Path(state.paper)
        n.require(actual == expected or actual.is_relative_to(expected))
    state.callback()
    if time.time() >= state.expiry:
        raise Paused("prospective deferred authority expired during admission")


@contextmanager
def admitted_stage(path, name):
    role = {
        "category": "classification",
        "decisions": "classification",
        "correction": "science",
        "tags": "taxonomy-tag",
    }.get(name, name)
    admit_path(path, role)
    token = _ROLE.set(role)
    try:
        yield
    finally:
        _ROLE.reset(token)


def child_expiry():
    state = _ACTIVE.get()
    admit_path()
    return None if state is None else str(state.expiry)


def declared_roots():
    state = _ACTIVE.get()
    return () if state is None else state.roots


def child_scope():
    state = _ACTIVE.get()
    admit_path()
    if state is None:
        return None
    value = n.parse(state.child_scope)
    value["role"] = _ROLE.get() or "classification"
    if state.wire_callback is not None:
        records = state.wire_callback()
        value["references"].extend(records)
        value["taxonomy_transitions"] = [
            record for record in records
            if Path(record["path"]).name == "retained-taxonomy-custody.json"
        ]
    return n.canonical(value).decode()


@contextmanager
def publishing(path, *, taxonomy=None):
    """Publish custody only for the active actual owner, after close/fsync."""
    state = _ACTIVE.get()
    if state is None or state.publish_callback is None:
        yield
    else:
        if taxonomy is not None:
            admit_path(taxonomy["context"]["run"], "classification")
        with state.publish_callback(path, **({"taxonomy": taxonomy} if taxonomy else
            {})):
            yield


def retention_preflight(keep_pdf):
    """Deny unsupported retirement BEFORE any paid work; never upgrade scope."""
    n.require(type(keep_pdf) is bool)
    state = _ACTIVE.get()
    if not keep_pdf and state is not None:
        n.require(state.retire_callback is not None)


@contextmanager
def retiring(run):
    """Local owner checkpoint only; never serialized to SDK/model scope."""
    state = _ACTIVE.get()
    if state is None:
        yield  # Existing explicit standalone retention remains its own owner.
        return
    n.require(state.retire_callback is not None)
    n.require(n.safe_path(run).parent.parent == n.safe_path(state.paper))
    with state.retire_callback(run):
        yield


@contextmanager
def callback_scope(
    callback,
    *,
    expires_at,
    paper,
    stages,
    roots,
    wire_bindings,
    wire_callback=None,
    publish_callback=None,
    settle_callback=None,
    retire_callback=None,
    download_context=None,
):
    """Optional checks for a real operator invocation, NOT an authority/permit.

    The caller still owns ordinary CLI intent, native preflight and credentials.
    This adapter only denies additional work; it never manufactures consent.
    wire_bindings are captured local source/reference hashes, not model input.
    """
    import math
    import time

    n.require(_ACTIVE.get() is None and callable(callback))
    n.require(type(expires_at) in (int, float) and math.isfinite(expires_at))
    n.require(time.time() < expires_at)
    n.require(wire_bindings["expires"] == expires_at)
    n.require(tuple(wire_bindings["allowed_stages"]) == tuple(stages))
    state = Scope(
        callback,
        expires_at,
        str(n.safe_path(paper)),
        tuple(stages),
        tuple(roots),
        n.canonical(wire_bindings),
        wire_callback,
        publish_callback,
        retire_callback,
        download_context,
    )
    token = _ACTIVE.set(state)
    primary = None
    try:
        admit_path()
        yield
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            if settle_callback is not None:
                try:
                    settle_callback()
                except BaseException as settlement:
                    if primary is None:
                        raise
                    # Settlement still runs and keeps all failure holds. Do not
                    # mask the original failure with the failed-custody check.
                    try:
                        from millefeuille.domain.batch_reporting import (
                            exception_locations,
                        )

                        primary._millefeuille_settlement_locations = (
                            exception_locations(settlement)[:1]
                        )
                    except BaseException:
                        pass  # Diagnostic failure must never replace primary.
        finally:
            _ACTIVE.reset(token)


def active_callback_scope():
    """Validated current deny-only scope, NEVER a native capability producer.

    ContextVar identity is preserved. The native consumer independently verifies
    its same-thread live producer claim, lock, proof, source and expiry; reading
    this scope cannot replace any of those checks or create a permission.
    """
    state = _ACTIVE.get()
    n.require(type(state) is Scope)
    admit_path()  # callback + expiry before/after, including current PAUSE gates
    n.require(_ACTIVE.get() is state)
    return state


def continuing_download():
    active = _ACTIVE.get()
    return active.download_context if active is not None else None
