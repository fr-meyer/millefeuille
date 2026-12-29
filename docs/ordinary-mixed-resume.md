# Same-intent mixed-wave resume

Use the public `process` command with the original tag, output/store, retained roots,
selection limit, batch size, concurrency, memory and retention options unchanged.
Do not start a fresh output root or shrink the original selected set. Existing
science is never sent through intake, OCR or summary again. Only untouched rows
enter the bounded science pool; finals remain serial.

## Procedure

1. On the reviewed, normally installed successor package, compute the SHA256 of
   the canonical native `deferred_final.source_pins()` map. Supply that exact digest
   as `--resume-source-sha256 HEX` and the frozen original science source tree as
   `--resume-producer-source PATH`. The digest is an explicit current invocation
   source pin, NOT a fabricated historical approval receipt.
2. Reuse the original process options, omit `--live --writeback`, and add
   `--continue-invocation ORIGINAL_OR_CONTINUATION --resume-plan OUTSIDE_OUTPUT.json`.
   This creates a factual native plan under the root lock, without acquiring live
   credentials, calling providers, publishing, archiving PAUSE or consuming holds.
3. Inspect its partitions and retained source/receipt bindings. Run the same
   command with `--live --writeback`, replacing `--resume-plan` with
   `--pre-effect-reconciliation OUTSIDE_OUTPUT.json`. Keep the two source options.
   The CLI recomputes every factual observation before consuming the exact plan.
   Install/source changes require a new digest and new plan.

The root-owned CLI appends a continuation under the original invocation. It
preserves the original intent/selection/result and every HELD/FINAL-HELD file.
Only the exact reconciled root PAUSE is archived using the existing native
handoff protocol. A new PAUSE or unrelated shared stop still blocks admission.
The 20 GiB floor plus admitted-worker/revision headroom is unchanged.

## Accepted partitions

* untouched: previous result says not-admitted, no paper in any retained root,
  no previous worker start event or selected hold.
* completed-science: exact sealed source/selected input, original source package,
  definitive summary response, settled Mistral OCR cleanup, matching observation
  pairs and closed file/directory census.
* held resource-before-final: original UNKNOWN remains UNKNOWN in history. Only
  a ResourceFloorError from native invocation admission plus the complete
  no-final-effect proof above can authorize a new final actor.
* final-published: native full completion/retention chain verified read-only;
  no new scope, provider, final actor, writeback or PDF disposal is scheduled.
* any other held, incomplete, ambiguous or unknown state: fail closed. No automatic
  fallback/retry, marker deletion, receipt resealing or source-hash substitution.

The continuation binds all original keys, every reused science hash, the frozen
producer map and actual installed executor map/root. Canonical final attempts and
completion/retention chains carry a separate mixed-wave executor link. They keep
original science provenance; no old receipt is rewritten to look newly produced.
Native CAS custody records, not current-pointer recapture, authenticate taxonomy
succession on later mixed interruptions. Inherited science checkpoints remain in
the next result even when the next wave is stopped before admission.

## Limits

This route does not recover ambiguous dispatches, partial final effects, missing
results after a hard process kill, or arbitrary classified/review/publication
checkpoints. Those remain held for their appropriate supported recovery route.
A second installed upgrade requiring several distinct historical source trees is
not covered by the single frozen producer-source option. Reuse the qualified
successor unchanged for this continuation chain.

Planning/reconciliation is read-only product evidence, not full-cycle acceptance.
Actual provider execution, reviewed publication, independent readback and PDF
retirement must still pass the ordinary native safety/credential/resource checks.
