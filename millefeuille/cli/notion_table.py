"""Prepare, render or check a reviewed table offline. No credentials required."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

from millefeuille.domain import notion_table as table
from millefeuille.domain.notion_table import check


def read(path: Path, limit: int = 2_000_000) -> bytes:
    check(stat.S_ISREG(path.lstat().st_mode), "expected a regular file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    check(len(data) <= limit, "input size limit exceeded")
    return data


def pdf_digest(path: Path) -> str:
    check(stat.S_ISREG(path.lstat().st_mode), "expected a regular PDF file")
    result = hashlib.sha256()
    with path.open("rb") as stream:
        check(stream.read(5) == b"%PDF-", "invalid PDF signature")
        stream.seek(0)
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def write_new(path: Path, data: bytes) -> None:
    """Publish complete bytes without replacing a previous file."""
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            stream.seek(0)
            check(stream.read() == data, "temporary readback failed")
        os.link(temp, path)
    finally:
        if temp is not None:
            temp.unlink()


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="millefeuille notion-table", description=__doc__, allow_abbrev=False
    )
    subs = cli.add_subparsers(dest="action", required=True)
    prepare = subs.add_parser(
        "prepare", help="create a reviewable JSON table from a CSV"
    )
    prepare.add_argument("csv", type=Path)
    prepare.add_argument("--name", required=True)
    prepare.add_argument("--pages", required=True, type=int)
    prepare.add_argument(
        "--part",
        required=True,
        action="append",
        metavar="PAGE:FIRST_ROW:COUNT",
        help="repeat per page, counting PDF pages from 1 and physical rows from 0",
    )
    render = subs.add_parser(
        "render", help="render one reviewed JSON table as Notion markup"
    )
    verify_cmd = subs.add_parser(
        "verify", help="check the exact request and two saved page reads"
    )
    for sub in (render, verify_cmd):
        sub.add_argument("table", type=Path)
    verify_cmd.add_argument("request", type=Path)
    verify_cmd.add_argument("first", type=Path)
    verify_cmd.add_argument("second", type=Path)
    verify_cmd.add_argument(
        "--receipt", type=Path, help="require a matching saved render receipt"
    )
    for sub in (prepare, render, verify_cmd):
        sub.allow_abbrev = False
        sub.add_argument("--pdf", required=True, type=Path)
    for sub in (prepare, render):
        sub.add_argument("--out", required=True, type=Path, help="new output file")
    return cli


def run(args: argparse.Namespace) -> dict:
    source = pdf_digest(args.pdf)
    if args.action == "prepare":
        doc = table.from_csv(read(args.csv), args.name, source, args.pages, args.part)
        output = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode()
    else:
        doc = table.decode(read(args.table))
        output = table.markup(doc)
        check(doc["source_sha256"] == source, "PDF differs from the reviewed source")
    if args.action == "verify":
        check(read(args.request) == output, "request differs from the reviewed table")
        check(not args.first.samefile(args.second), "supply two separate page reads")
        if args.receipt:
            check(
                json.dumps(table.decode(read(args.receipt)), sort_keys=True)
                == json.dumps(table.receipt(doc), sort_keys=True),
                "render receipt changed",
            )
        return table.verify(doc, read(args.first), read(args.second))
    report = table.receipt(doc)
    write_new(args.out, output)
    return report


def main(argv: list[str]) -> int:
    args = parser().parse_args(argv)
    try:
        result = run(args)
    except FileExistsError:
        print("Output already exists. Choose a new name.", file=sys.stderr)
        return 2
    except (OSError, RecursionError, NotImplementedError):
        print(
            "Check input files and output filesystem. Inspect before retrying.",
            file=sys.stderr,
        )
        return 2
    except (ValueError, csv.Error) as error:
        print(f"Table check failed. {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0
