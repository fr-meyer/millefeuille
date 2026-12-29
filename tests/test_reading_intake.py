"""Offline checks of reading request identities and attachment budgets."""

import hashlib
import unittest
from unittest.mock import patch

from hydra import compose, initialize_config_module

from millefeuille.cli import main as legacy
from millefeuille.domain.config import ConfigError, ProcessingConfig
from millefeuille.domain.multi_pdf_science import _valid_request_id
from millefeuille.domain.paper_intake import _download_timeouts


class ReadingIntakeTests(unittest.TestCase):
    def test_legacy_config_cannot_select_native_summary(self):
        self.assertFalse(ProcessingConfig().scientific_summary)
        with self.assertRaises(ConfigError):
            ProcessingConfig(scientific_summary=True)

    def test_hydra_rejects_summary_before_opening_a_scope(self):
        with initialize_config_module(
            config_module="millefeuille.conf", version_base=None
        ):
            cfg = compose(config_name="config")
            self.assertFalse(cfg.processing.scientific_summary)
            cfg.processing.scientific_summary = True
            with (
                patch.object(legacy, "native_batch_credential_scope") as scope,
                self.assertLogs(legacy.__name__, level="ERROR") as logs,
                self.assertRaises(SystemExit) as stop,
            ):
                legacy.main.__wrapped__(cfg)
            self.assertEqual(stop.exception.code, 3)
            self.assertIn("Use the native CLI", logs.output[0])
            scope.assert_not_called()

    def test_request_uses_canonical_bytes_and_prefix(self):
        raw = '{"input":{"text":"résumé"},"task":"summary"}'.encode()
        identity = "sha256:" + hashlib.sha256(raw).hexdigest()
        payload = {"task": "summary", "input": {"text": "résumé"}}
        self.assertTrue(_valid_request_id({**payload, "request_id": identity}))
        self.assertFalse(_valid_request_id(payload))
        for invalid in (identity[7:], identity.upper(), "sha256:" + identity):
            with self.subTest(invalid=invalid):
                self.assertFalse(_valid_request_id({**payload, "request_id": invalid}))

    def test_revision_identity_covers_parent_and_revision(self):
        raw = b'{"input":{"parent_revision":0,"revision":1}}'
        request = {
            "input": {"revision": 1, "parent_revision": 0},
            "request_id": "sha256:" + hashlib.sha256(raw).hexdigest(),
        }
        self.assertTrue(_valid_request_id(request))
        request["input"]["parent_revision"] = 1
        self.assertFalse(_valid_request_id(request))

    def test_metadata_keeps_short_deadline(self):
        self.assertEqual(_download_timeouts(pdf=False), (60, 20))

    def test_pdf_transfer_has_bounded_connection_and_read_times(self):
        total, request = _download_timeouts(pdf=True)
        self.assertEqual(total, 1800)
        self.assertEqual((request.connect, request.pool), (60, 60))
        self.assertEqual((request.read, request.write), (300, 300))
