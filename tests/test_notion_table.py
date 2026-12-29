"""Independent round trips and rejection cases for the offline table route."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from millefeuille.cli.dispatch import entrypoint
from millefeuille.domain import notion_table as table

PDF = b"%PDF-1.7\nlocal source binding only"
CSV = (
    'Region,Time,Value,Note\r\n"Busan, KR",0,,"A|B"\r\n경기,0.00,7.50,a_b & c\r\n'
).encode()
PARTS = ["2:1:1", "3:4:1"]
# The connector returns header flags on the table and td for every cell.
READ = (
    r"Series \| Source pages<br />"
    r"Start \| p2/5 \| rows 01-01 \| Busan, KR to Busan, KR<br />"
    r"""Continued from p2 \| p3/5 \| rows 02-02 \| 경기 to 경기

<table header-row="true" header-column="true">
<colgroup>
<col width="118" /><col width="118" /><col width="118" /><col width="118" />
</colgroup>
<tr><td>Region</td><td>Time</td><td>Value</td><td>Note</td></tr>
<tr><td>Busan, KR</td><td>
0
</td><td></td><td>A\|B</td></tr>
<tr><td>경기</td><td>0.00</td><td>7.50</td><td>a\_b &amp; c</td></tr>
</table>"""
).encode()


class TableTests(unittest.TestCase):
    def setUp(self):
        self.doc = table.from_csv(CSV, "Series", table.digest(PDF), 5, PARTS)

    def test_values_and_physical_origins(self):
        self.assertEqual(
            table.validate(self.doc), [(2, 1, "Busan, KR"), (3, 4, "경기")]
        )
        body = table.markup(self.doc)
        self.assertIn(b"<th>Busan, KR</th><td>0</td><td></td><td>A|B</td>", body)
        self.assertIn(rb"<td>0.00</td><td>7.50</td><td>a\_b &amp; c</td>", body)
        result = table.verify(self.doc, READ, READ)
        self.assertEqual(result["request_sha256"], table.digest(body))
        for key in ("zeros", "blanks", "decimal_zeros"):
            self.assertEqual(result[key], 1)
        self.assertEqual(result["measurements"], 6)
        self.doc["parts"][1]["first_row"] = 6
        changed = table.receipt(self.doc)
        self.assertNotEqual(result["identity_sha256"], changed["identity_sha256"])

    def test_corrupt_or_incomplete_input(self):
        for parts in [["2:1:1"], ["1:1:2", "2:1:1"], ["1:1:1", "4:1:1"], ["6:1:2"]]:
            with self.subTest(parts=parts), self.assertRaises(ValueError):
                table.from_csv(CSV, "Series", table.digest(PDF), 5, parts)
        with self.assertRaises(ValueError):
            table.decode(b'{"grid": [], "grid": []}')
        for value in (
            0,
            True,
            None,
            " leading",
            "<page>",
            "\u200b",
            "a\nb",
            "a" * 2001,
        ):
            doc = deepcopy(self.doc)
            doc["grid"][1][1] = value
            with self.subTest(value=repr(value)[:10]), self.assertRaises(ValueError):
                table.markup(doc)
        for row in (["A", "B"], ["A", "B", "C", ""], ["A", "B", "é", "e\u0301"]):
            doc = deepcopy(self.doc)
            doc["grid"][0] = row
            with self.subTest(row=row), self.assertRaises(ValueError):
                table.markup(doc)
        self.doc["parts"][0]["keys"] = ["Other"]
        with self.assertRaises(ValueError):
            table.markup(self.doc)

    def test_corrupt_reads_even_when_they_match(self):
        for old, new in [
            ("p2/5", "p1/5"),
            ("Time", "Date"),
            ("0.00", "0"),
            ("7.50", "7.5"),
            ("<td></td>", "<td>0</td>"),
            ("<tr>", '<tr colspan="2">'),
            ("<td>", '<td xmlns:x="urn:foo">'),
            ("118", "119"),
            ("true", "false"),
            ("<table ", "<!DOCTYPE table><table "),
            ("</table>", "</table><table />"),
        ]:
            bad = READ.replace(old.encode(), new.encode())
            with self.subTest(old=old), self.assertRaises(ValueError):
                table.verify(self.doc, bad, bad)
        with self.assertRaises(ValueError):
            table.verify(self.doc, READ, READ + b"\n")


class CommandTests(unittest.TestCase):
    def command(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        argv = ["millefeuille", "notion-table", *map(str, args)]
        with (
            patch.object(sys, "argv", argv),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            self.assertEqual(entrypoint(), code, err.getvalue())
        if code:
            self.assertEqual(out.getvalue(), "")
            self.assertTrue(err.getvalue())
            return None
        return json.loads(out.getvalue())

    def test_prepare_render_verify(self):
        with tempfile.TemporaryDirectory() as directory:
            pdf, csv, doc, request, receipt, first, second = [
                Path(directory) / name
                for name in ("pdf", "csv", "doc", "body", "log", "a", "b")
            ]
            pdf.write_bytes(PDF)
            csv.write_bytes(CSV)
            first.write_bytes(READ)
            second.write_bytes(READ)
            prepared = self.command(
                "prepare",
                csv,
                "--pdf",
                pdf,
                "--name",
                "Series",
                "--pages",
                5,
                "--part",
                PARTS[0],
                "--part",
                PARTS[1],
                "--out",
                doc,
            )
            render = ("render", doc, "--pdf", pdf, "--out", request)
            rendered = self.command(*render)
            self.assertEqual(prepared, rendered)
            receipt.write_text(json.dumps(rendered))
            verify = ("verify", doc, request, first, second, "--pdf", pdf)
            self.assertEqual(self.command(*verify, "--receipt", receipt)["reads"], 2)
            self.command(*render, code=2)
            self.assertEqual(
                table.digest(request.read_bytes()), rendered["request_sha256"]
            )
            self.command(*verify[:4], first, "--pdf", pdf, code=2)
            receipt.write_text("{}")
            self.command(*verify, "--receipt", receipt, code=2)
            pdf.write_bytes(PDF + b"changed")
            self.command(*verify, code=2)
            pdf.write_bytes(PDF)
            request.write_bytes(request.read_bytes() + b"\n")
            self.command(*verify, code=2)

    def test_route_without_site_packages(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                "-m",
                "millefeuille",
                "notion-table",
                "--help",
            ],
            cwd=Path(__file__).resolve().parents[1],
            timeout=30,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"verify", result.stdout)

    def test_existing_public_commands_and_csv_default(self):
        from millefeuille import cli
        from millefeuille.cli import commands
        from millefeuille.domain.table_converter import convert_markdown_tables_to_csv

        self.assertIs(cli.dry_run_command, commands.dry_run_command)
        self.assertIs(cli.process_command, commands.process_command)
        result = convert_markdown_tables_to_csv("| X | Y |\n|---|---|\n| A | 0 |")
        self.assertEqual(result, "```csv\nX,Y\nA,0\n```")


if __name__ == "__main__":
    unittest.main()
