"""Read native terminal reports without credentials, replay or authority changes."""

import argparse
from collections import Counter
import json
from pathlib import Path

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.evidence_reads import evidence_reads
from millefeuille.domain.postrun_reuse import _ref, read_role


@evidence_reads
def inspect(invocation):
    invocation = n.safe_path(invocation)
    result_ref = _ref(invocation / "result.json")
    result = read_role(result_ref)
    n.require(result["schema"] == "millefeuille-ordinary-full-batch-result/v1")
    n.require(
        result["status"]
        in {
            "all-completed",
            "completed-with-isolated-refusals",
            "stopped-with-unresolved",
        }
    )
    n.require(type(result["exit_code"]) is int and result["exit_code"] in (0, 1, 2))
    intent = read_role(result["intent"])
    selection = read_role(result["selection"])
    n.require(intent["selection"] == result["selection"])
    original = Path(result["intent"]["path"]).parent
    root = n.safe_path(intent["output_dir"])
    n.require(original.parent == root / "ordinary-invocations")
    if invocation != original:
        n.require(invocation.parent == original / "continuations")
        handoff = read_role(_ref(invocation / "mixed-wave-continuation.json"))
        n.require(
            handoff["intent"] == result["intent"]
            and handoff["selection"] == result["selection"]
        )
    rows = result["items"]
    keys = [row["item_key"] for row in rows]
    n.require(set(keys) == {row["item_key"] for row in selection["candidates"]})
    n.require(len(keys) == len(set(keys)) == result["selected_count"])
    counts = dict(sorted(Counter(row["status"] for row in rows).items()))
    return {
        "schema": "millefeuille-native-recovery-status/v1",
        "status": "terminal-report-observed",
        "result": result_ref,
        "terminal_status": result["status"],
        "terminal_exit_code": result["exit_code"],
        "selected_count": len(rows),
        "partition_counts": counts,
        "held_keys": [
            r["item_key"] for r in rows if r["status"] == "held-do-not-replay"
        ],
        "not_admitted_keys": [
            r["item_key"] for r in rows if r["status"] == "not-admitted"
        ],
        "admission_refusals": [
            {
                k: row[k]
                for k in (
                    "item_key",
                    "failed_stage",
                    "reason",
                    "stage_callback_entered",
                    "new_provider_or_writeback_effects",
                    "prior_effects",
                    "resume_input",
                )
                if k in row
            }
            for row in rows
            if row["status"] == "not-admitted" and "reason" in row
        ],
        "recovery_disposition": "reconciliation-required-before-replay",
        "execution_authority": False,
        "remote_results_reverified": False,
        "held_effects_reclassified": False,
        "automatic_retry": False,
        "provider_calls": 0,
        "writeback_calls": 0,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="millefeuille recovery-status",
        description=(
            "Observe an existing native terminal report and original partition. "
            "Never opens credentials, clears PAUSE/holds, or authorizes replay."
        ),
    )
    parser.add_argument("--invocation", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = inspect(args.invocation)
    except (OSError, ValueError, KeyError, TypeError, n.WritebackError) as error:
        print(
            json.dumps(
                {
                    "status": "blocked-no-retry",
                    "stage": "terminal-report-observation",
                    "exception_class": type(error).__name__,
                    "execution_authority": False,
                },
                sort_keys=True,
            )
        )
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0
