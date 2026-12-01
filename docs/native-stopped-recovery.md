# Native recovery of a stopped, committed first binding

`process` can import an **already-existing** qualified legacy launch receipt for a stopped continuation whose own diagnosis contains a materialized native terminal closure. The launch receipt and its linked checkpoint/exit are read-only historical provenance. Millefeuille never executes their runner, observer or argv.

This is a bounded compatibility route, not a general retry engine. It admits exactly one genuinely committed completed-preserved binding, authentic released-lock stop, absent original actor/launcher, unchanged prior custody and no unexplained later output. It does not accept a UUID, source digest or file count as proof of safety.

## Ordinary command

Use the original selection/configuration, but select the **actual stopped child**:

```sh
millefeuille process \
  --tag '<original-tag>' --max-items 85 --batch-size 4 --concurrency 4 \
  --max-revision-rounds 1 --scan-limit 10000 --library-type user \
  --output-dir '<existing-output>' --taxonomy-store '<existing-taxonomy-store>' \
  --shared-stop '<existing-shared-stop>' \
  --continue-invocation '<actual-stopped-child>' \
  --historical-taxonomy '<original-historical-taxonomy>' \
  --memory-dir '<original-memory-dir>' \
  --retained-root '<original-root-1>' \
  --retained-root '<each-other-original-root-in-original-order>' \
  --pdf-readmission-plan '<original-approved-plan>' \
  --pdf-readmission-plan-sha256 '<original-approved-plan-sha256>' \
  --protected-recovery-source '<qualified-private-historical-adapter-source>' \
  --recover-stopped-launch '<existing-qualified-launch-receipt>' \
  --recover-source '<complete-immutable-stopped-generation-source>' \
  --recovery-plan-dir '<existing-private-outside-output-plan-directory>' \
  --live --writeback
```

The retained-root placeholder above represents all the original roots, not a new selection. The currently qualified campaign has thirteen roots. No literal private values are supplied here.

Private historical adapter records are obtained by the native protected-input boundary, not public source literals. See [protected recovery inputs](protected-recovery-inputs.md) for the complete-archive proof, optional native descriptor export and owner-private installation requirements. This data binding is not stage or credential authority.

Remove the old `--resume-source-sha256`, `--resume-producer-source`, `--resume-metadata-*`, `--resume-metadata-only` and old `--pre-effect-reconciliation` options. Native code derives source pins, original producer-source identity, current custody and the new plan. Those old caller-generated descriptor/pin options are rejected with this mode.

`--recover-source` may be repeated for explicitly configured immutable archives. Exact historical recipe pins select a complete physical snapshot; the command does not search arbitrary filesystem locations. The original recorded installed source is accepted only if it still matches. Original scientific source and all inherited reader snapshots must also remain physically available; this mode never substitutes or rewrites historical source roots.

The private plan directory is ordinary installation configuration: it must already exist, belong to the process owner, have no group/world write bits and lie outside the retained output. Native code writes a new unique plan using the existing plan writer, independently re-observes the locked cut, and proceeds through ordinary live reconcile in the same CLI invocation. It never asks for stdin or an assistant checkpoint decision. A drift or unsupported cut returns blocked-no-retry, not automatic replay.

For a read-only plan, replace `--recovery-plan-dir ... --live --writeback` with `--resume-plan '<new-path-outside-output>'`. An existing native plan may also be supplied through `--pre-effect-reconciliation`; the live observation must still match exactly.

## Authentication integration

This patch does not implement or replace authentication. In the composed native-auth build, add its ordinary `--credential-config '<approved-config>'` option. Its safe metadata-only acquisition boundary must retain `_defer_metadata_pin=True` and the immediate, once-only `owner.prepare_generation(...)` after root/mode/PAUSE checks and before cold reconciliation. The new schema uses that same boundary. No code here refreshes a pinned generation, increases a TTL or resumes an old scope. The old process must be gone before any new scope is acquired.

## Historical compatibility evidence

The existing legacy launch receipt must link the original immutable runner/spec/argv, complete package manifest, trace, committed checkpoint and genuine exit/birth records in their canonical existing log directory. The compatibility importer verifies their byte references, the already-qualified observer/runner source, boot/PID/start identity, native COMMITTED/finally stop, requested-signals empty and launch/source/recipe/record relationships. No new assistant-produced custody descriptor is required or accepted.

There is deliberately **no heuristic search for a missing original launch receipt**. R21 did not persist a native backlink to it, so its existing location is a one-time explicit historical input. Missing or changed original evidence fails closed; manufacturing a replacement receipt is not recovery.

## Preserved contract and limits

Original intent/order, all85 accounting, six completed checkpoints, sealed science, H8/PDF holds, UNKNOWN states and the complete nested prior closure remain authoritative. A committed metadata binding is not new science or publication. The normal native coordinator still performs current final-T* classification, review/correction when required, publication through the existing writer, fresh readback and truthful final reporting. This mode does not add note PATCHes, change those stages, or reinterpret77 eligible completions as85.

Only the closed first-binding shape is supported. Later partial science/provider/publication/retention cuts, missing actor proof, stale/changed source or custody, a reboot with unverifiable old actor identity, or unexplained output are explicit failures. There is no general repeated safe-cut controller or automatic recovery after an arbitrary future interruption in this patch. A plan or static check is not actual installed bare-CLI acceptance.
