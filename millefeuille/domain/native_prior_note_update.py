"""Exact current-epoch CAS of a positively verified historical note, never POST.

Current native publication claim, independent exact PASS, current credentials and
immutable pre-dispatch admission remain mandatory. Any unknown response is held;
there is no retry, rollback, new note, or historical receipt mutation.
"""

from pathlib import Path

from millefeuille.domain import standalone_writeback as n
from millefeuille.domain.postrun_reuse import _ref


def original(run):
    if (Path(run) / "known-partial-source.json").exists():
        from millefeuille.domain.known_partial_source import original_note

        return original_note(run)
    from millefeuille.domain.native_science_import import prior
    from millefeuille.domain.ordinary_mixed_resume import verify_completed_checkpoint

    descriptor, oldrun = prior(run)
    checkpoint = descriptor["checkpoint"]
    n.require(checkpoint["mode"] == "completed-preserved")
    completed = verify_completed_checkpoint(checkpoint)
    note = n.load(oldrun.parent.parent / "standalone-writeback-NOTE-result.json")[
        "note"
    ]
    n.require(note["key"] == completed["note_key"])
    n.item_identity(note, completed["note_key"], descriptor["library_id"])
    return note


async def execute(render, review, directory):
    from millefeuille.domain.clean_writeback import fresh_snapshot
    from millefeuille.domain.deferred_execution import admitted_stage
    from millefeuille.domain.parallel_native_stages import ExactItemWriter, note_context
    from millefeuille.domain.parallel_stage_receipts import checked
    from millefeuille.domain.pipeline_receipts import dispatch_reserved, save

    c = note_context(render, review, directory)
    note = original(c["run"])
    before = checked(_ref(Path(directory) / "before-note.json"))
    actual = [child for child in before["children"] if child["key"] == note["key"]]
    n.require(len(actual) == 1 and actual[0]["data"] == note["data"])
    n.require(actual[0]["version"] == note["version"])
    intent = Path(directory) / "standalone-writeback-NOTE.json"
    save(
        intent,
        {
            "schema": "millefeuille-native-prior-note-update/v1",
            "status": "prior-note-cas-intent",
            "render": render,
            "review": review,
            "before": _ref(Path(directory) / "before-note.json"),
            "note_key": note["key"],
            "expected_note_version": note["version"],
            "payload": c["payload"][0],
            "automatic_retry": False,
            "create_note": False,
        },
    )
    writer = ExactItemWriter(render, review, directory)
    try:
        with admitted_stage(intent, "note"):
            from millefeuille.domain.parallel_item_scope import require_current

            dispatch_reserved(
                intent,
                lambda: require_current(role="note", credential_stage="writeback"),
            )
            ack = await writer.update_prior_note(
                note["key"], expected_version=note["version"]
            )
        save(Path(directory) / "standalone-writeback-NOTE-ack.json", ack)
    finally:
        await writer.close()
    after = await fresh_snapshot(c["key"], c["library"], "user")
    n.require(n.semantic(after["parent"]) == n.semantic(before["parent"]))
    found = [child for child in after["children"] if child["key"] == note["key"]]
    n.require(len(found) == 1)
    n.verify_note(found[0], c)
    n.require(found[0]["version"] == ack["last_modified_version"] > note["version"])
    n.require(
        {
            child["key"]: child["data"]
            for child in after["children"]
            if child["key"] != note["key"]
        }
        == {
            child["key"]: child["data"]
            for child in before["children"]
            if child["key"] != note["key"]
        }
    )
    save(Path(directory) / "prior-note-after.json", after)
    verify(directory, c)
    return {
        "status": "written-verified",
        "note_key": note["key"],
        "created_note": False,
        "updated_prior_note": True,
    }


def verify(directory, c):
    from millefeuille.domain.parallel_stage_receipts import checked
    from millefeuille.domain.pipeline_receipts import admission_records

    root = Path(directory)
    intent_path = root / "standalone-writeback-NOTE.json"
    intent = checked(_ref(intent_path))
    note = original(c["run"])
    n.require(intent["schema"] == "millefeuille-native-prior-note-update/v1")
    n.require(
        intent["status"] == "prior-note-cas-intent" and intent["create_note"] is False
    )
    n.require(
        intent["note_key"] == note["key"]
        and intent["expected_note_version"] == note["version"]
    )
    n.require(intent["payload"] == c["payload"][0])
    before = checked(intent["before"])
    actual = next(child for child in before["children"] if child["key"] == note["key"])
    n.require(actual["data"] == note["data"] and actual["version"] == note["version"])
    records = admission_records(intent_path)
    n.require(records and records[-1]["state"] == "DISPATCH_RESERVED")
    n.require(sum(r["state"] == "DISPATCH_RESERVED" for r in records) == 1)
    ack = checked(_ref(root / "standalone-writeback-NOTE-ack.json"))
    n.require(ack["status"] == 204 and ack["note_key"] == note["key"])
    after = checked(_ref(root / "prior-note-after.json"))
    n.require(n.semantic(after["parent"]) == n.semantic(before["parent"]))
    n.require(len(after["children"]) == len(before["children"]))
    found = next(child for child in after["children"] if child["key"] == note["key"])
    n.verify_note(found, c)
    n.require(found["version"] == ack["last_modified_version"] > note["version"])
    n.require(
        {
            child["key"]: child["data"]
            for child in after["children"]
            if child["key"] != note["key"]
        }
        == {
            child["key"]: child["data"]
            for child in before["children"]
            if child["key"] != note["key"]
        }
    )
    return note["key"]
