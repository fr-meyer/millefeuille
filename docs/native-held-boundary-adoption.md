# Positive native held-boundary adoption

`domain/ordinary_held_boundary.py` is an additive prior-outcome adapter. It never changes an original UNKNOWN, removes a hold, invents a paid response, starts a provider, opens another scientific revision, or converts the original selection into a larger campaign. Original terminal85 membership checks remain unchanged. Keys and counts are derived from authenticated original rows/events/trees, not product constants.

## Integration interface

```python
from millefeuille.domain.ordinary_held_boundary import (
    inspect_held_boundaries,
    adopt_held_boundaries,
    verify_held_boundary_adoption,
)

assessment = inspect_held_boundaries(terminal_observation.plan)
# After the ordinary NEW campaign has persisted its own immutable intent and
# selection, while BOTH historical/current native root owners remain held:
reference = adopt_held_boundaries(
    terminal_observation,
    successor_intent=intent_ref,
    successor_selection=selection_ref,
    successor_root_owner_fd=new_root_owner_fd,
)
verified = verify_held_boundary_adoption(
    reference, terminal_observation,
    successor_intent=intent_ref,
    successor_selection=selection_ref,
    successor_root_owner_fd=new_root_owner_fd,
)
```

`terminal_observation` is the existing opaque `ordinary_stopped_terminal.TerminalObservation`, produced by the supported native terminal observer under its kernel-owned root lock. Do not construct one or substitute a JSON plan for it. `inspect_held_boundaries(plan)` is the data-only interface for `full_scope_reuse.inspect_prior_outcomes`/`classify_retained_boundary`; a serialized authenticated plan is useful for diagnostics but is NOT writer/effect authority. Adoption independently rederives every assessment from the opaque observation, verifies actor-gone/full content+directory custody, both current native owner identities, exact successor intent/selection refs and matching library/attachment/MD5/size. The successor must have a different owned output root and its own exact selected keys, never a rewritten original85 intent.

Return schema: `millefeuille-native-held-boundary-assessment/v1`; `assessments` contains one entry per original passive item, with `item_key`, `kind`, `next_stage`, `selected_source`, retained `source` fullref or null, `original_adoption` (unchanged data/custody for downstream reuse), immutable `historical_hold`/`historical_item`, and pinned `evidence`. Every entry and the aggregate explicitly deny execution authority and automatic retry. A separate `scientific_review_gate` preserves actual review decisions, retained revision numbers and the original max-revision bound.

Supported positive kinds:

- `FIRST_PROVIDER_ADMISSION_FROM_DOWNLOADED_SOURCE` → `ocr`. Existing first-admission adjudications must be source/recipe/context/actor crosslinked and already sealed by the terminal reader. The alternative is the exact downloaded/verified/non-provider02 marker tree plus positive original Paused stage-entry traceback. Original source bytes/MD5/size are rehashed. Actual upload/OCR intent records cannot fit either tree. Exact original source bytes prove durable upload/OCR intent precedes each request; original admitted-stage source proves entry failed before yield. ADMISSION-STARTED and02 are not fabricated provider outcomes.
- `RESERVED_DOWNLOAD_CONTINUATION` → `download`. Exact existing three-file reservation checkpoint, closed original worker and positive raw Zotero GET timeout. Calls the existing native `check_download`. Repeating a raw source GET here is not a model-stage retry.
- `SEALED_SCIENCE_CLASSIFICATION_ONLY` → `classify_provisional`. Uses the existing passive-science validator and original science seal plus real paired failed classification events. No OCR/summary replay.
- `POSITIVE_PRE_ADMISSION_PAUSE` → `science`. Authentic complete selected-row intake seed, recipe/guard refs, paired stage events and exact original dispatch source/frame prove check_pause preceded science/callback. Namespace absence alone never qualifies.
- `EXISTING_SCIENTIFIC_REVISION_BOUND` has no next stage. Actual retained review outcomes/revisions and the original exhausted revision limit remain a separate owner gate; no extra round is authorized.
- `UNPROVEN_HELD_BOUNDARY` has no next stage. No inference from absence alone and no blanket UNKNOWN-to-safe conversion.

`adopt_held_boundaries` appends `held-boundary-adoption-<digest>.json` only beneath the NEW owned invocation using O_EXCL+fsync, then independently reads it back. Exact existing receipts are rederived/read back, never overwritten; partial/different receipts refuse. Schema is `millefeuille-native-held-boundary-adoption/v1`, binding the full original assessment, successor refs, exact current source pins and imported subset. `verify_held_boundary_adoption` recomputes the same proof under both owners without writing.

The receipt is provenance, NOT a worker capability. Parent integration must consume only the permitted next stage through the existing ordinary coordinator, current native per-item admission/effect scopes and stage drivers. It must preserve the original old roots, holds, science, original source relationships and receipts, and still perform current scientific/classification/review/settlement/writeback/readback. No external launcher, assistant continuation, checkpoint script or credential helper is required by these APIs. Parent owns those shared coordinator dispatch hunks and live acceptance.
