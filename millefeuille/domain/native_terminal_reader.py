"""Fixed read-only R7 reader. Started only by the current native bridge.

No CLI/executor/provider, report trust, module substitution or old live claim.
Whole-package selection happens once, before any millefeuille import.
"""

import hashlib
import json
import os
from pathlib import Path
import stat
import sys

R7 = "3cc18d887d61e60b85e505a4fa55400b628fa1d42d2ff55f142a653e44bc3b1e"
LIMIT = 16 * 1024 * 1024
_PHASE = "bootstrap"


def _require(value, predicate):
    if not value:
        raise RuntimeError("native-terminal-frozen-reader:" + predicate)


def _bytes(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME)
    try:
        before = os.fstat(fd)
        _require(stat.S_ISREG(before.st_mode), "regular-file")
        data = bytearray()
        while part := os.read(fd, 1024 * 1024):
            data.extend(part)
            _require(len(data) <= LIMIT, "bounded-file")
        after = os.fstat(fd)
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_nlink",
            "st_uid",
            "st_gid",
            "st_size",
            "st_atime_ns",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        _require(
            all(getattr(before, f) == getattr(after, f) for f in fields), "read-drift"
        )
        return bytes(data)
    finally:
        os.close(fd)


def _source(root):
    output = {}

    def walk(directory):
        fd = os.open(
            directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME
        )
        try:
            entries = list(os.scandir(fd))
        finally:
            os.close(fd)
        for entry in entries:
            path = directory / entry.name
            info = os.lstat(path)
            _require(not stat.S_ISLNK(info.st_mode), "source-no-symlink")
            if stat.S_ISDIR(info.st_mode):
                _require(entry.name != "__pycache__", "source-no-cache")
                walk(path)
            else:
                _require(
                    stat.S_ISREG(info.st_mode) and path.suffix != ".pyc",
                    "source-regular",
                )
                output[path.relative_to(root).as_posix()] = hashlib.sha256(
                    _bytes(path)
                ).hexdigest()

    walk(root / "millefeuille")
    return output


def _inherited_lock(request):
    # Inherited SAME canonical open description, not an unrelated child lock.
    identity = request["root_lock_identity"]
    fd = request["root_owner_fd"]
    _require(identity["observational"] is True, "no-create-native-observation-only")
    _require(
        type(fd) is int and identity["actor"]["pid"] == request["parent_pid"],
        "inherited-native-owner",
    )
    info = os.fstat(fd)
    path = Path(identity["path"])
    _require(
        path.name == "parallel-stage-owner.lock" and path.is_absolute(),
        "canonical-lock-role",
    )
    _require(
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and info.st_uid == os.geteuid()
        and info.st_size == 0
        and stat.S_IMODE(info.st_mode) == 0o600,
        "inherited-owned-regular-lock",
    )
    fields = (
        "dev",
        "ino",
        "mode",
        "nlink",
        "uid",
        "gid",
        "size",
        "atime_ns",
        "mtime_ns",
        "ctime_ns",
    )

    def custody(status):
        return {field: str(getattr(status, "st_" + field)) for field in fields}

    _require(
        custody(info) == custody(os.lstat(path)) == identity["custody"],
        "inherited-fd-path-full10-custody",
    )
    _require(
        str(info.st_dev) == identity["dev"] and str(info.st_ino) == identity["ino"],
        "inherited-lock-identity",
    )
    lock_info = Path("/proc/self/fdinfo/" + str(fd)).read_text()
    _require(
        any(
            "FLOCK" in line
            and "WRITE" in line
            and str(request["parent_pid"]) in line.split()
            for line in lock_info.splitlines()
            if line.startswith("lock:")
        ),
        "inherited-kernel-root-lock",
    )
    _require(os.getppid() == request["parent_pid"], "direct-parent")
    # Original parent process generation and boot are part of the same owner.
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    ticks = (
        Path("/proc/" + str(request["parent_pid"]) + "/stat")
        .read_text()
        .split(") ", 1)[1]
        .split()[19]
    )
    _require(
        boot == identity["actor"]["boot_id"]
        and ticks == identity["actor"]["start_ticks"],
        "inherited-parent-kernel-generation",
    )


def _main():
    global _PHASE
    request = json.loads(sys.stdin.buffer.read(LIMIT + 1))
    _require(
        request["operation"] == "native-terminal-frozen-read/v1", "fixed-operation"
    )
    _inherited_lock(request)
    descriptor = request["frozen_reader"]
    root = Path(descriptor["source_root"])
    _require(root.is_absolute(), "absolute-source-root")
    pins = _source(root)
    _require(pins == descriptor["source_pins"], "complete-physical-frozen-source")
    digest = hashlib.sha256(
        json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    _require(digest == R7, "genuine-r7-generation")
    _require(
        not any(
            k == "millefeuille" or k.startswith("millefeuille.") for k in sys.modules
        ),
        "pristine-whole-package-selection",
    )
    sys.path.insert(0, str(root))
    from millefeuille.domain import deferred_final as final
    from millefeuille.domain import ordinary_mixed_resume as mixed
    from millefeuille.domain import parallel_stage_receipts as j
    from millefeuille.domain import pdf_refusal_readmission as pdf
    from millefeuille.domain import retained_native_metadata as metadata

    _require(final.source_pins() == pins, "native-own-samegen")
    guard = j.checked(request["guard"])
    recipe = j.checked(request["recipe"])
    record = j.checked(request["record"])
    _require(
        recipe["execution_source_pins"] == pins
        and record["execution_source_pins"] == pins,
        "native-record-samegen",
    )
    _require(
        recipe["current_invocation"] == request["record"]
        and guard["config"]["invocation_intent"]
        == record["intent"]
        == recipe["original_intent"]
        and guard["config"]["selection_ref"]
        == record["selection"]
        == recipe["selection"],
        "native-control-links",
    )
    sources = request["historical_sources"]
    qualified = [
        metadata.qualify_source(s["source_root"], s["source_pins"]) for s in sources
    ]
    bindings = {}
    admissions = {}
    checkpoints = record["mixed_plan"]["checkpoints"]
    with metadata.historical_sources(qualified):
        for key, reference in request["bindings"].items():
            _PHASE = "verify_binding:" + key
            binding = j.verify_binding(reference)
            _require(
                binding["item_key"] == key
                and binding["recipe"] == request["recipe"]
                and binding["original_intent"] == record["intent"]
                and binding["selection"] == record["selection"]
                and binding["completed_checkpoint"] == checkpoints[key],
                "binding-exact-native-recipe-and-checkpoint",
            )
            bindings[key] = reference
        for key, reference in request["admissions"].items():
            _PHASE = "observe_admission:" + key
            value = pdf.observe_admission(reference)
            _require(value["item_key"] == key, "admission-member")
            admissions[key] = value
        proposed = j.checked(request["pdf_plan"])
        barrier = pdf.admission_barrier(
            proposed, tuple(request["admissions"].values()), "ADMISSION_OPEN"
        )
        _require(
            barrier["may_freeze_final_epoch"], "genuine-historical-admission-barrier"
        )
        scientific = {}
        for key, checkpoint in checkpoints.items():
            _PHASE = "sealed_scientific_checkpoint:" + key
            if checkpoint["mode"] == "completed-preserved":
                mixed.verify_completed_checkpoint(checkpoint)
                receipt = final.read_sealed(
                    checkpoint["science_receipt"],
                    completed_reader_pins=checkpoint["completed_reader"],
                )
            else:
                _require(
                    checkpoint["mode"] == "sealed-science-resume", "sealed-science-mode"
                )
                receipt = final.read_sealed(checkpoint["science_receipt"])
            _require(
                receipt["run_dir"] == record["mixed_plan"]["adopted"][key]["run"],
                "science-run-member",
            )
            scientific[key] = {
                "mode": checkpoint["mode"],
                "science_receipt": checkpoint["science_receipt"],
            }
        _PHASE = "original_inherited_baseline_full"
        baseline = mixed.inherited_established_baseline(guard)
    _inherited_lock(request)
    reply = {
        "schema": "native-terminal-owned-frozen-reply/v1",
        "nonce": request["nonce"],
        "request_sha256": request["request_sha256"],
        "pid": os.getpid(),
        "parent_pid": os.getppid(),
        "reader_source_pins_sha256": digest,
        "bindings": bindings,
        "admissions": admissions,
        "scientific": scientific,
        "original_baseline_full": baseline,
        "old_actor_authority_restored": False,
        "execution_authority": False,
    }
    sys.stdout.write(json.dumps(reply, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    try:
        _main()
    except Exception as error:
        failure = {
            "schema": "native-terminal-owned-frozen-error/v1",
            "phase": _PHASE,
            "error_class": type(error).__name__,
        }
        if (
            isinstance(error, KeyError)
            and error.args
            and type(error.args[0]) is str
            and error.args[0].isidentifier()
        ):
            failure["missing_field"] = error.args[0]
        sys.stderr.write(json.dumps(failure, sort_keys=True, separators=(",", ":")))
        raise SystemExit(2) from None
