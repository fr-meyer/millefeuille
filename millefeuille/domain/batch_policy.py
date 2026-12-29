"""Prospective ordinary native batches; historical effect epochs stay read-only.

Refactors the native batch manifest/approval/reconciliation contracts onto the
ordinary process path. No private publication continuation or qualification.
"""

from pathlib import Path
import re
import time

from millefeuille.domain import standalone_writeback as n

SCHEMA = "millefeuille-ordinary-batch-effect-policy/v2"
STAGE = "millefeuille-ordinary-batch-stage-policy/v2"


def keys(value):
    n.require(type(value) is list and bool(value))
    n.require(all(type(k) is str and re.fullmatch(r"[A-Z0-9]{8}", k) for k in value))
    n.require(len(set(value)) == len(value))
    return value


def state_ref(path):
    from millefeuille.domain.postrun_reuse import _ref

    return _ref(path)


def checked(ref):
    from millefeuille.domain.postrun_reuse import read_role

    n.require(type(ref) is dict and set(ref) == {"path", "sha256"})
    return read_role(ref)


def checked_source(ref):
    from millefeuille.domain.postrun_reuse import _read_raw

    n.require(type(ref) is dict and set(ref) == {"path", "sha256"})
    raw = _read_raw(ref["path"], source_receipt=True)
    n.require(n.sha(raw) == ref["sha256"])
    return n.parse(raw)


def load_manifest(path):
    value = n.load(n.safe_path(path))
    n.require(value["schema"] == "millefeuille-batch-manifest/v1")
    keys(value["keys"])
    n.require(
        type(value["batch_size"]) is int and value["batch_size"] == len(value["keys"])
    )
    n.require(type(value["concurrency"]) is int and value["concurrency"] == 1)
    n.require(value["automatic_retry"] is False)
    n.require(value["execution_profile"] == "native-sdk-bridge/v1")
    n.require(
        type(value["library_id"]) is str
        and re.fullmatch(r"[1-9][0-9]{0,14}", value["library_id"])
    )
    for field in ("output_dir", "authority", "effect_policy", "stage_policy"):
        n.require(Path(value[field]).is_absolute())
        n.require(str(n.safe_path(value[field])) == value[field])
    return value


def validate_source(source, accepted):
    receipt = checked_source(accepted)
    manifest = checked_source(source)
    n.require(receipt["schema"] == "millefeuille-publication-source-acceptance/v1")
    n.require(receipt["status"] == "ACCEPT_SOURCE" and receipt["sourceOnly"] is True)
    n.require(receipt["writerReleased"] is True)
    n.require(receipt["repository"] == "https://github.com/fr-meyer/millefeuille.git")
    n.require(receipt["full_source_manifest_sha256"] == source["sha256"])
    root = Path(__file__).resolve().parents[2]
    expected = {name for name in manifest if name.startswith("millefeuille/")}
    n.require(expected and package_members(root) == expected)
    for name in sorted(expected):
        n.require(source_hash(root, name) == manifest[name])
    n.require(package_members(root) == expected)
    return receipt


def validate(value):
    """Read-only admission. Does not mint owner or runtime acceptance."""
    authority_ref = state_ref(value["authority"])
    authority = checked(authority_ref)
    doc = n.load(value["effect_policy"])
    # Old budget/qualification graphs are observations, not ordinary admission.
    n.require(doc["schema"] == SCHEMA)
    spec = doc["spec"]
    owner = checked(spec["programme_owner"])
    n.require(authority["schema"] == "millefeuille-ordinary-batch-authority/v2")
    n.require(authority["approved"] is True and owner["approved"] is True)
    n.require(authority["owner"] == owner["owner"] and bool(authority["owner"]))
    n.require(authority["recurring"] is False and owner["automatic_retry"] is False)
    n.require(owner["max_revision_rounds"] == 1)
    n.require(authority["keys"] == owner["keys"] == spec["keys"] == value["keys"])
    n.require(authority["max_items"] == value["batch_size"] == spec["max_papers"])
    n.require(authority["output_dir"] == spec["root"] == value["output_dir"])
    n.require(authority["library_id"] == value["library_id"])
    n.require(owner["run_authority"] == spec["run_authority"] == authority_ref)
    n.require(spec["concurrency"] == 1 and spec["max_revision_rounds"] == 1)
    n.require(spec["automatic_retry"] is False and spec["cleanup"] is False)
    n.require(spec["retain_all_recovery_pdfs"] is True)
    n.require(spec["maximum_effects_per_paper"] == {"note": 1, "tags": 1})
    n.require(spec["execution_profile"] == value["execution_profile"])
    n.require(
        authority["allowed_effects"]
        == ["ocr", "science", "classification", "review", "note", "taxonomy-tag"]
    )
    import math

    n.require(
        type(authority["expires_unix"]) in (int, float)
        and math.isfinite(authority["expires_unix"])
        and time.time() < authority["expires_unix"]
    )
    root, store = (
        n.safe_path(value["output_dir"]),
        n.safe_path(authority["taxonomy_store"]),
    )
    n.require(
        root != store
        and not root.is_relative_to(store)
        and not store.is_relative_to(root)
    )
    n.require(
        not any((p / "RUN-AUTHORITY.json").exists() for p in (root, *root.parents))
    )
    validate_source(spec["source_manifest"], spec["source_acceptance"])
    approval = checked(doc["owner_approval"])
    n.require(
        approval["approved"] is True
        and approval["derived_from"] == spec["programme_owner"]
    )
    n.require(approval["scope_sha256"] == n.digest(spec))
    stage = checked(spec["stage_policy_authority"])
    n.require(spec["stage_policy_authority"] == state_ref(value["stage_policy"]))
    n.require(stage["schema"] == STAGE and stage["approved"] is True)
    n.require(stage["derivation_only"] is True and approval["derivation_only"] is True)
    n.require(
        stage["run_authority"] == authority_ref
        and stage["owner_approval"] == spec["programme_owner"]
    )
    n.require(
        stage["keys"] == value["keys"]
        and stage["source_manifest"] == spec["source_manifest"]
    )
    n.require(stage["revision_policy"] == {"max_revision_rounds": 1})
    inventory = checked(spec["reconciliation"])
    n.require(inventory["schema"] == "millefeuille-batch-inventory/v1")
    n.require(
        inventory["library_id"] == value["library_id"]
        and inventory["owner_approval"] == spec["programme_owner"]
    )
    n.require(bool(inventory["evidence"]))
    for ref in inventory["evidence"]:
        checked(ref)
    validate_genuine_owner(owner, value, authority, spec["source_manifest"], inventory)
    # Follow authoritative original/successor registers in the declared store.
    # Every historical root needs owner-declared snapshot custody before consume.
    ownership = store / "paper-lifecycle-ownership"
    records = list(ownership.glob(value["library_id"] + "-*.json"))
    n.require(len(records) <= 10000)
    for record in records:
        entries = [n.load(record)]
        successors = record.parent / (record.stem + ".successors")
        if successors.exists():
            entries += [n.load(p)["successor"] for p in successors.glob("*.json")]
        for entry in entries:
            n.require(entry["library_id"] == value["library_id"])
            historical = entry["output_dir"]
            if historical == value["output_dir"]:
                n.require(entry["authority_sha256"] == authority_ref["sha256"])
            else:
                n.require(historical in inventory["roots"])
    derived, retained_paths = historical_inventory(inventory, value["library_id"])
    completed = derived["completed"]
    held = derived["held"] | derived["unknown"]
    n.require(not completed.intersection(value["keys"]))
    if held.intersection(value["keys"]) or "recovery_authority" in spec:
        from millefeuille.domain.batch_retry import active

        grant = active(value)
        n.require(spec.get("recovery_authority") == grant[0])
        for key in held.intersection(value["keys"]):
            prior = checked(checked(grant[0])["predecessors"][key]["authority"])
            allowed = str(
                n.safe_path(prior["output_dir"])
                / ("user-" + value["library_id"] + "-" + key)
            )
            n.require(retained_paths.get(key, set()) == {allowed})
    inputs = authority["tag_inputs"]
    n.require(set(inputs) == {"historical", "lineage"} and inputs["lineage"] == [])
    for path in inputs["historical"]:
        n.require(n.sha(n.read_bytes(path)) == authority["input_sha256"][path])
    n.require(type(authority["tag"]) is str and 0 < len(authority["tag"]) <= 128)
    n.require(not any(ord(c) < 32 for c in authority["tag"]))
    # Optional exact attachment/version/PDF identity bindings pass to process.
    selections = authority.get("selections", {})
    n.require(not selections or set(selections) == set(value["keys"]))
    return doc, spec, authority


def package_members(root):
    import os
    import stat

    members = set()
    for path in (root / "millefeuille").rglob("*"):
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        info = path.lstat()
        n.require(not stat.S_ISLNK(info.st_mode))
        if stat.S_ISREG(info.st_mode):
            n.require(info.st_nlink == 1 and info.st_uid == os.getuid())
            members.add(path.relative_to(root).as_posix())
    return members


def source_hash(root, name):
    """Stable no-follow directory-FD walk; no path.read_bytes TOCTOU."""
    import hashlib
    import os
    import stat

    relative = Path(name)
    n.require(not relative.is_absolute() and ".." not in relative.parts)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in relative.parts[:-1]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = child
        datafd = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd)
        try:
            before = os.fstat(datafd)
            n.require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
            n.require(before.st_uid == os.getuid() and before.st_size <= 64 * 1024**2)
            sha = hashlib.sha256()
            while chunk := os.read(datafd, 65536):
                sha.update(chunk)
            after = os.fstat(datafd)
            current = os.stat(relative.name, dir_fd=fd, follow_symlinks=False)

            def identity(s):
                return (
                    s.st_dev,
                    s.st_ino,
                    s.st_size,
                    s.st_mtime_ns,
                    s.st_ctime_ns,
                    s.st_nlink,
                )

            n.require(identity(before) == identity(after) == identity(current))
            return sha.hexdigest()
        finally:
            os.close(datafd)
    finally:
        os.close(fd)


def expected_owner_scope(manifest, authority, source_ref, inventory):
    return {
        "library_id": manifest["library_id"],
        "keys": manifest["keys"],
        "run_authority": state_ref(manifest["authority"]),
        "source_manifest": source_ref,
        "taxonomy_store": authority["taxonomy_store"],
        "output_dir": manifest["output_dir"],
        "allowed_effects": authority["allowed_effects"],
        "execution_profile": manifest["execution_profile"],
        "expires_unix": authority["expires_unix"],
        "max_revision_rounds": 1,
        "automatic_retry": False,
        "inventory_roots": sorted(inventory["roots"]),
    }


def validate_genuine_owner(owner, manifest, authority, source_ref, inventory):
    """Existing genuine owner record, not compiler-created scope booleans."""
    genuine = checked(owner["derived_from"])
    n.require(genuine["kind"] == "GENUINE_OWNER_SCOPE_RECORD_NOT_EXECUTABLE_GRANT")
    n.require(genuine["approved"] is True)
    n.require(genuine["owner"] == genuine["verifiedRequester"] == owner["owner"])
    n.require(bool(genuine["in_reply_to_message_id"]) and bool(genuine["reply"]))
    n.require(
        genuine["scope"]
        == expected_owner_scope(manifest, authority, source_ref, inventory)
    )
    n.require(genuine["manifest"]["path"] == owner["manifest"]["path"])
    n.require(checked(genuine["manifest"]) == manifest)
    n.require(owner["manifest"] == genuine["manifest"])
    return genuine


def historical_inventory(inventory, library_id):
    """Conservative union from only genuinely declared, snapshot-bound roots."""
    from millefeuille.domain.batch_retry import PUBLICATION, snapshot

    roots = inventory["roots"]
    n.require(type(roots) is dict and 0 <= len(roots) <= 128)
    result = {
        name: set(inventory[name + "_keys"])
        for name in ("completed", "held", "unknown")
    }
    paths = {}
    prefix = "user-" + library_id + "-"
    for name, custody in roots.items():
        root = n.safe_path(name)
        n.require(root.is_dir() and len(root.parts) >= 5)
        n.require(snapshot(root) == checked(custody))
        for paper in root.iterdir():
            if not paper.is_dir() or not paper.name.startswith(prefix):
                continue
            key = paper.name[len(prefix) :]
            keys([key])
            paths.setdefault(key, set()).add(str(paper))
            descendants = list(paper.rglob("*"))
            if any(p.name in PUBLICATION for p in descendants):
                result["completed"].add(key)
            else:
                result["held"].add(key)
            if any(
                p.name.endswith("request.json")
                or p.name in {"intent.json", "mutation-started.json"}
                for p in descendants
            ):
                result["unknown"].add(key)
        for marker in root.glob("UNRESOLVED-*.json"):
            key = marker.stem.removeprefix("UNRESOLVED-")
            keys([key])
            result["held"].add(key)
    return result, paths
