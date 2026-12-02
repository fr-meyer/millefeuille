"""Progress bar utilities for the Millefeuille.

This module provides a ProgressBar class that wraps tqdm for consistent
progress display across the pipeline with unicode/emoji support.
"""

import json
import os
import re
import sys
import threading
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tqdm import tqdm


def _supports_unicode() -> bool:
    """Detect if terminal supports unicode/emoji.

    Checks system encoding and environment variables to determine if the
    terminal can display unicode characters and emoji.

    Returns:
        True if terminal supports unicode, False otherwise
    """
    # Check for explicit ASCII-only mode
    if os.environ.get("FORCE_ASCII") == "1":
        return False

    # Check stdout encoding
    encoding = getattr(sys.stdout, "encoding", None)
    if encoding is None:
        return False

    # Common unicode-capable encodings
    unicode_encodings = {"utf-8", "utf-16", "utf-32", "utf-8-sig"}
    return encoding.lower() in unicode_encodings


class ProgressBar:
    """Progress bar wrapper around tqdm for consistent styling.

    Provides a context manager interface for progress tracking with automatic
    cleanup and graceful unicode/emoji handling.

    Args:
        total: Total number of items to process
        desc: Description text to display with the progress bar
        unit: Unit label for items (e.g., "page", "item", "document")

    Example:
        >>> with ProgressBar(total=100, desc="Processing pages", unit="page") as pbar:
        ...     for page in pages:
        ...         # process page
        ...         pbar.update(1)
    """

    def __init__(self, total: int, desc: str, unit: str = "item") -> None:
        """Initialize progress bar.

        Args:
            total: Total number of items to process
            desc: Description text to display
            unit: Unit label for items
        """
        self.total = total
        self.desc = desc
        self.unit = unit
        self._pbar: tqdm | None = None

    def __enter__(self) -> "ProgressBar":
        """Enter context manager and initialize progress bar.

        Returns:
            Self for use in with statements
        """
        # Interactive UI is optional; native JSONL progress needs stdlib only.
        from tqdm import tqdm

        # Determine if we should use ASCII mode
        use_ascii = not _supports_unicode()

        # Default bar format
        bar_format = "{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}]"

        self._pbar = tqdm(
            total=self.total,
            desc=self.desc,
            unit=self.unit,
            ncols=80,
            bar_format=bar_format,
            ascii=use_ascii,
        )

        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Exit context manager and close progress bar.

        Args:
            exc_type: Exception type if exception occurred
            exc_val: Exception value if exception occurred
            exc_tb: Exception traceback if exception occurred
        """
        self.close()

    def update(self, n: int = 1) -> None:
        """Update progress bar by n items.

        Args:
            n: Number of items to increment progress by (default: 1)
        """
        if self._pbar is not None:
            self._pbar.update(n)

    def set_postfix(self, postfix: dict) -> None:
        """Set postfix text displayed after the progress bar.

        Args:
            postfix: Dictionary of key-value pairs to display as postfix.
                Values will be formatted as "key=value" pairs.
        """
        if self._pbar is not None:
            self._pbar.set_postfix(postfix)

    def close(self) -> None:
        """Manually close and cleanup progress bar."""
        if self._pbar is not None:
            self._pbar.close()
            self._pbar = None


# Native lifecycle records complement the existing interactive ProgressBar. They
# project actual native seams, not another scheduler, authority or receipt store.
_NATIVE_PROGRESS_LOCK = threading.Lock()
_NATIVE_PROGRESS_START = time.monotonic()
_NATIVE_PHASES = frozenset(
    {
        "startup",
        "admission",
        "science",
        "provisional",
        "reconciled",
        "provider",
        "result",
        "terminal",
    }
)
_NATIVE_STATES = frozenset(
    {
        "started",
        "completed",
        "returned",
        "failed",
        "interrupted",
        "stopped",
        "held",
        "dispatch-reserved",
        "not-started",
    }
)
_NATIVE_STAGES = frozenset(
    {
        "cli-load",
        "option-validation",
        "root-lock",
        "readonly-plan",
        "credential-metadata",
        "credential-provisioning",
        "reconciliation",
        "recovery-input",
        "recovery-inventory",
        "recovery-history",
        "recovery-binding",
        "recovery-checkpoint",
        "recovery-producer-preflight",
        "stop-normalization",
        "passive-validation",
        "baseline-admission",
        "stage-credentials",
        "retained-scope",
        "handoff",
        "retained-guard",
        "admission-custody",
        "coordinator-membership",
        "stage-inputs",
        "checkpoint-seed",
        "coordinator",
        "independent-readback",
        "science",
        "classify_provisional",
        "classify_reconciled",
        "review",
        "correction",
        "publish",
        "readback",
        "retain",
        "transport",
        "ocr-upload",
        "ocr-request",
        "ocr-cleanup",
    }
)
_NATIVE_STATUSES = frozenset(
    {
        "all-completed",
        "completed-with-isolated-refusals",
        "stopped-with-unresolved",
        "planned-not-executed",
        "empty-selection",
        "selection-incomplete-no-execution",
        "held-do-not-replay",
        "ineligible-before-provider",
        "science-ready-not-final",
        "not-admitted",
        "scientific-publication-verified-pdf-retained",
        "scientific-publication-verified-no-local-pdf",
    }
)


def native_progress(
    phase,
    state,
    *,
    stage=None,
    item_key=None,
    status=None,
    exception_class=None,
    reason=None,
    exit_code=None,
    **counts,
):
    """Best-effort fixed-schema JSONL on stderr; never execution evidence.

    No paths, argv, environment, payloads, error messages, provider IDs or secret
    values are accepted. Sink errors cannot change native admission or cleanup.
    A reservation is not dispatch proof; returned is not scientific acceptance.
    """
    try:
        if phase not in _NATIVE_PHASES or state not in _NATIVE_STATES:
            return
        record = {
            "schema": "millefeuille-native-process-progress/v1",
            "phase": phase,
            "state": state,
            "elapsed_seconds": round(time.monotonic() - _NATIVE_PROGRESS_START, 3),
            "observation_only": True,
        }
        if stage in _NATIVE_STAGES:
            record["stage"] = stage
        if type(item_key) is str and re.fullmatch(r"[A-Z0-9]{8}", item_key):
            record["item_key"] = item_key
        if status in _NATIVE_STATUSES:
            record["status"] = status
        if (
            type(exception_class) is str
            and len(exception_class) <= 80
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", exception_class)
        ):
            record["exception_class"] = exception_class
        if reason in {
            "PIPELINE_PAUSED",
            "WORKER_GROUP_STOPPED",
            "CREDENTIAL_GENERATION_EXPIRED",
        }:
            record["reason"] = reason
        if type(exit_code) is int and -255 <= exit_code <= 255:
            record["exit_code"] = exit_code
        for name in (
            "selected",
            "eligible",
            "passive",
            "verified",
            "held",
            "completed",
            "total",
            "sequence",
        ):
            value = counts.get(name)
            if type(value) is int and 0 <= value <= 1_000_000_000:
                record[name] = value
        line = (
            json.dumps(
                record, ensure_ascii=True, allow_nan=False, separators=(",", ":")
            )
            + "\n"
        )
        with _NATIVE_PROGRESS_LOCK:
            sys.stderr.write(line)
            sys.stderr.flush()
    except Exception:
        # Do not turn a broken output pipe into a new paid retry or lost cleanup.
        return
