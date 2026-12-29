"""Source-bound closed R7 terminal bridge. Historical closure grants DENIAL ONLY.

Reports/descriptors are data. Only observe under the current native root lock
can mint the private transient observation. No scientific/provider/CLI replay.
"""

from contextlib import contextmanager
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import time as time

from millefeuille.domain import standalone_writeback as n

PLAN_SCHEMA = "millefeuille-native-stopped-terminal-plan/v1"
CLOSURE_SCHEMA = "millefeuille-native-stopped-terminal-closure/v1"
R7 = "3cc18d887d61e60b85e505a4fa55400b628fa1d42d2ff55f142a653e44bc3b1e"
UNKNOWN = frozenset(
    (
        "2Y3BEFTL",
        "3KPVNF26",
        "3RKZGMLD",
        "5FAVZ2MD",
        "5GD2Y5CY",
        "5KSRJDQI",
        "5N45DDDJ",
        "65WQG4VI",
    )
)
REQUIRED = frozenset(("2Y3BEFTL", "3KPVNF26", "3RKZGMLD"))
FINALS = frozenset(
    ("2BKNPQGD", "2EEMBGUW", "2IAQ3CP8", "2N7XXYLS", "4H39FBCP", "65B47VLM")
)
SCIENCE = "66J6J2U9"
_SEAL = object()


def require(value, predicate):
    if not value:
        raise RuntimeError("native-terminal:" + predicate)


def _digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _wire(reference):
    return {key: reference[key] for key in ("path", "sha256")}


def _read(reference):
    from millefeuille.domain.parallel_stage_receipts import checked

    return checked(_wire(reference))


def _lock(fd, root):
    from millefeuille.domain.ordinary_batch import native_root_lock_identity

    require(type(fd) is int, "missing-current-native-root-lock-fd")
    return native_root_lock_identity(fd, root)


def _actor_gone(actor):
    require(
        type(actor) is dict and set(actor) == {"pid", "start_ticks", "boot_id"},
        "closed-actor-shape",
    )
    require(type(actor["pid"]) is int and actor["pid"] > 0, "closed-actor-pid")
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    require(
        boot == actor["boot_id"],
        "historical-actor-boot-identity-not-current-kernel-closure-unproven",
    )
    path = Path("/proc") / str(actor["pid"]) / "stat"
    try:
        fields = path.read_text().split(") ", 1)[1].split()
    except FileNotFoundError:
        return
    require(fields[19] != actor["start_ticks"], "old-native-actor-still-live")


def _claim_lock(path):
    import fcntl

    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME)
    try:
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and info.st_uid == os.geteuid(),
            "old-claim-lock-owned-regular-single-link",
        )
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError(
                "native-terminal:old-native-claim-lock-still-held"
            ) from error
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


class TerminalObservation:
    __slots__ = (
        "facts",
        "plan",
        "fd",
        "root",
        "files",
        "directories",
        "_fingerprint",
        "prefix",
    )

    def __init__(self, token, facts, plan, fd, root, files, directories, prefix=None):
        require(token is _SEAL, "opaque-observation-constructor")
        self.facts, self.plan = facts, plan
        self.fd, self.root = fd, root
        self.files, self.directories = files, directories
        self.prefix = prefix
        self._fingerprint = _digest([facts, plan, files, directories, prefix])

    def __reduce__(self):
        raise TypeError("native-terminal observation cannot be serialized")


def _scan(root):
    from millefeuille.domain.ordinary_mixed_resume import inventory

    return inventory(root)


def closed_epoch_inventory(
    files, *, recipe, guard, intent, selection, producer_actor=None
):
    """Authenticate sealed metadata against caller-closed full10 custody.

    producer_actor must come from independent native ownership/launch proof,
    never an epoch or its commit seal. No observation grants execution here.
    """
    from millefeuille.domain.native_credential_epochs import verify_epoch_inventory

    if producer_actor is not None:
        _actor_gone(producer_actor)
    result = verify_epoch_inventory(
        files,
        recipe=recipe,
        guard=guard,
        intent=intent,
        selection=selection,
        expected_actor=producer_actor,
    )
    require(result["execution_authority"] is False, "epoch-history-not-authority")
    return result


def _census_paths(value, root):
    # Exact native census rows, not counts or report-field authority.
    require(type(value) is list, "native-original-census-list-required")
    require(
        all(type(r) is dict and type(r.get("path")) is str for r in value),
        "native-original-census-paths",
    )
    require(
        len({r["path"] for r in value}) == len(value), "native-original-census-unique"
    )
    return {str(root / r["path"]): r for r in value}


def _role_graph(
    previous, record, guard, recipe, result, files, directories, prefix=None
):
    """Finite native producers/causal graph; NO filename-prefix exception."""
    from millefeuille.domain.ordinary_mixed_resume import state_ref
    from millefeuille.domain.ordinary_recipe_resume import _handoff
    from millefeuille.domain.ordinary_retained import pin

    prior = record["mixed_plan"]
    old = _census_paths(prior["output_census"], Path(guard["config"]["output_dir"]))
    require(len(old) == 707 and set(old) <= set(files), "original707-census-coverage")
    for path, row in old.items():
        require(
            row["sha256"] == files[path]["sha256"],
            "original-census-byte-hash:" + hashlib.sha256(path.encode()).hexdigest(),
        )
        if "bytes" in row:
            require(
                str(row["bytes"]) == files[path]["custody"]["size"],
                "original-census-byte-size:"
                + hashlib.sha256(path.encode()).hexdigest(),
            )
    controls = (
        "handoff-intent.json",
        "handoff-completed.json",
        "mixed-wave-continuation.json",
        "retained-guard.json",
        "native-stage-recipe.json",
        "original-PAUSE",
        "result.json",
    )
    roles = {str(previous / name): "control:" + name for name in controls}
    handoff = _read(files[str(previous / "handoff-intent.json")])
    completed = _read(files[str(previous / "handoff-completed.json")])
    require(
        set(handoff)
        == {
            "same_invocation",
            "credential_expires_at",
            "prior_workers_drained",
            "archive_pause_to",
            "fences",
        }
        and set(completed)
        == {"same_invocation", "archived_pause", "download_continuation", "fences"},
        "native-original-handoff-control-shapes",
    )
    require(
        handoff["same_invocation"] == completed["same_invocation"] == record["intent"]
        and completed["download_continuation"]
        == state_ref(previous / "mixed-wave-continuation.json")
        and handoff["prior_workers_drained"] is True
        and handoff["archive_pause_to"] == str(previous / "original-PAUSE")
        and completed["archived_pause"] == files[str(previous / "original-PAUSE")]
        and completed["fences"] == handoff["fences"] == prior["fences"],
        "native-pause-handoff-identity",
    )
    # Actual R7 begin persists archived_pause FULL5; original_pause is marker7.
    # The native reader pins post-rename FULL custody and checks pre-rename
    # marker fields without treating the expected rename ctime as unchanged.
    _handoff(
        previous,
        state_ref(previous / "mixed-wave-continuation.json"),
        {"fences": prior["fences"], "pause": record["original_pause"]},
        record["intent"],
    )
    # marker_identity accepts canonical stops, not original-PAUSE journals.
    # _handoff is the actual typed FULL5/post-rename + marker7/pre-rename reader.
    pin(files[str(previous / "original-PAUSE")])
    # Original plan and actual handoff fences are immutable native provenance.
    # Resolve each FULL original guard pin before its wire/content check.
    require(
        type(prior["fences"]) is dict
        and set(prior["fences"]) == {row["item_key"] for row in guard["rows"]},
        "native-original85-fences",
    )
    retained = guard["pins"] + guard["continuation_history"]
    for key, fence in prior["fences"].items():
        path = (
            Path(guard["config"]["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (guard["config"]["library_id"] + "-" + key + ".json")
        )
        require(fence["path"] == str(path), "native-fence-exact-path")
        matches = [full for full in retained if full["path"] == str(path)]
        require(
            matches and all(full == matches[0] for full in matches),
            "native-fence-unique-original-full-pin",
        )
        pin(matches[0])
        require(
            _wire(matches[0]) == fence == state_ref(path),
            "native-fence-original-pin-and-handoff",
        )
        owner = _read(fence)
        require(
            owner["output_dir"] == guard["config"]["output_dir"]
            and owner["authority_sha256"] == record["intent"]["sha256"],
            "native-fence-original-owner",
        )
    require(
        type(handoff["credential_expires_at"]) in (int, float)
        and math.isfinite(handoff["credential_expires_at"]),
        "historical-window-record-not-current-capability",
    )
    seeds, bindings, admissions = {}, {}, {}
    events = previous / "events"
    for key in FINALS:
        path = events / (key + "-preserved-science-seed.json")
        if str(path) not in files:
            continue
        seed = _read(files[str(path)])
        require(
            seed["schema"] == "millefeuille-native-preserved-science-seed/v1"
            and seed["item_key"] == key
            and seed["science_replay"] is False
            and seed["phase"] == "provisional"
            and seed["recipe"] == state_ref(previous / "native-stage-recipe.json"),
            "native-preserved-seed",
        )
        binding = seed["binding"]
        require(binding["path"] in files, "native-preserved-binding-in-census")
        seeds[key], bindings[key] = seed, _wire(binding)
        roles[str(path)] = "preserved-science-seed"
        roles[binding["path"]] = "retained-science-binding"
    require(
        set(seeds) == FINALS - {"65B47VLM"}, "actual-five-not-six-prior-native-seeds"
    )
    suffixes = (
        "intake-seed.json",
        "intake-started.json",
        "intake-effect-scope.json",
        "intake.lock",
        "pdf-admission-open.json",
        "pdf-readmission-context.json",
        "readmission-start.json",
        "readmission-end.json",
        "stage-000001-start.json",
    )
    actors = []
    result_items = {i["item_key"]: i for i in result["items"]}
    for key in sorted(REQUIRED):
        for suffix in suffixes:
            roles[str(events / (key + "-" + suffix))] = suffix
        started = _read(files[str(events / (key + "-intake-started.json"))])
        proof = _read(files[str(events / (key + "-intake-effect-scope.json"))])
        seed = _read(files[str(events / (key + "-intake-seed.json"))])
        require(
            seed["schema"] == "millefeuille-native-intake-seed/v1"
            and seed["item_key"] == key
            and seed["recipe"] == state_ref(previous / "native-stage-recipe.json"),
            "actual-native-intake-seed",
        )
        require(
            started["schema"] == "millefeuille-native-intake-stage/v1"
            and started["state"] == "STARTED"
            and proof["schema"] == "millefeuille-native-intake-effect-proof/v1",
            "actual-native-intake-schemas",
        )
        require(
            set(proof)
            in (
                {"schema", "ownership", "expires_at", "pdf_readmission"},
                {
                    "schema",
                    "ownership",
                    "expires_at",
                    "pdf_readmission",
                    "credential_epoch",
                },
            )
            and type(proof["expires_at"]) in (int, float)
            and math.isfinite(proof["expires_at"]),
            "closed-intake-effect-proof-not-live",
        )
        require(
            started["item_key"] == key
            and started["row"]
            == next(r for r in guard["rows"] if r["item_key"] == key),
            "closed-intake-exact-row",
        )
        require(
            started["guard"] == state_ref(previous / "retained-guard.json")
            and started["recipe"] == state_ref(previous / "native-stage-recipe.json"),
            "closed-intake-guard-recipe",
        )
        require(
            started["intent"] == record["intent"]
            and started["selection"] == record["selection"],
            "closed-intake-original-scope",
        )
        require(
            proof["ownership"] == state_ref(events / (key + "-intake-started.json")),
            "closed-intake-start-link",
        )
        _actor_gone(started["kernel_actor"])
        actors.append(started["kernel_actor"])
        pin(started["actor"])
        require(
            started["actor"] == files[str(events / (key + "-readmission-start.json"))],
            "closed-intake-actual-readmission-actor",
        )
        _claim_lock(events / (key + "-intake.lock"))
        require(
            started["source_pins"] == recipe["execution_source_pins"],
            "closed-claim-source-bindings",
        )
        context = _read(files[str(events / (key + "-pdf-readmission-context.json"))])
        require(context["item_key"] == key, "pdf-context-key")
        # Native context owns the exact admission reference; do not discover namespaces.
        admission = state_ref(Path(context["stage_root"]) / "ADMISSION-STARTED.json")
        require(
            context["schema"] == "millefeuille-native-pdf-readmission-context-proof/v1"
            and context["producer_guard"] == state_ref(previous / "retained-guard.json")
            and context["recipe"] == state_ref(previous / "native-stage-recipe.json")
            and proof["pdf_readmission"]["adjudication"]
            == state_ref(Path(context["stage_root"]) / "ADJUDICATION.json")
            and proof["pdf_readmission"]["admission"] == admission
            and context["plan"] == recipe["pdf_readmission_plan"]
            and context["established_baseline"] == guard["prospective_baseline"],
            "native-closed-pdf-context-links",
        )
        require(admission["path"] in files, "native-admission-in-census")
        _retained_admission_value = _read(admission)
        parent = Path(admission["path"]).parent
        require(
            Path(admission["path"]).name == "ADMISSION-STARTED.json"
            and str(parent / "ADJUDICATION.json") in files,
            "exact-native-pdf-namespace-pair",
        )
        admissions[key] = admission
        roles[str(parent / "ADMISSION-STARTED.json")] = "pdf-admission-started"
        roles[str(parent / "ADJUDICATION.json")] = "pdf-adjudication"
        stage_start = _read(files[str(events / (key + "-stage-000001-start.json"))])
        require(
            stage_start["schema"] == "millefeuille-native-coordinator-event/v1"
            and stage_start["item_key"] == key
            and stage_start["phase"] == "provisional"
            and stage_start["stage"] == "science"
            and stage_start["sequence"] == 1
            and stage_start["event_kind"] == "stage-start"
            and stage_start["execution_source_pins"] == recipe["execution_source_pins"]
            and stage_start["intent"] == record["intent"]
            and stage_start["selection"] == record["selection"]
            and stage_start["input"] == state_ref(events / (key + "-intake-seed.json")),
            "native-stage-start-link",
        )
        end_path = events / (key + "-stage-000001-end.json")
        if key == "2Y3BEFTL":
            require(str(end_path) not in files, "known2Y-end-must-remain-absent")
        else:
            roles[str(end_path)] = "native-stage-end"
            ended = _read(files[str(end_path)])
            require(
                ended["schema"] == stage_start["schema"]
                and ended["item_key"] == key
                and ended["started"] == stage_start["started"]
                and ended["phase"] == "provisional"
                and ended["stage"] == stage_start["stage"] == "science"
                and ended["sequence"] == stage_start["sequence"] == 1
                and ended["event_kind"] == "stage-end"
                and ended["execution_source_pins"]
                == stage_start["execution_source_pins"]
                and ended["intent"] == stage_start["intent"]
                and ended["selection"] == stage_start["selection"]
                and ended["input"] == stage_start["input"]
                and ended["ended"] >= ended["started"],
                "native-stage-end-causal-link",
            )
            require(
                ended["output"]["status"] == "held-do-not-replay",
                "stage-end-held-not-success",
            )
        held_path = previous / "held" / ("HELD-" + key + ".json")
        roles[str(held_path)] = "negative-held"
        holds = [_read(files[str(held_path)])]
        if key == "2Y3BEFTL":
            final_path = previous / "held" / ("FINAL-HELD-" + key + ".json")
            roles[str(final_path)] = "negative-final-held"
            holds.append(_read(files[str(final_path)]))
        require(
            all(
                v["item_key"] == key
                and v["status"] == "held-do-not-replay"
                and v["outcome"] == "UNKNOWN"
                for v in holds
            ),
            "native-negative-held-only",
        )
        require(result_items[key] in holds, "native-result-exact-held-body")
    additions = set(files) - set(old)
    require(len(roles) == 56, "independent-original56-causal-roles")
    require(
        actors and all(actor == actors[0] for actor in actors),
        "independent-closed-native-producer-actor",
    )
    epochs = closed_epoch_inventory(
        files,
        recipe=state_ref(previous / "native-stage-recipe.json"),
        guard=state_ref(previous / "retained-guard.json"),
        intent=record["intent"],
        selection=record["selection"],
        producer_actor=actors[0],
    )
    for key in sorted(REQUIRED):
        effect = _read(files[str(events / (key + "-intake-effect-scope.json"))])
        if "credential_epoch" in effect:
            pointer = effect["credential_epoch"]
            require(
                epochs["roles"].get(pointer["path"]) == "native-credential-epoch-commit"
                and pointer
                == {
                    field: files[pointer["path"]][field] for field in ("path", "sha256")
                },
                "closed-intake-sealed-epoch-chain-member",
            )
    require(not set(epochs["roles"]) & set(roles), "epoch-roles-distinct")
    roles.update(epochs["roles"])
    base_roles = dict(roles)
    if prefix is None:
        require(
            len(additions) == 56 + len(epochs["roles"]) and additions == set(roles),
            "finite56-role-graph-complete",
        )
    else:
        require(
            len(prefix["roles"]) == 2
            and not (set(prefix["roles"]) & (set(old) | set(roles)))
            and len(additions) == 58 + len(epochs["roles"])
            and additions == set(roles) | set(prefix["roles"]),
            "exact-original56-plus-two-authenticated-denial-roles",
        )
        roles.update(prefix["roles"])
    old_directories = prior["output_directories"]
    require(
        type(old_directories) is dict
        and len(old_directories) == 206
        and set(old_directories) <= set(directories),
        "original206-native-directory-coverage",
    )
    require(
        all(directories[p] == value for p, value in old_directories.items()),
        "original206-native-directory-identity-unchanged",
    )
    expected_directories = set()
    root = Path(guard["config"]["output_dir"])
    for path in additions:
        parent = Path(path).parent
        while parent != root and str(parent) not in old_directories:
            require(parent.is_relative_to(root), "native-role-directory-root")
            expected_directories.add(str(parent))
            parent = parent.parent
    require(
        set(directories) - set(old_directories) == expected_directories,
        "new-native-directories-only-exact56-role-ancestors-no-empty-adoption",
    )

    # Every causal reference into the new graph must name its actual bytes.
    def refs(value):
        if type(value) is dict:
            if (
                type(value.get("path")) is str
                and type(value.get("sha256")) is str
                and (value["path"] in additions)
            ):
                require(
                    value["sha256"] == files[value["path"]]["sha256"],
                    "native-causal-reference-hash",
                )
            for child in value.values():
                refs(child)
        elif type(value) is list:
            for child in value:
                refs(child)

    for path, role in roles.items():
        custody = files[path]["custody"]
        require(
            int(custody["uid"]) == os.geteuid()
            and int(custody["nlink"]) == 1
            and stat.S_ISREG(int(custody["mode"]))
            and not (int(custody["mode"]) & 0o022),
            "native-owned-single-link-nonpublic-write-control:" + role,
        )
        if role not in (
            "intake.lock",
            "control:original-PAUSE",
            "pre-handoff-empty-continuation",
        ):
            refs(_read(files[path]))
    return {
        "roles": roles,
        "base_roles": base_roles,
        "bindings": bindings,
        "admissions": admissions,
        "closed_actors": actors,
    }


def _frozen(request, lock):
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_retained import ref

    worker = Path(__file__).with_name("native_terminal_reader.py")
    pins = source_pins()
    relative = worker.relative_to(Path(__file__).resolve().parents[2]).as_posix()
    require(ref(worker)["sha256"] == pins[relative], "current-worker-source-pin")
    request = {
        **request,
        "operation": "native-terminal-frozen-read/v1",
        "parent_pid": os.getpid(),
        "nonce": secrets.token_hex(32),
        "root_lock_identity": lock,
    }
    request["request_sha256"] = _digest(request)
    body = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    require(len(body) <= 16 * 1024 * 1024, "bounded-frozen-request")
    # Native selected interpreter, isolated read-only helper; no inherited secrets/env
    # routes.
    environment = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
    }
    with subprocess.Popen(
        [sys.executable, "-I", "-B", str(worker)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=environment,
        pass_fds=(request["root_owner_fd"],),
    ) as process:
        try:
            stdout, stderr = process.communicate(body, timeout=120)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise RuntimeError(
                "native-terminal:bounded-readonly-frozen-reader-timeout"
            ) from None
        if process.returncode != 0:
            try:
                denied = json.loads(stderr)
                require(
                    denied["schema"] == "native-terminal-owned-frozen-error/v1",
                    "frozen-error-schema",
                )
                detail = (
                    denied["phase"]
                    + ":"
                    + denied["error_class"]
                    + ":"
                    + denied.get("missing_field", "")
                )
            except (ValueError, KeyError, TypeError):
                detail = "unstructured-worker-error"
            raise RuntimeError(
                "native-terminal:genuine-frozen-reader-denied:"
                + detail
                + ":"
                + hashlib.sha256(stderr).hexdigest()
            )
        require(len(stdout) <= 16 * 1024 * 1024, "bounded-frozen-reply")
        value = json.loads(stdout)
        require(
            value["pid"] == process.pid
            and value["parent_pid"] == os.getpid()
            and value["nonce"] == request["nonce"]
            and value["request_sha256"] == request["request_sha256"],
            "owned-native-frozen-reply",
        )
        require(
            value["reader_source_pins_sha256"] == R7
            and value["execution_authority"] is False
            and value["old_actor_authority_restored"] is False,
            "frozen-denial-only",
        )
        return value


def observe(args, library, roots, *, frozen_reader, root_owner_fd, planning=False):
    from millefeuille.domain import ordinary_mixed_resume as m
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_batch import runtime_config, selection_bounds
    from millefeuille.domain.ordinary_continue import census, marker_identity
    from millefeuille.domain.ordinary_retained import pin, pin_directory
    from millefeuille.domain.tag_selection import _validate_frozen_selection

    previous = n.safe_path(args.continue_invocation)
    root = n.safe_path(args.output_dir)
    lock = _lock(root_owner_fd, root)
    require(lock["observational"] is True, "same-native-no-create-observation-lock")
    # Native scheduler is validated through real runtime/recipe config below.
    # There is no parser field or CLI flag named native_single_tstar.
    require(
        not any(
            getattr(args, name, False)
            for name in (
                "resume_metadata_only",
                "resume_bootstrap_before_metadata",
                "resume_recipe_before_metadata",
            )
        ),
        "native-single-terminal-mode-only",
    )
    guard_ref, record_ref, recipe_ref, result_ref = [
        m.state_ref(previous / name)
        for name in (
            "retained-guard.json",
            "mixed-wave-continuation.json",
            "native-stage-recipe.json",
            "result.json",
        )
    ]
    guard, record, recipe, result = map(
        _read, (guard_ref, record_ref, recipe_ref, result_ref)
    )
    prior = record["mixed_plan"]
    require(
        record["schema"] == "millefeuille-native-mixed-wave-continuation/v1"
        and record["outcome"] == m.STATE
        and record["intent"] == prior["intent"] == recipe["original_intent"]
        and record["selection"] == prior["selection"] == recipe["selection"],
        "native-prior-control-schema-links",
    )
    intent, selection = _read(record["intent"]), _read(record["selection"])
    require(
        intent["schema"] == "millefeuille-ordinary-cli-intent/v1"
        and intent["operation"] == "process-full"
        and intent["live"] is True
        and intent["writeback"] is True
        and intent["roots"] == list(roots)
        and intent["selection"] == record["selection"],
        "native-original-intent-and-roots",
    )
    require(type(planning) is bool, "typed-native-observation-mode")
    if planning:
        require(
            args.live is False
            and args.writeback is False
            and args.resume_plan is not None,
            "native-readonly-plan-no-live-dispatch",
        )
    else:
        require(
            args.live is True and args.writeback is True,
            "same-native-live-writeback-scope",
        )
    for field in ("max_items", "batch_size", "concurrency"):
        require(
            type(getattr(args, field)) is int and intent[field] == getattr(args, field),
            "same-original-native-bound:" + field,
        )
    bounds = selection_bounds(args, library, selection["retained_scope"])
    _validate_frozen_selection(selection, **bounds)
    original = Path(record["intent"]["path"]).parent
    require(
        original.parent == root / "ordinary-invocations"
        and previous.parent == original / "continuations",
        "native-original-layout",
    )
    require(
        recipe["execution_source_pins"] == record["execution_source_pins"]
        and _digest(recipe["execution_source_pins"]) == R7
        and frozen_reader["source_pins"] == recipe["execution_source_pins"],
        "genuine-r7-profile",
    )
    require(
        result["schema"] == "millefeuille-ordinary-full-batch-result/v1"
        and result["intent"] == record["intent"]
        and result["selection"] == record["selection"]
        and result["selected_count"] == 85
        and result["exit_code"] == 2
        and result["status"] == "stopped-with-unresolved",
        "native-stopped-result",
    )
    require(
        intent["library_id"] == library and intent["output_dir"] == str(root),
        "native-intent-library-root",
    )
    rows = selection["candidates"]
    ordered = [r["item_key"] for r in rows]
    require(
        ordered == intent["keys"]
        and len(ordered) == len(set(ordered)) == 85
        and rows == guard["rows"],
        "original85-selection-and-order",
    )
    items = {v["item_key"]: v for v in result["items"]}
    require(
        len(items) == len(result["items"]) == 85 and set(items) == set(ordered),
        "native-result85-exact-members",
    )
    require(
        {key for key, value in items.items() if value.get("outcome") == "UNKNOWN"}
        == UNKNOWN,
        "actual-eight-unknown-not-science66J6",
    )
    parts = prior["partitions"]
    checkpoints = prior["checkpoints"]
    u = {k for k, v in parts.items() if v == "untouched"}
    f = {k for k, v in parts.items() if v == "final-published"}
    c = {k for k, v in parts.items() if v == "completed-science"}
    h = {k for k, v in parts.items() if v == "passive-terminal-preserved"}
    require(
        set(parts) == set(ordered)
        and len(u) == 70
        and f == FINALS
        and c == {SCIENCE}
        and h == UNKNOWN,
        "actual-disjoint70-plus6-plus66J6-plus8",
    )
    require(
        set(checkpoints) == f | c
        and all(checkpoints[k]["mode"] == "completed-preserved" for k in f)
        and checkpoints[SCIENCE]["mode"] == "sealed-science-resume",
        "native-seven-checkpoint-modes",
    )
    require(set(prior["passive_items"]) == h, "native-all-passive-exact-eight")
    pause = marker_identity(root / "PAUSE")
    files, directories = _scan(root)
    prefix = None
    if getattr(args, "resume_pre_handoff_denial", None) is not None:
        from millefeuille.cli.batch_process import pre_handoff_denial_request
        from millefeuille.domain.ordinary_pre_handoff_prefix import qualify

        require(pre_handoff_denial_request(args), "bounded-explicit-denial-input-mode")
        prefix = qualify(
            args,
            root,
            root_owner_fd,
            files,
            directories,
            {
                "intent": record["intent"],
                "selection": record["selection"],
                "guard": guard_ref,
                "record": record_ref,
                "recipe": recipe_ref,
                "result": result_ref,
            },
        )
        require(len(files) == 765, "exact-authenticated-complete765")
    else:
        require(
            getattr(args, "resume_pre_handoff_denial_sha256", None) is None
            and len(files) == 763,
            "actual-complete763-pre-handoff-files",
        )
    graph = _role_graph(
        previous, record, guard, recipe, result, files, directories, prefix=prefix
    )
    # Preserve original file FULL pins and native retained-directory records.
    for full in guard["pins"]:
        pin(full)
    for directory in guard["dirs"]:
        pin_directory(directory)
    baseline = m.inherited_established_baseline(guard)
    pdf_plan = recipe["pdf_readmission_plan"]
    proposed = _read(pdf_plan)
    require(
        set(proposed["required_admission_keys"]) == REQUIRED
        and proposed["intent"] == record["intent"]
        and proposed["selection"] == record["selection"],
        "immutable-original-pdf-required-three",
    )
    require(
        set(recipe["admitted_keys"]) == set(ordered) - (UNKNOWN - REQUIRED),
        "historical-native80",
    )
    for key in u | {"65B47VLM", SCIENCE}:
        require(
            items[key]["status"] == "not-admitted",
            "native-unattempted-member-status:" + key,
        )
    for key in u:
        require(
            not any(Path(path).name.startswith(key + "-") for path in graph["roles"]),
            "native-unattempted-no-durable-seed-or-claim:" + key,
        )
        require(
            str(root / ("user-" + library + "-" + key)) not in directories,
            "original-unattempted-no-paper:" + key,
        )
    historical = prior.get("metadata_only_recovery", {}).get("historical_sources")
    require(
        type(historical) is list and historical,
        "native-prior-qualified-historical-sources-required",
    )
    reply = _frozen(
        {
            "root_owner_fd": root_owner_fd,
            "frozen_reader": frozen_reader,
            "guard": guard_ref,
            "record": record_ref,
            "recipe": recipe_ref,
            "historical_sources": historical,
            "pdf_plan": pdf_plan,
            "bindings": graph["bindings"],
            "admissions": graph["admissions"],
        },
        lock,
    )
    require(
        reply["original_baseline_full"] == baseline
        and set(reply["scientific"]) == f | c,
        "native-frozen-baseline-and-all-seven-science",
    )
    require(
        _scan(root) == (files, directories)
        and marker_identity(root / "PAUSE") == pause,
        "native-readonly763-full-custody-no-drift",
    )
    _lock(root_owner_fd, root)
    pins = source_pins()
    require(
        _digest(pins) == args.resume_source_sha256, "actual-current-source-argument"
    )
    config = runtime_config(args, library, intent=intent)
    require(
        guard["config"]["invocation_intent"] == record["intent"]
        and guard["config"]["selection_ref"] == record["selection"]
        and guard["config"]["held_output_dir"] == str(previous / "held"),
        "native-original-guard-config-links",
    )
    require(
        config
        == {
            k: v
            for k, v in guard["config"].items()
            if k not in ("invocation_intent", "selection_ref", "held_output_dir")
        },
        "same-original-native-runtime-config",
    )
    # Current CAS/taxonomy admission is still performed by existing current_scope,
    # preflight, baseline validation and native freeze, NOT inferred here.
    plan = copy.deepcopy(prior)
    adopted = copy.deepcopy(prior["adopted"])
    for key, adoption in adopted.items():
        current_files, current_dirs = _scan(Path(adoption["paper"]))
        for path, old in adoption["files"].items():
            if old.get("kind") in ("retired-pdf", "retired-native-pdf"):
                require(
                    path not in current_files, "retired-source-not-resurrected:" + key
                )
                current_files[path] = old
            else:
                require(
                    current_files[path] == old,
                    "original-adopted-full-pin-not-refreshed:" + key,
                )
        require(
            all(current_dirs[p] == old for p, old in adoption["directories"].items()),
            "original-adopted-directory-identity-not-refreshed:" + key,
        )
        additions = set(current_files) - set(adoption["files"])
        require(
            additions <= set(graph["roles"]),
            "only-authenticated-new-denial-metadata:" + key,
        )
        require(
            all(
                graph["roles"][p]
                in (
                    "retained-science-binding",
                    "pdf-adjudication",
                    "pdf-admission-started",
                )
                for p in additions
            ),
            "no-scientific-adoption:" + key,
        )
        adoption["files"], adoption["directories"] = current_files, current_dirs
        if key in h:
            old = adoption["passive_checkpoint"]
            hold_options = [
                previous / "held" / (prefix + key + ".json")
                for prefix in ("HELD-", "FINAL-HELD-")
            ]
            matches = [
                p
                for p in hold_options
                if str(p) in files and _read(files[str(p)]) == items[key]
            ]
            if key in REQUIRED:
                require(len(matches) == 1, "exact-new-native-unknown-hold:" + key)
                old.update(
                    item=items[key], result=result_ref, hold=files[str(matches[0])]
                )
            else:
                require(old["item"] == items[key], "old-five-unknown-preserved")
    facts = {
        "schema": CLOSURE_SCHEMA,
        "state": "NATIVE_CLOSED_DENIAL_ONLY",
        "intent": record["intent"],
        "selection": record["selection"],
        "previous": str(previous),
        "guard": files[str(previous / "retained-guard.json")],
        "recipe": files[str(previous / "native-stage-recipe.json")],
        "result": files[str(previous / "result.json")],
        "record": files[str(previous / "mixed-wave-continuation.json")],
        "original_baseline_full": baseline,
        "ordered85": ordered,
        "eligible_keys": [key for key in ordered if key in u | f | c],
        "untouched_keys": sorted(u),
        "completed_final_keys": sorted(f),
        "sealed_science_keys": [SCIENCE],
        "passive_keys": sorted(h),
        "pdf_plan": pdf_plan,
        "historical_admissions": graph["admissions"],
        "closed_actors": graph["closed_actors"],
        "metadata_roles": graph["base_roles"],
        "closed_metadata_fullrefs": {p: files[p] for p in graph["base_roles"]},
        "source_generations": {"producer": R7, "current": _digest(pins)},
        "reader_descriptors": [frozen_reader] + historical,
        "unrecorded_birth_custody_claimed": False,
        "provider_zero_effects_claimed": False,
        "execution_authority": False,
        "old_authority_restored": False,
        "automatic_retry": False,
    }
    if prefix is not None:
        from millefeuille.domain.ordinary_pre_handoff_prefix import bind_facts

        bind_facts(prefix, facts)
        summary = {
            key: copy.deepcopy(prefix[key])
            for key in (
                "schema",
                "descriptor_ref",
                "inputs",
                "roles",
                "file_refs",
                "actors",
                "failed_source_pins",
                "failed_source_root",
                "execution_authority",
                "old_authority_restored",
                "direct_native_actor_to_uuid_record_present",
            )
        }
        facts["pre_handoff_denial"] = summary
        facts["metadata_roles"] = graph["roles"]
        facts["closed_metadata_fullrefs"] = {p: files[p] for p in graph["roles"]}
    plan.pop("metadata_only_recovery", None)
    plan.pop("prospective_baseline", None)
    plan.update(
        previous_attempt=str(previous),
        result=result_ref,
        retained_guard=guard_ref,
        operator_config=config,
        retained_pins=guard["pins"],
        retained_dirs=guard["dirs"],
        adopted=adopted,
        passive_items={k: adopted[k]["passive_checkpoint"]["item"] for k in h},
        output_census=census(root),
        output_directories=directories,
        pause=pause,
        execution_source_pins=pins,
        execution_source_pins_sha256=_digest(pins),
        execution_source_root=str(Path(__file__).resolve().parents[2]),
        producer_source=str(n.safe_path(args.resume_producer_source)),
        terminal_recovery={
            "schema": PLAN_SCHEMA,
            "frozen_reader": frozen_reader,
            "facts": facts,
            "execution_authority": False,
            "closure": None,
        },
    )
    if prefix is not None:
        plan["terminal_recovery"]["pre_handoff_denial"] = summary
    return TerminalObservation(
        _SEAL, facts, plan, root_owner_fd, root, files, directories, prefix=prefix
    )


def revalidate(observation):
    require(
        type(observation) is TerminalObservation
        and observation._fingerprint
        == _digest(
            [
                observation.facts,
                observation.plan,
                observation.files,
                observation.directories,
                observation.prefix,
            ]
        ),
        "native-opaque-observation",
    )
    _lock(observation.fd, observation.root)
    if observation.prefix is not None:
        from millefeuille.domain.ordinary_pre_handoff_prefix import (
            revalidate as revalidate_prefix,
        )

        revalidate_prefix(observation.prefix, observation.root, observation.fd)
    require(
        _scan(observation.root) == (observation.files, observation.directories),
        "pre-handoff-native-full-census-drift",
    )
    from millefeuille.domain.ordinary_continue import marker_identity

    require(
        marker_identity(observation.root / "PAUSE") == observation.plan["pause"],
        "pre-handoff-pause-drift",
    )
    return observation


def reconcile(args, library, roots, *, root_owner_fd):
    from millefeuille.domain import ordinary_mixed_resume as mixed

    reference = mixed.state_ref(args.pre_effect_reconciliation)
    supplied = _read(reference)
    require(
        supplied.get("terminal_recovery", {}).get("schema") == PLAN_SCHEMA,
        "typed-terminal-plan-required",
    )
    observation = observe(
        args,
        library,
        roots,
        frozen_reader=supplied["terminal_recovery"]["frozen_reader"],
        root_owner_fd=root_owner_fd,
    )
    require(observation.plan == supplied, "native-plan-reobserved-not-report-authority")
    return as_mixed_context(observation, reference, args=args, library=library)


def as_mixed_context(observation, report_reference, *, args, library):
    from millefeuille.domain import ordinary_mixed_resume as mixed
    from millefeuille.domain.ordinary_batch import selection_bounds
    from millefeuille.domain.ordinary_retained import ref

    revalidate(observation)
    report = observation.plan
    require(_read(report_reference) == report, "new-native-plan-exact-readback")
    history = [
        full
        for path, full in observation.files.items()
        if path != str(observation.root / "PAUSE")
        and not any(
            Path(path).is_relative_to(Path(value["paper"]))
            for value in report["adopted"].values()
        )
    ]
    history.append(ref(report_reference["path"]))
    original = Path(report["intent"]["path"]).parent
    require(
        type(report["previous_attempt"]) is str
        and report["previous_attempt"] == observation.facts["previous"],
        "original-previous-attempt-json-wire-string",
    )
    context = {
        "checkpoint": mixed.STATE,
        "invocation": original,
        "root": observation.root,
        "intent": _read(report["intent"]),
        "intent_ref": report["intent"],
        "selection_ref": report["selection"],
        "snapshot": _read(report["selection"]),
        "bounds": selection_bounds(
            args, library, _read(report["selection"])["retained_scope"]
        ),
        "config": report["operator_config"],
        "report_ref": report_reference,
        "census": report["output_census"],
        "pause": report["pause"],
        "holds": report["holds"],
        "fences": report["fences"],
        "downloads": report["adopted"],
        "final_checkpoint": report["checkpoints"],
        "passive_items": report["passive_items"],
        "history": history,
        "record_name": mixed.RECORD,
        "previous_attempt": report["previous_attempt"],
        "mixed_plan": copy.deepcopy(report),
        "_native_terminal_observation": observation,
    }
    # Validate every dynamic MIXED begin payload input before child mkdir or
    # materialization; operational Paths/opaque observation are NOT wire data.
    n.canonical(
        {
            key: context[key]
            for key in (
                "mixed_plan",
                "final_checkpoint",
                "passive_items",
                "intent_ref",
                "selection_ref",
                "report_ref",
                "holds",
                "pause",
                "census",
                "previous_attempt",
            )
        }
    )
    return context


def materialize(observation, new_invocation):
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_retained import pin, ref

    require(
        type(observation) is TerminalObservation
        and observation._fingerprint
        == _digest(
            [
                observation.facts,
                observation.plan,
                observation.files,
                observation.directories,
                observation.prefix,
            ]
        ),
        "native-materialization-token",
    )
    _lock(observation.fd, observation.root)
    new = Path(new_invocation)
    require(
        new.parent == Path(observation.facts["previous"]).parent
        and new != Path(observation.facts["previous"])
        and new.is_dir()
        and not any(new.iterdir()),
        "fresh-empty-native-child-before-pause-move",
    )
    # New empty directory is the ONLY permitted difference since revalidate.
    files, directories = _scan(observation.root)
    require(
        files == observation.files
        and set(directories) - set(observation.directories) == {str(new)},
        "materialization-only-new-empty-child",
    )
    require(
        all(directories[p] == v for p, v in observation.directories.items()),
        "old-native-directory-identity",
    )
    if observation.prefix is not None:
        from millefeuille.domain.ordinary_pre_handoff_prefix import revalidate_inputs

        revalidate_inputs(observation.prefix, observation.root, observation.fd)
    for full in observation.facts["closed_metadata_fullrefs"].values():
        pin(full)
    value = {
        **copy.deepcopy(observation.facts),
        "target_invocation": str(new),
        "execution_source_pins": source_pins(),
    }
    path = new / "stopped-terminal-closure.json"
    n.save_new(path, value)
    return ref(path)


def projection(reference, *, rows, current_invocation, expected_pdf_plan=None):
    """Read current native closure, not a supplied observation/report capability."""
    from millefeuille.domain.deferred_final import source_pins
    from millefeuille.domain.ordinary_retained import pin

    pin(reference)
    value = _read(reference)
    if value.get("schema") == "millefeuille-native-nested-first-binding-closure/v1":
        from millefeuille.domain.ordinary_nested_binding_resume import (
            projection as nested_projection,
        )

        return nested_projection(
            reference,
            rows=rows,
            current_invocation=current_invocation,
            expected_pdf_plan=expected_pdf_plan,
        )
    if value.get("schema") == "millefeuille-native-stopped-six-seed-closure/v1":
        from millefeuille.domain.ordinary_seeded_prefix_resume import (
            projection as seeded_projection,
        )

        return seeded_projection(
            reference,
            rows=rows,
            current_invocation=current_invocation,
            expected_pdf_plan=expected_pdf_plan,
        )
    if value.get("schema") == "millefeuille-native-post-first-binding-closure/v1":
        from millefeuille.domain.ordinary_post_binding_resume import (
            projection as post_binding_projection,
        )

        return post_binding_projection(
            reference,
            rows=rows,
            current_invocation=current_invocation,
            expected_pdf_plan=expected_pdf_plan,
        )
    require(
        value["schema"] == CLOSURE_SCHEMA
        and value["state"] == "NATIVE_CLOSED_DENIAL_ONLY"
        and value["execution_authority"] is False
        and value["old_authority_restored"] is False
        and value["provider_zero_effects_claimed"] is False
        and value["unrecorded_birth_custody_claimed"] is False,
        "current-native-denial-only-closure",
    )
    require(
        Path(reference["path"])
        == Path(current_invocation) / "stopped-terminal-closure.json"
        and value["target_invocation"] == str(current_invocation)
        and value["execution_source_pins"] == source_pins(),
        "current-closure-target-and-source",
    )
    require(
        _read(value["selection"])["candidates"] == rows,
        "current-original-full-selection-not-keys-only",
    )
    ordered = [r["item_key"] for r in rows]
    require(
        value["ordered85"] == ordered and len(ordered) == len(set(ordered)) == 85,
        "current-original85-selection-preserved",
    )
    eligible, passive = set(value["eligible_keys"]), set(value["passive_keys"])
    require(
        value["eligible_keys"] == [key for key in ordered if key not in UNKNOWN]
        and passive == UNKNOWN
        and eligible == set(ordered) - passive
        and len(eligible) == 77
        and set(value["completed_final_keys"]) == FINALS
        and value["sealed_science_keys"] == [SCIENCE]
        and len(value["untouched_keys"]) == 70
        and set(value["untouched_keys"]) | FINALS | {SCIENCE} == eligible,
        "current77-original70-plus6-plus66J6-eight-passive",
    )
    if expected_pdf_plan is not None:
        require(value["pdf_plan"] == expected_pdf_plan, "original-pdf-plan-unchanged")
    require(
        set(value["historical_admissions"]) == REQUIRED <= passive,
        "all-required-historical-unknown-passive",
    )
    for full in value["closed_metadata_fullrefs"].values():
        pin(full)
    pin(value["original_baseline_full"])
    return value


def partition_for_guard(guard, reference=None):
    full = guard.get("stopped_terminal_closure") if reference is None else reference
    require(full is not None, "missing-current-native-terminal-closure")
    return projection(
        full, rows=guard["rows"], current_invocation=Path(guard["events"]).parent
    )


def terminal_barrier(guard, plan, members):
    value = partition_for_guard(guard)
    require(
        value["pdf_plan"] == plan and set(members) == set(value["eligible_keys"]),
        "native-freeze-exact77-members",
    )
    proposed = _read(plan)
    require(
        set(proposed["required_admission_keys"]) == REQUIRED
        and proposed["intent"] == value["intent"]
        and proposed["selection"] == value["selection"],
        "native-freeze-original-admission-plan",
    )
    return {
        "schema": "millefeuille-native-terminal-passive-admission-barrier/v1",
        "original_plan": plan,
        "closure": guard["stopped_terminal_closure"],
        "historical_required_keys": sorted(REQUIRED),
        "effective_current_candidates": [],
        "terminal_passive_required": sorted(REQUIRED),
        "may_freeze_final_epoch": True,
        "unknown_effects_replayed": False,
        "scientific_success_claimed": False,
    }


@contextmanager
def historical_reader_context(guard):
    if guard.get("campaign_prior") is not None:
        from millefeuille.domain.retained_native_metadata import historical_sources

        # Source selectors only. Every old consumer independently checks exact
        # package bytes/native receipt provenance; this grants no effect scope.
        descriptors = guard["campaign_prior"]["original_reader_descriptors"]
        if descriptors:
            with historical_sources(descriptors):
                yield
            return
    if guard.get("stopped_terminal_closure") is None:
        yield
        return
    from millefeuille.domain.retained_native_metadata import historical_sources

    value = partition_for_guard(guard)
    descriptors = value["reader_descriptors"]
    require(
        type(descriptors) is list
        and 1 <= len(descriptors) <= 16
        and _digest(descriptors[0]["source_pins"]) == R7,
        "native-qualified-reader-descriptor-chain",
    )
    with historical_sources(descriptors):
        yield


def terminal_plan_candidate(args):
    """Route genuine R7 source-bound controls, never authorize by a switch."""
    from millefeuille.domain.ordinary_mixed_resume import state_ref

    previous = n.safe_path(args.continue_invocation)
    path = previous / "native-stage-recipe.json"
    if not os.path.lexists(path):
        return False
    recipe = _read(state_ref(path))
    if not (
        recipe.get("schema") == "millefeuille-parallel-native-recipe/v1"
        and _digest(recipe["execution_source_pins"]) == R7
    ):
        return False
    from millefeuille.domain.native_terminal_reader import _source

    source = getattr(args, "resume_metadata_source", None)
    return (
        source is not None
        and _source(n.safe_path(source)) == recipe["execution_source_pins"]
    )


def plan(args, library, roots, *, root_owner_fd):
    """Actual --resume-plan route: same no-create lock, no credential dispatch."""
    from millefeuille.cli.batch_process import terminal_readonly_plan_request
    from millefeuille.domain.native_terminal_reader import _source
    from millefeuille.domain.ordinary_mixed_resume import state_ref

    require(terminal_readonly_plan_request(args), "same-bounded-readonly-plan-mode")
    require(args.live is False and args.writeback is False, "readonly-plan-only")
    require(
        not any(
            getattr(args, name, False)
            for name in (
                "resume_metadata_only",
                "resume_recipe_before_metadata",
                "resume_bootstrap_before_metadata",
            )
        ),
        "no-legacy-actor-route",
    )
    require(
        not any(
            getattr(args, name, None) is not None
            for name in (
                "resume_metadata_guard_sha256",
                "resume_metadata_record_sha256",
                "resume_metadata_recipe_sha256",
                "resume_metadata_custody_input",
                "resume_metadata_custody_sha256",
                "resume_recipe_guard_sha256",
                "resume_recipe_record_sha256",
                "resume_recipe_sha256",
                "resume_recipe_source",
                "resume_bootstrap_guard_sha256",
                "resume_bootstrap_record_sha256",
                "resume_bootstrap_source",
            )
        ),
        "no-stale-legacy-boundary-arguments",
    )
    require(
        getattr(args, "resume_metadata_source", None) is not None,
        "existing-frozen-metadata-source-option-required",
    )
    # Existing option explicitly names the complete interrupted R7 metadata
    # producer package; no observer receipt or subset is accepted as authority.
    source = n.safe_path(args.resume_metadata_source)
    pins = _source(source)
    require(_digest(pins) == R7, "genuine-full-r7-plan-reader-source")
    descriptor = {"source_root": str(source), "source_pins": pins}
    observation = observe(
        args,
        library,
        roots,
        frozen_reader=descriptor,
        root_owner_fd=root_owner_fd,
        planning=True,
    )
    revalidate(observation)
    destination = n.safe_path(args.resume_plan)
    require(
        not any(destination.is_relative_to(n.safe_path(root)) for root in roots),
        "new-plan-outside-all-retained-roots",
    )
    n.save_new(destination, observation.plan)
    reference = state_ref(destination)
    require(_read(reference) == observation.plan, "new-plan-independent-readback")
    revalidate(observation)
    return {
        "status": "native-terminal-plan-written-not-executed",
        "plan": reference,
        "source_successor_sha256": observation.plan["execution_source_pins_sha256"],
        "original_selected": 85,
        "eligible_preserved": 77,
        "passive_unknown": 8,
        "historical_provider_effects": "UNKNOWN",
        "new_observation_provider_calls": 0,
        "writeback_calls": 0,
        "execution_authority": False,
        "exit_code": 0,
    }


def materialized_binding_plan(record, recipe, guard, source):
    """Read exact writer materialization; no execution or producer authority.

    An older generation must qualify against its COMPLETE physical frozen
    source, not today's installed root. Active projection stays current-only.
    """
    import copy
    import math

    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain.ordinary_mixed_resume import (
        RECORD,
        STATE,
    )
    from millefeuille.domain.ordinary_mixed_resume import (
        SCHEMA as MIXED_PLAN,
    )
    from millefeuille.domain.ordinary_recipe_resume import _handoff
    from millefeuille.domain.ordinary_retained import pin, ref
    from millefeuille.domain.postrun_reuse import _ref as state_ref
    from millefeuille.domain.retained_native_metadata import qualify_source

    original = j.checked(record["diagnosis"])
    require(
        record["schema"] == "millefeuille-native-mixed-wave-continuation/v1"
        and record["outcome"] == STATE
        and original["schema"] == MIXED_PLAN,
        "native-materialized-record-schema",
    )
    terminal = original["terminal_recovery"]
    required = {"schema", "frozen_reader", "closure", "facts", "execution_authority"}
    require(
        type(terminal) is dict
        and set(terminal) in (required, required | {"pre_handoff_denial"})
        and terminal["schema"] == PLAN_SCHEMA
        and terminal["closure"] is None
        and terminal["execution_authority"] is False,
        "unmaterialized-exact-terminal-plan",
    )
    closure = record["mixed_plan"]["terminal_recovery"]["closure"]
    require(
        type(closure) is dict
        and set(closure) == {"path", "sha256", "dev", "ino", "custody"},
        "native-materialized-full-closure-reference",
    )
    expected_plan = copy.deepcopy(original)
    expected_plan["terminal_recovery"]["closure"] = closure
    require(
        record["mixed_plan"] == expected_plan
        and n.canonical(record["mixed_plan"]) == n.canonical(expected_plan),
        "only-authenticated-closure-enrichment",
    )
    source = qualify_source(source["source_root"], source["source_pins"])
    pins = source["source_pins"]
    require(
        record["execution_source_pins"]
        == original["execution_source_pins"]
        == recipe["execution_source_pins"]
        == pins
        and original["execution_source_pins_sha256"] == _digest(pins),
        "physically-qualified-original-binding-generation",
    )
    current = n.safe_path(recipe["current_invocation"]["path"]).parent
    previous = n.safe_path(original["previous_attempt"])
    require(
        recipe["current_invocation"]["path"] == str(current / RECORD)
        and j.checked(recipe["current_invocation"]) == record
        and current != previous
        and current.parent == previous.parent
        and current.parent.name == "continuations",
        "native-materialized-new-same-intent-target",
    )
    path = n.safe_path(closure["path"])
    require(
        str(path) == closure["path"]
        and path == current / "stopped-terminal-closure.json",
        "native-materialized-canonical-closure-path",
    )
    pin(closure)
    facts = terminal["facts"]
    payload = {
        **copy.deepcopy(facts),
        "target_invocation": str(current),
        "execution_source_pins": pins,
    }
    nested_case = (
        facts["schema"] == "millefeuille-native-nested-first-binding-closure/v1"
    )
    terminal_result_case = nested_case and "terminal_result_history" in facts
    if terminal_result_case:
        from millefeuille.domain.ordinary_terminal_result_resume import KIND

        require(
            original["metadata_only_recovery"]["kind"] == KIND,
            "typed-native-terminal-result-diagnosis",
        )
    if nested_case:
        from millefeuille.domain.ordinary_nested_binding_resume import (
            MODE as NESTED_MODE,
        )
        from millefeuille.domain.ordinary_nested_binding_resume import (
            validate_closure as nested_validate,
        )

        require(
            original["metadata_only_recovery"]["schema"] == NESTED_MODE,
            "typed-nested-first-binding-diagnosis",
        )
        nested_validate(
            payload,
            j.checked(record["selection"])["candidates"],
            current,
            pins,
            recipe["pdf_readmission_plan"],
        )
    post_case = facts["schema"] == "millefeuille-native-post-first-binding-closure/v1"
    seeded_case = facts["schema"] == "millefeuille-native-stopped-six-seed-closure/v1"
    if seeded_case:
        from millefeuille.domain.ordinary_seeded_prefix_resume import (
            MODE as SEEDED_MODE,
        )
        from millefeuille.domain.ordinary_seeded_prefix_resume import (
            validate_closure as validate_seeded_closure,
        )

        require(
            original["metadata_only_recovery"]["schema"] == SEEDED_MODE,
            "typed-stopped-six-seed-diagnosis",
        )
        validate_seeded_closure(
            payload,
            j.checked(record["selection"])["candidates"],
            current,
            pins,
            recipe["pdf_readmission_plan"],
        )
    if post_case:
        from millefeuille.domain.ordinary_post_binding_resume import validate_closure

        require(
            original["metadata_only_recovery"]["schema"]
            == "millefeuille-native-post-first-binding-recovery/v1",
            "typed-post-binding-diagnosis",
        )
        validate_closure(
            payload,
            j.checked(record["selection"])["candidates"],
            current,
            pins,
            recipe["pdf_readmission_plan"],
        )
    require(
        _read(closure) == payload
        and n.read_bytes(path) == n.canonical(payload)
        and (
            facts["schema"] == CLOSURE_SCHEMA or post_case or seeded_case or nested_case
        )
        and facts["state"] == "NATIVE_CLOSED_DENIAL_ONLY"
        and all(
            facts[field] is False
            for field in (
                "execution_authority",
                "old_authority_restored",
                "provider_zero_effects_claimed",
                "unrecorded_birth_custody_claimed",
                "automatic_retry",
            )
        )
        and facts["source_generations"] == {"producer": R7, "current": _digest(pins)},
        "exact-original-facts-target-and-generation",
    )
    require(
        facts["reader_descriptors"][0] == terminal["frozen_reader"]
        and _digest(terminal["frozen_reader"]["source_pins"]) == R7,
        "original-frozen-reader-binding",
    )
    if "pre_handoff_denial" in terminal:
        require(
            terminal["pre_handoff_denial"] == facts["pre_handoff_denial"],
            "exact-original-pre-handoff-denial",
        )
    for descriptor in facts["reader_descriptors"]:
        qualify_source(descriptor["source_root"], descriptor["source_pins"])
    require(
        record["intent"]
        == original["intent"]
        == recipe["original_intent"]
        == facts["intent"]
        and record["selection"]
        == original["selection"]
        == recipe["selection"]
        == facts["selection"]
        and facts["previous"] == record["previous_attempt"] == str(previous),
        "native-original-invocation-selection-history",
    )
    require(
        guard["stopped_terminal_closure"]
        == recipe["stopped_terminal_closure"]
        == closure
        and guard["prospective_baseline"] == facts["original_baseline_full"],
        "native-guard-recipe-materialization-binding",
    )
    rows = j.checked(record["selection"])["candidates"]
    ordered = [row["item_key"] for row in rows]
    if terminal_result_case:
        # The cold validator above rederives this distinct result-bearing cut.
        # Its UNKNOWN holds are excluded, never relaxed into legacy admission.
        from millefeuille.domain.ordinary_terminal_result_resume import (
            validate_materialized_membership,
        )

        validate_materialized_membership(facts, recipe, ordered)
    else:
        require(
            facts["ordered85"] == ordered
            and len(ordered) == len(set(ordered)) == 85
            and facts["eligible_keys"] == [key for key in ordered if key not in UNKNOWN]
            and set(facts["passive_keys"]) == UNKNOWN
            and len(facts["eligible_keys"]) == 77
            and set(facts["completed_final_keys"]) == FINALS
            and facts["sealed_science_keys"] == [SCIENCE]
            and len(facts["untouched_keys"]) == 70
            and set(facts["untouched_keys"]) | FINALS | {SCIENCE}
            == set(facts["eligible_keys"])
            and set(facts["historical_admissions"]) == REQUIRED <= UNKNOWN
            and recipe["admitted_keys"] == facts["eligible_keys"]
            and recipe["pdf_readmission_plan"] == facts["pdf_plan"]
            and recipe["readmission_candidate_keys"] == [],
            "native-original85-and77-no-pdf-readmission",
        )
    require(
        record["final_checkpoint"] == original["checkpoints"]
        and record["passive_items"] == original["passive_items"]
        and record["original_pause"] == original["pause"]
        and record["original_holds"] == original["holds"]
        and record["original_census"] == original["output_census"],
        "native-original-plan-record-fields",
    )
    for full in facts["closed_metadata_fullrefs"].values():
        pin(full)
    pin(facts["original_baseline_full"])
    # Only the archived OWN stop is read. A newer PAUSE is neither removed nor
    # interpreted as permission or historical drift by this denial-only reader.
    handoff = n.load(current / "handoff-intent.json")
    completed = n.load(current / "handoff-completed.json")
    archive = completed["archived_pause"]
    require(
        type(handoff["credential_expires_at"]) in (int, float)
        and math.isfinite(handoff["credential_expires_at"])
        and handoff["credential_expires_at"] > 0,
        "historical-handoff-expiry-shape",
    )
    require(
        handoff
        == {
            "same_invocation": record["intent"],
            "fences": original["fences"],
            "prior_workers_drained": True,
            "credential_expires_at": handoff["credential_expires_at"],
            "archive_pause_to": str(current / "original-PAUSE"),
        },
        "exact-native-handoff-intent",
    )
    require(
        completed
        == {
            "same_invocation": record["intent"],
            "fences": original["fences"],
            "archived_pause": archive,
            "download_continuation": state_ref(current / RECORD),
        },
        "exact-native-handoff-completed",
    )
    require(
        archive["path"] == str(current / "original-PAUSE")
        and ref(archive["path"]) == archive,
        "exact-native-archived-pause-fullref",
    )
    _handoff(current, state_ref(current / RECORD), original, record["intent"])
    root = n.safe_path(j.checked(record["intent"])["output_dir"])
    papers = [n.safe_path(value["paper"]) for value in original["adopted"].values()]
    history = guard["continuation_history"]
    expected_history = {
        str(root / entry["path"]): entry["sha256"]
        for entry in original["output_census"]
        if entry["path"] != "PAUSE"
        and not any((root / entry["path"]).is_relative_to(paper) for paper in papers)
    }
    expected_history[record["diagnosis"]["path"]] = record["diagnosis"]["sha256"]
    expected_history[archive["path"]] = archive["sha256"]
    require(
        len(history) == len(expected_history)
        and {full["path"]: full["sha256"] for full in history} == expected_history,
        "exact-original-control-history-plus-diagnosis-and-archived-stop",
    )
    for full in history:
        pin(full)
    return expected_plan
