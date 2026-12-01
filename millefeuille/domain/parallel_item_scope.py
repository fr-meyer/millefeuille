"""Versioned native item authority; never mint authority from a caller dict.

Only the native parallel_stage_receipts verifier may authenticate durable stage
ownership. Missing producer integration fails closed. No credential or remote IO.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import copy
import math
from pathlib import Path
import threading
import time
from types import MappingProxyType

from millefeuille.domain import standalone_writeback as n

_SCHEMA = 'millefeuille-native-item-effect-scope/v1'
_ACTIVE = ContextVar('native_parallel_item_effect', default=None)
_LOCK = threading.RLock()
_OWNERS = {}
_LIVE = set()
_MINT = object()
_STAGE_ROLES = {
    'intake': frozenset({'discovery', 'ocr', 'science'}),
    'review': frozenset({'review'}),
    'correction': frozenset({'science'}),
    'classification': frozenset({'classification'}),
    'publication': frozenset({'note', 'taxonomy-tag', 'readback'}),
    'readback': frozenset({'readback'}),
    'retention': frozenset({'retention', 'readback'}),
}
_CREDENTIAL_STAGES = {
    'intake': frozenset({'discovery', 'ocr', 'science', 'decisions'}),
    'review': frozenset({'science', 'discovery'}),
    'correction': frozenset({'science', 'discovery'}),
    'classification': frozenset({'science', 'decisions', 'discovery'}),
    'publication': frozenset({'writeback', 'discovery'}),
    'readback': frozenset({'discovery'}),
    'retention': frozenset({'discovery'}),
}


class ItemCapability:
    """Opaque same-thread live handle, not a deserializable permission flag."""
    __slots__ = ('_facts', '_scope', '_thread', '_proof', '_digest')

    def __new__(cls, mint=None):
        n.require(mint is _MINT)
        return super().__new__(cls)

    def __repr__(self):
        return '<native item capability>'

    def __copy__(self):
        raise TypeError('native item capability cannot be copied')

    def __deepcopy__(self, memo):
        raise TypeError('native item capability cannot be copied')

    def __reduce__(self):
        raise TypeError('native item capability cannot be serialized')


def _verified(proof_path, proof_sha256):
    from millefeuille.domain.ordinary_retained import native_metadata_active
    n.require(not native_metadata_active())
    # Fixed native implementation, NOT an argument/callback supplied by a client.
    from millefeuille.domain.parallel_stage_receipts import verify_item_effect_scope

    n.require(verify_item_effect_scope.__module__ ==
              'millefeuille.domain.parallel_stage_receipts')
    path = n.safe_path(proof_path)
    n.require(type(proof_sha256) is str and len(proof_sha256) == 64)
    n.require(n.sha(n.read_bytes(path)) == proof_sha256)
    value = verify_item_effect_scope(path, proof_sha256)
    n.require(type(value) is dict and value.get('schema') == _SCHEMA)
    n.require(value.get('producer_authenticated') is True)
    n.require(value.get('unknown_effects') == 'NONE')
    n.require(value.get('proof') == {'path': str(path), 'sha256': proof_sha256})
    n.require(type(value.get('revision')) is int and value['revision'] in (0, 1))
    n.require(type(value.get('epoch')) is str and bool(value['epoch']))
    n.require(type(value.get('item_key')) is str and bool(value['item_key']))
    n.require(value.get('stage') in _STAGE_ROLES)
    roles = value.get('allowed_roles')
    n.require(type(roles) is list and len(roles) == len(set(roles)) and bool(roles))
    n.require(set(roles) <= _STAGE_ROLES[value['stage']])
    expiry = value.get('expires_at')
    n.require(type(expiry) in (int, float) and math.isfinite(expiry))
    n.require(time.time() < expiry)
    for name in ('intent', 'selection', 'ownership'):
        record = value.get(name)
        n.require(type(record) is dict and set(record) == {'path', 'sha256'})
        n.require(n.sha(n.read_bytes(n.safe_path(record['path']))) == record['sha256'])
    paper = n.safe_path(value['paper'])
    if value['stage'] == 'intake':
        # Native existing producer allocates its UUID after this scope starts.
        # The proof reader authenticates the owning actor/selection, not an
        # invented preselected run or a newly adopted foreign namespace.
        n.require(value.get('run') is None)
    else:
        run = n.safe_path(value['run'])
        n.require(run.parent.name == 'runs' and run.parent.parent == paper)
    n.require(paper.name.endswith('-' + value['item_key']))
    n.require(type(value.get('source_pins')) is dict and bool(value['source_pins']))
    return copy.deepcopy(value)


def _scope_matches(value, scope):
    n.require(scope is not None)
    n.require(str(n.safe_path(scope.paper)) == value['paper'])
    n.require(value['expires_at'] <= scope.expiry)
    n.require(set(value['allowed_roles']) <= set(scope.stages))
    wire = n.parse(scope.child_scope)
    n.require(wire.get('source_pins') == value['source_pins'])
    refs = wire.get('references', ())
    for name in ('intent', 'selection', 'proof', 'ownership'):
        n.require(value[name] in refs)


@contextmanager
def item_effect_scope(proof_path, proof_sha256):
    """Enter inside a fresh native callback_scope, then borrow credentials."""
    from millefeuille.domain import deferred_execution as execution
    from millefeuille.domain.deferred_final import source_pins

    n.require(_ACTIVE.get() is None)
    scope = execution.active_callback_scope()
    value = _verified(proof_path, proof_sha256)
    _scope_matches(value, scope)
    n.require(value['source_pins'] == source_pins())
    cap = ItemCapability(_MINT)
    cap._facts = value
    cap._scope = scope
    cap._thread = threading.get_ident()
    cap._proof = (str(n.safe_path(proof_path)), proof_sha256)
    cap._digest = n.digest(value)
    owner_key = value['paper']  # Exclusive across epochs/revisions/stages.
    with _LOCK:
        n.require(owner_key not in _OWNERS)
        _OWNERS[owner_key] = cap
        _LIVE.add(cap)
    token = _ACTIVE.set(cap)
    try:
        # Genuine intake run:null means this exact paper, never a guessed UUID.
        execution.admit_path(value['paper'] if value['run'] is None else value['run'])
        yield cap
    finally:
        _ACTIVE.reset(token)
        with _LOCK:
            n.require(_OWNERS.get(owner_key) is cap)
            del _OWNERS[owner_key]
            _LIVE.remove(cap)


def current_capability():
    """Presence accessor only; call require_current before any authority use."""
    return _ACTIVE.get()


def require_current(path=None, role=None, credential_stage=None, *, capability=None):
    from millefeuille.domain import deferred_execution as execution
    from millefeuille.domain.ordinary_retained import native_metadata_active
    n.require(not native_metadata_active())

    cap = _ACTIVE.get()
    n.require(type(cap) is ItemCapability and
              (capability is None or capability is cap))
    with _LOCK:
        n.require(cap in _LIVE and _OWNERS.get(cap._facts['paper']) is cap)
    n.require(cap._thread == threading.get_ident())
    n.require(execution.active_callback_scope() is cap._scope)
    value = _verified(*cap._proof)
    n.require(n.digest(value) == cap._digest)
    _scope_matches(value, cap._scope)
    if path is not None:
        actual = n.safe_path(path)
        paper = Path(value['paper'])
        n.require(actual == paper or actual.is_relative_to(paper))
    if role is not None:
        n.require(role in value['allowed_roles'])
    if credential_stage is not None:
        n.require(credential_stage in _CREDENTIAL_STAGES[value['stage']])
    # Proof validation may hash a complete closed census. Recheck both native
    # proof and callback deadlines AFTER that read-only work, before authority
    # is returned to a credential/path consumer. No null-run path exemption.
    execution.admit_path(value['paper'] if path is None else path, role)
    n.require(time.time() < value['expires_at'])
    # Return an isolated immutable top-level view, never the mint's mutable facts.
    return MappingProxyType(copy.deepcopy(value))
