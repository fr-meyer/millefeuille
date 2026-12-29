# Deferred scientific processing

The module interfaces are preserved:

- `python -m millefeuille.cli.deferred_batch --permit PATH --total-slots 2 --plan`
- Omit `--plan` only with explicit current execution approval.
- `python -m millefeuille.cli.finalize_deferred --receipt PATH --taxonomy-store PATH`
- Add `--live` for exactly one ordinary classification/export attempt.
- Add both `--live --writeback`, with the actual seed taxonomy supplied through
  repeated `--historical-taxonomy`, for normal independent scientific review,
  bounded revision, one-note publication, tag completion and fresh readback.

Verification/help never opens credentials or providers. Verification is strict
science-ready verification, not recovery or independent remote readback. Completed
or attempted finalization cannot be replayed. Local PDFs are always retained.

## Ordinary parallel permits

The prospective schema is `millefeuille-ordinary-parallel-permit/v2`. It is a
separate ordinary contract, not an upgrade or grant conversion. The implementation
validates operator-provided records; it does not create approvals or new grants.

Required scope includes: numeric user library, exact initialized taxonomy store,
new owned output directory, `PAUSE` at that directory, exact tag, ordered unique
selection (1–24 papers), explicit writeback choice, one revision round, no cleanup
or automatic retry, one-hour maximum validity and complete package source pins.
Each selected row carries its actual queue-row hash and exact attachment key,
parent/attachment versions, PDF byte size and MD5. The unchanged ordinary intake
compares those against fresh parent/attachment metadata and downloaded PDF bytes.

The queue snapshot, initial current taxonomy snapshot and approval authority are
immutable path/SHA-256 references. Historical taxonomy paths have explicit hashes.
The authority schema is `millefeuille-ordinary-parallel-authority/v1`, with explicit
owner/approval, matching library/output/store/ordered keys and allowed stages. Its
scope hash is the canonical JSON digest of the permit excluding `authority`. It
also references an actual owner approval whose owner and scope digest must match.
No historical budget/grant engine is imported. Ordinary owner/provider limits are
not advertised as provider-enforced monetary hard caps.

Science uses genuinely concurrent ordinary `process --defer-final` cores in finite
waves. Two total slots means two science workers, not a renamed serial pipeline.
The parser accepts the historical 2–5 capacity range; effective science workers
are capped at four by the existing resource model. Finals run serially, after the
whole science wave drains, under the existing shared taxonomy/final lane. Capacity
above two additionally requires a genuine same-source two-slot result with actual
science-stage overlap, completed final receipts and independent remote readback;
a historical boolean claiming acceptance is insufficient.

One invocation owns one generation-pinned native credential session. Thread-local
borrower views serialize access to its mutable metadata/cache/clocks. Workers do
not reopen or close credentials and cannot borrow writeback credentials. The
unchanged clean intake still preflights the Decisions key; classification itself
runs only in the serial final lane. Credentials close only after executor drain.

Global failure, UNKNOWN or PAUSE stops new admissions. A context-local deny-only
shared event also fences existing core admission checks when writing PAUSE fails.
Already-dispatched effects are drained, not killed. Immutable attempt, per-item
hold and existing request/publication journals prohibit automatic replay. An
ineligible document is a separate pre-provider outcome, not successful processing.

## Historical compatibility and acceptance ceiling

`millefeuille-parallel-permit/v1` is observation-only with `--plan` and cannot be
executed as ordinary authorization. V1 science receipts can be inspected when
otherwise valid but cannot authorize new ordinary finalization. Fresh public seals
use `millefeuille-deferred-science/v2` with package code/data pins; live finalization
rejects legacy receipts before opening any credential scope.

Source/import/packaging/help and existing-artifact verification are not actual
multi-paper processing acceptance. Real overlapping science and final publication
must be separately authorized and observed; no such run is implied by this port.
