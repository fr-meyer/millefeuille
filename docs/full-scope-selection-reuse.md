# Explicit campaign selection and prior reuse

These modules are read-only product components, not a second runner. They do not
change CLI routing, ordinary tag selection, the immutable historical85 guards,
provider transports, native terminal adjudication, scientific seals or writer
capabilities. Parent integration owns those seams.

## Selection API (`domain.full_scope_selection`)

All values below are JSON-serializable dictionaries, except the optional reader
callable. Input keys are data, not product constants. `ScopeError` means invalid,
changed or incomplete evidence. Reads are bounded, owned regular files, no
symlinks/hardlinks, with no access-time updates and descriptor/path identity checks.

- `load_scope_manifest(path) -> dict`: accepts generic
  `millefeuille-explicit-scope-input/v1`. Required: user `library_id` (string),
  `parents` with unique item keys, every expected attachment and accepted MD5,
  per-attachment reading group, and exact top-level `reading_groups` mapping.
  Optional counts, source receipt references and preserve policies are checked
  or retained as **claims**, not authority. The returned `scope` commits the
  full input and actual input-file reference. Every subsequent use rechecks it.
- `async refresh_explicit_scope(scope, retained, library, *, reader=None) -> dict`:
  exact per-key discovery. Native default uses existing qualified Zotero GET
  helpers, paginated complete children, per-attachment and final-parent GET
  consistency. No remote tag is written. `retained` is an opaque committed
  existing retained-root census, not a fresh permission or replacement census.
  Supply a product-internal `reader(item_key, library_id) -> selected` (sync or
  async) to inspect existing genuine native transcripts. A supplied reader is
  ALWAYS labelled `retained-read`, never `native-read`, even if the caller says
  otherwise. Missing/invalid parents remain item-local `skipped` entries; every
  explicit parent appears exactly once in candidates plus skipped.
- `explicit_single_bindings(selected, *, library_id) -> dict`: genuine parent,
  complete child-page transcript, sole PDF, ownership/version/enclosure size and
  MD5 checks equivalent to the ordinary binder, **without its queue-tag rule**.
  Distinct `selection_mode=explicit-scope`, `source_kind=single`; no `tag` key.
  `tag_selection.ordinary_bindings` is untouched and must not be used for these
  rows. No fake tag is inserted into genuine parent metadata.
- `ordinary_single_row(parent, children, attachment, *, library_id, selected,
  tag=None) -> dict`: compatibility-named constructor using the new tag-free
  binder, returning argument/identity/selected fields with `kind=single-pdf`.
  `tag` must be None. It does not invoke or weaken the ordinary tag selector.
- `bindings_for_row(row, library_id) -> dict`: public runtime/intent binding
  dispatch. Revalidates typed row/proofs. Single returns the fields above plus
  item/attachment, expected versions, enclosure size/MD5, source SHA256=None,
  library_type=user and max_items=1. Multi returns item/current parent version,
  member identities and reading groups, never a fabricated singular attachment
  or PDF hash. Historical-only multi rows are refused. Neither branch has `tag`.
- `multi_source_row(parent, children, members, groups, *, library_id,
  selected=None) -> dict`: preserves the complete actual child set, all PDFs,
  per-member MD5/version/size and every reading group. With genuine `selected`
  transcript, verifies full child proof and existing PDF identity checks for
  every member, returning `qualification=complete-transcript`. Without that
  proof, historical metadata is useful but explicitly
  `qualification=historical-needs-refresh`, never execution-ready. It never
  hides extra PDFs or calls the singleton ambiguity validator on a filtered set.
- `validate_explicit_selection(snapshot) -> dict`: rechecks input commitment,
  exact complete scope accounting, every genuine proof/binding/group, and no
  declared provider/write effects. Rebuilds all candidate rows, so resealing a
  mutated singleton or relabelled multi row does not qualify it.

Snapshot schema is **`millefeuille-explicit-selection/v1`**, not tag selection.
It carries `selection_mode=explicit-scope`, the committed scope, `observation`,
`candidates`, `skipped`, `counts`, `prior_accounting`, `complete`, `retained_scope`,
`selection_sha256`, `provider_calls=write_calls=0` and `execution_authority=none`.
`complete` means every explicit source qualified, not simply that keys were
listed. All keys are accounted even when complete=False; keep item-local failures
separate from usable candidates. Counts include matched/observed_matching,
query_total=None (no tag query), selected/skipped/unprocessed, selected single/
multi source counts, full-scope PDF and reading-group totals. Prior accounting
carries the unchanged preserve-policy claims, input reference count, and zero
qualified outcomes pending separate native prior adoption. Do not pass it to a tag-schema verifier or claim
that an original85 continuation selected94. Parent must freeze a NEW campaign
intent, recheck fresh native identities and bind positively verified prior
provenance before admission. Historical selection validates historical
membership only; neither completeness nor the digest alone grants freshness.

## Prior reuse API (`domain.full_scope_reuse`)

- `classify_retained_boundary(item_root) -> dict`: bounded, no-atime complete
  file inventory and real provider-intent/science-candidate/manifest references.
  A missing namespace or absence of provider intents is ONLY a candidate for
  native predispatch adjudication, never permission to replay or a declaration
  that an UNKNOWN paid request is safe. It preserves the observed file list so
  adoption reinspection detects new files as well as changed receipts.
- `legacy_partial_checkpoint(item_root, *, library_id=None, item_key=None)
  -> dict | None`: validates source manifest identity, real legacy analysis
  evidence, response/request ID observations, raw OCR/fulltext hashes/metrics,
  retained note and taxonomy writeback observations. Returned legacy proposals
  have `source_quality=legacy-unqualified`, `accepted=False`, no replay grant.
  A retired source PDF is not fabricated. Weak extraction, known responses and
  a historical note POST cannot become current clean science by changing roots.
- `inspect_prior_outcomes(scope, refs=None, roots=(), *, verifier=None,
  boundary_adapter=None) -> dict`: pins prior reference bytes, matches claimed
  parent identities, inspects actual per-parent retained roots, and produces94
  (or the actual generic scope size) distinct outcomes. Input preserve flags,
  result filenames and existing local completion are not positive acceptance.
  Inaccessible evidence blocks positive qualification for that item. By default
  every prior claim remains unqualified, including historical accepted claims.
- `verify_prior_adoption(plan, *, verifier=None, boundary_adapter=None) -> dict`:
  verifies commitment, reopens input/prior/retained evidence and re-runs native
  adapters. The entire new report must equal the old one. Omitting the native
  adapter when a report previously contained positive outcomes fails closed.

The prior plan schema is `millefeuille-explicit-prior-provenance/v1`, with
`scope`, `refs`, `roots`, `outcomes`, `provenance_sha256` and no execution authority.
Each outcome distinguishes raw reference claims, observed boundaries, legacy
partials, errors, and an optional `positive` result.

### Native verifier/terminal-author import contract

Both optional code-only callbacks have exactly this signature:

`adapter(item_spec: dict, observations: dict, matching_refs: list[dict])
 -> VerifiedPriorOutcome | None`

Never load an adapter by name from dataset/config, never deserialize the typed
result from projection JSON. The adapter calls the existing **native** verifier
for the authentic receipt, writer/reader source provenance, selected source
identity, custody/actor-gone/current root/fence state and any independent
publication readback required by that receipt. It may inspect additional
qualified receipts in roots. Return None when native qualification is missing.

`VerifiedPriorOutcome` is a frozen dataclass with fields:

- `kind: str`, one of `accepted-publication`, `qualified-science`,
  `verified-initial-admission`.
- `library_id: str`, `item_key: str`.
- `member_md5s: tuple[tuple[str, str], ...]`, exact attachment/accepted-MD5 set
  for this explicit parent, with no missing, duplicate or additional member.
- `evidence: tuple[dict, ...]`, nonempty genuine native receipt references,
  each `{path: absolute_path, sha256: actual_file_hash}`.

`verifier` is the parent's accepted-publication/science bridge. The terminal
author supplies `boundary_adapter` for positive first-admission adjudications;
that adapter can return **only** `verified-initial-admission`, not science or
publication. A provider-intent filename being absent is not its proof: the
terminal author must qualify exact historical source/order, closed actor,
complete transcript and append-only successor adjudication. Original outer
UNKNOWN evidence and original85 guard remain immutable. No hardcoded paper keys
or generalized UNKNOWN-to-safe rule belong in either callback.

A positive accepted-publication result describes a **prior accepted outcome**,
not a newly published item or proof of final classification in the new campaign's
settled taxonomy epoch. Preserve its real note/receipt lineage. The parent must
still include any required taxonomy-final-pass work and obtain current native
epoch receipts before counting current-epoch success. Historical readback alone
must not suppress that final pass or become a new publication count.

Even a typed positive outcome is a read-only report, not an execution capability.
Parent must call adoption revalidation immediately before native admission and
bind the resulting references into the new campaign's existing native intent,
resource/custody/worker ownership and stage receipt chain. Qualified science
skips OCR/summary; accepted publication preserves publication and verifies it;
verified initial admission starts the *first* provider effect, not an exception
for a previously UNKNOWN paid attempt. Other/unqualified results stay held or
need source review, rather than silently rerunning.

## Parent-owned wiring (not changed here)

1. Parent CLI supplies `args.scope_manifest: Path`, `args.prior_results:
   list[Path]`, and `args.tag=None`. Reject --tag, --exclude-tag, explicit legacy
   item/attachment selectors and --continue-invocation with scope mode. This is
   a NEW campaign with prior proof, never membership expansion of an old85 run.
2. `scope=load_scope_manifest(args.scope_manifest)`;
   `snapshot=await refresh_explicit_scope(scope, retained, library_id_string)`;
   `validate_explicit_selection(snapshot)`;
   `bindings_for_row(row, library_id_string)` for runtime_config and intents.
   The refresher is ASYNC; a supplied retained-reader is a qualification-only
   helper and cannot pretend to be native fresh discovery. Do not pass a tag,
   or route a singleton back through ordinary_bindings. Keep the same native
   coordinator, bounded pool and transports.
3. Bind the existing complete retained-root census and native terminal-author
   adapter. Call `inspect_prior_outcomes`, then `verify_prior_adoption` at admission.
4. Dispatch single rows to existing native paths; multi rows need the separately
   assigned typed OCR/science driver. Do not pretend multi members are a single
   source.pdf or ordinary source hash. No live multi science is implemented here.
5. Preserve the original85 invocation/selection byte-for-byte. The new input is
   a campaign with authenticated prior provenance, not a rewritten continuation.

## Real-data qualification boundary

Qualification uses retained real94/99/103 input, original85 native selected
proofs, actual historical complete child metadata for six multi parents/15
attachments, and real retained effect artifacts.85 existing transcript rows
qualify as retained singleton observations; the other9 lack that transcript in
this retained selection and stay item-locally unqualified, not fabricated fresh.
Six historical multi membership rows retain all15 members/11 reading groups,
explicitly needing refresh. Legacy insufficient source proposals remain
unqualified. No native positive-verifier adapter was impersonated for testing:
zero input references auto-promote to positive acceptance.

No fixture/synthetic/mock tests or provider calls are required for this bounded
read-only qualification. It does not prove live94 discovery, positive adapter
acceptance, multi-PDF science, CLI integration, or full-cycle publication. Those
remain the parent's real installed single-command acceptance, not new gates
imposed on unrelated source delivery.
