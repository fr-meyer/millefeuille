# One ordinary full-pipeline command

```sh
millefeuille process --tag TAG --max-items 8 --batch-size 4 --concurrency 2 \
  --output-dir NEW_RUN --taxonomy-store EXISTING_STORE \
  --historical-taxonomy ACTUAL_SEED --retained-root PREVIOUS_RUN \
  --live --writeback
```

This public `process` route uses the ordinary native SDK/GCP credential path and
Decision API. Set the existing `ZOTERO_LIBRARY_ID` configuration for the user
library. Credentials are resolved by the existing invocation scope, never passed
as CLI values. The taxonomy store must already be initialized. Supply the actual
seed with `--historical-taxonomy` when its provenance requires it. `NEW_RUN` must
be a fresh ordinary output directory, not an old recovery/campaign root. A live
invocation creates it if needed (its parent must exist) and acquires its output
lock before the original retained-selection census. That same lock remains held
through worker drain, finalization and credential closure. The frozen census is
never refreshed to excuse a later mutation.

## Selection total, wave size and workers

- `--tag` is one exact **input** tag, distinct from additive **output** taxonomy
  tags. It is explicit for the batch route. `--exclude-tag` adds a repeatable exact
  input exclusion. There is no implicit whole-library selection.
- `--max-items` is the finite selected total, 1..1000. If omitted with
  `--batch-size 4`, total becomes four, never the old hidden one. Otherwise the
  legacy single-item default stays one.
- `--batch-size` is the finite wave size, 1..total, default total.
- `--concurrency` is actual simultaneous science workers, 1..min(4,wave), default
  min(2,wave). It is not a development-agent limit and not the selected total.
  Resource/expiry gates can refuse work, never silently market one worker as
  parallel. Final shared taxonomy/publication remains serialized.
- `--scan-limit` bounds discovery rows, 1..100000 and at least total, default
  10000. Complete paginated selection is required before execution. Incomplete
  discovery exits without executing any candidates. More matches than total
  are reported as unprocessed, not silently considered processed.
- Repeat `--retained-root` for other retained attempts, PDFs and held/UNKNOWN
  custody that must be excluded. The explicit output root and all roots indexed
  by the selected taxonomy store are included automatically. This is not a
  global private filesystem scan or authority to retry old work.

Supplying batch/worker/scan/exclusion/retained-root options selects the ordinary
batch route even with a total of one. Without those options or a total above
one, existing exact-item process/status semantics are preserved. Exact-item
identity options cannot be combined with batch selection. `--max-revision-rounds`
is 0 or1. `--memory-dir` receives every immutable classified revision, including
an accepted correction. Final results and completion verification bind the card
for the actually accepted revision; the initial card is preserved, not replaced.
`--memory-project-comment` is supported only by the explicit legacy-analysis-only
route. Normal clean/full paths reject it before credentials or paid work rather
than silently omitting the requested comment.

## Full means through independent readback

Bulk `--live` requires `--writeback`. Both flags express the current operator
intent, no hand-created approval JSON or copied historical grant is required.
The command creates immutable invocation intent/selection provenance, not a
fabricated owner-approval record. Advanced manifest/recovery commands retain
their separate strict authorization and no-replay gates.

Without `--live`, batch process performs only authenticated read-only selection
preview: no PDF download, OCR, native generation, taxonomy writes or Zotero
publication. Preview still needs valid existing library/read credentials and
existing declared directories, including the output root. It does not create a
directory or lock; preparing a live output namespace is not a preview side effect.

The shared existing coordinator performs:

1. Complete bounded input-tag pagination/eligibility, immutable parent and PDF
   identity/version/size/MD5 selection, retained and replay exclusions.
2. Exact ordinary per-item intake, source PDF download/retention and
   `mistral-ocr-latest` extraction. One credential owner spans discovery through
   readback; real workers borrow the same pinned generation without refresh.
3. Actual concurrent native scientific analysis in finite waves, using the same
   ordinary `_operate` core, not a private launcher or second executor.
4. Serial existing full finalization: Decisions classification, taxonomy
   assignment/export, any allowed correction, independent scientific review,
   additive taxonomy tags, intended scientific note and independent remote GET.
5. Per-item stage/effect/usage observations and whole-batch outcome. Selected,
   processed, published and independently read back are distinct counts.

The batch frontdoor rejects `--legacy-analysis-only`, `--defer-final`, executor
overrides and taxonomy-prior overrides. No full request is silently reported
successful at an analysis-only or deferred stop. Original/recovery PDFs remain
retained. Existing PAUSE, source/expiry/integrity/resource and UNKNOWN gates
stop new admission, drain dispatched workers and preserve journals. There is
no automatic retry; isolated typed pre-provider document refusals do not grant
permission to ignore unknown/provider/auth/integrity failures.

## Read-only terminal diagnostics

`millefeuille recovery-status --invocation PATH` observes an existing native
`result.json`, verifies its original intent/selection and continuation crosslinks,
and reports the original selected/held/not-admitted partition. It opens no
credentials and makes no provider or writeback calls. The diagnostic neither
reverifies remote publications nor proves actor death, clears PAUSE, reclassifies
old UNKNOWN holds, or grants continuation authority.

Admission-only PAUSE/credential-expiry refusals caught before a stage callback is
entered now retain its exact input descriptor as `not-admitted`. A stage-start
observation may already exist; it is not a provider intent. This prospective
distinction does not release any historical `held-do-not-replay` result. Exceptions
after entering the stage and integrity/unknown-effect failures remain fail-closed.
Structured stderr progress identifies membership, checkpoint seeding, epoch input
preflight and retained-custody admission without logging payloads or secrets.

One native command/worker stage can reuse bytes or SHA256 digests only after
reopening the file with the original no-symlink/no-atime/ownership checks and
matching all ten custody fields. Same-descriptor and named-path postchecks still
run. The bounded, memory-only cache stores no admission decisions, namespace
inventories or continuation grants; source enumeration, schema and retained-denial
checks still run. Credential reads and freshness rules are unchanged.

The native coordinator now owns drained-worker credential-epoch transitions
with saved native credential configuration, without extending any old projection
or retrying paid/unknown effects. Original scope, membership, custody, resource
checks and holds remain independent of credential freshness. See `native-auth.md`.
Genuine installed one-command acceptance across a live epoch transition and
result-bearing recovery qualification remain required; source checks alone do
not establish that outcome.

## Qualification ceiling

The frontend source and frozen-dependency scratch installation have genuine
no-effect help, parser, local-status and missing-configuration dispatch evidence.
That proves public installed reachability of the actual ordinary coordinator,
not paid science, real parallel SDK request overlap or completed note/tag/GET
acceptance. The parent still owns semantic integration, independent review and
any separately authorized real full-cycle qualification. No live batch, provider,
credential refresh, Zotero write, old-run retry or default promotion was run
while authoring this frontend.
