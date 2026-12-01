# Native ordinary batch interface

The packaged `millefeuille batch` interface preserves the native command names:
`envelope`, `prepare`, `inspect`, `plan`, `status`, `run`, `retry` and
`continue-unstarted`. Use each command's `--help` for its arguments.

## Observations are not execution approval

`plan --manifest` and `status --manifest` accept the existing
`millefeuille-batch-manifest/v1` shape. They read only local metadata and never
initialize credentials, native SDK workers, OCR, or remote clients. They do not
validate execution authority or independently reverify remote results. The
manifest contains exact keys, a numeric library ID, batch size, concurrency one,
automatic retry false, the native execution profile, output directory, authority,
effect-policy and stage-policy paths. No library or campaign is compiled in.

Completed, held, and existing uncertain paper directories are not replayable.
A held marker takes precedence over a local completion marker. An observation
that a paper is not started does not make an already-consumed batch root reusable.

`inspect --authority` uses the authority's existing output/library/keys.
`envelope --approval` retains native owner-envelope arithmetic only. Its local
reservations are not billing, credits, a spending ceiling, or executable admission.

## Prospective execution uses the ordinary process path

Execution is sequential, with one revision round and no automatic retries.
Each item calls the same ordinary process implementation used by
`process --live --writeback`. This reuses current invocation-local native
credentials, Mistral OCR, native scientific generation, Decisions classification,
independent scientific review, guarded note/tag publication and independent
remote readback. It does not launch the old private CLI or resurrect the removed
Hydra scientific delegate, historical qualification, or private recovery engine.
A single lazy credential session covers the batch; credentials are never
refreshed or repointed by this command.

For safety, a historical v1 effect graph is **not** silently converted to ordinary
execution authority. `prepare --inputs --output` compiles a prospective
`millefeuille-ordinary-batch-effect-policy/v2` graph from genuine operator
inputs. It does not execute papers or claim runtime acceptance. Inputs are
path/SHA256 references named `batch`, `authority`, `owner`, `source`,
`accepted_source`, `inventory`, and, for recovery, `recovery_authority`.
The output directory is exclusive, private, outside the paper output root, and
bound to the manifest's exact policy paths.

The authority must bind keys, library, output, initialized taxonomy store, exact
selection tag, maximum items, explicit nonrecurring approval, expiry, and allowed
effects (OCR, science, classification, review, note, taxonomy tag). Actual
historical taxonomy paths (including the actual seed, when present) and their
hashes are bound; lineage is resolved
by the ordinary publication path, not supplied as arbitrary successors.
Optional per-key `selections` forward the process attachment/version/PDF identity
arguments unchanged. The owner projection binds the authority and real approval
evidence, keys, no retry and one revision. Complete historical inventory must
explicitly preserve completed, held and UNKNOWN keys and its evidence.

Source acceptance must cover the exact current package bytes, not only a batch
wrapper. The compiler derives exact-scope and stage documents from the supplied
approval. It never invents a runtime qualification or SDK admission receipt.
No legacy budget graph is interpreted as ordinary policy or billing proof.

The paper output root must be new. Before credentials or providers, the command
exclusively writes `BATCH-ATTEMPT.json`, `BATCH-AUTHORITY.json`, the ordinary
`PIPELINE-POLICY.json` and immutable taxonomy-store ownership fences.
It deliberately does not write `RUN-AUTHORITY.json`: that name belongs to
historical recovery roots, which ordinary process continues to refuse.
Scientific/ineligible items remain held while independent keys can continue.
An operational exception records UNKNOWN and stops new item admission. The
command does not treat an exception, timeout or missing response as settlement.
Both PDFs are retained; no cleanup or retention campaign runs.

## Explicit recovery remains a new attempt

`retry` and `continue-unstarted` require their existing explicit recovery-authority
schemas and a new manifest, authority and output root. Recovery is invocation-local,
never an environment flag or persistent global grant. The authority must preserve
old attempts and all accounting holds. It binds complete immutable predecessor-root
snapshots and original fences. Successor records are exclusive; the original fence
is never rewritten.

Retry additionally requires actual full-paper snapshots, no publication/admission
markers, independent settled-failure evidence covering every recorded intent, and
an explicit empty unknown-effects list. It does not resolve unknown effects itself.
Unstarted continuation verifies actual paper absence, disjoint held keys, original
manifest and owner approval, unchanged constraints and the full retained root.
Only the exact reconciled predecessor can be excluded from ordinary intake's
retained-work refusal during the active scope. Current/successor work is never
excluded, so it cannot be replayed.

Private case-specific publication continuation, qualification and physical-request
recovery are not part of this portable interface. Their old installations and
immutable recovery records must be retained. New source/CLI observation checks
alone are not real batch processing, publication, default-promotion, or CI acceptance.
