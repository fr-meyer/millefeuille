"""Bounded custody for explicitly owner-declared roots and stores only."""

import os
import stat

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.postrun_reuse import read_role as checked


def stable_hash(path):
    path = n.safe_path(path)
    noatime = getattr(os, "O_NOATIME", 0)
    n.require(type(noatime) is int and noatime > 0)
    before_atime = path.lstat().st_atime_ns
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | noatime)
    try:
        before = os.fstat(fd)
        n.require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
        n.require(before.st_uid == os.getuid() and before.st_size <= 64 * 1024**2)
        from millefeuille.domain.evidence_reads import sha256

        with os.fdopen(fd, "rb", closefd=False) as stream:
            digest = sha256(stream, before)
        after = os.fstat(fd)
        current = path.lstat()

        def identity(value):
            return (
                value.st_dev,
                value.st_ino,
                value.st_size,
                value.st_mtime_ns,
                value.st_ctime_ns,
                value.st_nlink,
                value.st_atime_ns,
            )

        n.require(identity(before) == identity(after) == identity(current))
        n.require(before_atime == before.st_atime_ns)
        return digest
    finally:
        os.close(fd)


def snapshot(root):
    root = n.safe_path(root)
    n.require(root.is_dir() and len(root.parts) >= 5)

    def members():
        names = set()
        for path in root.rglob("*"):
            n.safe_path(path)
            n.require(not path.is_symlink())
            if path.is_file():
                names.add(path.relative_to(root).as_posix())
        n.require(len(names) <= 10000)
        return names

    before = members()
    result = {name: stable_hash(root / name) for name in sorted(before)}
    n.require(before == members())
    return result


def validate(permit):
    """PENDING is a queue observation, never prior-effect settlement."""
    inventory = checked(permit["inventory"])
    n.require(inventory["library_id"] == permit["library_id"])
    roots, stores = inventory["roots"], inventory["stores"]
    n.require(type(roots) is dict and 1 <= len(roots) <= 128)
    n.require(type(stores) is dict and 1 <= len(stores) <= 128)
    n.require(permit["output_dir"] in roots and permit["taxonomy_store"] in stores)
    retained = set()
    prefix = "user-" + permit["library_id"] + "-"
    for name, reference in roots.items():
        root = n.safe_path(name)
        actual = snapshot(root)
        n.require(actual == checked(reference))
        for path in root.iterdir():
            if path.is_dir() and path.name.startswith(prefix):
                retained.add(path.name[len(prefix) :])
            elif (
                path.name.startswith(("HELD-", "FINAL-HELD-", "UNRESOLVED-"))
                and path.suffix == ".json"
            ):
                value = n.load(path)
                retained.add(value["item_key"])
    for name, reference in stores.items():
        store = n.safe_path(name)
        ownership = store / "paper-lifecycle-ownership"
        actual = snapshot(ownership) if ownership.exists() else {}
        n.require(actual == checked(reference))
        for item in ownership.glob(permit["library_id"] + "-*.json"):
            entry = n.load(item)
            n.require(entry["library_id"] == permit["library_id"])
            retained.add(entry["item_key"])
            n.require(entry["output_dir"] in roots)
            successors = item.parent / (item.stem + ".successors")
            for path in successors.glob("*.json"):
                successor = n.load(path)["successor"]
                n.require(successor["library_id"] == permit["library_id"])
                retained.add(successor["item_key"])
                n.require(successor["output_dir"] in roots)
    n.require(not retained.intersection(row["item_key"] for row in permit["selected"]))
    return tuple(roots)
