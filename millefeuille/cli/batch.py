"""Normal native batch interface. Plan/status never initialize provider clients."""

import argparse
from contextlib import nullcontext
import json
import logging
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.batch_policy import keys, load_manifest, state_ref, validate


def status(root, selected, library):
    root = n.safe_path(root)
    keys(selected)
    n.require(type(library) is str and re.fullmatch(r"[1-9][0-9]{0,14}", library))
    rows = []
    for key in selected:
        paper = n.safe_path(root / ("user-" + library + "-" + key))
        n.safe_path(paper / "runs")
        retained = sorted(paper.glob("runs/*/PUBLICATION-RETAINED.json"))
        completed = sorted(paper.glob("runs/**/FULL-CYCLE.json"))
        ordinary = sorted(paper.glob("runs/**/PUBLICATION.json"))
        held = sorted(paper.glob("runs/*/UNRESOLVED.json"))
        if held or (root / ("UNRESOLVED-" + key + ".json")).exists():
            state = "held-do-not-replay"
        elif retained or completed or ordinary:
            state = "completed-do-not-replay"
        elif paper.exists():
            state = "existing-effects-reconciliation-required"
        else:
            state = "not-started"
        rows.append(
            {
                "item_key": key,
                "state": state,
                "retained_receipts": [str(p) for p in retained + ordinary],
                "fullcycle_receipts": [str(p) for p in completed],
            }
        )
    return rows


def _args(value, authority, key):
    args = SimpleNamespace(
        max_items=1,
        tag=authority["tag"],
        item_key=key,
        output_dir=value["output_dir"],
        live=True,
        writeback=True,
        legacy_analysis_only=False,
        defer_final=False,
        taxonomy=None,
        final_taxonomy=None,
        taxonomy_store=authority["taxonomy_store"],
        executor_command=None,
        library_type="user",
        shared_stop=str(Path(value["output_dir"]) / "PAUSE"),
        memory_dir=None,
        memory_project_comment=None,
        keep_pdf=True,
        max_revision_rounds=1,
        historical_taxonomy=[Path(p) for p in authority["tag_inputs"]["historical"]],
        attachment_key=None,
        expected_item_version=None,
        expected_attachment_version=None,
        expected_pdf_size=None,
        expected_pdf_md5=None,
    )
    selected = authority.get("selections", {}).get(key, {})
    allowed = {
        "attachment_key",
        "expected_item_version",
        "expected_attachment_version",
        "expected_pdf_size",
        "expected_pdf_md5",
    }
    n.require(set(selected) <= allowed)
    for field, item in selected.items():
        setattr(args, field, item)
    return args


def run(value):
    """The native sequential lifecycle loop, delegated to the SAME ordinary process.

    No Hydra scientific fallback (that old delegate is absent from public code),
    no subprocess router, no alternative credentials/science/writeback engine.
    """
    from millefeuille.cli.standalone import _operate
    from millefeuille.credentials import command_credential_scope
    from millefeuille.domain.independent_review import ScientificUnresolved
    from millefeuille.domain.paper_intake import PaperIneligible
    from millefeuille.domain.pipeline_guards import check_pause, fence

    doc, spec, authority = validate(value)
    from millefeuille.domain import batch_policy as policy_source
    from millefeuille.domain.batch_execution import execution_scope, item_scope
    from millefeuille.domain.batch_reporting import aggregate_outcomes
    from millefeuille.domain.batch_reporting import paper as paper_report

    inventory = policy_source.checked(spec["reconciliation"])
    references = [
        state_ref(value["authority"]),
        state_ref(value["effect_policy"]),
        spec["source_manifest"],
        spec["source_acceptance"],
        spec["programme_owner"],
        spec["stage_policy_authority"],
        spec["reconciliation"],
        doc["owner_approval"],
        policy_source.checked(spec["programme_owner"])["derived_from"],
    ]
    from millefeuille.clients.direct_mistral import DirectOCRDocumentError

    n.require(os.environ.get("ZOTERO_LIBRARY_ID") == value["library_id"])
    n.require(
        os.environ.get("MILLEFEUILLE_EXECUTION_PROFILE", "native-sdk-bridge/v1")
        == value["execution_profile"]
    )
    root = n.safe_path(value["output_dir"])
    store = n.safe_path(authority["taxonomy_store"])
    n.require(
        all(
            row["state"] == "not-started"
            for row in status(root, value["keys"], value["library_id"])
        )
    )
    # An invocation is consumed before any credentials/provider work. It can
    # never reopen this root, even if interrupted before its first paper.
    root.mkdir(mode=0o700)
    n.save_new(
        root / "BATCH-ATTEMPT.json",
        {
            "schema": "millefeuille-batch-attempt/v1",
            "authority": state_ref(value["authority"]),
            "keys": value["keys"],
            "automatic_retry": False,
        },
    )
    n.save_new(root / "BATCH-AUTHORITY.json", authority)
    policy = {
        "selected_keys": value["keys"],
        "max_papers": value["batch_size"],
        "concurrency": 1,
        "max_revision_rounds": 1,
        "authority_sha256": state_ref(value["authority"])["sha256"],
    }
    n.save_new(root / "PIPELINE-POLICY.json", policy)
    fence(store, value["authority"], value["keys"], policy)
    old_profile = os.environ.get("MILLEFEUILLE_EXECUTION_PROFILE")
    os.environ["MILLEFEUILLE_EXECUTION_PROFILE"] = value["execution_profile"]
    old_level = logging.getLogger("httpx").level
    logging.getLogger("httpx").setLevel(logging.WARNING)
    results, observations = [], {}
    try:
        # One lazy generation-bound session for the whole sequential invocation;
        # never refresh/repoint credentials or reopen a 300-second first-use gate.
        with (
            execution_scope(
                value,
                authority,
                references,
                inventory["roots"],
                {spec["source_manifest"]["path"], spec["source_acceptance"]["path"]},
            ),
            command_credential_scope(
                _args(value, authority, value["keys"][0]), "process"
            ),
        ):
            for key in value["keys"]:
                try:
                    validate(value)
                    check_pause(root / "PAUSE")
                    with item_scope(key):
                        result = _operate(_args(value, authority, key))
                    n.require(
                        result.get("status")
                        == "scientific-publication-verified-pdf-retained"
                    )
                    row = {
                        "item_key": key,
                        "status": result["status"],
                        "run_dir": result["run_dir"],
                    }
                    n.save_new(root / ("COMPLETED-" + key + ".json"), row)
                    results.append(row)
                except PaperIneligible:
                    row = {"item_key": key, "status": "ineligible-no-provider-attempt"}
                    n.save_new(root / ("UNRESOLVED-" + key + ".json"), row)
                    results.append(row)
                except DirectOCRDocumentError as exc:
                    failure_path = n.safe_path(exc.evidence_path)
                    paper_root = root / ("user-" + value["library_id"] + "-" + key)
                    n.require(failure_path.is_relative_to(paper_root))
                    evidence = n.load(failure_path)
                    n.require(
                        evidence["scope"] == "individual_document"
                        and evidence["cleanup_settled"] is True
                    )
                    n.require(
                        evidence["source_sha256"]
                        == n.sha(n.read_bytes(paper_root / "source.pdf", 64 * 1024**2))
                    )
                    row = {
                        "item_key": key,
                        "status": "individual-document-failure",
                        "failure": state_ref(failure_path),
                    }
                    n.save_new(root / ("UNRESOLVED-" + key + ".json"), row)
                    results.append(row)
                except ScientificUnresolved:
                    row = {
                        "item_key": key,
                        "status": "scientifically-unresolved-do-not-replay",
                    }
                    n.save_new(root / ("UNRESOLVED-" + key + ".json"), row)
                    results.append(row)
                except Exception as exc:
                    # A failure is not a settlement or proof that a call was not
                    # sent. Preserve it and leave remaining keys unstarted.
                    row = {
                        "item_key": key,
                        "status": "held-do-not-replay",
                        "exception_class": type(exc).__name__,
                        "outcome": "UNKNOWN",
                    }
                    n.save_new(root / ("UNRESOLVED-" + key + ".json"), row)
                    results.append(row)
                    break
                runs = sorted(
                    (root / ("user-" + value["library_id"] + "-" + key) / "runs").glob(
                        "*"
                    )
                )
                if runs:
                    observations[key] = paper_report(runs[-1], store=store)
                    if observations[key]["unknown_effect_count"]:
                        results[-1]["outcome"] = "UNKNOWN"
                        results[-1]["status"] = "held-do-not-replay"
                        break
        observed_keys = {r["item_key"] for r in results}
        results.extend(
            {"item_key": k, "status": "not-started"}
            for k in value["keys"]
            if k not in observed_keys
        )
        for key in value["keys"]:
            if key not in observations:
                runs = sorted(
                    (root / ("user-" + value["library_id"] + "-" + key) / "runs").glob(
                        "*"
                    )
                )
                if runs:
                    observations[key] = paper_report(runs[-1], store=store)
        for row in results:
            known = observations.get(row["item_key"], {})
            row.update(
                processed=known.get("processed", False),
                published=known.get("published", False),
                independently_verified=known.get("independently_verified", False),
                held=row["status"]
                in {"held-do-not-replay", "scientifically-unresolved-do-not-replay"},
                unknown=row.get("outcome") == "UNKNOWN"
                or bool(known.get("unknown_effect_count", 0)),
                not_started=row["status"] == "not-started",
            )
        report = {
            "schema": "millefeuille-batch-result/v1",
            "items": results,
            "batch_finished": not any(
                r["unknown"] or r["not_started"] for r in results
            ),
            "observations": observations,
            "not_started_items": sum(r["not_started"] for r in results),
            "held_items": sum(r["held"] for r in results),
            **aggregate_outcomes(results, observations),
            "automatic_retry": False,
            "cleanup": False,
            "successful_items": sum(
                r["status"] == "scientific-publication-verified-pdf-retained"
                for r in results
            ),
        }
        n.save_new(root / "BATCH-RESULT.json", report)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["successful_items"] == value["batch_size"] else 2
    except Exception as exc:
        destination = root / "BATCH-RESULT.json"
        if not destination.exists():
            by_key = {row["item_key"]: row for row in results}
            rows = []
            for key in value["keys"]:
                existing = root / ("user-" + value["library_id"] + "-" + key)
                rows.append(
                    by_key.get(
                        key,
                        {
                            "item_key": key,
                            "status": "held-do-not-replay"
                            if existing.exists()
                            else "not-started",
                            "unknown": existing.exists(),
                            "not_started": not existing.exists(),
                        },
                    )
                )
            for row in rows:
                known = observations.get(row["item_key"], {})
                row.setdefault("processed", known.get("processed", False))
                row.setdefault("published", known.get("published", False))
                row.setdefault(
                    "independently_verified", known.get("independently_verified", False)
                )
                row.setdefault("held", row["status"] == "held-do-not-replay")
                row.setdefault("unknown", row["held"])
                row.setdefault("not_started", row["status"] == "not-started")
            n.save_new(
                destination,
                {
                    "schema": "millefeuille-batch-result/v1",
                    "items": rows,
                    "batch_finished": False,
                    "observations": observations,
                    "exception_class": type(exc).__name__,
                    "automatic_retry": False,
                    "actual_usage": "UNKNOWN",
                    "actual_cost": "UNKNOWN",
                    "cleanup": False,
                },
            )
        print(json.dumps(n.load(destination), sort_keys=True))
        return 2
    finally:
        logging.getLogger("httpx").setLevel(old_level)
        if old_profile is None:
            os.environ.pop("MILLEFEUILLE_EXECUTION_PROFILE", None)
        else:
            os.environ["MILLEFEUILLE_EXECUTION_PROFILE"] = old_profile


def main(argv=None):
    parser = argparse.ArgumentParser(prog="millefeuille batch", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    envelope = sub.add_parser(
        "envelope", help="Read genuine owner envelope; no grants or calls"
    )
    envelope.add_argument("--approval", required=True)
    prepare = sub.add_parser(
        "prepare",
        help="Compile genuine owner/source/inventory evidence; no provider calls",
    )
    prepare.add_argument("--inputs", required=True)
    prepare.add_argument("--output", required=True)
    inspect = sub.add_parser(
        "inspect", help="Read retained authority and local outcome markers"
    )
    inspect.add_argument("--authority", required=True)
    for command in ("plan", "status", "run", "retry", "continue-unstarted"):
        child = sub.add_parser(command)
        child.add_argument("--manifest", required=True)
        if command in ("retry", "continue-unstarted"):
            child.add_argument("--recovery-authority", required=True)
    terminal = sub.add_parser("verify-completed")
    terminal.add_argument("--invocation-intent", type=Path, required=True)
    terminal.add_argument("--invocation-intent-sha256", required=True)
    terminal.add_argument("--reader-source-pins", nargs=2, required=True)
    terminal.add_argument("--completion", nargs=2, action="append", required=True)
    args = parser.parse_args(argv)
    if args.command == "verify-completed":
        import json as terminal_json
        import sys as terminal_sys

        from millefeuille.domain.deferred_final import verify_existing_completed_pair
        from millefeuille.domain.standalone_writeback import require as terminal_require

        terminal_require(terminal_sys.dont_write_bytecode is True)
        value = verify_existing_completed_pair(
            {
                "path": str(args.invocation_intent),
                "sha256": args.invocation_intent_sha256,
            },
            [{"path": path, "sha256": pin} for path, pin in args.completion],
            {"path": args.reader_source_pins[0], "sha256": args.reader_source_pins[1]},
        )
        print(terminal_json.dumps(value, sort_keys=True))
        return 0
    try:
        if args.command == "envelope":
            from millefeuille.domain.batch_amendment import approved

            facts = approved(state_ref(args.approval))
            print(
                json.dumps(
                    {
                        "schema": "millefeuille-envelope-observation/v1",
                        "approval": state_ref(args.approval),
                        "manifest": facts["approval"]["manifest"],
                        "envelope": {
                            k: v
                            for k, v in facts.items()
                            if k not in ("approval", "manifest")
                        },
                        "executable_admission": False,
                        "provider_calls": 0,
                    },
                    sort_keys=True,
                )
            )
            return 0
        if args.command == "prepare":
            from millefeuille.domain.batch_preparation import main as prepare

            return prepare(["--inputs", args.inputs, "--output", args.output])
        if args.command == "inspect":
            authority = n.load(n.safe_path(args.authority))
            rows = status(
                n.safe_path(authority["output_dir"]),
                keys(authority["keys"]),
                str(authority["library_id"]),
            )
            print(
                json.dumps(
                    {
                        "items": rows,
                        "provider_calls": 0,
                        "independent_remote_readback": False,
                    },
                    sort_keys=True,
                )
            )
            return 0
        value = load_manifest(args.manifest)
        if args.command in ("plan", "status"):
            rows = status(
                n.safe_path(value["output_dir"]), value["keys"], value["library_id"]
            )
            print(
                json.dumps(
                    {
                        "schema": "millefeuille-batch-observation/v1",
                        "command": args.command,
                        "batch_size": value["batch_size"],
                        "concurrency": 1,
                        "items": rows,
                        "provider_calls": 0,
                        "independent_remote_readback": False,
                        "automatic_retry": False,
                        "execution_authority_validated": False,
                        "batch_attempt_consumed": (
                            Path(value["output_dir"]) / "BATCH-ATTEMPT.json"
                        ).exists(),
                    },
                    sort_keys=True,
                )
            )
            return 0
        scope = nullcontext()
        if args.command in ("retry", "continue-unstarted"):
            from millefeuille.domain.batch_retry import scoped

            grant = n.load(n.safe_path(args.recovery_authority))
            expected = (
                "millefeuille-batch-unstarted-authority/v1"
                if args.command == "continue-unstarted"
                else "millefeuille-batch-retry-authority/v1"
            )
            n.require(grant["schema"] == expected)
            scope = scoped(
                state_ref(args.recovery_authority), value, state_ref(args.manifest)
            )
        with scope:
            return run(value)
    except Exception as exc:
        print(
            json.dumps(
                {"status": "blocked-no-retry", "exception_class": type(exc).__name__}
            ),
            file=sys.stderr,
        )
        return 2
