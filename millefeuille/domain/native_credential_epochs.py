"""Product-owned credential renewal at drained native coordinator cuts.

A credential epoch changes transport freshness only. Original intent, selection,
held effects, source/custody, fences and spending/resource admission stay intact.
No stage replay, helper launcher, model supervisor or background refresher.
"""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import threading
import time

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.evidence_reads import identity
from millefeuille.domain.pipeline_guards import Paused
from millefeuille.domain.postrun_reuse import _ref, read_role
from millefeuille.utils.progress import native_progress

SCHEMA = "millefeuille-native-credential-epoch/v1"
RENEW_BEFORE = 3600


class CredentialEpochBoundaryRequired(Paused):
    """Pre-callback credential-only refusal; no paid/unknown effect to replay."""

    def __init__(self):
        super().__init__(
            "drained credential epoch boundary required",
            reason="CREDENTIAL_GENERATION_EXPIRED",
        )


def _generation(owner):
    """Nonsecret, descriptor-pinned provenance; old generation files stay put."""
    name = ".millefeuille-generation.json"
    fd = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME, dir_fd=owner._generation_fd
    )
    try:
        before = os.fstat(fd)
        owner._verify(before)
        n.require(0 < before.st_size <= 65536)
        raw = os.read(fd, before.st_size + 1)
        n.require(identity(before) == identity(os.fstat(fd)))
        n.require(
            identity(before)
            == identity(
                os.stat(name, dir_fd=owner._generation_fd, follow_symlinks=False)
            )
        )
        n.require(len(raw) == before.st_size and json.loads(raw) == owner._metadata)
        return {
            "path": str(Path(owner.runtime_root) / owner._generation / name),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "custody": list(identity(before)),
            "runtime_root": owner.runtime_root,
            "generation": owner._generation,
            "ownership_profile": owner._ownership_profile,
            "created_at": owner._metadata["created_at_unix"],
            "expires_at": owner._metadata["expires_at_unix"],
        }
    finally:
        os.close(fd)


def verify_generation(value):
    """Historical provenance, not a fresh credential scope or execution grant."""
    from millefeuille.credentials import _GENERATION, PRINCIPAL, CredentialSession

    n.require(type(value) is dict and _GENERATION.fullmatch(value["generation"]))
    root = Path(value["runtime_root"])
    n.require(
        value["path"]
        == str(root / value["generation"] / ".millefeuille-generation.json")
    )
    reader = CredentialSession(
        root,
        library_id="",
        allowed_stages=(),
        ownership_profile=value["ownership_profile"],
    )
    generation_fd = fd = None
    try:
        reader._open_root()
        generation_fd = os.open(
            value["generation"],
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
            dir_fd=reader._root_fd,
        )
        reader._verify(os.fstat(generation_fd), directory=True)
        fd = os.open(
            ".millefeuille-generation.json",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME,
            dir_fd=generation_fd,
        )
        before = os.fstat(fd)
        reader._verify(before)
        n.require(list(identity(before)) == value["custody"])
        n.require(0 < before.st_size <= 65536)
        raw = os.read(fd, before.st_size + 1)
        n.require(identity(before) == identity(os.fstat(fd)))
        n.require(
            identity(before)
            == identity(
                os.stat(
                    ".millefeuille-generation.json",
                    dir_fd=generation_fd,
                    follow_symlinks=False,
                )
            )
        )
        n.require(hashlib.sha256(raw).hexdigest() == value["sha256"])
        metadata = json.loads(raw)
        n.require(metadata["schema"] == "millefeuille-credential-generation/v1")
        n.require(metadata["complete"] is True)
        n.require(metadata["principal"] == PRINCIPAL)
        n.require(metadata["transport"] == "metadata-rest")
        n.require(metadata["generation"] == value["generation"])
        n.require(metadata["created_at_unix"] == value["created_at"])
        n.require(metadata["expires_at_unix"] == value["expires_at"])
        n.require(value["expires_at"] == value["created_at"] + 18000)
    finally:
        if fd is not None:
            os.close(fd)
        if generation_fd is not None:
            os.close(generation_fd)
        reader.close()


def verify_epoch(reference, *, recipe, guard, intent, selection):
    """Read the exact append-only chain; never turn a JSON file into authority."""
    first = current = read_role(reference)
    expected_sequence = current["sequence"]
    n.require(type(expected_sequence) is int and expected_sequence >= 0)
    while True:
        n.require(current["schema"] == SCHEMA)
        n.require(current["sequence"] == expected_sequence)
        n.require(current["recipe"] == recipe and current["guard"] == guard)
        n.require(current["intent"] == intent and current["selection"] == selection)
        recipe_value = read_role(recipe)
        guard_value = read_role(guard)
        n.require(current["source_pins"] == recipe_value["execution_source_pins"])
        n.require(
            Path(reference["path"])
            == Path(guard_value["events"])
            / ("credential-epoch-" + str(expected_sequence).zfill(6) + ".json")
        )
        verify_generation(current["generation"])
        n.require(current["expires_at"] == current["generation"]["expires_at"])
        if expected_sequence == 0:
            n.require(current["previous"] is None)
            break
        reference = current["previous"]
        previous = read_role(reference)
        n.require(
            previous["generation"]["generation"] != current["generation"]["generation"]
        )
        n.require(
            previous["generation"]["created_at"] <= current["generation"]["created_at"]
        )
        current = previous
        expected_sequence -= 1
    return first


class NativeCredentialEpochs:
    def __init__(self, args, owner, root):
        from millefeuille.credential_provisioning import load_config
        from millefeuille.credentials import _SCOPE, CredentialSession
        from millefeuille.domain.parallel_stage_receipts import _root_owned

        n.require(type(owner) is CredentialSession and _SCOPE.get() is owner)
        _root_owned(root)
        self.args, self.owner, self.root = args, owner, Path(root)
        self.config_path = getattr(args, "credential_config", None)
        self.config = load_config(self.config_path) if self.config_path else None
        if self.config is not None:
            n.require(str(self.config.runtime_root) == owner.runtime_root)
        self.producer = self.driver = self.integrity = None
        self.reference = None
        self.sequence = -1
        self.lock = threading.RLock()
        self.workers = 0
        self.requested = False
        self.borrow_scope = self._borrow = None
        self.thread = threading.get_ident()
        if owner._generation_fd is None:
            owner.prepare_generation()
        if self.due():
            self._refresh()

    def pinned_expiry(self):
        return self.owner.pinned_expiry()

    def request(self):
        with self.lock:
            self.requested = True

    def due(self):
        return self.requested or time.time() + RENEW_BEFORE >= self.pinned_expiry()

    def _refresh(self):
        from millefeuille.credential_provisioning import load_config, refresh
        from millefeuille.credentials import _SCOPE, CredentialSession

        n.require(threading.get_ident() == self.thread and self.workers == 0)
        n.require(_SCOPE.get() is self.owner and self.config is not None)
        n.require(load_config(self.config_path) == self.config)
        n.require(self.owner._generation_fd is not None)
        if self.borrow_scope is not None:
            self.borrow_scope.__exit__(None, None, None)
            self.borrow_scope = self._borrow = None
        fresh = None
        token = _SCOPE.set(None)
        try:
            refresh(self.config)  # Existing qualified metadata-rest implementation.
            fresh = CredentialSession(
                self.owner.runtime_root,
                library_id=self.owner.library_id,
                allowed_stages=self.owner.allowed_stages,
                ownership_profile=self.owner._ownership_profile,
            )
            fresh_token = _SCOPE.set(fresh)
            try:
                fresh.prepare_generation()
            finally:
                _SCOPE.reset(fresh_token)
            n.require(fresh._generation != self.owner._generation)
            # No borrower or native effect claim is live at this point. Only the
            # command owner identity survives; prior disk generations are kept.
            self.owner.close()
            self.owner.__dict__.update(fresh.__dict__)
            fresh._root_fd = fresh._generation_fd = None
        except BaseException:
            if fresh is not None:
                fresh.close()
            raise
        finally:
            _SCOPE.reset(token)
        self.requested = False
        if self.producer is not None:
            self._open_borrow()

    def _open_borrow(self):
        from millefeuille.credentials import worker_credential_scopes

        self.borrow_scope = worker_credential_scopes(self.owner)
        self._borrow = self.borrow_scope.__enter__()

    @contextmanager
    def workers_scope(self, producer, integrity):
        self.producer, self.integrity = producer, integrity
        self._open_borrow()
        try:
            yield self.borrow
        finally:
            if self.borrow_scope is not None:
                self.borrow_scope.__exit__(None, None, None)
                self.borrow_scope = self._borrow = None

    @contextmanager
    def borrow(self, **kwargs):
        with self.lock:
            n.require(self._borrow is not None)
            self.workers += 1
            borrow = self._borrow
        try:
            with borrow(**kwargs) as view:
                yield view
        finally:
            with self.lock:
                self.workers -= 1

    def boundary(self):
        """Only the coordinator calls this with its existing executor drained."""
        from millefeuille.domain import parallel_stage_receipts as j
        from millefeuille.domain.pipeline_guards import check_pause

        with self.lock:
            n.require(threading.get_ident() == self.thread and self.workers == 0)
            j._live_producer(self.producer)
            with j._PRODUCER_LOCK:
                n.require(
                    not any(c["producer"] is self.producer for c in j._CLAIMS.values())
                )
            n.require(not self.producer.custody.failed)
            n.require(not any(self.producer.custody.metadata_pending.values()))
            check_pause(self.root / "PAUSE")
            check_pause(Path(self.producer.value["config"]["shared_stop"]))
            if self.reference is not None and not self.due():
                return
            self.integrity()  # Full non-temporal admission, never skips holds.
            if self.due():
                native_progress("startup", "started", stage="credential-provisioning")
                self._refresh()
                native_progress("startup", "completed", stage="credential-provisioning")
            self._commit()
            if self.driver is not None:
                self.driver.deadline = self.pinned_expiry()
                self.driver.wire["expires"] = self.pinned_expiry()
                self.driver.wire["credential_epoch"] = self.reference
                self.driver.wire["references"] = (
                    *self.driver.wire["references"],
                    self.reference,
                )

    def _commit(self):
        from millefeuille.domain import parallel_stage_receipts as j
        from millefeuille.domain.pipeline_receipts import save

        p = self.producer
        self.sequence += 1
        key = read_role(p.recipe)["admitted_keys"][0]
        path = Path(p.value["events"]) / (
            "credential-epoch-" + str(self.sequence).zfill(6) + ".json"
        )
        value = {
            "schema": SCHEMA,
            "sequence": self.sequence,
            "previous": self.reference,
            "recipe": p.recipe,
            "guard": p.guard,
            "intent": p.value["config"]["invocation_intent"],
            "selection": p.value["config"]["selection_ref"],
            "source_pins": read_role(p.recipe)["execution_source_pins"],
            "actor": p.actor,
            "generation": _generation(self.owner),
            "expires_at": self.pinned_expiry(),
        }
        with j._metadata_transaction(p, "claim", key, {path: value}):
            save(path, value)
        self.reference = _ref(path)
        p.credential_epoch = self.reference
