"""Explicit reconciled retries; immutable predecessor custody and successor fences.

Ported from the native batch retry boundary. A scope never settles UNKNOWN,
rewrites an old fence, or reopens an old paper directory.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import time

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.batch_policy import checked, state_ref

_ACTIVE = ContextVar("ordinary_batch_recovery", default=None)
PUBLICATION = {
    "PUBLICATION-RETAINED.json",
    "FULL-CYCLE.json",
    "PUBLICATION.json",
    "NATIVE-EFFECT-ADMISSION.json",
    "PUBLICATION-WINNER.json",
}


def snapshot(root):
    root = n.safe_path(root)
    if not root.exists():
        return {}
    from millefeuille.domain.batch_policy import source_hash

    def names():
        result = set()
        for path in root.rglob("*"):
            n.safe_path(path)
            n.require(not path.is_symlink())
            if path.is_file():
                result.add(path.relative_to(root).as_posix())
        n.require(len(result) <= 10000)
        return result

    before = names()
    result = {name: source_hash(root, name) for name in sorted(before)}
    n.require(names() == before)
    return result


def settlement(evidence, attempt, paper):
    """A caller boolean never settles an unknown or potential publication."""
    value = checked(evidence)
    intent = n.safe_path(paper / attempt["intent"])
    n.require(value["intent"] == state_ref(intent))
    n.require(value["operation"] == attempt["kind"])
    if attempt["effect"] == "not-started":
        n.require(value["outcome"] == "NOT_STARTED")
        from millefeuille.domain.pipeline_receipts import proven_not_started

        n.require(proven_not_started(intent))
    else:
        n.require(attempt["kind"] not in {"note", "taxonomy-tag"})
        n.require(
            attempt["effect"] in {"definitive-response", "definitive-document-failure"}
        )
        n.require(value["outcome"] == "SETTLED_FAILED_NO_PUBLICATION")
        n.require(value["response"] == state_ref(paper / attempt["response"]))
    n.require(value["preserve_accounting_holds"] is True)


def children_snapshot(children, parent, library):
    """Keyed exact child data/version census; envelope/list order is not identity."""
    n.require(type(children) is list and len(children) <= 100)
    result = {}
    for child in children:
        key = child["key"]
        n.require(type(key) is str and n.KEY.fullmatch(key) and key not in result)
        n.item_identity(child, key, library)
        data = child["data"]
        n.require(data["parentItem"] == parent)
        n.require(data["itemType"] in {"attachment", "note"})
        n.require(type(data["version"]) is int and data["version"] > 0)
        result[key] = {"version": child["version"], "data": data}
    return result


def independent_readback(reference, paper, key, library):
    value = checked(reference)
    snapshot = value.get("fresh_snapshot", value)
    selected_paths = list(paper.glob("runs/*/00-selected.json"))
    n.require(len(selected_paths) == 1)
    selected = n.load(selected_paths[0])
    n.item_identity(snapshot["parent"], key, library)
    n.item_identity(snapshot["attachment"], selected["attachment"]["key"], library)
    n.require(snapshot["parent"]["data"] == selected["item"]["data"])
    n.require(snapshot["attachment"]["data"] == selected["attachment"]["data"])
    original_children = n.parse(selected["children_raw_utf8"].encode())
    before = children_snapshot(original_children, key, library)
    after = children_snapshot(snapshot["children"], key, library)
    attachment = selected["attachment"]
    n.item_identity(selected["item"], key, library)
    n.item_identity(attachment, attachment["key"], library)
    n.require(before == after)
    n.require(before[attachment["key"]]["data"] == attachment["data"])


def validate(path, manifest, *, allow_started=False):
    ref = state_ref(path)
    grant = checked(ref)
    unstarted = grant["schema"] == "millefeuille-batch-unstarted-authority/v1"
    n.require(unstarted or grant["schema"] == "millefeuille-batch-retry-authority/v1")
    authority = n.load(manifest["authority"])
    n.require(grant["approved"] is True and grant["owner"] == authority["owner"])
    n.require(grant["automatic_retry"] is False and time.time() < grant["expires_unix"])
    n.require(grant["new_authority"] == state_ref(manifest["authority"]))
    n.require(checked(grant["manifest"]) == manifest)
    n.require(
        grant["keys"] == manifest["keys"] and grant["preserve_old_attempts"] is True
    )
    n.require(set(grant["predecessors"]) == set(manifest["keys"]))
    approval = checked(grant["owner_approval"])
    n.require(approval["approved"] is True and approval["owner"] == grant["owner"])
    n.require(approval["automatic_retry"] is False)
    n.require(approval["kind"] == "GENUINE_OWNER_SCOPE_RECORD_NOT_EXECUTABLE_GRANT")
    n.require(approval["verifiedRequester"] == grant["owner"])
    n.require(bool(approval["reply"]) and bool(approval["in_reply_to_message_id"]))
    n.require(
        approval["scope"]
        == {
            "manifest": grant["manifest"],
            "new_authority": grant["new_authority"],
            "keys": grant["keys"],
            "predecessors": grant["predecessors"],
            "expires_unix": grant["expires_unix"],
            "automatic_retry": False,
            "preserve_old_attempts": True,
        }
    )
    if unstarted:
        n.require(
            approval["schema"]
            == "millefeuille-owner-unstarted-continuation-approval/v1"
        )
        n.require(approval["kind"] == "GENUINE_OWNER_SCOPE_RECORD_NOT_EXECUTABLE_GRANT")
        n.require(approval["verifiedRequester"] == grant["owner"])
        n.require(approval["selected_unstarted_keys"] == manifest["keys"])
        n.require(set(approval["held_keys"]).isdisjoint(manifest["keys"]))
        n.require(approval["concurrency"] == 1 and approval["max_revision_rounds"] == 1)
        for field in (
            "retain_all_pdfs",
            "retain_all_predecessor_reservations_and_unknowns",
            "no_replay_of_ocr_analysis_decision_or_classification_for_held_item",
            "unchanged_paper_budget_ceilings",
            "unchanged_spending_limits",
        ):
            n.require(approval[field] is True)
        n.require(bool(approval["in_reply_to_message_id"]) and bool(approval["reply"]))
        original_manifest = checked(approval["original_manifest"])
        n.require(set(manifest["keys"]) <= set(original_manifest["keys"]))
        n.require(original_manifest["library_id"] == manifest["library_id"])
        original_owner = checked(approval["original_envelope_approval"])
        n.require(
            original_owner["approved"] is True
            and original_owner["owner"] == grant["owner"]
        )
        n.require(original_owner["manifest"] == approval["original_manifest"])

    for key, prior in grant["predecessors"].items():
        old = checked(prior["authority"])
        if unstarted:
            n.require(prior["authority"] == approval["predecessor_authority"])
            n.require(prior["authority"]["path"] == original_manifest["authority"])
            n.require(
                old["output_dir"]
                == approval["predecessor_root"]
                == original_manifest["output_dir"]
            )
        n.require(old["taxonomy_store"] == authority["taxonomy_store"])
        n.require(
            old["library_id"] == authority["library_id"] == manifest["library_id"]
        )
        n.require(key in old["keys"])
        oldroot, newroot = (
            n.safe_path(old["output_dir"]),
            n.safe_path(manifest["output_dir"]),
        )
        n.require(oldroot.is_dir())
        n.require(
            not oldroot.is_relative_to(newroot) and not newroot.is_relative_to(oldroot)
        )
        paper = oldroot / ("user-" + manifest["library_id"] + "-" + key)
        # Snapshot the WHOLE predecessor root, preserving other keys and UNKNOWNs.
        n.require(snapshot(oldroot) == checked(prior["root_snapshot"]))
        actual = snapshot(paper)
        n.require(not any(p.name in PUBLICATION for p in paper.rglob("*")))
        if unstarted:
            n.require(not paper.exists() and not paper.is_symlink() and not actual)
            n.require(not (oldroot / ("UNRESOLVED-" + key + ".json")).exists())
        else:
            n.require(bool(actual) and actual == checked(prior["snapshot"]))
            reconciliation = checked(prior["reconciliation"])
            n.require(
                reconciliation["schema"]
                == "millefeuille-batch-attempt-reconciliation/v1"
            )
            n.require(reconciliation["snapshot"] == prior["snapshot"])
            n.require(
                reconciliation["item_key"] == key
                and reconciliation["authority"] == prior["authority"]
            )
            n.require(
                reconciliation["approved"] is True
                and reconciliation["owner"] == grant["owner"]
            )
            n.require(reconciliation["outcome"] == "SETTLED_FAILED_NO_PUBLICATION")
            n.require(
                reconciliation["unknown_effects"] == []
                and reconciliation["preserve_accounting_holds"] is True
            )
            runs = list((paper / "runs").iterdir())
            n.require(len(runs) == 1)
            from millefeuille.domain.batch_reporting import paper as report

            attempts = report(runs[0])["attempts"]
            n.require(
                set(reconciliation["settlements"]) == {a["intent"] for a in attempts}
            )
            n.require(not any(a["effect"] == "unknown" for a in attempts))
            for attempt in attempts:
                settlement(
                    reconciliation["settlements"][attempt["intent"]], attempt, paper
                )
            n.require(bool(reconciliation["independent_evidence"]))
            for evidence in reconciliation["independent_evidence"]:
                independent_readback(evidence, paper, key, manifest["library_id"])
        target = newroot / paper.name
        n.require(allow_started or not target.exists())
        fence = n.safe_path(prior["fence"]["path"])
        expected = (
            n.safe_path(authority["taxonomy_store"])
            / "paper-lifecycle-ownership"
            / (manifest["library_id"] + "-" + key + ".json")
        )
        n.require(fence == expected and state_ref(fence) == prior["fence"])
        original_fence = checked(prior["fence"])
        n.require(original_fence["authority_sha256"] == prior["authority"]["sha256"])
        n.require(
            original_fence["item_key"] == key
            and original_fence["library_id"] == manifest["library_id"]
        )
        n.require(original_fence["output_dir"] == old["output_dir"])
        directory = fence.parent / (fence.stem + ".successors")
        if directory.exists():
            n.require(allow_started)
            record_path = directory / (prior["fence"]["sha256"] + ".json")
            n.require(set(directory.iterdir()) == {record_path})
            record = n.load(record_path)
            n.require(record["schema"] == "millefeuille-batch-fence-successor/v1")
            n.require(
                record["predecessor"] == prior["fence"]
                and record["retry_authority"] == ref
            )
            n.require(
                record["successor"]
                == {
                    "library_id": manifest["library_id"],
                    "item_key": key,
                    "output_dir": manifest["output_dir"],
                    "authority_sha256": grant["new_authority"]["sha256"],
                    "policy": {
                        "selected_keys": manifest["keys"],
                        "max_papers": manifest["batch_size"],
                        "concurrency": 1,
                        "max_revision_rounds": 1,
                        "authority_sha256": grant["new_authority"]["sha256"],
                    },
                }
            )
    n.require(state_ref(path) == ref)
    return grant


def active(manifest):
    current = _ACTIVE.get()
    n.require(current is not None and current[1] == manifest)
    validate(current[0]["path"], manifest, allow_started=True)
    return current


@contextmanager
def scoped(reference, manifest, manifest_ref):
    checked(reference)
    grant = validate(reference["path"], manifest)
    n.require(grant["manifest"] == manifest_ref and checked(manifest_ref) == manifest)
    n.require(_ACTIVE.get() is None)
    token = _ACTIVE.set((reference, manifest))
    try:
        yield grant
    finally:
        _ACTIVE.reset(token)


def successor(store, authority_path, key, value):
    current = _ACTIVE.get()
    n.require(current is not None and current[1]["authority"] == str(authority_path))
    ref, manifest = active(current[1])
    prior = checked(ref)["predecessors"][key]
    fence = Path(prior["fence"]["path"])
    n.require(fence.parent == store / "paper-lifecycle-ownership")
    directory = fence.parent / (fence.stem + ".successors")
    directory.mkdir(mode=0o700, exist_ok=True)
    n.require(not list(directory.iterdir()))
    n.save_new(
        directory / (prior["fence"]["sha256"] + ".json"),
        {
            "schema": "millefeuille-batch-fence-successor/v1",
            "predecessor": prior["fence"],
            "retry_authority": ref,
            "successor": value,
        },
    )


def retained_allowed(paths, args):
    """Only the in-process exact reconciled predecessor may be ignored by intake."""
    current = _ACTIVE.get()
    if current is None:
        return paths
    ref, manifest = active(current[1])
    n.require(
        args.item_key in manifest["keys"]
        and str(args.output_dir) == manifest["output_dir"]
    )
    prior = checked(ref)["predecessors"][args.item_key]
    old = checked(prior["authority"])
    allowed = n.safe_path(old["output_dir"]) / (
        "user-" + manifest["library_id"] + "-" + args.item_key
    )
    # Current/successor work is NEVER filtered, so second execution is refused.
    return [path for path in paths if path != allowed]
