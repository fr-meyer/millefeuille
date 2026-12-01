# Native protected recovery inputs

Historical recovery adapters sometimes require exact original private filesystem records. These records are **data**, not public Python constants, examples, credentials, or new permission to execute a stage. The supported CLI extracts and binds them itself. No assistant generator, launcher, environment-value loader or external service is required.

## Ordinary use

Keep the original complete, immutable historical source archive in private installation storage. Add one option to the usual installed native command:

```sh
millefeuille process --protected-recovery-source '<qualified-private-historical-source>' \
  <the-original-process-selection-and-recovery-options>
```

This builds a protected descriptor in process memory only. It does not persist private records or open retained paper products during extraction. Existing stage validators still open and authenticate their real inputs at their normal boundaries.

For an optional persistent installation input, use the **product's own command**:

```sh
millefeuille recovery-input extract \
  --source '<qualified-private-historical-source>' \
  --output '<existing-owner-private-directory>/recovery-input.json'

millefeuille process --protected-recovery-input '<existing-owner-private-directory>/recovery-input.json' \
  <the-original-process-selection-and-recovery-options>
```

The output directory must already be owned by the executing user and inaccessible to group/others. Export creates a new0600 file without overwriting anything, fsyncs it and independently rereads it. Source archives, the installed source/package and the known retained operation tree are forbidden export destinations. Keep this descriptor and the historical archive out of public repositories, packages, logs and reports. They contain genuine private records, not publishable examples. No descriptor contents are printed by the command.

The two options are mutually exclusive and supported on the native console dispatcher. They do not alter stage authorization, library selection, credentials or native auth configuration. `process --help` describes them; help does not load the input. There is no environment-variable fallback. A native command needing a historical adapter without a binding fails closed with `native-protected-recovery-input-required`. Unrelated native commands that never need these adapters require neither option.

## What qualifies the archive

This finite migration deliberately reuses **the existing historical generation authority** `ordinary_seeded_prefix_resume.SOURCE`. It adds no source digest, record digest, UUID or output-count approval list. The complete physical package map must match that existing authority before any values are parsed. Supplying a different hash, a partial module, a modified source snapshot or a hand-written record cannot qualify it.

The native loader uses descriptor-relative file opens with no-follow/no-atime semantics, owner/non-writable-by-others checks, single-link regular files, bounded reads and before/after file/directory identity checks. It verifies every non-cache package file and then extracts only seven finite AST assignments using `ast.literal_eval`. The one historical `Path` wrapper is recognized structurally, not executed. It never imports, evaluates or runs historical code.

The seven data slots are:

- `ordinary_metadata_resume.PREFIX_EXPECTED_FULL`
- `ordinary_mixed_resume._INHERITED_BASELINE`
- `ordinary_pre_handoff_prefix.FROZEN_ROOT`
- `ordinary_recipe_resume.CURRENT_GUARD_CUSTODY`
- `retained_provenance.SKIPPED_PAPER`
- `retained_provenance.SKIPPED_ORIGINALS`
- `deferred_final.R36_SUCCESSOR_POINTER`

These exact assignments in the already-qualified generation have the same values/types as the formerly embedded records. Opaque historical source/decision/CAS/custody hashes remain in their original validators. Hash-only classified-directory/anchor tables are not redacted. A source archive for another generation is not accepted merely because it contains similarly named assignments.

A descriptor has schema `millefeuille-native-protected-recovery-input/v1`, source root, complete source pins and their already-authorized digest, the extracted values, and `execution_authority: false`. Loading rejects duplicate/extra JSON fields and checks owner-private permissions. It freshly qualifies the archive, re-extracts the values, and compares the **entire canonical descriptor**, including types. A caller's boolean or checksum is never an approval. Copying an identical qualified archive does not relocate any original paths or rewrite any recorded custody.

## Binding and threat model

The existing source proof fixes the exact original intent, selection, guard, baseline, source location and custody values. Every adapter still performs its original full identity/equality, digest, role, intent/guard, cold-reader, denial and live-root checks. The change is where it obtains its immutable data, not what makes that data valid. Extraction alone is **not** proof that the original private files still exist or remain unchanged, and cannot adopt a fresh baseline or authorize replay.

The native command owns an in-memory data binding until its existing synchronous execution and worker-pool joins return. Copies are provided to native worker threads without granting credential/stage capabilities. A concurrent console command cannot borrow the binding; it is rejected in that process. Bindings do not survive a fork or subsequent command, and no binding is refreshed in flight. The implementation is not a sandbox against arbitrary Python code already executing in the same trusted process, nor a filesystem ACL replacement.

The supported deployment must permit Linux no-atime/no-follow opens on the private archive. Missing/inaccessible/changed archives or original evidence, invalid protected files and unsupported historic generations fail closed. Do not fabricate replacement receipts, rewrite old paths, set wildcard approvals or move the current baseline to work around those failures.

## Acceptance and remaining scope

This is protected-data plumbing for finite existing recovery adapters and the bounded native stopped-binding route. It does not implement a general repeated safe-cut controller, credential renewal of an active owner, or arbitrary later science/provider/publication/retention recovery. All85 accounting, eligible77/H8 holds, UNKNOWN, no-replay and independent publication readback remain unchanged. Source compilation and equivalence inspection are not installed CLI or current801 acceptance. Those real outcomes must still be verified using the genuine authorized inputs.
