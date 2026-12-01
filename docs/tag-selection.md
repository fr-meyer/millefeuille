# Exact input-tag selection

Input filtering is a read-only library query, not output tag mutation. The public
frontdoor owns operator intent and the one existing invocation credential scope.
This module starts no OCR, SDK, provider, taxonomy, note, tag or recovery action.
It does not create execution permits or settle prior attempts.

## Public reusable API

`millefeuille.domain.tag_selection`

- `capture_retained_scope(*, library_id, roots, taxonomy_store,
  excluded_keys=(), taxonomy_stores=())`: deny inventory of explicitly declared
  ordinary output roots and stores. Existing roots/store directories are required.
  Supply all retained roots/stores in the declared execution scope. Every paper
  directory, HELD/FINAL-HELD/UNRESOLVED marker, ownership fence and successor is
  excluded, regardless of whether its last outcome is known. Fence output roots
  must also be declared. This is not universal discovery of private filesystems.
- `await select_tagged(*, tag, library_id, selection_limit, scan_limit,
  retained_scope, exclude_tags=(), page_size=100, child_limit=1000)`: GET-only
  user-library enumeration. The invocation library must equal ZOTERO_LIBRARY_ID.
  Fetches every bounded query page before deterministic parent-key ordering.
- `ordinary_bindings(selected, *, tag, library_id)`: validates a genuine ordinary
  selected record and returns exact ordinary per-item expectations. This function
  alone does not prove current enumeration completeness or exclude retained work.
- `save_selection(path, snapshot)`: exclusive private local snapshot, no overwrite.
- `load_selection(path)`: bounded private local read and commitment check, no GET.
- `validate_selection(snapshot, *, tag, library_id, selection_limit, scan_limit,
  retained_scope, exclude_tags=(), page_size=100, child_limit=1000)`: exact frozen
  bounds/scope and local inventory revalidation. Rejects incomplete enumeration.

All are exported by `millefeuille.domain.tag_selection`. Errors are ValueError
family (including existing ProcessError, writeback and contract validators), not
permission to skip integrity/credential failures or retry an unknown operation.

## Selection and PDF policy

The tag is compared as an exact string on every parent. A tag starting with '-'
or containing '||' uses bounded unfiltered top-level enumeration followed by
local exact matching, avoiding server expression semantics. Extra query rows are
reported separately. A scan limit is a hard enumeration cap, never an assumption
that the first page is complete. Page size (1..100), selection total (1..10000),
scan bound (selection total..10000), child bound (1..10000), batch wave size and
runtime paper concurrency are different controls.

Every page requires Total-Results and Last-Modified-Version. Missing/inconsistent
metadata, repeated page keys or library mutation deny the whole selection.
Selected parents and attachments are GET again and strictly checked for user
library, key, version, parent ownership, PDF size and lowercase MD5. Complete
child pagination precedes PDF admission. Missing/multiple PDFs are explicitly
skipped; linked/non-stored PDFs are skipped. The existing exactly-one-PDF policy
is preserved. Distinct parent keys and distinct PDF MD5/size identities are
required. Every retained run selection is inventoried independently of manifest
existence. Its validated MD5/size remains a deny identity even when no source SHA
is known (the value is null, never invented). Existing source.pdf is streamed
through a no-follow stable file descriptor: actual size, MD5 and SHA256 must agree
with the exact manifest source.ref, selection_ref, run, parent, attachment and
versions. JSON hashes alone are not PDF custody. Directory/file identities bind
the declared roots, stores, paper/run directories and custody records.

Unproved missing/malformed manifest, uncovered PDF absence, conflicting
relationships or unknown retained identity remain unresolved holds. Expected
completed historical retention is not corruption and does not require restoration. capture_retained_scope can describe
these observations, but alias_eligibility_complete=false makes selector and
validator refuse ALL candidate eligibility before any credential/network use.
This does not settle or retry a held paper. Completed and UNKNOWN parents and
known PDF aliases remain denied. No retained-source uncertainty becomes absence.

Top-level roots/stores are opened from filesystem root by descriptor-relative
O_DIRECTORY|O_NOFOLLOW traversal of every normalized absolute path component.
Normalization is lexical (abspath), never symlink-following resolve(). Ancestors
are traversed without O_NOATIME; the final enumerated directory retains it. Each
intermediate descriptor closes after opening its child, or on an exception. The
final descriptor transfers to the existing custody context and remains open
through its yield and final before/after checks, including failed custody checks.
Descendants continue to open relative to their already anchored parent descriptor.
Enumeration charges one shared budget before retaining each entry, reading each
file or recording evidence.
Only already-bounded entries are sorted. Limits:10000 entries and record
reservations,8MB metadata I/O,8MB evidence reservations,2MiB per JSON file,
50MB per PDF,512MB total PDF I/O. Overflow refuses; never omit roots or truncate
to obtain executable inventory. PDFs stream in64KiB chunks, not temporary files.
On supporting systems no-atime read flags also preserve read-access metadata.
All old pre-custody scope commitments must be recaptured, not upgraded by hand.

The existing ordinary discovery route now enumerates children to the finite10000
bound too, instead of rejecting a valid bulk-selected paper above ten children.
It keeps exact raw page bodies plus the derived full children list. Parent proof
uses the existing parent-only projector; child envelopes use existing ordinary
identity/version semantics, never a fake parent proof.

## Frozen snapshot contract

Schema: `millefeuille-tag-selection/v1`. Includes bounds, exact tags, library,
retained scope, full observed page bodies/hashes and metadata, candidate parent /
attachment / children records, skipped reasons, query-rejected rows and counts.
Candidate entries contain item_key and a real `identity` dictionary accepted by
`deferred_batch.process_args(config, row, deferred=True)`:

- attachment_key and expected_attachment_key (same actual key)
- expected_item_version and expected_attachment_version
- expected_pdf_size and expected_pdf_md5

Both key spellings are checked by the ordinary intake. Source inspection found
that the released worker handoff names expected_attachment_key while its actual
intake used attachment_key only; supporting/checking both closes that ABI gap.
Candidate top-level expectations mirror this dictionary. expected_source_sha256
is null for a fresh undownloaded PDF, not an invented SHA. Download verification
and later core SHA256 production remain ordinary pipeline responsibilities.

Complete counts satisfy matched = selected + skipped + unprocessed. matched is
exact tagged parent count, query_total is the server query population, and
query_rejected records non-parent/non-exact rows. unprocessed includes remaining
matching parents beyond the selection limit, whose PDF eligibility is unexamined.
Incomplete enumeration has zero candidates, matched/unprocessed null and a real
observed_matching lower bound plus exact query_total. It is never executable.
Empty complete enumeration is valid status empty, not processing success.

Snapshot commitments detect changes, not owner approval/authenticity. Inspection
and execution must bind the same snapshot reference and all bounds, revalidate
the local deny scope, and feed actual candidate identity into ordinary fresh
intake. Never use a fresh output directory as evidence that old work is absent.
Retained-state changes caused by this invocation need the frontdoor's existing
per-item/current-attempt guard, not a blanket call to full pre-run scope equality
after the first paper has legitimately reserved its directory.

## Qualification ceiling

No network or credentials were used while authoring. Real retained selected
records, independently streamed retained PDFs and output/store metadata qualify
identity, custody and exclusion consumers only.
Live multi-page Zotero behavior, actual new frozen selection creation, installed
unified CLI execution and full parallel publication/readback remain unproved here.
No synthetic pages, grants, positive selections or provider outcomes were made.

## Historical retention compatibility (deny-only)

A missing PDF can be covered only by the exact qualified legacy17-pin or
clean20-pin retention shape. The pure retained_provenance adapter reads original
records through the same anchored reader/shared inventory budgets. It never calls
retain, cloud/download, credential or provider routes. Every original artifact
pin is independently read, not accepted from a self-consistent declaration.

The proof binds manifest/reservation/selected raw bytes, run/library/parent/PDF
attachment and versions, original06 source identity, actual08-to-07 raw hash,
both cloud receipts and the exact two declared PDF absences. The historical
attachment_md5/bounded-download receipt contract is validated as originally
written, without changing its binding digest or inventing current-PDF custody.
Current source_md5 receipts reuse their existing pure validator. OCR, analysis,
scientific evidence and clean final/installation/registry/lock relationships
must agree. Unsupported shapes, incomplete pins or conflicting provenance remain B
holds. No assertion of current independent PDF bytes follows from old receipts.

historical_retention entries explicitly identify historical-completed-retention
provenance, source SHA, original pins, negative PDF census and
current_pdf_custody=false. The parent keys and known PDF aliases remain excluded.
A second pass can cover an early UNKNOWN asset alias only when its immutable
original selection bytes and library/parent/attachment/versions/MD5/size exactly
match a fully proved full-SHA asset. Only the exact two-file selected/start shape
with its original reservation qualifies. UNKNOWN stays visibly UNKNOWN-held in
unknown_attempts; downloaded bytes and settled effects are never asserted.

All file records remain ordinary hash/custody records and all negative census
parent directories remain immutable retained-directory records, preserving the
ordinary retained callback and SDK retained_guard schema. Extra provenance is
observation, never approval. Source membership automatically includes the new
Python module; a new exact installation must still be independently qualified.

The shared8MB metadata I/O, per-file and other caps are unchanged. Hashing
opaque provider artifacts is still metadata I/O, not relabeled PDF I/O. Complete
full-scope proof may hit a real guard; this must stop without returning a
truncated executable observation. Do not split/omit roots, use sample coverage
as whole-scope evidence, silently raise caps, or restore timestamps/old PDFs.
