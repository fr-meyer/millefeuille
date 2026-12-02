"""Explicit campaign admission into the SAME ordinary native coordinator.

Historical selection/intent/UNKNOWN files are immutable prior evidence. A native
opaque terminal observation, not input JSON, qualifies original first admission
or scientific reuse. This module is orchestration, not a provider/scheduler.
"""

from __future__ import annotations

from contextlib import ExitStack
import copy
from dataclasses import dataclass, field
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
        in ("initial-admission", "qualified-science", "known-partial-source"),
        "Passive/UNKNOWN prior has no successor effect permission",
    )
    expected = {
        **old,
        "authority_sha256": intent_ref["sha256"],
        "output_dir": authority["output_dir"],
        "policy": {
            "concurrency": authority["concurrency"],
            "max_revision_rounds": authority["max_revision_rounds"],
            "selected_keys": authority["keys"],
            "max_papers": len(authority["keys"]),
        },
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

    ref, result, intent, selected = terminal
    previous = Path(ref["path"]).parent
    record = read_reference(reference(previous / "mixed-wave-continuation.json"))
    prior = record["mixed_plan"]
    old = copy.copy(args)
    for name, value in prior["operator_config"].items():
        setattr(old, name, copy.deepcopy(value))
    old.output_dir = Path(intent["output_dir"])
    _need(
        old.output_dir != Path(args.output_dir),
        "Explicit campaign requires a distinct successor root; preserve original root",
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
        set(intent["roots"]) <= set(declared_roots(old, library)),
        "Original native retained-root set changed",
    )
    nested.prepare_inputs(old)
    observation = nested.observe(old, library, intent["roots"], root_owner_fd=owner_fd)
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
    successor_owner_fd: int | None = None
    adoption: dict | None = None
    intent_ref: dict | None = None
    selection_ref: dict | None = None
    assessments: dict = field(default_factory=dict)

    def revalidate(self):
        from millefeuille.domain.ordinary_stopped_terminal import revalidate

        # Revalidation remains mandatory after birth while BOTH owners live.
        _scope(self.scope)
        for ref in self.refs:
            read_reference(ref)
        if self.observation is not None:
            revalidate(self.observation)
        if self.assessments:
            from millefeuille.domain.known_partial_source import describe

            for key, assessment in self.assessments.items():
                _need(
                    describe(assessment) == self.dispositions[key]["assessment"],
                    "Known partial observation drift",
                )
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
            if value["kind"]
            not in ("initial-admission", "qualified-science", "known-partial-source")
        }

    def checkpoints(self):
        if self.observation is None:
            return {}
        # A completed historical receipt must never seed a NEW epoch as
        # completed-preserved. Its scientific-only import needs the native
        # source/retired-custody bridge, not a rewritten receipt mode.
        return {}  # Imported science enters through the SAME claimed intake producer.

    def downloads(self):
        return {}  # No old paper/run is reopened for writes.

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
            "held_adoption": self.adoption,
            "original_reader_descriptors": []
            if self.observation is None
            else copy.deepcopy(
                self.observation.plan["terminal_recovery"]["facts"][
                    "reader_descriptors"
                ]
            ),
            "original_selection_reinterpreted": False,
            "current_epoch_acceptance_from_prior_publication": False,
            "execution_authority": False,
        }

    def birth(self, invocation, intent_ref, rows, config):
        """Append a new campaign under two real owners; never mutate predecessor."""
        from millefeuille.domain.ordinary_batch import native_root_lock_identity
        from millefeuille.domain.pipeline_guards import fence

        self.revalidate()
        _need(not self.consumed, "Native campaign already born")
        authority = read_reference(intent_ref)
        self.intent_ref, self.selection_ref = intent_ref, authority["selection"]
        native_root_lock_identity(self.successor_owner_fd, Path(config["output_dir"]))
        if self.observation is not None:
            from millefeuille.domain.ordinary_held_boundary import adopt_held_boundaries

            self.adoption = adopt_held_boundaries(
                self.observation,
                successor_intent=intent_ref,
                successor_selection=self.selection_ref,
                successor_root_owner_fd=self.successor_owner_fd,
            )
        n.save_new(invocation / "prior-provenance.json", self.prior_payload())
        policy = {
            "concurrency": authority["concurrency"],
            "max_revision_rounds": config["max_revision_rounds"],
            "selected_keys": authority["keys"],
            "max_papers": len(rows),
        }
        store = Path(config["taxonomy_store"])
        old_fences = {} if self.observation is None else self.observation.plan["fences"]
        for row in rows:
            key = row["item_key"]
            if self.dispositions[key]["kind"] not in (
                "initial-admission",
                "qualified-science",
                "known-partial-source",
            ):
                continue
            path = (
                store
                / "paper-lifecycle-ownership"
                / (config["library_id"] + "-" + key + ".json")
            )
            if key not in old_fences:
                _need(not path.exists(), "Unqualified existing lifecycle fence")
                fence(store, Path(intent_ref["path"]), [key], policy)
                continue
            from millefeuille.domain.ordinary_retained import pin

            pin(old_fences[key])
            old = n.load(path)
            _need(
                old["authority_sha256"] == self.observation.plan["intent"]["sha256"],
                "Prior lifecycle authority changed",
            )
            successor = {
                **old,
                "authority_sha256": intent_ref["sha256"],
                "output_dir": config["output_dir"],
                "policy": policy,
            }
            receipt = {
                "schema": "millefeuille-native-campaign-fence-successor/v1",
                "item_key": key,
                "original": reference(path),
                "previous_value": old,
                "successor": successor,
                "campaign_prior": reference(invocation / "prior-provenance.json"),
                "intent": intent_ref,
                "original_terminal": self.observation.plan["terminal_recovery"][
                    "facts"
                ]["result"],
            }
            directory = path.parent / (path.stem + ".successors")
            directory.mkdir(mode=0o700, exist_ok=True)
            _need(
                not list(directory.iterdir()),
                "Existing successor requires native reconciliation",
            )
            n.save_new(directory / (old_fences[key]["sha256"] + ".json"), receipt)
        self.consumed = True
        _CAMPAIGNS[intent_ref["path"]] = self

    def decorate_guard(self, guard, custody, entered):
        guard["campaign_prior"] = self.prior_payload()
        guard["campaign_passive"] = sorted(self.passive_items())
        guard["campaign_passive_fences"] = {}
        guard["campaign_successor_dirs"] = []
        guard["campaign_successor_refs"] = {}
        if self.observation is not None:
            guard["reconciled_holds"] = copy.deepcopy(self.observation.plan["holds"])
        for key, disposition in self.dispositions.items():
            path = (
                Path(guard["config"]["taxonomy_store"])
                / "paper-lifecycle-ownership"
                / (guard["config"]["library_id"] + "-" + key + ".json")
            )
            if key in self.passive_items() and path.exists():
                from millefeuille.domain.ordinary_retained import ref

                guard["campaign_passive_fences"][key] = ref(path)
            elif disposition["kind"] in (
                "initial-admission",
                "qualified-science",
                "known-partial-source",
            ):
                directory = path.parent / (path.stem + ".successors")
                if directory.exists():
                    guard["campaign_successor_dirs"].append(str(directory))
                    for successor in directory.iterdir():
                        from millefeuille.domain.ordinary_retained import ref

                        guard["campaign_successor_refs"][str(successor)] = ref(
                            successor
                        )
        return guard


_CAMPAIGNS = {}


def current_campaign(facts):
    """Only an actual current native item claim may select live campaign state."""
    intent = dict(facts["intent"])
    campaign = _CAMPAIGNS.get(intent["path"])
    if campaign is None:
        return None
    _need(
        campaign.intent_ref == intent
        and campaign.selection_ref == dict(facts["selection"]),
        "Current claim/campaign authority mismatch",
    )
    campaign.revalidate()
    if campaign.adoption is not None:
        from millefeuille.domain.ordinary_held_boundary import (
            verify_held_boundary_adoption,
        )

        verify_held_boundary_adoption(
            campaign.adoption,
            campaign.observation,
            successor_intent=intent,
            successor_selection=campaign.selection_ref,
            successor_root_owner_fd=campaign.successor_owner_fd,
        )
    _need(
        campaign.dispositions[facts["item_key"]]["kind"]
        in ("initial-admission", "qualified-science", "known-partial-source"),
        "Passive campaign item has no execution path",
    )
    return campaign


def intake_context(producer, row):
    campaign = _CAMPAIGNS.get(producer.value["config"]["invocation_intent"]["path"])
    if campaign is None:
        return None
    campaign.revalidate()
    value = campaign.dispositions[row["item_key"]]
    return {
        "campaign_item": copy.deepcopy(value),
        "campaign_intent": campaign.intent_ref,
    }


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
        from millefeuille.domain.ordinary_held_boundary import inspect_held_boundaries

        assessments = {
            a["item_key"]: a for a in inspect_held_boundaries(prior)["assessments"]
        }
    untouched = {
        key for key, mode in prior.get("partitions", {}).items() if mode == "untouched"
    }
    checkpoints = prior.get("checkpoints", {})
    dispositions = {}
    source_assessments = {}
    for item in value["parents"]:
        key = item["item_key"]
        if key in untouched:
            dispositions[key] = {"kind": "initial-admission", "status": "not-started"}
        elif key in checkpoints:
            dispositions[key] = {
                "kind": "qualified-science",
                "status": "prior-science-needs-current-epoch-final-pass",
                "checkpoint": copy.deepcopy(checkpoints[key]),
                "producer_source": str(original_args.resume_producer_source),
            }
        elif key in assessments:
            from millefeuille.domain.ordinary_held_boundary import (
                DOWNLOAD,
                FINAL_ONLY,
                FIRST_OCR,
                INITIAL,
            )

            assessment = assessments[key]
            positive = assessment["kind"] in (FIRST_OCR, DOWNLOAD, INITIAL, FINAL_ONLY)
            checkpoint = (assessment.get("original_adoption") or {}).get(
                "final_checkpoint"
            )
            dispositions[key] = {
                "kind": "qualified-science"
                if positive and assessment["kind"] == FINAL_ONLY
                else "initial-admission"
                if positive
                else "native-held-boundary",
                "status": "native-positive-next-stage"
                if positive
                else "held-do-not-replay",
                "outcome": "NOT_DISPATCHED" if positive else "UNKNOWN",
                "assessment": copy.deepcopy(assessment),
                "checkpoint": copy.deepcopy(checkpoint),
                "producer_source": str(original_args.resume_producer_source),
                "next_stage": assessment["next_stage"],
                "execution_authority": False,
            }
        elif observation is not None and key in read_reference(prior["intent"])["keys"]:
            dispositions[key] = {
                "kind": "native-held-boundary",
                "status": "held-do-not-replay",
                "outcome": "UNKNOWN",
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
            source = value.get("known_partial_sources", {}).get(key)
            if partials and source is not None:
                from millefeuille.domain.known_partial_source import assess, describe

                papers = [
                    Path(root) / ("user-" + library + "-" + key) for root in roots
                ]
                papers = [p for p in papers if p.exists()]
                _need(len(papers) == 1, "Known partial source ownership is ambiguous")
                assessment = assess(papers[0], source)
                source_assessments[key] = assessment
                dispositions[key] = {
                    "kind": "known-partial-source",
                    "status": "known-effects-qualified-new-source-required",
                    "assessment": describe(assessment),
                }
            else:
                dispositions[key] = {
                    "kind": "legacy-source-review" if partials else "initial-admission",
                    "status": "source-review-required" if partials else "not-started",
                }
    campaign = Campaign(
        scope, refs, observation, original_args, root_owner_fd, prior, dispositions
    )
    campaign.assessments = source_assessments
    return campaign


def execute_locked(args, library, owner, roots, root_owner_fd):
    """Supported process path: discover -> native qualification -> SAME C4 engine."""
    import asyncio

    from millefeuille.domain.ordinary_batch import execute_selected
    from millefeuille.domain.tag_selection import capture_retained_scope

    scope = load_scope_manifest(args.scope_manifest)
    bounds = selection_bounds(scope, library, args.max_items)
    refs, terminals = prior_inputs(scope, getattr(args, "prior_results", ()))
    cold = None
    automatic_continuation = False
    if args.live and getattr(args, "continue_invocation", None) is None:
        from millefeuille.domain.native_campaign_checkpoint import locate

        existing = locate(args.output_dir, root_owner_fd=root_owner_fd)
        if existing is not None:
            args = copy.copy(args)
            args.continue_invocation = existing
            automatic_continuation = True
    if getattr(args, "continue_invocation", None) is not None:
        from millefeuille.domain.native_campaign_checkpoint import observe

        cold = observe(args.continue_invocation, root_owner_fd=root_owner_fd)
        frozen = read_reference(cold["value"]["intent"])
        _need(
            frozen["scope_manifest"] == scope["input_ref"],
            "Cold scope manifest changed",
        )
        _need(frozen["roots"] == roots, "Cold retained-root set changed")
        _need(frozen["max_items"] == args.max_items, "Cold max-items changed")
        snapshot = read_reference(cold["value"]["selection"])
    else:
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
    with ExitStack() as contexts:
        from millefeuille.domain.ordinary_batch import root_lock

        old_owner_fd = None
        if terminals:
            old_root = Path(terminals[0][2]["output_dir"])
            _need(
                old_root != Path(args.output_dir),
                "New explicit campaign must use a distinct native root",
            )
            old_owner_fd = contexts.enter_context(root_lock(old_root, create=False))
        campaign = qualify(scope, refs, terminals, args, library, roots, old_owner_fd)
        campaign.successor_owner_fd = root_owner_fd
        for item in snapshot["skipped"]:
            campaign.dispositions[item["item_key"]] = {
                "kind": "source-review",
                "status": item["reason"],
            }
        if campaign.observation is not None:
            from millefeuille.domain.retained_native_metadata import historical_sources

            contexts.enter_context(
                historical_sources(
                    campaign.prior["terminal_recovery"]["facts"]["reader_descriptors"]
                )
            )
        try:
            if cold is not None:
                from millefeuille.domain.native_campaign_checkpoint import (
                    restore_campaign,
                )

                restore_campaign(cold, campaign)
            result = execute_selected(
                args,
                library,
                owner,
                roots,
                snapshot,
                bounds,
                campaign=campaign,
                cold=cold,
            )
            result["explicit_scope"] = {
                "parents": len(scope["input"]["parents"]),
                "scope_reference": scope["input_ref"],
                "counts": snapshot["counts"],
                "prior_provenance": campaign.prior_payload(),
                "historical_publication_is_new_epoch_success": False,
                "automatic_same_command_continuation": automatic_continuation,
            }
            return result
        finally:
            if campaign.intent_ref is not None:
                _CAMPAIGNS.pop(campaign.intent_ref["path"], None)


def validate_coordinator_passive(config, rows, preserved):
    campaign = _CAMPAIGNS.get(config["invocation_intent"]["path"])
    _need(
        campaign is not None and campaign.consumed,
        "Native explicit campaign owner required",
    )
    campaign.revalidate()
    _need(
        campaign.intent_ref == config["invocation_intent"]
        and campaign.selection_ref == config["selection_ref"],
        "Campaign coordinator provenance mismatch",
    )
    _need(
        preserved == campaign.passive_items(),
        "Passive rows changed after native admission",
    )
    _need(
        set(preserved) <= {row["item_key"] for row in rows},
        "Passive key outside selection",
    )
