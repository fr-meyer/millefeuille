"""One additive reviewed tag, without note creation or automatic retry.

The old argument shape is retained. Current public note/review evidence replaces
campaign snapshots and hardcoded versions. Planning is entirely local.
"""

import asyncio
import hashlib
import time

from millefeuille.credentials import credential_value
from millefeuille.domain import standalone_writeback as n

PREFIX = "standalone-taxonomy-tags"


def _paths(c):
    return {
        role: c["paper"] / (PREFIX + suffix + ".json")
        for role, suffix in (
            ("intent", "-intent"),
            ("ack", "-ack"),
            ("result", "-result"),
            ("unresolved", "-unresolved"),
        )
    }


def _pdf(c):
    source = c["paper"] / "source.pdf"
    if source.exists():
        raw = n.read_bytes(source, 50_000_000)
        original = c["attachment"]["data"]
        n.require(
            raw.startswith(b"%PDF-") and n.sha(raw) == c["entry"]["source_sha256"]
        )
        n.require(
            hashlib.md5(raw, usedforsecurity=False).hexdigest() == original["md5"]
        )
        manifest = n.load(c["paper"] / "manifest.json")
        n.require(len(raw) == manifest["source"]["byte_size"])
    else:
        from millefeuille.domain.standalone_retention import (
            validate_completed_retention,
        )

        proof = validate_completed_retention(c["run"])
        n.require(proof["source"]["sha256"] == c["entry"]["source_sha256"])


def child_data(children):
    n.require(len({value["key"] for value in children}) == len(children))
    return {value["key"]: value["data"] for value in children}


def prepare(run_dir, item_key, library_id, approval_manifest, tag):
    from millefeuille.cli.standalone_writeback import prepare as note_context
    from millefeuille.domain.request_recovery import _normal_stage_scope, _root

    run = n.safe_path(run_dir)
    _normal_stage_scope(_root(run))
    n.require(type(tag) is str and 1 <= len(tag) <= 255 and tag == tag.strip())
    n.require(not any(ord(char) < 32 or ord(char) == 127 for char in tag))
    c = note_context(run, item_key, library_id, approval_manifest)
    _pdf(c)
    approval = n.load(n.safe_path(approval_manifest))
    if approval["schema"] == "millefeuille-standalone-note-approval/v1":
        registry = n.load(run / "taxonomy.json")
        classification = n.load(run / "analysis/classification.json")
        matches = [
            entry
            for entry in registry["entries"]
            if entry["entry_id"] == classification["primary_entry_id"]
        ]
        n.require(len(matches) == 1)
        selected = matches[0]
        n.require(selected["level"] == 2 and selected["status"] == "active")
        n.require(tag == selected["label"])
        final_ref = {
            "classification": n.sha(n.read_bytes(run / "analysis/classification.json")),
            "registry": n.sha(n.read_bytes(run / "taxonomy.json")),
        }
    else:
        from millefeuille.domain.clean_final import directory, verify
        from millefeuille.domain.clean_final import prepare as final_context

        context = final_context(
            run, c["entry"]["taxonomy_store"], revision=c["entry"].get("revision", 0)
        )
        final = verify(context)
        n.require(tag == final["label"])
        root = directory(run, context.get("revision", 0))
        journal = root / "writeback"
        if (journal / "intent.json").exists():
            n.require((journal / "verified.json").exists())
        final_ref = {
            "final": n.sha(n.read_bytes(root / "final.json")),
            "binding_sha256": context["binding_sha256"],
        }
    receipt = n.load(c["paper"] / "standalone-writeback-NOTE-result.json")
    intent = n.load(c["paper"] / "standalone-writeback-NOTE.json")
    n.require(receipt["status"] == "written-verified")
    n.require(receipt["binding"] == intent["binding"] == c["binding"])
    n.require(intent["parent_before"]["data"] == c["original"]["data"])
    n.require(n.semantic(receipt["parent_after"]) == n.semantic(c["original"]))
    n.require(intent["payload"] == c["payload"])
    n.verify_note(receipt["note"], c)
    n.require(receipt["note_key"] == receipt["note"]["key"])
    n.require(receipt["note_version"] == receipt["note"]["version"])
    n.require(receipt["attachment_after"]["data"] == c["attachment"]["data"])
    children = child_data(receipt["children_after"])
    n.require(children.pop(receipt["note_key"]) == receipt["note"]["data"])
    n.require(children == child_data(intent["children_before"]))
    c.update(
        tag=tag, note_receipt=receipt, approval_path=n.safe_path(approval_manifest)
    )
    c["tag_binding"] = n.digest(
        {
            "operation": PREFIX,
            "artifact_binding": c["binding"],
            "tag": tag,
            "final": final_ref,
            "note_receipt": n.digest(receipt),
            "approval_sha256": n.sha(n.read_bytes(c["approval_path"])),
        }
    )
    return c


def same_tags(actual, expected):
    return sorted(n.canonical(tag) for tag in actual) == sorted(
        n.canonical(tag) for tag in expected
    )


def _plan(existing, tag):
    n.require(type(existing) is list)
    n.require(
        all(type(value) is dict and type(value.get("tag")) is str for value in existing)
    )
    n.require(len({value["tag"] for value in existing}) == len(existing))
    return (
        list(existing)
        if any(value["tag"] == tag for value in existing)
        else [*existing, {"tag": tag}]
    )


def _accepted(actual, planned, tag):
    # Zotero can add type:0 only to the newly added manual tag. All old tag
    # dictionaries, including their types, must remain byte-semantically equal.
    normalized = [
        dict(value, type=0) if value == {"tag": tag} else value for value in planned
    ]
    n.require(same_tags(actual, planned) or same_tags(actual, normalized))


class TagTransport(n.Transport):
    async def patch_tags(self, path, tags, version):
        remaining = self.deadline - time.monotonic()
        n.require(remaining > 0)
        async with asyncio.timeout(min(30, remaining)):
            # Revalidate the invocation-owned pinned generation at the wire handoff.
            # No new session/refresh or replacement of the client's cached key.
            n.require(
                credential_value("ZOTERO_WRITE_KEY", stage="writeback")
                == self.client.headers["Zotero-API-Key"]
            )
            async with self.client.stream(
                "PATCH",
                "https://api.zotero.org" + path,
                json={"tags": tags},
                headers={"If-Unmodified-Since-Version": str(version)},
            ) as response:
                n.require(response.status_code == 204)
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    n.require(size <= n.CAP)
                modified = int(response.headers["Last-Modified-Version"])
                n.require(modified > version)
                return modified


async def _permissions(client, c, writable=False):
    metadata, _ = await client.request("GET", "/keys/current")
    n.require(str(metadata["userID"]) == c["library"])
    access = metadata["access"]["user"]
    n.require(access.get("library") is True)
    n.require(access.get("write") is True if writable else access.get("notes") is True)


async def _snapshot(reader, c):
    base = "/users/" + c["library"]
    values = {}
    for name, key in (
        ("parent", c["key"]),
        ("attachment", c["entry"]["attachment_key"]),
        ("note", c["note_receipt"]["note_key"]),
    ):
        value, _ = await reader.request("GET", base + "/items/" + key)
        n.item_identity(value, key, c["library"])
        values[name] = value
    values["children"] = await n.inventory(reader, base, c["key"])
    for child in values["children"]:
        n.item_identity(child, child["key"], c["library"])
    n.verify_note(values["note"], c)
    n.require(values["note"]["data"] == c["note_receipt"]["note"]["data"])
    n.require(values["attachment"]["data"] == c["attachment"]["data"])
    n.require(
        child_data(values["children"])
        == child_data(c["note_receipt"]["children_after"])
    )
    return values


def _verify(after, before, tags, version):
    def preserved(item):
        return {key: value for key, value in n.semantic(item).items() if key != "tags"}

    n.require(preserved(after["parent"]) == preserved(before["parent"]))
    n.require(same_tags(after["parent"]["data"]["tags"], tags))
    n.require(
        after["parent"]["version"] == after["parent"]["data"]["version"] == version
    )
    for name in ("attachment", "note"):
        n.require(after[name]["data"] == before[name]["data"])
    n.require(child_data(after["children"]) == child_data(before["children"]))


def _admit(c):
    from millefeuille.domain.pipeline_guards import check_pause
    from millefeuille.domain.pipeline_resources import admit
    from millefeuille.domain.postrun_reuse import forbid_new_provider
    from millefeuille.domain.request_recovery import _normal_stage_scope, _root

    _normal_stage_scope(_root(c["run"]))
    forbid_new_provider()
    output = c["paper"].parent
    check_pause(output / "PAUSE")
    n.require(not (c["run"] / "UNRESOLVED.json").exists())
    n.require(not (output / ("UNRESOLVED-" + c["key"] + ".json")).exists())
    admit(c["run"], c["entry"].get("taxonomy_store", c["run"]))


def _local(c):
    paths = _paths(c)
    n.require(not paths["unresolved"].exists())
    if paths["intent"].exists():
        intent = n.load(paths["intent"])
        n.require(intent["schema"] == "millefeuille-standalone-taxonomy-tags/v2")
        n.require(intent["binding"] == c["tag_binding"])
        n.require(type(intent["maximum_patch_calls"]) is int)
        n.require(intent["maximum_patch_calls"] == 1)
        n.require(intent["note_creation_permitted"] is False)
        n.require(paths["ack"].exists() and paths["result"].exists())
        ack = n.load(paths["ack"])
        result = n.load(paths["result"])
        n.require(ack["schema"] == "millefeuille-standalone-taxonomy-tags-ack/v2")
        n.require(result["schema"] == "millefeuille-standalone-taxonomy-tags-result/v2")
        n.require(ack["binding"] == intent["binding"] == result["binding"])
        n.require(type(ack["version"]) is int and type(result["version"]) is int)
        n.require(ack["version"] == result["version"])
        for record in (ack, result):
            n.require(type(record["patch_attempts"]) is int)
            n.require(record["patch_attempts"] == 1)
        n.require(result["before"] == intent["before"])
        n.require(result["independent_remote_readback"] is True)
        n.require(result["note_creation_permitted"] is False)
        n.require(result["status"] == "tagged-verified")
        n.require(result["binding"] == c["tag_binding"])
        n.require(result["intent_digest"] == n.digest(intent))
        planned = _plan(intent["before"]["parent"]["data"]["tags"], c["tag"])
        n.require(intent["tags"] == planned)
        _accepted(result["tags"], planned, c["tag"])
        _verify(result["after"], intent["before"], result["tags"], result["version"])
        n.require(result["version"] > intent["before"]["parent"]["version"])
        return result
    n.require(not paths["ack"].exists() and not paths["result"].exists())
    return None


async def execute(c, live=False):
    previous = _local(c)
    if not live:
        return {
            "status": "planned-read-only",
            "local_state": "verified-receipt-do-not-replay"
            if previous
            else "not-started",
            "write_calls": 0,
            "provider_calls": 0,
            "credentials_resolved": False,
            "independent_remote_readback": False,
        }
    _admit(c)
    deadline = time.monotonic() + 120
    reader = n.Transport(
        credential_value("ZOTERO_READ_KEY", stage="writeback"), deadline
    )
    writer = None
    reserved = False
    paths = _paths(c)
    try:
        await _permissions(reader, c)
        before = await _snapshot(reader, c)
        if previous:
            n.require(before["parent"]["data"] == previous["after"]["parent"]["data"])
            _verify(before, previous["before"], previous["tags"], previous["version"])
            return {
                "status": "already-tagged-verified",
                "write_calls": 0,
                "independent_remote_readback": True,
            }
        original = c["note_receipt"]["parent_after"]
        n.require(
            {
                key: value
                for key, value in n.semantic(before["parent"]).items()
                if key != "tags"
            }
            == {
                key: value
                for key, value in n.semantic(original).items()
                if key != "tags"
            }
        )
        prior = original["data"]["tags"]
        planned_original = _plan(prior, c["tag"])
        actual = before["parent"]["data"]["tags"]
        n.require(
            same_tags(actual, prior)
            or same_tags(actual, planned_original)
            or same_tags(
                actual,
                [
                    dict(value, type=0) if value == {"tag": c["tag"]} else value
                    for value in planned_original
                ],
            )
        )
        n.require(before["parent"]["version"] >= original["version"])
        planned = _plan(actual, c["tag"])
        if same_tags(planned, actual):
            return await _independent(
                c, before, actual, before["parent"]["version"], written=False
            )
        _admit(c)
        current = prepare(
            c["run"], c["key"], c["library"], c["approval_path"], c["tag"]
        )
        n.require(current["tag_binding"] == c["tag_binding"])
        writer = TagTransport(
            credential_value("ZOTERO_WRITE_KEY", stage="writeback"), deadline
        )
        await _permissions(writer, c, writable=True)
        intent = {
            "schema": "millefeuille-standalone-taxonomy-tags/v2",
            "binding": c["tag_binding"],
            "before": before,
            "tags": planned,
            "maximum_patch_calls": 1,
            "note_creation_permitted": False,
        }
        n.save_new(paths["intent"], intent)
        reserved = True
        _admit(c)
        version = await writer.patch_tags(
            "/users/" + c["library"] + "/items/" + c["key"],
            planned,
            before["parent"]["version"],
        )
        n.save_new(
            paths["ack"],
            {
                "schema": "millefeuille-standalone-taxonomy-tags-ack/v2",
                "binding": c["tag_binding"],
                "version": version,
                "patch_attempts": 1,
            },
        )
        after = await _snapshot(reader, c)
        tags = after["parent"]["data"]["tags"]
        _accepted(tags, planned, c["tag"])
        _verify(after, before, tags, version)
        fresh = await _independent(c, before, tags, version, written=True)
        result = {
            "schema": "millefeuille-standalone-taxonomy-tags-result/v2",
            "status": "tagged-verified",
            "binding": c["tag_binding"],
            "intent_digest": n.digest(intent),
            "before": before,
            "after": fresh,
            "tags": tags,
            "version": version,
            "patch_attempts": 1,
            "independent_remote_readback": True,
            "note_creation_permitted": False,
        }
        n.save_new(paths["result"], result)
        return {
            "status": "tagged-verified",
            "write_calls": 1,
            "independent_remote_readback": True,
        }
    except BaseException:
        if reserved and not paths["unresolved"].exists():
            n.save_new(
                paths["unresolved"],
                {"binding": c["tag_binding"], "status": "needs-review-do-not-retry"},
            )
        raise
    finally:
        await reader.close()
        if writer is not None:
            await writer.close()


async def _independent(c, before, tags, version, *, written):
    reader = n.Transport(
        credential_value("ZOTERO_READ_KEY", stage="writeback"), time.monotonic() + 120
    )
    try:
        await _permissions(reader, c)
        fresh = await _snapshot(reader, c)
        _verify(fresh, before, tags, version)
        if written:
            return fresh
        return {
            "status": "already-tagged-verified",
            "write_calls": 0,
            "independent_remote_readback": True,
        }
    finally:
        await reader.close()
