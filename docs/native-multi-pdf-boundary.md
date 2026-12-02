# Native multi-PDF item boundary

This is a product library boundary for the existing C4 `NativeStageDriver` item
worker, not another batch coordinator or a CLI launcher. No batch, selection,
credential configuration, final classifier, reviewer, publication or retirement
implementation is replaced. These modules introduce **new schemas**. Canonical
manifest, OCR, clean-science, note, revision, native binding and fixed native
epoch-retention consumers explicitly dispatch on that typed multi schema;
singleton and original85 qualified readers retain their existing branch.

## Input and custody

`multi_pdf_intake.prepare_members(row, prior=None) -> tuple[MemberSpec, ...]` is
pure. `row` has `item_key`, `attachments` (each has `attachment_key`,
`reading_group`, `expected_pdf_md5`, optional `expected_pdf_size` and
`expected_pdf_sha256`), and distinct `reading_groups`. This accepts the actual
full-scope projection without giving historical versions current authority.
`prior` is an optional attachment-key to SHA256 constraint map, **not** permission
to adopt or retry any provider effect.

Before live work, form `{**projected_parent, "item": fresh_parent_envelope,
"children": complete_fresh_child_envelopes}`. All PDF children must exactly equal
the projected membership. The refresh producer must retain the genuine complete
child result; this module cannot prove a server pagination census from a caller
supplied list. Fresh enclosure length, accepted MD5, parent relation, library,
attachment version, imported-file/URL type and canonical filenames are checked.

Construct `MultiPDFScope(run, store, row, prepare_members(row, prior))` using the
existing caller-created native run, whose paper namespace is
`LIBRARYTYPE-LIBRARYID-ITEMKEY/runs/32hex`. Run/selection/recovery/retained-source
admission remains the C4 owner's responsibility. `initialize_scope(scope)` writes
`multi-intake.json` only inside the caller's existing live native item capability.
Every effectful entry point checks `parallel_item_scope.require_current`, the
matching item, resource floor, and immutable selection. No capability is minted,
serialized, accepted from JSON, or replaced by a permissive callback.

Bounds: 2 to 32 members, 1 to 32 reading groups, existing 128,000,000-byte original
PDF limit per member, 512 KiB joined scientific source, existing 50,000-character
final scientific summary and 2 MiB independent-review request limits. A complete
review that does not fit must fail, never drop members. Existing spending,
request admission, deadline, credential, effect and chunk limits still apply.

## Intake calls inside the existing item worker

1. `await acquire_member(member, scope) -> dict`: ordinary existing safe Zotero
   GET with its discovery credential route, no alternate HTTP/credential path.
   Sources are `paper/members/ATTACHMENT/original.pdf`, individually verified for
   fresh size, accepted MD5 and SHA256, with immutable member download records.
   A missing previously recorded original is held, not silently reacquired.
2. `extract_member(member, scope) -> dict`: existing `direct_mistral.extract_pdf`
   and its chunk planner/transport, requesting **mistral-ocr-latest**. Each member
   uses `run/ocr-members/ATTACHMENT/direct-mistral`. Completed effects are fully
   verified before reuse. Existing partial/unknown reservations are not retried
   under a different namespace. The existing `max_ocr_requests` budget is consumed
   across the WHOLE parent, not reset for each attachment (hard cap 64).
   Successful receipts bind every upload intent,
   provider file ID, OCR intent, raw response and matching successful cleanup;
   chunk receipts retain distinct effect IDs and page offsets.
3. `join_ocr_members(scope, receipts) -> dict`: requires the exact full member set,
   verifies originals and receipts, reuses
   `write_source_pack_from_recovered_pdfs`, `aggregate_source_hash` and typed
   `SourceScopeMember/MultiSourceScope`. No single `source.pdf` is fabricated.
   Source-pack members remain separate under deterministic `sources/*.pdf` refs.
   The older writer's fixed `fixture-recovered-pdf` **method identifier** remains
   in its v0.2 manifest for compatibility; this is not a claim the inputs are
   synthetic. Each record adds actual native origin, selection SHA and fresh
   MD5/size/SHA verification strength. Native intake and OCR receipts are the
   authoritative current provenance.

New OCR schema: `millefeuille-mistral-ocr-multi-evidence/v1`, written to
`run/multi-ocr/evidence.json`. It binds the entire source scope, member downloads,
requested and returned model identities, raw response/fulltext refs, settled
member/chunk effects, and explicit attachment/local-page/global-page/reading-group
mapping. Every page retains its own text hash and attachment/page/line locators.
`run/multi-ocr/fulltext.md` has explicit source headings, and
`run/multi-ocr/readings/GROUP.md` keeps each distinct reading group separate.
This schema never claims native embedded-text extraction.

`verify_member_ocr(member, direct_mistral_dir, source_descriptor)` is provider-free
and does not confer scientific adequacy or reuse authority. It can authenticate
real legacy OCR while correctly leaving the weak-source gate intact.
`verify_ocr_join(scope)` recomposes all text/maps and source/effect bindings
read-only using descriptor-anchored O_NOFOLLOW/O_NOATIME reads.

Member failure is an item-local exception. The C4 driver must retain completed
members and continue unrelated items. Its existing reconciliation path decides
whether a partial member may continue. These modules do not clear holds or
reinterpret the whole parent as UNKNOWN because one member failed.

## Scientific interfaces

`multi_pdf_science.analyze_scope(scope) -> dict` calls existing
`clean_evidence.analyze` once per distinct reading group, retaining original
member/page headings. Its own request reservation, admission, raw response,
provider request ID and scientific artifacts remain in
`run/analysis/readings/GROUP/`. It requires the supported native OpenClaw ChatGPT
OAuth bridge and verifies the exact bridge receipt and subscription endpoint;
there is no API-key, proxy or custom executor fallback. No classifier is called.
Completed groups are authenticated before reuse; partial group calls are held
for existing native reconciliation, never automatically replayed.

`project(run, revision=0) -> dict` independently authenticates all member OCR,
reading requests and outputs. It returns the existing five scientific fields
(`paper_id`, `source_sha256`, `summary`, `source_spans`, `provenance`), with an
aggregate source identity, member/page locators, explicit group-labeled summaries
and complete group/model response provenance. Revision 1 readback verifies the
existing native correction request/response and exact parent-source lineage;
it does not introduce another correction transport.

`seal_multi_science(run) -> dict` publishes `multi-science-seal.json` and returns
`{schema, run_dir, seal: {path, sha256, byte_size}}`. It seals exact whole-member
membership, sources, page/group map, request/response/effect/cleanup artifacts,
science and local retention census. It is **science-ready, not scientific PASS**.
`verify_multi_science(reference) -> dict` rechecks exact bytes, the entire required
artifact census and semantics with no network, model call or writes.

`review_materials(run, revision=0) -> dict[str, Path]` supplies all original member
OCR/table payloads, whole source/group maps and per-group science. The parent
uses this in existing `independent_review.prepare_review_request` in place of
its singleton-only source map. Keep its unchanged instructions, request budget,
hash binding, exact note/payload reads, PASS/REVISE/HOLD validation, correction
limit, reservation and effect custody. **No review verdict is produced here.**

`scientific_note(run, final, revision=0) -> (identity, html, payload)` is a pure
note producer for the existing note/review/writeback path. `final` must already
be authenticated by the existing Decision API stage. It discloses group/member
identity, MD5/SHA/bytes/pages, actual OCR model, cleanup, group scientific provider
request IDs and response hashes. It never substitutes an aggregate for a single
PDF hash or claims review acceptance. Revision 1 keeps original group provenance.

## Retention and required parent wiring

`retention_members(reference) -> tuple[dict, ...]` verifies the seal and returns
**every local original copy**: downloaded member, source-pack member and existing
OCR transport's retained original. Existing chunk request bytes are memory-only,
so nonexistent derived `source.pdf` files are never invented. Each descriptor
has attachment/group, path, SHA256, size and original MD5/SHA identity. This is
not a deletion grant. Existing retention must freshly verify every original's
remote identity and preserve its journal/custody/no-last-recovery-path checks.

## Existing native stage integration

`NativeStageDriver.produce_intake(row,args)` selects typed multi
`execute_native_intake(row,args)` **inside the existing native intake capability**.
It validates `full_scope_selection.bindings_for_row`, preserves the genuine raw
parent/complete-child transcript, creates the existing finite initial-paper
reservation/selected/download-started transaction, and executes member download,
Mistral extraction, group science and both the multi seal and existing canonical
deferred-science seal. It creates no executor, queue, launcher or callback token.
The scopeauthor-owned ordinary caller must select this producer for multi rows
inside its existing `staged['intake']` context; tag-free singles retain their
separate ordinary producer. Exact source/custody registration is owned by that
same existing ordinary_retained implementation, not replaced here.

`manifest_lineage.validate` and `completed_ocr.resolve/review_paths` dispatch the
new typed source map. `clean_evidence.project`, `scientific_revision.science_path`
and `scientific_note.prepared_note` dispatch the aggregate science and correction
paths. `clean_final.prepare` accepts the frozen `registry_snapshot` already
required by the existing epoch classifier; its original default registry and
content/identity checks are unchanged. Native final classification remains the
Decision API, and GPT taxonomy text/review/correction use supported OAuth only.

Existing independent review receives the complete raw member/table records and
current corrected scientific projection without overwriting revision 1 with the
original summary. The existing exact verdict/correction, item CAS, epoch
freshness, unknown-effect, note journal and independent readback checks remain
in place. The native note writer rechecks every selected attachment. Fresh render
and publication snapshots must retain the exact complete selected PDF membership,
not just one preferred member.

## Authenticated post-retirement closure

The **existing fixed** `parallel_stage_receipts` native epoch successor producer
and reader now dispatch typed multi. Before unlink it authenticates every local
original's physical custody and the exact 3*N descriptor set, every member's fresh
remote metadata/download MD5/SHA/size check, source pins, actor, native readback,
07 intent and genuine PREUNLINK successor. Originals cannot be retired using a
self-hashed descriptor list or by replacing an aggregate hash with one PDF hash.

`standalone_retention._pdf_paths`, `_pdf`, `_cloud`, `_receipt` and
`source_identity(binding,path)` dispatch per physical member identity. The native
retention body keeps its existing intent, fsync, preunlink revalidation and
no-last-recovery-path controls. `verify_source` allows an absent physical source
only if that same fixed authenticated native PREUNLINK/07 successor verifies its
exact member/path/hash/size. This spans the already-authorized unlink-to-durable08
window but **does not claim completion**. `validate_epoch_completed_retention`
separately requires the genuine durable08, all absent physical originals, the
same cloud readback, exact intent hash, authentic source provenance and the full
native review/publication/readback chain. No boolean or injected callback can
explain absence. The multi science seal and scientific projection can therefore
be independently read after that genuine retirement, without a synthetic PDF,
synthetic receipt, new helper runner or credential refresh dependency.

Interrupted group analysis with an authenticated existing request AND settled
response can be projected through the same existing clean analyzer without a
new provider call. Missing/unknown responses remain held under the existing
native reconciliation authority; changing the directory never authorizes retry.

No live acceptance is claimed. Offline evidence uses the real 94-parent input
projection (six multi parents, 15 attachments, 11 distinct groups), six genuine
retained PDFs and genuine settled legacy OCR. No synthetic fixtures, provider
calls, private-state writes, credential changes or external writeback were used.
