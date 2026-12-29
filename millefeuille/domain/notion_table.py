"""Review bindings and native Notion markup for flat, single-line PDF tables."""

import csv
import hashlib
import html
import io
from itertools import islice
import json
import re
import unicodedata
import xml.etree.ElementTree as ET

WIDTH = 118
MAX_BYTES = 500000
FLAGS = {"header-row": "true", "header-column": "true"}
BACKSLASH = chr(92)
ESCAPE = BACKSLASH + "*_~[]{}$" + chr(96)
DECODE = ESCAPE + "|!#<>-+.,():=\"'&"


def check(condition, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "duplicate JSON key")
    return result


def decode(data: bytes) -> dict:
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique)


def text_ok(value, label):
    check(type(value) is str, label + " must be text, including numbers and blanks")
    check(value == value.strip(), label + " contains outer whitespace")
    check(len(value.encode("utf-16-le")) <= 4000, label + " exceeds 2,000 units")
    check(
        all(
            unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Zl", "Zp")
            and (ord(c) & 0xFFFF) not in (0xFFFE, 0xFFFF)
            for c in value
        ),
        label + " has a control, invisible format or line break",
    )
    check(
        not re.search(
            r"<\s*[/!?a-zA-Z][^>]*>|(?:https?://|javascript:|data:|mailto:|file://)",
            value,
            re.I,
        ),
        label + " includes markup or an active URI",
    )


def number(value):
    return type(value) is int and 1 <= value <= 1_000_000


def distinct(values):
    return all(values) and len(
        {unicodedata.normalize("NFC", s) for s in values}
    ) == len(values)


def validate(doc: dict) -> list[tuple[int, int, str]]:
    """Validate exact strings and associate each row with its PDF source."""
    check(
        type(doc) is dict
        and set(doc) == {"table_id", "source_sha256", "page_count", "parts", "grid"},
        "unexpected table fields",
    )
    text_ok(doc["table_id"], "table label")
    check(
        doc["table_id"] and doc["table_id"][0].isalnum() and "|" not in doc["table_id"],
        "use a plain table name beginning with a letter or digit",
    )
    check(
        type(doc["source_sha256"]) is str
        and re.fullmatch("[0-9a-f]{64}", doc["source_sha256"]),
        "expected a lowercase PDF SHA-256",
    )
    grid, parts = doc["grid"], doc["parts"]
    check(
        type(grid) is list and 2 <= len(grid) <= 100,
        "expected 2 to 100 rows including headers",
    )
    check(
        type(grid[0]) is list and 2 <= len(grid[0]) <= 100, "expected 2 to 100 columns"
    )
    for i, row in enumerate(grid):
        check(
            type(row) is list and len(row) == len(grid[0]),
            f"wrong width at row {i + 1}",
        )
        for j, value in enumerate(row):
            text_ok(value, f"row {i + 1} column {j + 1}")
    check(distinct(grid[0]), "header labels must be unique and nonempty")
    keys = [r[0] for r in grid[1:]]
    check(distinct(keys), "row keys must be unique and nonempty")
    check(
        number(doc["page_count"])
        and type(parts) is list
        and 1 <= len(parts) <= len(keys),
        "missing or invalid page information",
    )
    origins = []
    for part in parts:
        check(
            type(part) is dict and set(part) == {"page", "first_row", "keys"},
            "bad page declaration",
        )
        page, first, names = part["page"], part["first_row"], part["keys"]
        check(
            number(page) and page <= doc["page_count"] and number(first),
            "invalid PDF page or row",
        )
        check(
            not origins or page == origins[-1][0] + 1, "expected consecutive PDF pages"
        )
        check(
            type(names) is list
            and names
            and names == keys[len(origins) : len(origins) + len(names)],
            f"wrong row association on PDF page {page}",
        )
        origins.extend((page, first + r, key) for r, key in enumerate(names))
    check(len(origins) == len(keys), "source pages do not cover every data row")
    return origins


def encode(value):
    # HTML protects the XML table structure. Backslashes quote inline formatting.
    return html.escape("".join(BACKSLASH + c if c in ESCAPE else c for c in value))


def unquote(value):
    result = []
    it = iter(value)
    for c in it:
        if c == BACKSLASH:
            c = next(it, None)
            check(c is not None and c in DECODE, "unrecognized escape")
        elif c in ESCAPE:
            raise ValueError("unexpected inline formatting")
        result.append(c)
    return "".join(result)


def labels(doc):
    lines = [doc["table_id"] + " | Source pages"]
    begin = 1
    for i, part in enumerate(doc["parts"]):
        p, names = part["page"], part["keys"]
        end = begin + len(names) - 1
        prefix = "Start" if i == 0 else f"Continued from p{p - 1}"
        lines.append(
            f"{prefix} | p{p}/{doc['page_count']} | rows {begin:02d}-{end:02d} | "
            + names[0]
            + " to "
            + names[-1]
        )
        begin = end + 1
    check(
        len("\n".join(lines).encode("utf-16-le")) <= 4000,
        "source legend exceeds 2,000 units",
    )
    return lines


def markup(doc: dict) -> bytes:
    """Serialize one reviewed grid for the Notion Markdown connector."""
    validate(doc)
    grid = doc["grid"]
    legend = (BACKSLASH + "\n").join(map(encode, labels(doc)))
    lines = [
        legend,
        "",
        '<table header-row="true" header-column="true">',
        "<colgroup>" + f'<col width="{WIDTH}" />' * len(grid[0]) + "</colgroup>",
    ]
    for i, row in enumerate(grid):
        cells = []
        for j, v in enumerate(row):
            tag = "th" if i == 0 or j == 0 else "td"
            cells.append("<" + tag + ">" + encode(v) + "</" + tag + ">")
        lines.append("<tr>" + "".join(cells) + "</tr>")
    data = "\n".join(lines + ["</table>"]).encode("utf-8")
    check(len(data) <= MAX_BYTES, "markup exceeds local 500,000 byte limit")
    return data


def from_csv(
    raw: bytes, table_id: str, source_hash: str, pages: int, segments: list[str]
) -> dict:
    """Keep the CSV cell strings intact, including empty fields and literal zeros."""
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    rows = list(islice(reader, 101))
    check(2 <= len(rows) <= 100 and all(rows), "empty CSV row or wrong row count")
    offset, parts = 1, []
    for segment in segments:
        check(
            re.fullmatch("[1-9][0-9]{0,6}:[1-9][0-9]{0,6}:[1-9][0-9]?", segment),
            "expected PAGE:FIRST_ROW:COUNT",
        )
        page, first, count = map(int, segment.split(":"))
        keys = [r[0] for r in rows[offset : offset + count]]
        check(len(keys) == count, "page contains fewer rows than declared")
        parts.append({"page": page, "first_row": first, "keys": keys})
        offset += count
    doc = {
        "table_id": table_id,
        "source_sha256": source_hash,
        "page_count": pages,
        "parts": parts,
        "grid": rows,
    }
    validate(doc)
    return doc


def no_text(node):
    return not node.text or not node.text.strip(" \n\t")


def parse_readback(doc: dict, raw: bytes) -> list[list[str]]:
    """Parse a saved connector section and check the entire legend and table."""
    validate(doc)
    check(len(raw) <= 2_000_000, "readback size limit exceeded")
    s = raw.decode("utf-8")
    check(
        "<!" not in s and "<?" not in s and "\r" not in s, "unsupported XML or newline"
    )
    legend, sep, table = s.partition("\n\n")
    check(
        sep and table.startswith("<table "), "expected the source legend and one table"
    )
    check(
        not re.search(r"<[a-z]+[^<>]*\sxmlns(?=[:=\s])", table), "unexpected namespace"
    )
    lines = legend.split("<br />")
    check(all("<" not in x and ">" not in x for x in lines), "unexpected legend markup")
    try:
        actual = [unquote(ET.fromstring("<s>" + x + "</s>").text or "") for x in lines]
        root = ET.fromstring(table)
    except ET.ParseError:
        raise ValueError("invalid table or source legend") from None
    check(actual == labels(doc), "source legend changed")
    grid = doc["grid"]
    width = len(grid[0])
    check(
        root.tag == "table" and root.attrib == FLAGS,
        "header flags or table attributes changed",
    )
    check(
        all(not n.tail or not n.tail.strip(" \n\t") for n in root.iter()),
        "unexpected text",
    )
    check(
        no_text(root) and [n.tag for n in root] == ["colgroup"] + ["tr"] * len(grid),
        "row count or table structure changed",
    )
    columns = root[0]
    check(
        not columns.attrib
        and no_text(columns)
        and len(columns) == width
        and all(
            col.tag == "col"
            and col.attrib == {"width": str(WIDTH)}
            and not len(col)
            and not col.text
            for col in columns
        ),
        "column definitions changed",
    )
    result = []
    for i, row in enumerate(root[1:]):
        check(
            not row.attrib and no_text(row) and len(row) == width,
            f"row {i + 1} structure changed",
        )
        actual = []
        for j, cell in enumerate(row):
            check(
                cell.tag == "td" and not cell.attrib and not len(cell),
                "unexpected formatting or merge",
            )
            value = cell.text or ""
            if len(value) > 2 and value.startswith("\n") and value.endswith("\n"):
                value = value[1:-1]
            value = unquote(value)
            check(grid[i][j] == value, f"cell changed at row {i + 1}, column {j + 1}")
            actual.append(value)
        result.append(actual)
    return result


def identity(doc, grid):
    origins = validate(doc)
    records = [
        [page, local, i, key, col, grid[0][col], grid[i][col]]
        for i, (page, local, key) in enumerate(origins, 1)
        for col in range(1, len(grid[0]))
    ]
    return digest(
        json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    )


def receipt(doc: dict) -> dict:
    """Bind the full reviewed input, ordered measurement identities and output."""
    body = markup(doc)
    grid = doc["grid"]
    values = [v for r in grid[1:] for v in r[1:]]
    return {
        "source_sha256": doc["source_sha256"],
        "table_sha256": digest(
            json.dumps(
                doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode()
        ),
        "request_sha256": digest(body),
        "request_bytes": len(body),
        "identity_sha256": identity(doc, grid),
        "rows": len(grid),
        "columns": len(grid[0]),
        "cells": len(grid) * len(grid[0]),
        "measurements": len(values),
        "source_pages": [p["page"] for p in doc["parts"]],
        "blanks": values.count(""),
        "zeros": values.count("0"),
        "decimal_zeros": values.count("0.00"),
    }


def verify(doc: dict, first: bytes, second: bytes) -> dict:
    """Check two complete saved sections using the reviewed table as reference."""
    report = receipt(doc)
    check(first == second, "the two page reads differ")
    grid = parse_readback(doc, first)
    check(
        identity(doc, grid) == report["identity_sha256"],
        "ordered value identities changed",
    )
    return {**report, "readback_sha256": digest(first), "reads": 2}
