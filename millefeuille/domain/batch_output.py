"""Descriptor-anchored, exclusive preparation output; existing authority only."""

import os
from pathlib import Path
import stat

from millefeuille.domain import standalone_writeback as n


def identity(info):
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def directory_identity(info):
    return (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode)


class Output:
    def __init__(self, path, authority_ref):
        self.path = Path(path)
        self.authority_ref = authority_ref
        self.fd = None
        self.files = {}
        self.directory = None

    def __enter__(self):
        from millefeuille.domain.batch_policy import checked

        n.require(
            self.path.is_absolute()
            and n.safe_path(self.path) == self.path
            and self.path.resolve() == self.path
        )
        checked(self.authority_ref)
        existing = self.path.exists()
        if not existing:
            self.path.mkdir(mode=0o700)
        try:
            before = self.path.lstat()
            self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            after = os.fstat(self.fd)
            n.require(identity(before) == identity(after))
            n.require(
                stat.S_ISDIR(after.st_mode)
                and stat.S_IMODE(after.st_mode) == 0o700
                and after.st_uid == os.getuid()
            )
            self.directory = directory_identity(after)
            names = set(os.listdir(self.fd))
            if existing:
                n.require(names == {"RUN-AUTHORITY.json"})
                n.require(
                    Path(self.authority_ref["path"]) == self.path / "RUN-AUTHORITY.json"
                )
                raw, stamp = self.read_file("RUN-AUTHORITY.json")
                n.require(n.sha(raw) == self.authority_ref["sha256"])
                self.files["RUN-AUTHORITY.json"] = (stamp, n.sha(raw))
            else:
                n.require(not names)
            self.verify()
            return self
        except BaseException:
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            raise

    def read_file(self, name):
        n.require(Path(name).name == name and name not in {".", ".."})
        before = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            n.require(identity(info) == identity(before))
            n.require(
                stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
            )
            n.require(
                info.st_uid == os.getuid()
                and info.st_nlink == 1
                and info.st_size <= n.CAP
            )
            raw = stream.read(n.CAP + 1)
            n.require(
                len(raw) == info.st_size
                and identity(os.fstat(stream.fileno())) == identity(info)
            )
        n.require(
            identity(os.stat(name, dir_fd=self.fd, follow_symlinks=False))
            == identity(info)
        )
        return raw, identity(info)

    def verify(self):
        n.require(
            n.safe_path(self.path) == self.path and self.path.resolve() == self.path
        )
        n.require(
            directory_identity(self.path.lstat())
            == self.directory
            == directory_identity(os.fstat(self.fd))
        )
        n.require(set(os.listdir(self.fd)) == set(self.files))
        for name, (stamp, digest) in self.files.items():
            raw, actual = self.read_file(name)
            n.require(actual == stamp and n.sha(raw) == digest)
        n.require(directory_identity(self.path.lstat()) == self.directory)

    def save(self, name, value):
        n.require(
            Path(name).name == name and name not in {".", "..", "RUN-AUTHORITY.json"}
        )
        self.verify()
        raw = n.canonical(value)
        n.require(len(raw) <= n.CAP)
        fd = os.open(
            name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=self.fd,
        )
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            stamp = identity(os.fstat(stream.fileno()))
        os.fsync(self.fd)
        self.files[name] = (stamp, n.sha(raw))
        self.verify()
        # Revalidate path-based native reference against descriptor-backed bytes.
        from millefeuille.domain.batch_policy import state_ref

        ref = state_ref(self.path / name)
        n.require(ref == {"path": str(self.path / name), "sha256": n.sha(raw)})
        self.verify()
        return ref

    def __exit__(self, kind, value, traceback):
        try:
            if kind is None:
                self.verify()
        finally:
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
        return False
