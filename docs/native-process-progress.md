# Native process lifecycle output

The ordinary `millefeuille process` console command now reports actual lifecycle
advancement directly. No bespoke launcher, tracing observer, health script,
checkpoint reader, monitor daemon or parent-written continue input is required.
The same console entrypoint is used by `python -m millefeuille process`.
Ordinary installation/authentication and the original explicit process/recovery
inputs remain required. This change does not provide credentials or bypass native
recovery evidence, PAUSE, UNKNOWN, resource, source or publication gates.

## Output contract

- Existing command result/error JSON and exit codes are unchanged.
- Additional flushed JSON lines go to **stderr**, with schema
  `millefeuille-native-process-progress/v1` and `observation_only: true`.
  Other existing diagnostics may also appear on stderr; filter by schema, not by
  assuming stderr contains only JSONL.
- Every progress record has `phase`, `state` and `elapsed_seconds` (monotonic time
  since this process loaded its existing progress utility). Ordering across
  parallel workers reflects observation/write order, not proof of causal order.
- Optional allowlisted metadata: fixed `stage`, native eight-character `item_key`,
  fixed native `status`, sanitized exception **class only**, actual `exit_code`,
  and bounded integer `selected`, `eligible`, `passive`, `verified`, `held`,
  `completed`, `total` or native event `sequence`. No percentage or periodic
  heartbeat is invented. Absent/UNKNOWN counts are omitted, never assumed zero.
- No argv, paths, environment, credentials, document content, prompts, provider
  IDs, URLs, exception messages or tracebacks are accepted by the emitter.

## What the records mean

1. `startup`: CLI loading, option validation, actual root lock, native readonly
   planning or live reconciliation. The stopped-six-seed reader additionally
   reports real input/inventory/history/binding/checkpoint/producer-preflight
   transitions, including each actually validated item. Expensive cold proof
   remains mandatory, it is not replaced with a cached plan or invented liveness.
2. Startup then reports metadata-only credential preparation where already
   supported, stop normalization, passive validation, baseline admission,
   actual stage-credential checks, retained-scope capture, native handoff,
   retained-guard capture and native coordinator construction. These records are
   emitted around the original operations without changing their order/gates.
3. `science`, `provisional`, `reconciled`: the existing native coordinator's
   already committed per-item journal event is projected to stderr. Existing
   science/classification/review/correction/publication/readback/retention stage
   names and sequence numbers are reused, not scheduled a second time.
4. `provider`: an existing durable generic `dispatch-reserved` transport record
   is projected **before transport**, and typed local refusal is `not-started`.
   This is NOT proof a request reached a provider. Actual native OCR upload,
   OCR call and cleanup boundaries also report started/returned/failed/held
   (`ocr-upload`, `ocr-request`, `ocr-cleanup`) without provider IDs or content.
   `ocr-cleanup: not-started` means there was no retained file ID to delete, not
   proof that an ambiguous upload had no remote effect.
5. `result`: actual native publication/report validation and the durable final
   native result summary. Existing unknown usage/cost and held states remain
   unknown/held. Reporting failure is explicit. Verified counts are taken only
   from the real native report.
6. `terminal`: the direct process call returned its actual exit code, raised an
   exception, or was interrupted by KeyboardInterrupt. A native error caught by
   the full-batch adapter also emits its sanitized class. `returned`/exit0 does
   not mean all85 published: readonly planning/status can also return0. Native
   result/publication/independent-readback evidence remains authoritative.

`completed` means that named local phase returned successfully, not that all
scientific work or external effects completed. A stage `returned` is deliberately
not promoted to verified publication. Stage ends with a held output or exception
remain held/failed. Original85 membership, its eight passive UNKNOWNs and the
existing bounded four-worker policy are unchanged.

## Independence and limits

The ordinary process route already executes straight through native handoff and
stage coordination. It contains no operator `input()`/stdin continue handshake.
The former tracing observer's checkpoint pause/continue was an external diagnostic
facility, not a product requirement. It is not transplanted into this code: no
`sys.settrace`, monkeypatch, new launcher, polling loop, thread worker or external
checkpoint is added. Existing historical recovery inputs may authenticate genuine
archived observation receipts; that is historical provenance, not a requirement
to start a new observer or have a parent continue the current execution. Native
internal child IPC is not an operator continuation channel.

The existing interactive ProgressBar imports its optional tqdm UI only when
entered; the native JSONL emitter and its startup imports use stdlib only. The
interactive bar's rendering, update and cleanup behavior is otherwise unchanged.

The progress projection writes no new retained-product/status/checkpoint files,
opens no new credential/provider route, performs no retry and changes no native
journal/receipt schema. It adds only synchronous stderr writes protected by a
short output lock, reusing the existing progress module and native journals.
Output exceptions are best-effort and cannot authorize retry or interrupt native
cleanup. There is no promise of a timer tick during a single long operation.
Ordinary stream backpressure still applies. SIGKILL, process death, or abrupt
termination need not produce a terminal record; reconcile real native journals.

This source delivery is not runtime/provider/installation qualification. Exact
installed direct-CLI execution and independent external readback remain required;
a progress record is never paid-work, scientific-quality or85-completion proof.
