"""Finite F3 pre-handoff DENIAL provenance; no execution capability or repair."""

import copy
import hashlib as hashlib
import os
from pathlib import Path
import stat

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.protected_recovery import protected_value

SCHEMA = "millefeuille-pre-handoff-denial-input/v1"
TARGET = "b781d204d241422db4c7ffd12ae2f99e"
FAILED_DIGEST = "bda94af9a411c9f63dd27699a7415d47c140b5725fd56ce0fbd6d8399ecea5b2"
# Private historical data is supplied only by the native protected-input scope.
ANCHORS = {
    "native_argv_ref": (
        "19662c1124ac6078f782705535fd641c977375f475ac78d646eaf017ce555282"
    ),
    "observer_argv_ref": (
        "b199cce0e8e5bb7dfaf85f41579564e5503064e96e28a8c654a829d52b9defac"
    ),
    "observer_ref": "b17d2e1c61a981ff211314c8038175a6a06c1ea7d441e82e571ec8419fe4090c",
    "package_manifest_ref": (
        "a7f4707fdb089b9f3f064b06790024a385da98b306a4a8e47d2cb8c00d0127b9"
    ),
    "environment_ref": (
        "f4becf2ed34a0d1f1384b934ee9001bc7fdf7e3f54e08fd12cc8a7c443cdeddd"
    ),
    "original_intent_ref": (
        "8c3598471fc184c197abb8418314e49ea2383e59af5d22af6fe654cc8cba4e1f"
    ),
    "selection_ref": "ad10a54974e60164b3d98b79fb9a71ac73a54fd47a6f7f082a9d1a652c0d0e23",
    "qualified_launch_inputs": (
        "a2f6b2ac10266c434a8565284c21acef480ed32e02ce291d7014a30e87f620ef"
    ),
    "runner": "6688f66c4dcbe38013be942fc9e250c0841367639a8f75f1751573fc219a7cad",
    "runner_spec": "91fb44287fefc08d0baff934e8e1561fd31fd21d0f902cff125e837a08be691d",
    "launch_intent": "d76f960a1956a14aa8a7bfe859287b68722eeb6491304b98881437d2b2b9f77f",
    "process_birth": "2b3bd29383f0f6e2325e5d47945f08053d75853055de507291932f007eedc6bc",
    "natural_exit": "60ca419d72bc95d5b26181a7845e30a66f23d0963ad26ac5be03e0b58f4da7ba",
    "native_trace": "aa88262f47fe177c3f72458d733077749974177608f1c29062f9ee1d6ace6510",
    "original_plan": "62d41dc8aba8cb6090ad9812198fa9ded4f9562864fc3ebcfd836e9e9ebe5aa7",
    "failed_source_manifest": (
        "dd215cad841f0aad4e48548264c10b7d20012c1b8a05f9a7c9c259f401b4cea5"
    ),
    "failed_source_pins": (
        "2809b0444a2f582bf4f4ea8662b8f51d99e9cdf3903f683752753496195ae72e"
    ),
    "original_launch_package_pins": (
        "2809b0444a2f582bf4f4ea8662b8f51d99e9cdf3903f683752753496195ae72e"
    ),
    "actual_closure": (
        "355550d281a2ba90443de9969c11c7a0de73fb7c59b4fe6a2aede978fc06c068"
    ),
    "actual_empty_record": (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    ),
}
FULL = {"path", "sha256", "dev", "ino", "custody"}
FIELDS = {"dev", "ino", "mode", "uid", "gid", "nlink", "size", "mtime_ns", "ctime_ns"}
CONTROLS = {"intent", "selection", "guard", "record", "recipe", "result"}


def require(value, reason):
    if not value:
        raise RuntimeError("native-pre-handoff-denial:" + reason)


def _wire(reference):
    return {key: reference[key] for key in ("path", "sha256")}


def _raw(reference, cap=64 * 1024 * 1024):
    """Native FULL pins bracket an exact bounded no-atime/no-follow read."""
    from millefeuille.domain.ordinary_retained import pin

    require(type(reference) is dict and set(reference) == FULL, "full-ref-required")
    require(
        type(reference["custody"]) is dict and set(reference["custody"]) == FIELDS,
        "full-custody-required",
    )
    require(all(type(v) is str for v in reference["custody"].values()), "custody-types")
    path = n.safe_path(reference["path"])
    require(str(path) == reference["path"], "canonical-ref-path")
    pin(reference)
    before = path.lstat()
    require(
        stat.S_ISREG(before.st_mode)
        and before.st_uid == os.getuid()
        and before.st_nlink == 1
        and before.st_size <= cap,
        "bounded-owned-regular-input",
    )
    names = tuple("st_" + key for key in sorted(FIELDS)) + ("st_atime_ns",)

    def identity(value):
        return tuple(getattr(value, key) for key in names)

    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME | os.O_NONBLOCK)
    try:
        require(identity(os.fstat(fd)) == identity(before), "open-custody-drift")
        data = bytearray()
        while len(data) <= cap:
            chunk = os.read(fd, min(65536, cap + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        require(len(data) <= cap and len(data) == before.st_size, "read-size")
        require(
            identity(os.fstat(fd)) == identity(before) == identity(path.lstat()),
            "read-custody-drift",
        )
    finally:
        os.close(fd)
    require(n.sha(data) == reference["sha256"], "input-hash-drift")
    pin(reference)
    return bytes(data)


def _json(reference):
    return n.parse(_raw(reference))


def _actor(value):
    require(
        type(value) is dict and set(value) == {"pid", "startTicks", "bootId"},
        "original-complete-birth-required",
    )
    require(
        type(value["pid"]) is int
        and value["pid"] > 0
        and type(value["startTicks"]) is str
        and value["startTicks"].isdigit()
        and type(value["bootId"]) is str,
        "birth-types",
    )
    return {
        "pid": value["pid"],
        "start_ticks": value["startTicks"],
        "boot_id": value["bootId"],
    }


def _kernel(fd, root, actors):
    from millefeuille.domain.ordinary_batch import native_root_lock_identity
    from millefeuille.domain.ordinary_stopped_terminal import _actor_gone

    value = native_root_lock_identity(fd, root)
    require(
        value["observational"] is True
        and value["dev"] == "2049"
        and value["ino"] == "5112392",
        "same-canonical-observational-native-lock",
    )
    for actor in actors.values():
        _actor_gone(actor)
    return value


def _relative(value):
    require(type(value) is str and value, "relative-source-path-type")
    path = Path(value)
    require(
        not path.is_absolute() and ".." not in path.parts and str(path) == value,
        "relative-source-path",
    )
    return path


def _source(inputs, root):
    """Read complete original835 tree, then bind all288 launch/native source pins."""
    from millefeuille.domain.ordinary_mixed_resume import entries
    from millefeuille.domain.ordinary_retained import ref

    manifest = _json(inputs["failed_source_manifest"])
    pins = _json(inputs["failed_source_pins"])
    package = _json(inputs["package_manifest_ref"])
    require(
        root == n.safe_path(protected_value("FROZEN_ROOT")),
        "exact-genuine-frozen-f3-root",
    )
    require(type(manifest) is dict and len(manifest) == 835, "whole835-source-manifest")
    require(
        type(pins) is dict and len(pins) == 288 and n.digest(pins) == FAILED_DIGEST,
        "complete288-original-source-map",
    )
    require(
        _json(inputs["original_launch_package_pins"]) == pins,
        "original-launch-source-map",
    )
    physical, source_directories, pending = set(), set(), [root]
    while pending:
        directory = pending.pop()
        source_directories.add(directory)
        for name, status in entries(directory):
            path = directory / name
            if stat.S_ISDIR(status.st_mode):
                pending.append(path)
            else:
                require(stat.S_ISREG(status.st_mode), "source-nonregular")
                physical.add(path.relative_to(root).as_posix())
    require(physical == set(manifest), "whole835-source-membership")
    expected_directories = {root}
    for relative in manifest:
        expected_directories.update(
            p for p in (root / _relative(relative)).parents if p.is_relative_to(root)
        )
    require(
        source_directories == expected_directories,
        "no-unlisted-frozen-source-directories",
    )
    for relative, row in manifest.items():
        path = root / _relative(relative)
        require(
            type(row) is dict and set(row) == {"bytes", "sha256"}, "source-manifest-row"
        )
        actual = ref(path)
        require(
            actual["sha256"] == row["sha256"]
            and actual["custody"]["size"] == str(row["bytes"]),
            "whole-source-byte-drift",
        )
    require(
        type(package) is dict and set(package) == set(pins),
        "original-package-membership288",
    )
    for relative, digest in pins.items():
        require(
            _relative(relative).parts[0] == "millefeuille"
            and relative in manifest
            and manifest[relative]["sha256"] == digest
            and package[relative]["sha256"] == digest,
            "original-package-source-binding",
        )
    return pins


def _flag(argv, name):
    require(argv.count(name) == 1, "missing-or-duplicate-original-flag:" + name)
    index = argv.index(name)
    require(index + 1 < len(argv), "missing-original-flag-value")
    return argv[index + 1]


def _lineage(inputs, root, controls, source):
    spec = _json(inputs["runner_spec"])
    launch = _json(inputs["launch_intent"])
    birth = _json(inputs["process_birth"])
    ended = _json(inputs["natural_exit"])
    trace = _json(inputs["native_trace"])
    qualified = _json(inputs["qualified_launch_inputs"])
    native = _json(inputs["native_argv_ref"])
    observer = _json(inputs["observer_argv_ref"])
    plan = _json(inputs["original_plan"])
    require(
        spec["schema"] == "millefeuille-parent-owned-native-launch/v1"
        and spec["checkpoint_mode"] == "required",
        "qualified-original-spec",
    )
    for role in (
        "native_argv_ref",
        "observer_argv_ref",
        "observer_ref",
        "package_manifest_ref",
        "environment_ref",
        "original_intent_ref",
        "selection_ref",
    ):
        require(spec[role] == inputs[role], "original-spec-full-link:" + role)
    # Pin refresh command only. Never run it or interpret environment values.
    refresh = spec["credential_refresh_argv_ref"]
    _raw(refresh)
    require(
        type(spec["additional_input_pins"]) is list
        and len(spec["additional_input_pins"]) == 2,
        "original-additional-inputs",
    )
    for full in spec["additional_input_pins"]:
        _raw(full)
    require(
        inputs["original_plan"] in spec["additional_input_pins"]
        and inputs["original_launch_package_pins"] in spec["additional_input_pins"],
        "original-plan-and-source-launch-additional-pins",
    )
    require(
        launch["specSha256"] == inputs["runner_spec"]["sha256"]
        and launch["argvRef"] == inputs["native_argv_ref"]
        and launch["automaticRetry"] is False
        and launch["checkpointMode"] == "required",
        "original-execution-intent",
    )
    actors = {role: _actor(birth[role]) for role in ("native", "launcher")}
    require(
        birth["launcher"] == launch["launcher"]
        and actors["native"]
        == {
            "pid": 700909,
            "start_ticks": "648452592",
            "boot_id": "7277c953-173e-4af1-9cbe-dee5e5ddc334",
        }
        and actors["launcher"]
        == {
            "pid": 700890,
            "start_ticks": "648451424",
            "boot_id": "7277c953-173e-4af1-9cbe-dee5e5ddc334",
        },
        "actual-original-child-and-launcher-birth",
    )
    require(
        ended["state"] == "NATIVE_EXIT_REQUIRES_INDEPENDENT_PRODUCT_READBACK"
        and ended["nativeExitCode"] == 2
        and ended["nativeSignal"] is None
        and ended["requestedSignals"] == []
        and ended["automaticRetry"] is False
        and ended["observerExceptionReport"] == inputs["native_trace"]["path"]
        and ended["observerExceptionSha256"] == inputs["native_trace"]["sha256"],
        "natural-original-exit2",
    )
    require(
        type(native) is list
        and all(type(v) is str for v in native)
        and native[1:6] == ["-I", "-B", "-m", "millefeuille", "process"]
        and native[:3] == observer[:3]
        and len(observer) == 10
        and observer[3] == inputs["observer_ref"]["path"]
        and observer[4::2] == ["--argv", "--trace-output", "--metadata-checkpoint"]
        and _flag(observer, "--argv") == inputs["native_argv_ref"]["path"]
        and _flag(observer, "--trace-output") == inputs["native_trace"]["path"],
        "same-process-qualified-observer-route",
    )
    require(
        "--live" in native
        and "--writeback" in native
        and _flag(native, "--batch-size") == _flag(native, "--concurrency") == "4"
        and _flag(native, "--max-revision-rounds") == "1"
        and _flag(native, "--max-items") == "85"
        and _flag(native, "--output-dir") == str(root)
        and _flag(native, "--pre-effect-reconciliation")
        == inputs["original_plan"]["path"],
        "exact-original-live-plan-root-and-bounds",
    )
    require(
        qualified["runnerSha256"] == inputs["runner"]["sha256"]
        and qualified["specSha256"] == inputs["runner_spec"]["sha256"]
        and qualified["observerSha256"] == inputs["observer_ref"]["sha256"]
        and qualified["nativeArgvSha256"] == inputs["native_argv_ref"]["sha256"]
        and qualified["installedPlanSha256"] == inputs["original_plan"]["sha256"]
        and qualified["sourcePinsSha256"] == FAILED_DIGEST,
        "original-qualified-launch-envelope",
    )
    require(
        trace["sourceRoot"] == spec["site_packages"], "historical-installed-source-root"
    )
    require(
        trace["schema"] == "millefeuille-observational-native-exceptions/v2"
        and trace["nativeExitCode"] == 2
        and trace["uncaught"] is None
        and trace["candidateSourceSelectionOnly"] is False
        and trace["nativeLive"] is True
        and trace["metadataCheckpointReached"] is False
        and trace["executionSourcePinsSha256"] == FAILED_DIGEST
        and trace["noProductFunctionMonkeypatchOrSourceInstrumentation"] is True
        and trace["exceptionFramesDropped"] == 0,
        "original-complete-failed-trace",
    )
    frames = trace["exceptionFrames"]
    require(
        type(frames) is list
        and any(
            frame["file"] == "millefeuille/domain/ordinary_continue.py"
            and frame["function"] == "begin"
            and frame["class"] == "TypeError"
            for frame in frames
        )
        and any(
            frame["file"] == "millefeuille/domain/standalone_writeback.py"
            and frame["function"] == "canonical"
            and frame["class"] == "TypeError"
            for frame in frames
        ),
        "exact-pre-handoff-serialization-failure-causal-chain",
    )
    require(
        plan["execution_source_root"] == spec["site_packages"],
        "original-plan-historical-installed-site",
    )
    require(
        plan["execution_source_pins"] == source
        and plan["execution_source_pins_sha256"] == FAILED_DIGEST
        and "prospective_baseline" not in plan,
        "original-plan-f3-no-baseline-side-branch",
    )
    facts = plan["terminal_recovery"]["facts"]
    require(
        plan["terminal_recovery"]["schema"]
        == "millefeuille-native-stopped-terminal-plan/v1"
        and facts["execution_authority"] is False
        and facts["old_authority_restored"] is False
        and facts["automatic_retry"] is False,
        "original-plan-denial-facts",
    )
    require(set(controls) == CONTROLS, "current-original-control-set")
    for role in CONTROLS:
        require(
            type(controls[role]) is dict
            and set(controls[role]) in (FULL, {"path", "sha256"}),
            "current-original-control-reference",
        )
        require(
            _wire(controls[role]) == _wire(facts[role]),
            "unchanged-original-control:" + role,
        )
        if role in ("intent", "selection"):
            require(
                _wire(
                    inputs[
                        "original_intent_ref" if role == "intent" else "selection_ref"
                    ]
                )
                == _wire(controls[role]),
                "launch-original-control:" + role,
            )
        else:
            _raw(facts[role])
    require(
        _flag(native, "--continue-invocation") == facts["previous"]
        and _flag(native, "--resume-source-sha256") == FAILED_DIGEST,
        "original-previous-and-current-source-route",
    )
    return plan, facts, actors, [refresh] + spec["additional_input_pins"]


def _product(root, files, directories, plan, facts, inputs, source, target):
    from millefeuille.domain.ordinary_mixed_resume import inventory
    from millefeuille.domain.ordinary_retained import pin

    require(
        inventory(root) == (files, directories) and len(files) == 765,
        "real-unmasked-complete765",
    )
    old = plan["output_census"]
    require(type(old) is list and len(old) == 763, "original-complete763-census")
    paths = set()
    for row in old:
        require(set(row) == {"path", "bytes", "sha256"}, "original-census-row")
        path = str(root / _relative(row["path"]))
        require(path not in paths and path in files, "original-census-unique-present")
        paths.add(path)
        require(
            files[path]["sha256"] == row["sha256"]
            and files[path]["custody"]["size"] == str(row["bytes"]),
            "original763-byte-exact",
        )
    closure = str(target / "stopped-terminal-closure.json")
    empty = str(target / "mixed-wave-continuation.json")
    require(set(files) == paths | {closure, empty}, "exact-two-new-files-only")
    require(
        files[closure] == inputs["actual_closure"]
        and files[empty] == inputs["actual_empty_record"],
        "two-original-prefix-full-custody-refs",
    )
    require(
        files[closure]["custody"]["size"] == "190980"
        and files[empty]["custody"]["size"] == "0",
        "exact-prefix-byte-sizes",
    )
    expected = dict(facts, target_invocation=str(target), execution_source_pins=source)
    require(
        _raw(files[closure]) == n.canonical(expected) and _raw(files[empty]) == b"",
        "original-canonical-facts-target-f3-and-empty-not-json",
    )
    old_dirs = plan["output_directories"]
    require(
        type(old_dirs) is dict
        and set(directories) == set(old_dirs) | {str(target)}
        and str(target) not in old_dirs,
        "exact-one-new-native-child-no-empty-extras",
    )
    require(
        all(directories[path] == value for path, value in old_dirs.items()),
        "original-directory-identities",
    )
    for full in facts["closed_metadata_fullrefs"].values():
        pin(full)
    # Preserve all retained current immutable files, including original PAUSE,
    # while native existing bridges retain their separate retired/dir contracts.
    for adoption in plan["adopted"].values():
        for full in adoption["files"].values():
            pin(full)
    require(str(root / "PAUSE") in paths, "original-pause-still-present")
    return {
        closure: "pre-handoff-denial-closure",
        empty: "pre-handoff-empty-continuation",
    }


def _qualify(descriptor_ref, root, fd, files, directories, controls):
    descriptor = _json(descriptor_ref)
    require(
        type(descriptor) is dict
        and set(descriptor)
        == {
            "schema",
            "root",
            "target_invocation",
            "failed_source_root",
            "inputs",
            "execution_authority",
            "old_authority_restored",
        }
        and descriptor["schema"] == SCHEMA
        and descriptor["execution_authority"] is False
        and descriptor["old_authority_restored"] is False,
        "strict-versioned-denial-descriptor",
    )
    require(descriptor["root"] == str(root), "descriptor-canonical-root")
    inputs = descriptor["inputs"]
    require(
        type(inputs) is dict and set(inputs) == set(ANCHORS),
        "complete-original-input-set",
    )
    require(
        inputs["process_birth"]["sha256"] == ANCHORS["process_birth"],
        "original-birth-anchor",
    )
    birth = _json(inputs["process_birth"])
    early_actors = {role: _actor(birth[role]) for role in ("native", "launcher")}
    before = _kernel(fd, root, early_actors)
    for role, digest in ANCHORS.items():
        require(inputs[role]["sha256"] == digest, "original-trust-anchor:" + role)
        _raw(inputs[role])
    source_root = n.safe_path(descriptor["failed_source_root"])
    source = _source(inputs, source_root)
    plan, facts, actors, extra = _lineage(inputs, root, controls, source)
    require(
        actors == early_actors and _kernel(fd, root, actors) == before,
        "same-actors-and-fd-after-whole-source-lineage",
    )
    target = n.safe_path(descriptor["target_invocation"])
    require(
        target == Path(facts["previous"]).with_name(TARGET)
        and target.parent.parent.parent.parent == root,
        "exact-canonical-original-sibling",
    )
    roles = _product(root, files, directories, plan, facts, inputs, source, target)
    for full in list(inputs.values()) + extra:
        _raw(full)
    require(_source(inputs, source_root) == source, "whole-frozen-source-post-read")
    from millefeuille.domain.ordinary_mixed_resume import inventory

    require(inventory(root) == (files, directories), "whole765-post-read-custody")
    require(_kernel(fd, root, actors) == before, "same-fd-root-and-actors-post")
    return {
        "schema": "millefeuille-pre-handoff-denial-proof/v1",
        "roles": roles,
        "actors": actors,
        "descriptor_ref": copy.deepcopy(descriptor_ref),
        "inputs": copy.deepcopy(inputs),
        "original_facts": copy.deepcopy(facts),
        "file_refs": {path: copy.deepcopy(files[path]) for path in roles},
        "failed_source_pins": source,
        "failed_source_root": str(source_root),
        "execution_authority": False,
        "old_authority_restored": False,
        "direct_native_actor_to_uuid_record_present": False,
        "root": str(root),
        "fd": fd,
        "root_lock": before,
        "files": copy.deepcopy(files),
        "directories": copy.deepcopy(directories),
        "original_controls": copy.deepcopy(controls),
        "additional_inputs": copy.deepcopy(extra),
    }


def qualify(args, root, root_owner_fd, files, directories, original_controls):
    from millefeuille.domain.ordinary_retained import ref

    path = getattr(args, "resume_pre_handoff_denial", None)
    digest = getattr(args, "resume_pre_handoff_denial_sha256", None)
    require(
        isinstance(path, Path)
        and type(digest) is str
        and len(digest) == 64
        and all(c in "0123456789abcdef" for c in digest),
        "explicit-native-descriptor-input-required",
    )
    descriptor_ref = ref(n.safe_path(path))
    require(descriptor_ref["sha256"] == digest, "descriptor-input-hash")
    return _qualify(
        descriptor_ref,
        n.safe_path(root),
        root_owner_fd,
        files,
        directories,
        original_controls,
    )


def bind_facts(proof, facts):
    """Compare freshly independently derived old56 base facts, never a projection."""
    original = copy.deepcopy(proof["original_facts"])
    current = copy.deepcopy(facts)
    require(
        original["source_generations"]["producer"]
        == current["source_generations"]["producer"],
        "original-producer-generation",
    )
    original["source_generations"]["current"] = current["source_generations"]["current"]
    require(original == current, "all-original-base-facts-except-current-source-equal")
    require(
        proof["execution_authority"] is False
        and proof["old_authority_restored"] is False,
        "denial-proof-never-authority",
    )
    return proof


def revalidate(proof, root, fd):
    """Full fresh qualification, no cached permit or lock identity accepted."""
    from millefeuille.domain.ordinary_mixed_resume import inventory

    root = n.safe_path(root)
    require(
        proof["root"] == str(root) and proof["fd"] == fd, "same-root-same-fd-required"
    )
    fresh = _qualify(
        proof["descriptor_ref"], root, fd, *inventory(root), proof["original_controls"]
    )
    require(fresh == proof, "full-prefix-proof-drift")
    return proof


def revalidate_inputs(proof, root, fd):
    """Materialization already checks real files plus ONLY new empty child.

    Repeat lineage/source/actor custody without rejecting that owned empty dir.
    """
    root = n.safe_path(root)
    require(
        proof["root"] == str(root) and proof["fd"] == fd, "same-materialization-root-fd"
    )
    before = _kernel(fd, root, proof["actors"])
    _raw(proof["descriptor_ref"])
    for full in list(proof["inputs"].values()) + proof["additional_inputs"]:
        _raw(full)
    require(
        _source(proof["inputs"], n.safe_path(proof["failed_source_root"]))
        == proof["failed_source_pins"],
        "materialization-genuine-frozen-source",
    )
    require(
        _kernel(fd, root, proof["actors"]) == before == proof["root_lock"],
        "materialization-current-actors-and-root",
    )
    return proof
