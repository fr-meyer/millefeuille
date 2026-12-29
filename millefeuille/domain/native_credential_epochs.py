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
import re
import threading
import time

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.evidence_reads import identity
from millefeuille.domain.pipeline_guards import Paused
from millefeuille.domain.postrun_reuse import _ref, read_role
from millefeuille.utils.progress import native_progress

SCHEMA = "millefeuille-native-credential-epoch/v2"
COMMIT_SCHEMA = "millefeuille-native-credential-epoch-commit/v1"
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
        return metadata
    finally:
        if fd is not None:
            os.close(fd)
        if generation_fd is not None:
            os.close(generation_fd)
        reader.close()


def _protected_snapshot(path):
    """Reuse native protected-path policy, but never update retained atime."""
    from millefeuille import credential_provisioning as auth

    path = auth._absolute(os.fspath(path))
    parent = fd = None
    try:
        parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        auth._safe(os.fstat(parent), directory=True)
        for part in path.parts[1:-1]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
            )
            os.close(parent)
            parent = child
            auth._safe(os.fstat(parent), directory=True)
        fd = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOATIME,
            dir_fd=parent,
        )
        before = os.fstat(fd)
        auth._safe(before)
        n.require(0 < before.st_size <= 1024 * 1024)
        raw = os.read(fd, before.st_size + 1)
        n.require(len(raw) == before.st_size)
        n.require(
            identity(before)
            == identity(os.fstat(fd))
            == identity(os.stat(path.name, dir_fd=parent, follow_symlinks=False))
        )
        return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}, raw
    finally:
        if fd is not None:
            os.close(fd)
        if parent is not None:
            os.close(parent)


def _auth_context(config_path, library_id, allowed_stages):
    from millefeuille import credential_provisioning as auth
    from millefeuille._vendor import qualified_gcp_sm as core
    from millefeuille.credentials import PRINCIPAL

    reference, raw = _protected_snapshot(config_path)
    config = auth._config_from_bytes(raw)
    allowlist, raw = _protected_snapshot(config.allowlist)
    manifest = auth._manifest_from_bytes(config, core, raw)
    n.require(
        set(allowed_stages) == {"discovery", "ocr", "science", "decisions", "writeback"}
    )
    binding = {
        "schema": "millefeuille-native-credential-projection/v1",
        "config": reference,
        "allowlist": allowlist,
        "manifest": manifest,
        "runtime_root": str(config.runtime_root),
        "principal": PRINCIPAL,
        "transport": "metadata-rest",
        "ownership_profile": config.ownership_profile,
        "library_id": str(library_id),
        "allowed_stages": sorted(allowed_stages),
    }
    return config, binding


def _projection(binding, generation):
    return n.digest({"binding": binding, "generation": generation})


def _record_path(guard, sequence, *, seal=False):
    value = read_role(guard)
    suffix = ".commit.json" if seal else ".json"
    return Path(value["events"]) / (
        "credential-epoch-" + str(sequence).zfill(6) + suffix
    )


def _verify_bound_generation(generation, binding):
    from millefeuille._vendor import qualified_gcp_sm as core

    n.require(generation["runtime_root"] == binding["runtime_root"])
    n.require(generation["ownership_profile"] == binding["ownership_profile"])
    metadata = verify_generation(generation)
    n.require(set(metadata["entries"]) == set(binding["manifest"]))
    for logical, spec in binding["manifest"].items():
        entry = metadata["entries"][logical]
        n.require(entry["state"] == "ENABLED")
        n.require(str(entry["requested_version"]) == str(spec.get("version", "latest")))
        core.validated_resource(spec, entry["resolved_version"])
    return metadata


def _verify_record(value, *, recipe, guard, intent, selection):
    n.require(value["schema"] == SCHEMA)
    n.require(type(value["sequence"]) is int and value["sequence"] >= 0)
    n.require(value["recipe"] == recipe and value["guard"] == guard)
    n.require(value["intent"] == intent and value["selection"] == selection)
    recipe_value, guard_value = read_role(recipe), read_role(guard)
    n.require(value["source_pins"] == recipe_value["execution_source_pins"])
    n.require(guard_value["config"]["invocation_intent"] == intent)
    n.require(guard_value["config"]["selection_ref"] == selection)
    n.require(read_role(intent)["selection"] == selection)
    binding = value["projection"]
    _, actual = _auth_context(
        binding["config"]["path"], binding["library_id"], binding["allowed_stages"]
    )
    n.require(actual == binding)
    n.require(binding["library_id"] == str(guard_value["config"]["library_id"]))
    generation = value["generation"]
    n.require(generation["runtime_root"] == binding["runtime_root"])
    n.require(generation["ownership_profile"] == binding["ownership_profile"])
    _verify_bound_generation(generation, binding)
    n.require(value["expires_at"] == generation["expires_at"])
    n.require(value["projection_id"] == _projection(binding, generation))
    n.require(
        generation["created_at"] - 30
        <= value["pinned_at"]
        <= generation["created_at"] + 300
    )
    n.require(value["pinned_at"] <= value["recorded_at"] < value["expires_at"])
    actor = value["actor"]
    n.require(set(actor) == {"pid", "start_ticks", "boot_id"})
    n.require(type(actor["pid"]) is int and actor["pid"] > 0)
    n.require(type(actor["start_ticks"]) is str and actor["start_ticks"].isdigit())
    n.require(type(actor["boot_id"]) is str and len(actor["boot_id"]) == 36)
    cut = value["transition"]
    if cut is not None:
        n.require(cut["schema"] == "millefeuille-native-drained-credential-cut/v1")
        n.require(cut["actor"] == actor and cut["borrowed_workers"] == 0)
        n.require(
            cut["native_effect_claims"] == 0 and cut["old_projection_closed"] is True
        )
        old = cut["generation"]
        _verify_bound_generation(old, binding)
        n.require(old["runtime_root"] == generation["runtime_root"])
        n.require(old["ownership_profile"] == generation["ownership_profile"])
        n.require(old["generation"] != generation["generation"])
        n.require(old["created_at"] < generation["created_at"])
        n.require(cut["projection_id"] == _projection(binding, old))
        n.require(old["expires_at"] - RENEW_BEFORE <= cut["closed_at"])
        n.require(cut["closed_at"] - 30 <= generation["created_at"])
        n.require(cut["closed_at"] <= value["pinned_at"] <= cut["completed_at"])
        n.require(cut["completed_at"] <= value["recorded_at"])
    return value


def _verify_seal(seal, record_reference, value):
    n.require(seal["schema"] == COMMIT_SCHEMA and seal["epoch"] == record_reference)
    n.require(seal["sequence"] == value["sequence"])
    n.require(seal["previous"] == value["previous"] and seal["actor"] == value["actor"])
    receipt = seal["native_commit"]
    n.require(receipt["schema"] == "millefeuille-native-metadata-commit/v1")
    facts = receipt["facts"]
    # The genuine metadata producer always normalizes this subject, including
    # the native readmission stage root when present; it never emits {}.
    n.require(receipt["subject"] == {"stage_root": facts["stage_root"]})
    n.require(facts["schema"] == "millefeuille-native-metadata-transaction/v1")
    n.require(
        facts["producer_authenticated"] is True and facts["metadata_only"] is True
    )
    n.require(facts["allowed_roles"] == [] and facts["kind"] == "claim")
    n.require(receipt["actor"] == value["actor"])
    n.require(re.fullmatch("[0-9a-f]{64}", facts["transaction_id"]) is not None)
    n.require(
        facts["guard"] == value["guard"] and facts["recipe_ref"] == value["recipe"]
    )
    n.require(
        facts["intent"] == value["intent"] and facts["selection"] == value["selection"]
    )
    n.require(facts["source_pins"] == value["source_pins"])
    recipe = read_role(value["recipe"])
    n.require(facts["current_invocation"] == recipe["current_invocation"])
    n.require(facts["item_key"] in recipe["admitted_keys"])
    n.require(
        facts["new_paths"] == [{"path": record_reference["path"], "kind": "json"}]
    )
    n.require(
        receipt["outputs"]
        == [
            {
                "path": record_reference["path"],
                "kind": "json",
                "sha256": record_reference["sha256"],
            }
        ]
    )
    n.require(receipt["records_sha256"] == n.digest({record_reference["path"]: value}))


def _verify_cold_transition(value, previous):
    from millefeuille.domain.native_campaign_checkpoint import verify_seal
    from millefeuille.domain.ordinary_stopped_terminal import _actor_gone

    reference = value.get("cold_checkpoint")
    n.require(reference is not None)
    seal = read_role(reference)
    checkpoint = verify_seal(seal, read_role(seal["checkpoint"]))
    n.require(checkpoint["actor"] == previous["actor"])
    n.require(checkpoint["credential_epoch"] == value["previous"])
    n.require(
        checkpoint["recipe"] == value["recipe"]
        and checkpoint["guard"] == value["guard"]
    )
    n.require(
        checkpoint["intent"] == value["intent"]
        and checkpoint["selection"] == value["selection"]
    )
    n.require(checkpoint["source_pins"] == value["source_pins"])
    n.require(value["actor"] != previous["actor"])
    n.require(value["projection"] == previous["projection"])
    n.require(value["recorded_at"] >= previous["recorded_at"])
    _actor_gone(previous["actor"])
    return checkpoint


def verify_epoch(reference, *, recipe, guard, intent, selection, expected_actor=None):
    """Authenticate sealed append-only history, never freshness or actor death.

    v1 unsealed observations cannot extend authority. A v2 epoch pointer names
    its commit seal; no partially written/orphan record can become a grant.
    """
    from millefeuille.domain.parallel_stage_receipts import metadata_reference_contract

    metadata_reference_contract(guard, read_role(guard), recipe)
    tip = None
    successor = None
    expected = None
    transactions = set()
    while reference is not None:
        seal = read_role(reference)
        n.require(seal["schema"] == COMMIT_SCHEMA)
        value = _verify_record(
            read_role(seal["epoch"]),
            recipe=recipe,
            guard=guard,
            intent=intent,
            selection=selection,
        )
        if expected_actor is not None and tip is None:
            n.require(value["actor"] == expected_actor)
        sequence = value["sequence"]
        n.require(Path(reference["path"]) == _record_path(guard, sequence, seal=True))
        n.require(Path(seal["epoch"]["path"]) == _record_path(guard, sequence))
        _verify_seal(seal, seal["epoch"], value)
        transaction = seal["native_commit"]["facts"]["transaction_id"]
        n.require(transaction not in transactions)
        transactions.add(transaction)
        if tip is None:
            tip = value
            expected = sequence
        n.require(sequence == expected)
        if successor is not None:
            if successor.get("cold_checkpoint") is not None:
                _verify_cold_transition(successor, value)
            else:
                n.require(successor["actor"] == value["actor"])
                n.require(successor["projection"] == value["projection"])
                n.require(successor["transition"] is not None)
                n.require(successor["transition"]["generation"] == value["generation"])
                n.require(successor["transition"]["closed_at"] >= value["recorded_at"])
                n.require(successor["recorded_at"] >= value["recorded_at"])
        if sequence == 0:
            n.require(value["previous"] is None)
        else:
            n.require(
                value["previous"] is not None
                and (
                    value["transition"] is not None
                    or value.get("cold_checkpoint") is not None
                )
            )
        reference = value["previous"]
        successor = value
        expected -= 1
    n.require(tip is not None and expected == -1)
    return tip


def verify_epoch_inventory(
    files, *, recipe, guard, intent, selection, tip=None, expected_actor=None
):
    """Cold terminal integration: caller-owned full10 census in; typed roles out.

    Does not enumerate namespaces, acquire credentials, infer actor death,
    release PAUSE/holds or authorize replay. Caller retains all those gates.
    """
    from millefeuille.domain.ordinary_retained import pin

    events = Path(read_role(guard)["events"])
    epochs = {}
    for raw_path, reference in files.items():
        path = Path(raw_path)
        if path.parent != events or not path.name.startswith("credential-epoch-"):
            continue
        match = re.fullmatch(r"credential-epoch-(\d{6})(\.commit)?\.json", path.name)
        n.require(match is not None and reference["path"] == str(path))
        n.require("custody" in reference)
        pin(reference)
        sequence = int(match[1])
        epochs.setdefault(sequence, {})["seal" if match[2] else "epoch"] = reference
    if not epochs:
        n.require(tip is None)
        return {
            "schema": "millefeuille-native-credential-epoch-inventory/v1",
            "tip": None,
            "roles": {},
            "execution_authority": False,
        }
    n.require(sorted(epochs) == list(range(max(epochs) + 1)))
    n.require(expected_actor is not None)  # Independently qualified terminal actor.
    roles = {}
    previous = None
    for sequence in sorted(epochs):
        pair = epochs[sequence]
        n.require(set(pair) == {"epoch", "seal"})
        epoch_reference = {k: pair["epoch"][k] for k in ("path", "sha256")}
        seal_reference = {k: pair["seal"][k] for k in ("path", "sha256")}
        seal, value = read_role(seal_reference), read_role(epoch_reference)
        n.require(seal["epoch"] == epoch_reference and value["previous"] == previous)
        verify_epoch(
            seal_reference,
            recipe=recipe,
            guard=guard,
            intent=intent,
            selection=selection,
            expected_actor=expected_actor
            if sequence == max(epochs)
            else value["actor"],
        )
        roles[epoch_reference["path"]] = "native-credential-epoch"
        roles[seal_reference["path"]] = "native-credential-epoch-commit"
        previous = seal_reference
    if tip is not None:
        n.require(tip == previous)
    for raw_path in roles:
        pin(files[raw_path])
    return {
        "schema": "millefeuille-native-credential-epoch-inventory/v1",
        "tip": previous,
        "roles": roles,
        "execution_authority": False,
    }


class NativeCredentialEpochs:
    def __init__(self, args, owner, root):
        from millefeuille.credentials import _SCOPE, CredentialSession
        from millefeuille.domain.parallel_stage_receipts import _root_owned

        n.require(type(owner) is CredentialSession and _SCOPE.get() is owner)
        _root_owned(root)
        self.args, self.owner, self.root = args, owner, Path(root)
        self.config_path = getattr(args, "credential_config", None)
        self.config, self.binding = (
            _auth_context(self.config_path, owner.library_id, owner.allowed_stages)
            if self.config_path
            else (None, None)
        )
        self.last_cut = None
        self.cold_checkpoint = None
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
        from millefeuille.credential_provisioning import refresh
        from millefeuille.credentials import _SCOPE, CredentialSession

        n.require(threading.get_ident() == self.thread and self.workers == 0)
        n.require(_SCOPE.get() is self.owner and self.config is not None)
        current_config, current_binding = _auth_context(
            self.config_path, self.owner.library_id, self.owner.allowed_stages
        )
        n.require(current_config == self.config and current_binding == self.binding)
        n.require(self.owner._generation_fd is not None)
        old_generation = _generation(self.owner)
        if self.borrow_scope is not None:
            self.borrow_scope.__exit__(None, None, None)
            self.borrow_scope = self._borrow = None
        from millefeuille.domain import parallel_stage_receipts as j

        with j._PRODUCER_LOCK:
            n.require(
                not any(
                    Path(c["producer"].value["config"]["output_dir"]) == self.root
                    for c in j._CLAIMS.values()
                )
            )
        cut = {
            "schema": "millefeuille-native-drained-credential-cut/v1",
            "actor": j._actor(),
            "generation": old_generation,
            "projection_id": _projection(self.binding, old_generation),
            "closed_at": time.time(),
            "borrowed_workers": 0,
            "native_effect_claims": 0,
            "old_projection_closed": True,
        }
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
        cut["completed_at"] = time.time()
        self.last_cut = cut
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
            if self.config is None:
                # Preserve the existing helper-only lease; never fabricate a
                # native acquisition/projection history for that auth route.
                if self.due():
                    self._refresh()  # Denies without configured native authority.
                return
            if (
                self.reference is not None
                and self.cold_checkpoint is None
                and not self.due()
            ):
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

    def restore_cold(self, cold):
        n.require(self.reference is None and self.sequence == -1)
        reference = cold["value"]["credential_epoch"]
        n.require(reference is not None)
        previous = verify_epoch(
            reference,
            recipe=cold["value"]["recipe"],
            guard=cold["value"]["guard"],
            intent=cold["value"]["intent"],
            selection=cold["value"]["selection"],
            expected_actor=cold["value"]["actor"],
        )
        n.require(previous["projection"] == self.binding)
        self.reference, self.sequence = reference, previous["sequence"]
        self.cold_checkpoint = cold["seal"]
        # New command: no borrowed old projection exists to close. Preserve
        # authentic prior generation without inventing a drained refresh cut.
        self.last_cut = None

    def _commit(self):
        from millefeuille.credentials import _SCOPE
        from millefeuille.domain import parallel_stage_receipts as j
        from millefeuille.domain.pipeline_receipts import save

        p = self.producer
        n.require(threading.get_ident() == self.thread and self.workers == 0)
        n.require(_SCOPE.get() is self.owner)
        j._live_producer(p)
        with j._PRODUCER_LOCK:
            n.require(not any(c["producer"] is p for c in j._CLAIMS.values()))
        n.require(not p.custody.failed and not any(p.custody.metadata_pending.values()))
        self.sequence += 1
        key = read_role(p.recipe)["admitted_keys"][0]
        path = _record_path(p.guard, self.sequence)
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
            "projection": self.binding,
            "pinned_at": self.owner._started_wall,
            "recorded_at": time.time(),
            "transition": self.last_cut,
        }
        value["projection_id"] = _projection(self.binding, value["generation"])
        if self.cold_checkpoint is not None:
            value["cold_checkpoint"] = self.cold_checkpoint
        with j._metadata_transaction(p, "claim", key, {path: value}) as authority:
            save(path, value)
        reference = _ref(path)
        seal_path = _record_path(p.guard, self.sequence, seal=True)
        seal = {
            "schema": COMMIT_SCHEMA,
            "epoch": reference,
            "sequence": self.sequence,
            "previous": self.reference,
            "actor": p.actor,
            "native_commit": j.native_metadata_commit_receipt(authority),
        }
        with j._metadata_transaction(p, "claim", key, {seal_path: seal}):
            save(seal_path, seal)
        self.reference = _ref(seal_path)
        p.credential_epoch = self.reference
        self.last_cut = None
        self.cold_checkpoint = None


def retirement_epoch_binding(run, binding, *, guard, intent, selection):
    """Only a live native callback plus matching borrowed projection qualifies.

    Legacy/no-epoch callers retain their existing deadline. A serialized epoch
    observation alone can never select this branch or authorize retirement.
    """
    from millefeuille.credentials import current_worker_projection
    from millefeuille.domain import deferred_execution as execution

    scope = execution._ACTIVE.get()
    if scope is None:
        return None
    scope = execution.active_callback_scope()
    wire = n.parse(scope.child_scope)
    candidates = [
        r
        for r in wire.get("references", ())
        if Path(r["path"]).name.startswith("credential-epoch-")
        and r["path"].endswith(".commit.json")
    ]
    if not candidates:
        return None
    reference = candidates[-1]
    seal = read_role(reference)
    record = read_role(seal["epoch"])
    from millefeuille.domain.parallel_stage_receipts import _actor

    epoch = verify_epoch(
        reference,
        recipe=record["recipe"],
        guard=guard,
        intent=intent,
        selection=selection,
        expected_actor=_actor(),
    )
    projection = current_worker_projection()
    n.require(projection["generation"] == epoch["generation"]["generation"])
    n.require(projection["runtime_root"] == epoch["projection"]["runtime_root"])
    n.require(
        projection["ownership_profile"] == epoch["projection"]["ownership_profile"]
    )
    n.require(projection["library_id"] == epoch["projection"]["library_id"])
    n.require(projection["allowed_stages"] == epoch["projection"]["allowed_stages"])
    n.require(projection["expires_at"] == epoch["expires_at"])
    execution.admit_path(run, "retention")
    value = {
        "schema": "millefeuille-native-retirement-credential-binding/v1",
        "credential_epoch": reference,
        "recipe": epoch["recipe"],
        "guard": guard,
        "intent": intent,
        "selection": selection,
        "run_dir": str(n.safe_path(run)),
        "item_key": binding["item_key"],
        "projection_id": epoch["projection_id"],
        "callback_scope": wire,
        "recorded_at": time.time(),
        "deadline": min(scope.expiry, epoch["expires_at"]),
    }
    verify_retirement_epoch_binding(
        value, run=run, binding=binding, guard=guard, intent=intent, selection=selection
    )
    n.require(time.time() < value["deadline"])
    return value


def verify_retirement_epoch_binding(value, *, run, binding, guard, intent, selection):
    """Cold positive eligibility evidence; never a live capability or replay grant."""
    n.require(value["schema"] == "millefeuille-native-retirement-credential-binding/v1")
    n.require(
        value["guard"] == guard
        and value["intent"] == intent
        and value["selection"] == selection
    )
    n.require(value["run_dir"] == str(n.safe_path(run)))
    n.require(value["item_key"] == binding["item_key"])
    epoch = verify_epoch(
        value["credential_epoch"],
        recipe=value["recipe"],
        guard=guard,
        intent=intent,
        selection=selection,
    )
    n.require(value["projection_id"] == epoch["projection_id"])
    wire = value["callback_scope"]
    n.require(wire["schema"] == "millefeuille-deferred-deny-scope/v1")
    n.require(n.safe_path(wire["paper"]) == n.safe_path(run).parent.parent)
    n.require("retention" in wire["allowed_stages"])
    n.require(wire["source_pins"] == epoch["source_pins"])
    n.require(
        all(
            r in wire["references"]
            for r in (guard, intent, selection, value["credential_epoch"])
        )
    )
    n.require(value["deadline"] == min(wire["expires"], epoch["expires_at"]))
    n.require(epoch["recorded_at"] <= value["recorded_at"] < value["deadline"])
    return value["deadline"]
