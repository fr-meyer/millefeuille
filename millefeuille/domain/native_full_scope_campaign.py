"""Explicit campaign admission into the SAME ordinary native coordinator.

Historical selection/intent/UNKNOWN files are immutable prior evidence. A native
opaque terminal observation, not input JSON, qualifies original first admission
or scientific reuse. This module is orchestration, not a provider/scheduler.
"""

from __future__ import annotations

from contextlib import ExitStack
import copy
from dataclasses import dataclass
import os
from pathlib import Path

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.full_scope_selection import (
    _scope,
    load_scope_manifest,
    read_reference,
    reference,
    refresh_explicit_scope,
    validate_explicit_selection,
)


class CampaignGateError(RuntimeError):
    """Concrete native source/admission gate; never permission for fallback."""


def _need(value, message):
    if not value:
        raise CampaignGateError(message)


def selection_bounds(scope, library, maximum):
    value = _scope(scope)
    _need(
        value["library_id"] == library and maximum >= len(value["parents"]),
        "Explicit campaign library/max-items does not cover its immutable scope",
    )
    return {
        "selection_mode": "explicit-scope",
        "library_id": library,
        "scope_sha256": scope["scope_sha256"],
        "max_items": maximum,
    }


def validate_snapshot(snapshot, **bounds):
    validate_explicit_selection(snapshot)
    _need(
        snapshot["observation"] == "native-read",
        "Historical metadata is not live selection",
    )
    _need(
        bounds["selection_mode"] == "explicit-scope"
        and bounds["scope_sha256"] == snapshot["scope"]["scope_sha256"]
        and bounds["library_id"] == snapshot["library_id"],
        "Explicit selection bounds changed",
    )
    return snapshot


def save_snapshot(path, snapshot):
    validate_explicit_selection(snapshot)
    n.save_new(path, snapshot)
    return {"path": str(path), "sha256": reference(path)["sha256"]}


def effective_fence(config, key, intent_ref):
    """Read an append-only successor; this view itself grants NO item effect.

    Protected consumers must still validate their current native producer/item
    claim, source binding and custody. Old fences and UNKNOWN nodes are never
    rewritten or implicitly settled here.
    """
    path = (
        Path(config["taxonomy_store"])
        / "paper-lifecycle-ownership"
        / (config["library_id"] + "-" + key + ".json")
    )
    original = reference(path)
    old = read_reference(original)
    if old["authority_sha256"] == intent_ref["sha256"]:
        return old, [original]
    directory = path.parent / (path.stem + ".successors")
    files = list(directory.iterdir()) if directory.exists() else []
    _need(len(files) == 1, "Native lifecycle successor is absent or ambiguous")
    successor_ref = reference(files[0])
    record = read_reference(successor_ref)
    _need(
        record["schema"] == "millefeuille-native-campaign-fence-successor/v1"
        and record["original"] == original
        and record["previous_value"] == old
        and record["intent"] == intent_ref
        and record["item_key"] == key,
        "Native successor does not bind exact original/current authority",
    )
    authority = read_reference(intent_ref)
    prior = read_reference(record["campaign_prior"])
    _need(
        authority["selection_mode"] == "explicit-scope"
        and prior["original_intent"]["sha256"] == old["authority_sha256"]
        and prior["dispositions"][key]["kind"]
        in ("initial-admission", "qualified-science"),
        "Passive/UNKNOWN prior has no successor effect permission",
    )
    expected = {
        **old,
        "authority_sha256": intent_ref["sha256"],
        "policy": authority["execution_policy"],
    }
    _need(
        record["successor"] == expected
        and expected["output_dir"] == config["output_dir"],
        "Native successor value changed",
    )
    return expected, [original, successor_ref, record["campaign_prior"]]


def _terminal_result(ref):
    value = read_reference(ref)
    if value.get("schema") != "millefeuille-ordinary-full-batch-result/v1":
        return None
    intent, selected = (
        read_reference(value["intent"]),
        read_reference(value["selection"]),
    )
    _need(
        intent["selection"] == value["selection"]
        and intent["keys"] == [r["item_key"] for r in selected["candidates"]],
        "Prior native result does not bind its exact original selection",
    )
    return value, intent, selected


def prior_inputs(scope, extra=()):
    """Pin actual inputs; parsing reports here does NOT qualify any outcome."""
    value = _scope(scope)
    refs = [
        {"path": r["path"], "sha256": r["sha256"]}
        for r in value.get("prior_outcome_refs", [])
    ]
    for path in extra:
        pinned = reference(path)
        if pinned not in refs:
            refs.append(pinned)
    terminals = []
    for ref in refs:
        terminal = _terminal_result(ref)
        if terminal is not None:
            terminals.append((ref, *terminal))
    _need(len(terminals) <= 1, "Ambiguous original native terminal lineage")
    selected_keys = {p["item_key"] for p in value["parents"]}
    if terminals:
        _, _, intent, selection = terminals[0]
        _need(
            intent["library_id"] == value["library_id"]
            and set(intent["keys"]) <= selected_keys,
            "Prior native selection lies outside the NEW explicit campaign",
        )
        expected = {p["item_key"]: p for p in value["parents"]}
        for row in selection["candidates"]:
            spec = expected[row["item_key"]]
            _need(
                len(spec["attachments"]) == 1
                and spec["attachments"][0]["attachment_key"] == row["attachment_key"]
                and spec["attachments"][0]["expected_pdf_md5"]
                == row["expected_pdf_md5"],
                "Original selection source differs from explicit accepted membership",
            )
    return refs, terminals


def _native_observation(args, library, roots, owner_fd, terminal):
    """Rederive the actual native terminal observation under its CURRENT lock.

    Stored launch/source paths only select native verification inputs. They are
    never executed, and the old selection/intent/runtime bounds are not widened.
    """
    from millefeuille.domain import ordinary_nested_binding_resume as nested
    from millefeuille.domain.ordinary_batch import declared_roots
    from millefeuille.domain.ordinary_terminal_result_resume import observe

    ref, result, intent, selected = terminal
    previous = Path(ref["path"]).parent
    record = read_reference(reference(previous / "mixed-wave-continuation.json"))
    prior = record["mixed_plan"]
    old = copy.copy(args)
    for name, value in prior["operator_config"].items():
        setattr(old, name, copy.deepcopy(value))
    old.output_dir = Path(intent["output_dir"])
    _need(
        old.output_dir == Path(args.output_dir),
        "Qualify original lineage at its real current root; do not move output",
    )
    old.taxonomy_store = Path(intent["taxonomy_store"])
    old.max_items = intent["max_items"]
    old.batch_size, old.concurrency = intent["batch_size"], intent["concurrency"]
    old.tag = intent["tag"]
    old.exclude_tags = selected.get("exclude_tags", [])
    old.retained_roots = [Path(p) for p in intent["roots"]]
    old.continue_invocation = previous
    old.scope_manifest, old.prior_results = None, []
    old.resume_plan, old.pre_effect_reconciliation = None, None
    old.resume_metadata_only = old.resume_bootstrap_before_metadata = False
    old.resume_recipe_before_metadata = False
    old.resume_producer_source = Path(prior["producer_source"])
    legacy = prior["metadata_only_recovery"]["legacy_inputs"]
    launch = legacy["qualified_launch_inputs"]
    read_reference({k: launch[k] for k in ("path", "sha256")})
    old.recover_stopped_launch = Path(launch["path"])
    sources = prior["metadata_only_recovery"].get("historical_sources", [])
    old.recover_source = [Path(x["source_root"]) for x in sources]
    _need(
        set(intent["roots"]) <= set(roots),
        "Current command omitted original retained roots",
    )
    _need(
        declared_roots(old, library) == intent["roots"],
        "Original native retained-root set changed",
    )
    nested.prepare_inputs(old)
    observation = observe(old, library, intent["roots"], root_owner_fd=owner_fd)
    _need(
        observation.plan["terminal_recovery"]["facts"]["result"]["path"] == ref["path"],
        "Native observation qualified a different current terminal result",
    )
    return observation, old


@dataclass(eq=False)
class Campaign:
    """Same-process state from the native owner, not a deserializable grant."""

    scope: dict
    refs: list
    observation: object
    original_args: object
    root_owner_fd: int
    prior: dict
    dispositions: dict
    consumed: bool = False
    prepared: bool = False

    def revalidate(self):
        from millefeuille.domain.ordinary_stopped_terminal import revalidate

        _need(not self.consumed, "Native campaign birth already consumed")
        _scope(self.scope)
        for ref in self.refs:
            read_reference(ref)
        if self.observation is not None:
            revalidate(self.observation)
        self.prepared = True
        return self

    def passive_items(self):
        return {
            key: {
                "item_key": key,
                "status": value["status"],
                "outcome": value.get("outcome", "NOT_DISPATCHED"),
                "campaign_disposition": value["kind"],
                "execution_authority": False,
            }
            for key, value in self.dispositions.items()
            if value["kind"] not in ("initial-admission", "qualified-science")
        }

    def checkpoints(self):
        if self.observation is None:
            return {}
        # A completed historical receipt must never seed a NEW epoch as
        # completed-preserved. Its scientific-only import needs the native
        # source/retired-custody bridge, not a rewritten receipt mode.
        return {
            k: copy.deepcopy(v)
            for k, v in self.observation.plan["checkpoints"].items()
            if v.get("mode") != "completed-preserved"
        }

    def downloads(self):
        if self.observation is None:
            return {}
        return {
            k: copy.deepcopy(v)
            for k, v in self.observation.plan["adopted"].items()
            if self.dispositions.get(k, {}).get("kind") == "qualified-science"
        }

    def prior_payload(self):
        return {
            "schema": "millefeuille-native-full-scope-prior/v1",
            "scope": self.scope["input_ref"],
            "references": copy.deepcopy(self.refs),
            "original_selection": None
            if self.observation is None
            else self.observation.plan["selection"],
            "original_intent": None
            if self.observation is None
            else self.observation.plan["intent"],
            "dispositions": copy.deepcopy(self.dispositions),
            "original_selection_reinterpreted": False,
            "execution_authority": False,
        }

    def birth(self, invocation, intent_ref, rows, config):
        """Fence qualified first admission/science, preserving old UNKNOWN fences.

        Per-item old fence values are journalled before replacement. This is
        called exactly once while the same native root owner remains locked.
        No historical report or callback provided by the dataset can call it.
        """
        from millefeuille.domain import ordinary_stopped_terminal as stopped
        from millefeuille.domain.ordinary_retained import ref
        from millefeuille.domain.pipeline_guards import fence

        _need(
            self.prepared and not self.consumed,
            "Native pre-effect qualification required",
        )
        _scope(self.scope)
        for prior_ref in self.refs:
            read_reference(prior_ref)
        if self.observation is not None:
            stopped._lock(self.root_owner_fd, Path(config["output_dir"]))
        authority = read_reference(intent_ref)
        _need(
            authority["selection_mode"] == "explicit-scope"
            and authority["scope_manifest"] == self.scope["input_ref"],
            "Unbound explicit intent",
        )
        prior = self.prior_payload()
        n.save_new(invocation / "prior-provenance.json", prior)
        journal = invocation / "lifecycle-successors"
        journal.mkdir(mode=0o700)
        store = Path(config["taxonomy_store"])
        old_fences = {} if self.observation is None else self.observation.plan["fences"]
        active = {
            k
            for k, d in self.dispositions.items()
            if d["kind"] in ("initial-admission", "qualified-science")
        }
        for row in rows:
            key = row["item_key"]
            if key not in active:
                continue
            path = (
                store
                / "paper-lifecycle-ownership"
                / (config["library_id"] + "-" + key + ".json")
            )
            if key not in old_fences:
                fence(
                    store,
                    Path(intent_ref["path"]),
                    [key],
                    authority["execution_policy"],
                )
                continue
            expected = old_fences[key]
            _need(ref(path) == expected, "Original native lifecycle fence changed")
            old = n.load(path)
            _need(
                old["authority_sha256"] == self.observation.plan["intent"]["sha256"]
                and old["output_dir"] == config["output_dir"],
                "Prior lifecycle authority mismatch",
            )
            successor = {
                **old,
                "authority_sha256": intent_ref["sha256"],
                "policy": authority["execution_policy"],
            }
            receipt = {
                "schema": "millefeuille-native-campaign-fence-successor/v1",
                "item_key": key,
                "original": expected,
                "previous_value": old,
                "successor": successor,
                "campaign_prior": reference(invocation / "prior-provenance.json"),
                "intent": intent_ref,
                "original_terminal": self.observation.plan["terminal_recovery"][
                    "facts"
                ]["result"],
            }
            n.save_new(journal / (key + ".json"), receipt)
            successor_dir = path.parent / (path.stem + ".successors")
            successor_dir.mkdir(mode=0o700, exist_ok=True)
            _need(
                not list(successor_dir.iterdir()),
                "Existing lifecycle successor requires native reconciliation",
            )
            n.save_new(successor_dir / (expected["sha256"] + ".json"), receipt)
        if self.observation is not None:
            from millefeuille.domain.pipeline_guards import marker_identity

            pause = Path(config["output_dir"]) / "PAUSE"
            expected_pause = self.observation.plan["pause"]
            _need(
                marker_identity(pause) == expected_pause, "Original exact pause changed"
            )
            os.rename(pause, invocation / "original-PAUSE")
            n.save_new(
                invocation / "pause-handoff.json",
                {
                    "schema": "millefeuille-native-campaign-pause-handoff/v1",
                    "original": expected_pause,
                    "archived": ref(invocation / "original-PAUSE"),
                    "intent": intent_ref,
                    "prior": reference(invocation / "prior-provenance.json"),
                },
            )
        self.consumed = True
        return prior

    def decorate_guard(self, guard, custody, entered):
        """Native current custody, not reclassification of the original guard."""
        from millefeuille.domain.ordinary_retained import ref

        passive = self.passive_items()
        guard["campaign_prior"] = self.prior_payload()
        guard["campaign_passive"] = sorted(passive)
        guard["campaign_passive_fences"] = {}
        guard["campaign_successor_dirs"] = [
            str(
                Path(guard["config"]["taxonomy_store"])
                / "paper-lifecycle-ownership"
                / (guard["config"]["library_id"] + "-" + key + ".successors")
            )
            for key, value in self.dispositions.items()
            if value["kind"] in ("initial-admission", "qualified-science")
        ]
        for key in passive:
            path = (
                Path(guard["config"]["taxonomy_store"])
                / "paper-lifecycle-ownership"
                / (guard["config"]["library_id"] + "-" + key + ".json")
            )
            if path.exists():
                guard["campaign_passive_fences"][key] = ref(path)
        active_papers = {str(Path(item["paper"])) for item in self.downloads().values()}
        guard["pins"] = [
            r
            for r in guard["pins"]
            if not any(Path(r["path"]).is_relative_to(p) for p in active_papers)
        ]
        for record in guard["dirs"]:
            if any(Path(record["path"]).is_relative_to(p) for p in active_papers):
                record["immutable_custody"] = None
        if self.observation is not None:
            plan = self.observation.plan
            guard["reconciled_holds"] = list(plan["holds"].values())
            guard["reservation_continuations"] = self.downloads()
        return guard


def qualify(scope, refs, terminals, args, library, roots, root_owner_fd):
    """Native adapters determine dispositions; source-policy flags never accept."""
    from millefeuille.domain import full_scope_reuse as reuse

    value = _scope(scope)
    observation, original_args = (None, None)
    if terminals:
        _need(
            root_owner_fd is not None,
            "Current native root lock required for prior qualification",
        )
        observation, original_args = _native_observation(
            args, library, roots, root_owner_fd, terminals[0]
        )
    prior = {} if observation is None else observation.plan
    assessments = {}
    if observation is not None:
        from millefeuille.domain.ordinary_held_boundary import assess_held_boundaries

        assessments = {a.item_key: a for a in assess_held_boundaries(observation)}
    untouched = {
        key for key, mode in prior.get("partitions", {}).items() if mode == "unstarted"
    }
    checkpoints = prior.get("checkpoints", {})
    dispositions = {}
    for item in value["parents"]:
        key = item["item_key"]
        if key in untouched:
            dispositions[key] = {"kind": "initial-admission", "status": "not-started"}
        elif key in checkpoints:
            completed = checkpoints[key].get("mode") == "completed-preserved"
            dispositions[key] = {
                "kind": "prior-science-current-epoch-import-gate"
                if completed
                else "qualified-science",
                "status": "prior-publication-preserved-not-new-epoch-success"
                if completed
                else "science-ready-needs-current-epoch-final-pass",
            }
        elif observation is not None and key in read_reference(prior["intent"])["keys"]:
            assessment = assessments.get(key)
            dispositions[key] = {
                "kind": "native-held-boundary",
                "status": "held-do-not-replay",
                "outcome": "UNKNOWN",
                "positive_native_boundary": None
                if assessment is None
                else assessment.kind.value,
                "next_stage": None if assessment is None else assessment.next_stage,
                "successor_root_and_both_native_owners_required": True,
                "execution_authority": False,
            }
        elif key in value.get("preserve_no_replay_item_keys", []):
            # Explicit preserve policy forbids duplicate work, but its old report
            # is NOT a native current publication/epoch completion receipt.
            dispositions[key] = {
                "kind": "prior-publication-needs-native-readback",
                "status": "prior-preserve-no-replay-unqualified",
            }
        else:
            partials = []
            for root in roots:
                path = Path(root) / ("user-" + library + "-" + key)
                if path.exists():
                    partials.append(reuse.classify_retained_boundary(path))
            dispositions[key] = {
                "kind": "legacy-source-review" if partials else "initial-admission",
                "status": "source-review-required" if partials else "not-started",
            }
    return Campaign(
        scope, refs, observation, original_args, root_owner_fd, prior, dispositions
    )


def execute_locked(args, library, owner, roots, root_owner_fd):
    """Supported process path: discover -> native qualification -> SAME C4 engine."""
    import asyncio

    from millefeuille.domain.ordinary_batch import execute_selected
    from millefeuille.domain.tag_selection import capture_retained_scope

    scope = load_scope_manifest(args.scope_manifest)
    bounds = selection_bounds(scope, library, args.max_items)
    refs, terminals = prior_inputs(scope, getattr(args, "prior_results", ()))
    retained = capture_retained_scope(
        library_id=library, roots=roots, taxonomy_store=args.taxonomy_store
    )
    snapshot = asyncio.run(refresh_explicit_scope(scope, retained, library))
    validate_explicit_selection(snapshot)
    if not args.live:
        return {
            "status": "explicit-scope-discovered-not-executed",
            "selection_counts": snapshot["counts"],
            "selected_count": len(snapshot["candidates"]),
            "provider_calls": 0,
            "writeback_calls": 0,
            "runtime_acceptance": "not-claimed",
            "exit_code": 0,
        }
    campaign = qualify(scope, refs, terminals, args, library, roots, root_owner_fd)
    # Item-local discovery failure cannot authorize a callback or erase scope.
    for item in snapshot["skipped"]:
        campaign.dispositions[item["item_key"]] = {
            "kind": "source-review",
            "status": item["reason"],
        }
    with ExitStack() as contexts:
        if campaign.observation is not None:
            from millefeuille.domain.retained_native_metadata import historical_sources

            contexts.enter_context(
                historical_sources(
                    campaign.prior["terminal_recovery"]["facts"]["reader_descriptors"]
                )
            )
        result = execute_selected(
            args, library, owner, roots, snapshot, bounds, campaign=campaign
        )
        result["explicit_scope"] = {
            "parents": len(scope["input"]["parents"]),
            "scope_reference": scope["input_ref"],
            "counts": snapshot["counts"],
            "prior_provenance": campaign.prior_payload(),
            "historical_publication_is_new_epoch_success": False,
        }
        return result
