# Native utility command contracts

These commands use the ordinary public CLI. No private campaign snapshots,
item/version allowlists, historical SDK grants or installed-package forwarding
are used. Existing unrelated commands retain the legacy dispatcher fallback.

## Add one reviewed taxonomy tag

    millefeuille standalone-taxonomy-tags --run-dir RUN --item-key KEY \
      --library-id LIBRARY --approval-manifest NOTE_EVIDENCE --tag REVIEWED_LABEL

The six existing options are unchanged: five required value options shown above
and optional --live. The default is entirely local planning: no credentials,
Zotero reads, provider calls, authority creation, journal writes or mutations.
--live is the explicit request to add the exact reviewed final label to the
specified parent. This operation never creates a note, deletes a tag or changes
a PDF. It requires the note to have already been written and independently
verified using the ordinary public note evidence and immutable note journal.

Current public automated-independent-review evidence is supported, as is the
legacy public note-evidence shape with an active level-two classified entry.
The tag must equal the reviewed final/entry label. The former private campaign
snapshot, exact item/version allowlists and separate historical grant file are
not imported or accepted as new authority. Historical recovery roots remain
closed by the ordinary public scope guard. A flag is not a waiver of that guard.

Local preparation verifies source PDF SHA-256, MD5 and manifest byte count, or
existing immutable local retention receipts. The latter is not a claim that a
remote cloud object still exists. It also verifies the current note payload,
review/final taxonomy state, original parent/attachment and complete child set.
The existing normal writeback credential session supplies only scoped Zotero
read/write credentials; no separate auth route, model, account or agent default
is introduced. Neither credential values nor permission payloads are logged.

Before a new mutation, live execution checks stop/recovery/resource gates,
credential-library permissions and fresh exact parent/PDF/note/child identities.
It reserves a permanent exclusive intent, then issues at most one conditional
PATCH with only a tags field. Every existing tag dictionary is retained exactly;
Zotero's type:0 normalization is accepted only for the newly added manual tag.
All non-tag parent fields, existing note, children and attachment must remain
unchanged. A separately instantiated reader performs the independent final
GETs. An existing tag is verified without a PATCH; a completed local transaction
is rechecked read-only. Unknown intent, missing ACK/result, conflicting binding
or unresolved marker cannot trigger a retry. There is no automatic rollback.

The journal uses the existing standalone-taxonomy-tags intent/ack/result prefix
with v2 schemas and a new unresolved marker. It binds current public evidence
and the final label rather than old private campaign grants. Older v1 journal
identities are not rewritten or implicitly migrated. Completed transactions
require matching v2 intent, ACK and result schemas/bindings, exact before-state,
matching integer version/one-attempt counts, and independent readback. Missing
or conflicting ACK/result (including older schema-less ACKs) is an integrity
hold before credentials or remote reads, not reconstructed success. The
no-intent/already-tagged zero-PATCH branch does not require an invented ACK.
Immediately before the PATCH stream, the same invocation-owned writeback
session is revalidated against the cached client key; no refresh/new generation
is created. Expiry after reservation leaves the permanent intent/unresolved
hold. Planning reports local observation only, not independent remote readback.

## Metadata-only native SDK inventory

    millefeuille native-sdk inventory --output ABSENT_PRIVATE_FILE

Only --output is required, as in the old inventory command. Its parent must
already be owned by the invoking user and private (0700). Existing output or
symlink paths are refused without overwrite. Four exclusive 0600/fsynced files
are written: the requested inventory, its .execution.json and .runtime.json
companions, and a permanent .reservation.json. Partial output is retained after
failure; choose a separately authorized new output path rather than deleting it.

The inventory hashes the current /app package and its two actual ordinary SDK
export targets, the native worker's three local JavaScript source files, and
resolved Python/Node executable bytes. /app is the existing native worker's
public package anchor, not a newly selected connector. Explicit agent, profile
and execution-profile environment metadata are preserved in the private
execution receipt; missing configuration is recorded, never guessed. No runtime
configuration, auth store or credential values are read; no SDK module or
worker is imported/run, no subprocess starts, no auth refresh and no provider
request occurs.

The primary selected-file schema remains millefeuille-installed-native-sdk/v1.
The companion receipt schemas are explicitly v2 process/runtime *inventory*
records, not historical execution or qualification authorities. Receipt paths
and public-source hashes are private metadata outputs, not safe publication
examples. The result is INVENTORIED_NOT_QUALIFIED and explicitly disclaims a
frozen transitive SDK/auth closure. It cannot authorize subsequent paid work.

native-sdk qualify and prepare-sdk are not advertised or implemented here.
The old names represented paid explicit qualification and private sandbox/grant
preparation. The ordinary public process route already has its own accepted
normal SDK lifecycle; that is not proof of equivalence to either old utility.
Qualification, account verification, package installation and live writeback
are separate authorization and acceptance steps. CLI help and inventory alone
never constitute scientific, parallel, batch or publication acceptance.
