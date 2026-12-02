"""Concrete ordinary CLI factory; one existing coordinator, no alternate runner.

All models run in coordinate's C-bounded executor. Provisional singleton epochs
are emitted only after authentic immutable science exists. Reconciliation plans
are rebuilt between short own-CAS rounds, never paid-retried after stale CAS.
One all-admitted final epoch is frozen, including preserved science members.
"""

import asyncio
from contextlib import contextmanager, nullcontext
from pathlib import Path

from millefeuille.domain import final_classification as c
from millefeuille.domain import parallel_stage_receipts as j
from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.parallel_native_stages import (
    NativeStageDriver,
    NativeTransports,
)
from millefeuille.domain.pipeline_receipts import save
from millefeuille.domain.postrun_reuse import _ref
from millefeuille.utils.progress import native_progress


class NativeCoordinator:
    def __init__(
        self,
        producer,
        driver,
        rows,
        *,
        checkpoints=None,
        continuation=None,
        readmission_plan=None,
        readmissions=None,
    ):
        j._live_producer(producer)
        n.require(type(driver) is NativeStageDriver and driver.producer is producer)
        self.producer, self.driver = producer, driver
        self.rows = {r["item_key"]: r for r in rows}
        self.checkpoints = checkpoints or {}
        self.continuation = continuation
        self.bindings = {}
        self.readmission_plan = readmission_plan
        self.readmissions = readmissions if readmissions is not None else {}
        self.root = Path(producer.value["events"]).parent
        self.epochs = self.root / "classification-epochs"
        self.recipe = j.checked(producer.recipe)
        self.config = producer.value["config"]
        from millefeuille.domain.native_epoch_contracts import preflight_epoch_contracts

        native_progress("startup", "started", stage="stage-inputs")
        self.epoch_inputs = preflight_epoch_contracts(
            producer.guard_custody, producer.custody, producer.recipe
        )
        native_progress("startup", "completed", stage="stage-inputs")
        n.require(set(self.rows) == set(self.recipe["admitted_keys"]))
        n.require(
            type(self.config["concurrency"]) is int and self.config["concurrency"] > 0
        )
        n.require(self.config["concurrency"] == self.recipe["aggregate_concurrency"])
        import threading

        self._cold_lock = threading.RLock()
        self._cold = {
            "phases": {},
            "close": {},
            "freeze": {},
            "adjudicate": {},
            "sequences": {},
        }

    def cold_state(self):
        import copy

        with self._cold_lock:
            return {
                "bindings": copy.deepcopy(self.bindings),
                "checkpoints": copy.deepcopy(self.checkpoints),
                "state": copy.deepcopy(self._cold),
            }

    def restore_cold(self, state):
        n.require(not self.bindings)
        n.require(set(state) == {"bindings", "checkpoints", "state"})
        n.require(set(state["bindings"]) <= set(self.rows))
        for key, reference in state["bindings"].items():
            binding = j.verify_binding(reference)
            n.require(
                binding["item_key"] == key and binding["recipe"] == self.producer.recipe
            )
        self.bindings = state["bindings"]
        n.require(self.checkpoints == state["checkpoints"])
        self._cold = state["state"]
        n.require(
            set(self._cold) == {"phases", "close", "freeze", "adjudicate", "sequences"}
        )
        for key, phases in list(self._cold["phases"].items()):
            n.require(key in self.rows and set(phases) <= {"provisional", "reconciled"})
            for phase, reference in list(phases.items()):
                self.verify(self.rows[key], reference, phase)

    def callbacks(self):
        def _step_callbacks():
            steps = {}
            for stage in (
                "classify_provisional",
                "classify_reconciled",
                "review",
                "correction",
                "publish",
                "readback",
                "retain",
            ):
                steps[stage] = self.driver.run
            return steps

        return {
            "journal_offsets": dict(self._cold["sequences"]),
            "seed": self.seed,
            "verify": self.verify,
            "steps": _step_callbacks(),
            "close": self.close,
            "adjudications": self.adjudications,
            "adjudicate": self.adjudicate,
            "freeze": self.freeze,
            "settled": self.settled,
            "intake": self.intake,
            "science_ready": self.science_ready,
            "journal": self.journal,
        }

    def _admit_pdf(self, row):
        key = row["item_key"]
        proposed = (
            None if self.readmission_plan is None else j.checked(self.readmission_plan)
        )
        if proposed is None or key not in proposed["required_admission_keys"]:
            return
        n.require(key not in self.readmissions)
        from millefeuille.domain.ordinary_retained import (
            register_native_pdf_readmission,
        )
        from millefeuille.domain.pdf_refusal_readmission import fresh_intake_refs

        with j.pdf_readmission_claim(self.producer, self.readmission_plan, key) as (
            context,
            observation,
        ):
            admitted = observation["admission"]
            refs = fresh_intake_refs(admitted, context)
            register_native_pdf_readmission(
                self.producer.value,
                self.producer.custody,
                self.producer.entered,
                key,
                context,
                admitted,
            )
            with j._PRODUCER_LOCK:
                j._PDF_READMISSIONS[(self.producer.guard["path"], key)] = refs
            self.readmissions[key] = admitted

    @contextmanager
    def intake(self, row):
        key = row["item_key"]
        proposed = (
            None if self.readmission_plan is None else j.checked(self.readmission_plan)
        )
        if proposed is not None and key in proposed["required_admission_keys"]:
            n.require(
                key in self.readmissions
            )  # genuine seed metadata committed it once
            n.require(
                j.verify_pdf_readmission_adjudication(
                    self.readmissions[key]["path"], self.readmissions[key]["sha256"]
                )
            )
        with self.driver.intake(row):
            yield

    def journal(self, row, name, payload):
        key = row["item_key"]
        n.require(self.rows[key] == row)
        record = {
            **payload,
            "schema": "millefeuille-native-coordinator-event/v1",
            "item_key": key,
        }
        if payload.get("sequence") is not None:
            with self._cold_lock:
                self._cold["sequences"][key] = payload["sequence"]
        reference = payload.get("input")
        binding_ref = self.bindings.get(key)
        if reference is not None:
            initial = j.checked(reference)
            n.require(initial["item_key"] == key)
            if initial.get("binding") is not None:
                binding_ref = initial["binding"]
        subject = {"binding": binding_ref} if binding_ref is not None else {}
        if (
            key in self.checkpoints
            and self.checkpoints[key].get("mode") == "completed-preserved"
        ):
            subject["completed_checkpoint"] = self.checkpoints[key]
        path = Path(self.producer.value["events"]) / name
        with j._metadata_transaction(
            self.producer, "claim", key, {path: record}, subject=subject
        ):
            save(path, record)
        native_progress(
            payload.get("phase", "science"),
            "started"
            if payload.get("event_kind") in {"stage-start", "science-start"}
            else "failed"
            if payload.get("exception_class")
            else "held"
            if isinstance(payload.get("output"), dict)
            and payload["output"].get("status") == "held-do-not-replay"
            else "returned",
            stage=payload.get("stage", "science"),
            item_key=key,
            exception_class=payload.get("exception_class"),
            sequence=payload.get("sequence"),
        )
        return _ref(path)

    def _put(self, name, value):
        key = value.get("item_key")
        if value.get("schema") in (
            "millefeuille-native-intake-seed/v1",
            "millefeuille-native-preserved-science-seed/v1",
        ):
            path = Path(self.producer.value["events"]) / name
            subject = {}
            if value.get("binding") is not None:
                subject = {
                    "binding": value["binding"],
                    "completed_checkpoint": value["completed_checkpoint"],
                }
            with j._metadata_transaction(
                self.producer, "seed", key, {path: value}, subject=subject
            ):
                save(path, value)
        else:
            path = self.root / name
            save(path, value)
        return _ref(path)

    def _member(self, binding_ref):
        binding = j.verify_binding(binding_ref)
        from millefeuille.domain.native_epoch_contracts import retained_full

        reservation = retained_full(
            binding["reservation"],
            self.producer.value,
            self.producer.custody,
            key=binding["item_key"],
        )
        result = {
            "item_key": binding["item_key"],
            "science_ref": binding["science_receipt"],
            "provider_reservation_ref": reservation,
            "revision": 0,
        }
        checkpoint = self.checkpoints.get(binding["item_key"])
        if checkpoint is not None and checkpoint.get("mode") == "completed-preserved":
            from millefeuille.domain.ordinary_mixed_resume import (
                verify_completed_checkpoint,
            )

            completed = verify_completed_checkpoint(checkpoint)
            result["completed_checkpoint"] = checkpoint
            # The final renderer performs a new fresh snapshot and final review;
            # publication may never use the historical PASS as candidate authority.
            snapshots = [
                (path, digest)
                for path, digest in completed["chain"]["refs"].items()
                if Path(path).name == "FRESH-WRITEBACK.json"
            ]
            n.require(len(snapshots) == 1)
            path, digest = snapshots[0]
            snapshot = j.checked({"path": path, "sha256": digest})
            result["expected_publication_version"] = snapshot["parent"]["version"]
        return result

    def _bind(self, row, science_reference, *, completed=None):
        science = j.checked(science_reference)
        from millefeuille.domain.native_readmission_paths import final_root

        path = (
            final_root(Path(science["run_dir"]))
            / "parallel-native"
            / n.digest(self.producer.recipe)
        )
        result = j.bind(
            path,
            row,
            science_reference,
            self.producer.recipe,
            producer=self.producer,
            completed_checkpoint=completed,
        )
        self.bindings[row["item_key"]] = result
        return result

    def science_ready(self, row, outcome):
        n.require(outcome["item_key"] == row["item_key"])
        n.require(outcome["status"] == "science-ready-not-final")
        binding_ref = self._bind(row, outcome["science_receipt"])
        epoch = c.epoch_snapshot(
            self.epochs,
            self.config["taxonomy_store"],
            invocation_ref=self.epoch_inputs["intent"],
            selection_ref=self.epoch_inputs["selection"],
            guard_ref=self.epoch_inputs["guard"],
            members=[self._member(binding_ref)],
            kind="provisional",
            concurrency=self.config["concurrency"],
        )
        return self.driver.descriptor(binding_ref, epoch, "provisional")

    def seed(self, row, phase, prior, checkpoint, continuation, frozen):
        key = row["item_key"]
        n.require(self.rows[key] == row and phase in ("provisional", "reconciled"))
        saved = self._cold["phases"].get(key, {}).get(phase)
        if saved is not None:
            self.verify(row, saved, phase)
            return saved
        n.require(checkpoint == self.checkpoints.get(key))
        if phase == "reconciled":
            n.require(frozen["state"] == "FINAL_SNAPSHOT_FROZEN")
            j.verify_final_selector(frozen["epoch"])
            previous = j.checked(prior)
            if previous.get("schema") == j.SCHEMA:
                self.driver.inspect(prior)
            else:
                self.verify(row, prior, "provisional")
            predecessor = prior if previous.get("schema") == j.SCHEMA else None
            return self.driver.descriptor(
                self.bindings[key], frozen["epoch"], phase, predecessor=predecessor
            )
        n.require(prior is None)
        if checkpoint is None:
            with self.producer.custody.lock:
                if key not in self.producer.entered:
                    paper = Path(self.config["output_dir"]) / (
                        "user-" + self.config["library_id"] + "-" + key
                    )
                    n.require(
                        key not in self.producer.custody
                        and not paper.exists()
                        and not paper.is_symlink()
                    )
                    self.producer.entered.add(key)
            self._admit_pdf(row)
        if checkpoint is not None:
            if checkpoint.get("mode") == "completed-preserved":
                from millefeuille.domain.ordinary_mixed_resume import (
                    verify_completed_checkpoint,
                )

                verify_completed_checkpoint(checkpoint)
                bound = self._bind(
                    row, checkpoint["science_receipt"], completed=checkpoint
                )
                return self._put(
                    key + "-preserved-science-seed.json",
                    {
                        "schema": "millefeuille-native-preserved-science-seed/v1",
                        "recipe": self.producer.recipe,
                        "binding": bound,
                        "item_key": key,
                        "phase": phase,
                        "revision": 0,
                        "next_stage": None,
                        "completed_checkpoint": checkpoint,
                        "science_replay": False,
                    },
                )
            return self.science_ready(
                row,
                {
                    "item_key": key,
                    "status": "science-ready-not-final",
                    "science_receipt": checkpoint["science_receipt"],
                },
            )
        return self._put(
            key + "-intake-seed.json",
            {
                "schema": "millefeuille-native-intake-seed/v1",
                "recipe": self.producer.recipe,
                "guard": self.producer.guard,
                "item_key": key,
                "row": row,
                "phase": phase,
                "revision": 0,
                "next_stage": "science",
                "source_pins": self.recipe["execution_source_pins"],
                "execution_authority": False,
            },
        )

    def verify(self, row, reference, phase):
        value = j.checked(reference)
        n.require(self.rows[row["item_key"]] == row)
        schema = value.get("schema")
        if schema == "millefeuille-native-intake-seed/v1":
            n.require(
                value["recipe"] == self.producer.recipe
                and value["guard"] == self.producer.guard
            )
            n.require(
                value["row"] == row
                and value["source_pins"] == self.recipe["execution_source_pins"]
            )
            n.require(
                Path(reference["path"])
                == Path(self.producer.value["events"])
                / (row["item_key"] + "-intake-seed.json")
            )
            n.require(phase == "provisional" and value["next_stage"] == "science")
        elif schema == "millefeuille-native-preserved-science-seed/v1":
            from millefeuille.domain.ordinary_mixed_resume import (
                verify_completed_checkpoint,
            )

            n.require(value["recipe"] == self.producer.recipe)
            n.require(
                value["completed_checkpoint"] == self.checkpoints[row["item_key"]]
            )
            verify_completed_checkpoint(value["completed_checkpoint"])
            j.verify_binding(value["binding"])
            n.require(
                Path(reference["path"])
                == Path(self.producer.value["events"])
                / (row["item_key"] + "-preserved-science-seed.json")
            )
            n.require(phase == "provisional" and value["next_stage"] is None)
        else:
            value = self.driver.inspect(reference)
        n.require(value["item_key"] == row["item_key"] and value["phase"] == phase)
        with self._cold_lock:
            self._cold["phases"].setdefault(row["item_key"], {})[phase] = reference
        return value

    def close(self, references):
        identity = n.digest(sorted(references, key=n.digest))
        if identity in self._cold["close"]:
            result = self._cold["close"][identity]
            self._collection(result)
            return result
        result = self._close(references)
        self._cold["close"][identity] = result
        return result

    def _close(self, references):
        closed = []
        refused = []
        members = []
        for reference in references:
            if reference.get("status") == "ineligible-before-provider":
                n.require(reference.get("isolated_document_refusal") is True)
                refused.append(reference)
                continue
            value = j.checked(reference)
            key = value["item_key"]
            self.verify(self.rows[key], reference, "provisional")
            n.require(value["next_stage"] is None)
            members.append(self._member(value["binding"]))
            if value.get("schema") == j.SCHEMA:
                n.require(value["stage"] == "classify_provisional")
                closed.append(
                    c.epoch_close(value["epoch"], [value["evidence"]["proposal"]])
                )
            else:
                n.require(
                    value["schema"] == "millefeuille-native-preserved-science-seed/v1"
                )
        n.require(
            {m["item_key"] for m in members} | {v["item_key"] for v in refused}
            == set(self.rows)
        )
        n.require(closed)  # This original cohort has genuine provisional members.
        value = {
            "schema": "millefeuille-native-classification-collection-state/v1",
            "state": "RECONCILIATION_COLLECTION_PENDING",
            "recipe": self.producer.recipe,
            "round": 0,
            "pending": closed,
            "reconciliations": [],
            "members": sorted(members, key=lambda m: m["item_key"]),
            "refused": refused,
        }
        return {
            **value,
            "reference": self._put("classification-collection-0.json", value),
        }

    def _collection(self, closed):
        value = j.checked(closed["reference"])
        n.require(value == {k: v for k, v in closed.items() if k != "reference"})
        n.require(value["recipe"] == self.producer.recipe and value["pending"])
        n.require(
            Path(closed["reference"]["path"])
            == self.root
            / ("classification-collection-" + str(value["round"]) + ".json")
        )
        return value

    def adjudications(self, closed):
        if n.digest(closed) in self._cold["freeze"]:
            self._collection(closed)
            return ()
        value = self._collection(closed)
        plan = c.epoch_reconcile_plan(
            value["pending"][0], self.config["taxonomy_store"]
        )
        requests = c.epoch_adjudication_requests(plan)
        return tuple(
            {
                "kind": "adjudication",
                "closed": value["pending"][0],
                "plan": plan,
                "request": request,
            }
            for request in requests
        )

    @contextmanager
    def _epoch_scope(self, task):
        from millefeuille.domain.parallel_item_scope import item_effect_scope

        epoch = c._epoch_document(task["plan"]["epoch"])
        key = epoch["members"][0]["item_key"]
        binding_ref = self.bindings[key]
        with j.claim_epoch_task(
            self.producer,
            binding_ref,
            task["plan"]["epoch"],
            task,
            expires_at=self.driver.deadline,
        ) as proof:
            binding = j.verify_binding(binding_ref)
            with (
                self.driver._scope(proof, binding, proof),
                item_effect_scope(proof["path"], proof["sha256"]) as cap,
            ):
                n.require(task["kind"] in ("install", "adjudication"))
                credentials = (
                    self.driver.borrow(item_capability=cap)
                    if task["kind"] == "adjudication"
                    else nullcontext()
                )
                with credentials:
                    previous = getattr(self.driver._local, "epoch_task", None)
                    self.driver._local.epoch_task = (task, proof)
                    try:
                        yield proof
                    finally:
                        self.driver._local.epoch_task = previous

    def adjudicate(self, task):
        identity = n.digest(task)
        if identity in self._cold["adjudicate"]:
            result = self._cold["adjudicate"][identity]
            n.require(result["task"] == task)
            j._epoch_task_record(result["proof"])
            return result
        result = self._adjudicate(task)
        self._cold["adjudicate"][identity] = result
        return result

    def _adjudicate(self, task):
        with self._epoch_scope(task) as proof:
            transport = NativeTransports(
                self.config,
                Path(proof["path"]).parent / "transports",
                self.driver,
                self.producer.recipe,
            )
            result = asyncio.run(
                c.epoch_adjudication_step(
                    task["plan"],
                    task["request"],
                    admit=transport.admit,
                    category=transport.category,
                )
            )
            return {"task": task, "result": result, "proof": proof}

    def freeze(self, closed, adjudications):
        identity = n.digest(closed)
        if identity in self._cold["freeze"]:
            self._collection(closed)
            result = self._cold["freeze"][identity]
            if result["state"] == "FINAL_SNAPSHOT_FROZEN":
                c._epoch_document(result["epoch"])
            else:
                self._collection(result)
            return result
        result = self._freeze(closed, adjudications)
        self._cold["freeze"][identity] = result
        return result

    def _freeze(self, closed, adjudications):
        value = self._collection(closed)
        current = c.epoch_reconcile_plan(
            value["pending"][0], self.config["taxonomy_store"]
        )
        expected = c.epoch_adjudication_requests(current)
        n.require(len(adjudications) == len(expected))
        n.require([a["task"]["request"] for a in adjudications] == expected)
        for result in adjudications:
            n.require(result["task"]["plan"] == current)
            j._epoch_task_record(result["proof"])
        task = {
            "kind": "install",
            "closed": value["pending"][0],
            "plan": current,
            "request": None,
        }

        @contextmanager
        def install(epoch, pointer, registry):
            from millefeuille.domain.ordinary_retained import (
                installing_parallel_taxonomy,
            )

            n.require(epoch == current["epoch"] and pointer == current["current_ref"])
            material = (
                Path(epoch["path"]).parent
                / "reconciliation"
                / n.digest(current)
                / "material.json"
            )
            prepared = j.prepare_taxonomy_epoch_precommit(
                self.producer, active_proof, _ref(material)
            )
            key = j.checked(
                self.bindings[c._epoch_document(epoch)["members"][0]["item_key"]]
            )["item_key"]
            with installing_parallel_taxonomy(
                self.producer.value,
                self.producer.custody,
                self.producer.entered,
                key,
                Path(self.config["taxonomy_store"]) / "current.json",
                prepared["path"],
                prepared["sha256"],
            ):
                yield

        with self._epoch_scope(task) as active_proof:
            reconciled = c.epoch_reconcile(
                current,
                self.config["taxonomy_store"],
                adjudications=tuple(a["result"] for a in adjudications),
                admit_install=install,
            )
        records = [*value["reconciliations"], reconciled]
        if len(value["pending"]) > 1:
            next_value = {
                **value,
                "round": value["round"] + 1,
                "pending": value["pending"][1:],
                "reconciliations": records,
            }
            return {
                **next_value,
                "reference": self._put(
                    "classification-collection-" + str(next_value["round"]) + ".json",
                    next_value,
                ),
            }
        pdf_barrier = None
        if self.producer.value.get("stopped_terminal_closure") is not None:
            from millefeuille.domain.ordinary_stopped_terminal import terminal_barrier

            pdf_barrier = terminal_barrier(
                self.producer.value,
                self.readmission_plan,
                {m["item_key"] for m in value["members"]},
            )
        elif self.readmission_plan is not None:
            from millefeuille.domain.pdf_refusal_readmission import admission_barrier

            proposed = j.checked(self.readmission_plan)
            pdf_barrier = admission_barrier(
                proposed, tuple(self.readmissions.values()), "ADMISSION_OPEN"
            )
            n.require(pdf_barrier["may_freeze_final_epoch"])
            n.require(
                set(proposed["required_admission_keys"])
                <= {m["item_key"] for m in value["members"]}
            )
        # Native immutable birth returns its FULL ref; no later stat-adoption.
        j._live_producer(self.producer)
        admission_reference = c._epoch_put(
            self.root / "classification-admission-closed.json",
            {
                "schema": "millefeuille-native-classification-admission-closed/v1",
                "invocation_ref": self.epoch_inputs["intent"],
                "selection_ref": self.epoch_inputs["selection"],
                "reconciliations": sorted(records, key=lambda r: r["path"]),
                "final_member_keys": sorted(m["item_key"] for m in value["members"]),
                "outstanding_batches": 0,
                "unknown_effects_replayed": False,
                "pdf_readmission_barrier": pdf_barrier,
                "recipe": self.producer.recipe,
            },
        )
        epoch = c.epoch_final_snapshot(
            self.epochs,
            self.config["taxonomy_store"],
            records,
            value["members"],
            invocation_ref=self.epoch_inputs["intent"],
            selection_ref=self.epoch_inputs["selection"],
            guard_ref=self.epoch_inputs["guard"],
            admission_ref=admission_reference,
            concurrency=self.config["concurrency"],
        )
        return {"state": "FINAL_SNAPSHOT_FROZEN", "epoch": epoch}

    def settled(self, row, reference, stopped):
        raw = j.checked(reference)
        if raw.get("schema") == "millefeuille-native-preserved-science-seed/v1":
            self.verify(row, reference, "provisional")
            n.require(stopped)
            return {
                "item_key": row["item_key"],
                "status": "science-preserved-final-pass-pending",
                "science_receipt": self.checkpoints[row["item_key"]]["science_receipt"],
                "native_seed": reference,
                "current_final_epoch_complete": False,
                "science_replay": False,
            }
        value = self.driver.inspect(reference)
        if value["next_stage"] is not None:
            n.require(stopped)
            return {
                "item_key": row["item_key"],
                "status": "native-stage-held-no-replay",
                "native_stage_receipt": reference,
                "publication_verified": False,
            }
        return self.driver.settled(row, reference)
