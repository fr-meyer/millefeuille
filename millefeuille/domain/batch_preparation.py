"""Exclusive ordinary batch preparation, genuine inputs only; no provider calls.

Retains the native compiler's input/ref, owner, source and inventory boundaries.
Historical monetary/SDK qualification graphs are not converted into grants.
"""

import argparse
import json
from pathlib import Path

from millefeuille.domain import batch_policy as e
from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.batch_output import Output


def assemble(inputs, output):
    if "recovery_authority" in inputs:
        from millefeuille.domain.batch_retry import scoped

        manifest = e.load_manifest(inputs["batch"]["path"])
        with scoped(inputs["recovery_authority"], manifest, inputs["batch"]):
            return _assemble(inputs, output)
    return _assemble(inputs, output)


def _assemble(inputs, output):
    manifest = e.load_manifest(inputs["batch"]["path"])
    n.require(e.checked(inputs["batch"]) == manifest)
    authority = e.checked(inputs["authority"])
    owner = e.checked(inputs["owner"])
    n.require(authority["schema"] == "millefeuille-ordinary-batch-authority/v2")
    n.require(authority["approved"] is True and owner["approved"] is True)
    n.require(owner["owner"] == authority["owner"] and bool(owner["owner"]))
    n.require(owner["keys"] == authority["keys"] == manifest["keys"])
    n.require(owner["run_authority"] == inputs["authority"])
    n.require(owner["automatic_retry"] is False and owner["max_revision_rounds"] == 1)
    n.require(inputs["authority"]["path"] == manifest["authority"])
    e.validate_source(inputs["source"], inputs["accepted_source"])
    inventory = e.checked(inputs["inventory"])
    e.validate_genuine_owner(owner, manifest, authority, inputs["source"], inventory)
    e.historical_inventory(inventory, manifest["library_id"])
    output = n.safe_path(output)
    root = n.safe_path(manifest["output_dir"])
    n.require(not output.is_relative_to(root) and not root.is_relative_to(output))
    n.require(Path(manifest["effect_policy"]) == output / "EFFECT-POLICY.json")
    n.require(Path(manifest["stage_policy"]) == output / "STAGE-POLICY.json")
    with Output(output, inputs["authority"]) as target:
        save = target.save
        save("INPUTS.json", inputs)
        stage = save(
            "STAGE-POLICY.json",
            {
                "schema": e.STAGE,
                "approved": owner["approved"],
                "derivation_only": True,
                "run_authority": inputs["authority"],
                "owner_approval": inputs["owner"],
                "keys": manifest["keys"],
                "source_manifest": inputs["source"],
                "revision_policy": {"max_revision_rounds": 1},
            },
        )
        spec = {
            "run_authority": inputs["authority"],
            "programme_owner": inputs["owner"],
            "keys": manifest["keys"],
            "max_papers": manifest["batch_size"],
            "root": manifest["output_dir"],
            "concurrency": 1,
            "max_revision_rounds": 1,
            "automatic_retry": False,
            "cleanup": False,
            "retain_all_recovery_pdfs": True,
            "maximum_effects_per_paper": {"note": 1, "tags": 1},
            "execution_profile": manifest["execution_profile"],
            "source_manifest": inputs["source"],
            "source_acceptance": inputs["accepted_source"],
            "reconciliation": inputs["inventory"],
            "stage_policy_authority": stage,
        }
        if "recovery_authority" in inputs:
            spec["recovery_authority"] = inputs["recovery_authority"]
        approval = save(
            "EXACT-OWNER-SCOPE.json",
            {
                "approved": owner["approved"],
                "derived_from": inputs["owner"],
                "derivation_only": True,
                "scope_sha256": n.digest(spec),
            },
        )
        effect = save(
            "EFFECT-POLICY.json",
            {"schema": e.SCHEMA, "spec": spec, "owner_approval": approval},
        )
        e.validate(manifest)
        save(
            "PREPARATION.json",
            {
                "status": "NATIVE_GRAPH_VALIDATED_NO_DISPATCH",
                "effect_policy": effect,
                "stage_policy": stage,
                "inputs": inputs,
                "runtime_acceptance": "not-claimed",
            },
        )
        return effect


def main(argv=None):
    parser = argparse.ArgumentParser(prog="millefeuille batch prepare")
    parser.add_argument("--inputs", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    result = assemble(e.checked(e.state_ref(args.inputs)), args.output)
    print(json.dumps(result, sort_keys=True))
    return 0
