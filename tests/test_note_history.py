"""Local policy and filesystem checks for the note POST boundary."""

import asyncio
import os
from pathlib import Path
import tempfile
import unittest

from millefeuille.domain import standalone_writeback as notes
from tests.platform_capabilities import requires_secure_nofollow_writes


class NewNoteTargetTests(unittest.TestCase):
    def test_empty_mapping_is_not_a_child_list(self):
        with self.assertRaises(notes.WritebackError):
            notes.require_new_note_target({})

    def test_previous_run_marker_blocks_even_after_tag_removal(self):
        marker = "Millefeuille writeback identity: sha256:" + notes.digest("prior")
        data = {"itemType": "note", "note": f"<p>{marker}</p>", "tags": []}
        with self.assertRaises(notes.PriorSummaryNoteError):
            notes.require_new_note_target([{"data": data}])

    def test_reserved_tag_blocks_even_after_marker_removal(self):
        for tag in (
            {"tag": "millefeuille-summary"},
            {"tag": "millefeuille-summary", "type": 0},
        ):
            data = {"itemType": "note", "note": "", "tags": [tag]}
            with (
                self.subTest(tag=tag),
                self.assertRaises(notes.PriorSummaryNoteError),
            ):
                notes.require_new_note_target([{"data": data}])

    def test_custom_notes_and_attachment_tags_do_not_block(self):
        notes.require_new_note_target(
            [
                {
                    "data": {
                        "itemType": "attachment",
                        "tags": [{"tag": "millefeuille-summary"}],
                    }
                },
                {
                    "data": {
                        "itemType": "note",
                        "note": "<p>My summary</p>",
                        "tags": [{"tag": "millefeuille-summary-draft"}],
                    }
                },
            ]
        )


@requires_secure_nofollow_writes
class NoteHistoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.paper = Path(directory.name).resolve()
        self.journal = self.paper / "standalone-writeback-NOTE.json"
        self.binding = notes.digest(str(self.paper))

    def inspect_history(self):
        return notes.checked_note_history(self.journal, self.binding)

    def test_new_dry_run_leaves_directory_empty(self):
        context = {"paper": self.paper, "binding": self.binding}
        result = asyncio.run(notes.execute(context, live=False))
        self.assertEqual(result["status"], "planned-read-only")
        self.assertEqual(list(self.paper.iterdir()), [])

    def test_orphaned_admission_or_outcome_blocks_new_intent(self):
        for name in (
            "standalone-writeback-NOTE.json.admission",
            "standalone-writeback-NOTE-ack.json",
            "standalone-writeback-NOTE-result.json",
        ):
            with self.subTest(name=name):
                path = self.paper / name
                if name.endswith(".admission"):
                    path.mkdir(mode=0o700)
                else:
                    path.touch(mode=0o600)
                with self.assertRaises(notes.WritebackError):
                    self.inspect_history()
                self.assertEqual(list(self.paper.iterdir()), [path])
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink()

    def test_dangling_ack_is_not_absence(self):
        path = self.paper / "standalone-writeback-NOTE-ack.json"
        path.symlink_to(self.paper / "missing")
        with self.assertRaises(notes.WritebackError):
            self.inspect_history()

    @unittest.skipUnless(hasattr(os, "O_NOATIME"), "journal reads pin access time")
    def test_empty_object_is_not_absence(self):
        notes.save_new(self.journal, {})
        with self.assertRaises(notes.WritebackError):
            self.inspect_history()

    @unittest.skipUnless(hasattr(os, "O_NOATIME"), "journal reads pin access time")
    def test_existing_intent_is_read_only_and_bound_to_its_owner(self):
        intent = {
            "schema": "millefeuille-standalone-note-journal/v1",
            "status": "mutation-intent",
            "binding": self.binding,
        }
        notes.save_new(self.journal, intent)
        self.assertEqual(self.inspect_history(), intent)
        with self.assertRaises(notes.WritebackError):
            notes.checked_note_history(self.journal, notes.digest("other"))
        context = {"paper": self.paper, "binding": self.binding}
        result = asyncio.run(notes.execute(context, live=False))
        self.assertEqual(result["status"], "needs-review")
        self.assertEqual(list(self.paper.iterdir()), [self.journal])
        self.assertEqual(notes.load(self.journal), intent)
