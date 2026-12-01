# Native acquisition and metadata status

`millefeuille auth status --config PATH` validates protected configuration,
allowlist and current generation metadata/FD ownership/provenance/freshness. It
makes no HTTP request and reads no stage secret value file. Status0 means only
metadata ready for a new pin, not that every key's value/provider permission or
paper publication has been verified. Status2 reports a fixed public code/action,
never raw exception/configuration/provider text.

`millefeuille auth refresh --config PATH` deliberately provisions a fresh
credential generation through the qualified **metadata-rest** route, then checks
its metadata. It fetches actual Secret Manager values and materializes them using
the qualified core; it is not a read-only command. It does not dispatch OCR,
science or writeback. No secret value, provider token, private path or principal
configuration value is printed. Optional `--legacy-transition PATH` calls the
unchanged qualified core's existing protected, hardcoded approval-bound legacy
transition validator. No transition is inferred or applied automatically.

## Explicit protected config

`millefeuille process --credential-config PATH` selects the native configured
GCP-runtime route without exporting/changing environment variables. Existing
process selection/library/profile/output/recovery arguments are still required.
The config contains **references and nonsecret settings only**, never key values.
It is duplicate-key-free JSON with these fields:

- `schema`: `millefeuille-native-auth-config/v1`.
- `transport`: exactly `metadata-rest`; no gcloud/subprocess fallback.
- `http_timeout_seconds`: exactly10, the qualified per-request timeout.
- `principal`: the existing approved
  `openclaw-secret-resolver@openclaw-family-gateway.iam.gserviceaccount.com`.
- `allowlist`: absolute path to the existing protected approved JSON allowlist.
  The existing logical Secret Manager IDs and requested versions are preserved:
  Mistral/read latest, images-key version1, write-key explicitly positive pinned
  version. Equivalent project name/number identify the same existing project.
  Other entries in that protected approved manifest pass unchanged to the same
  provisioner; the product does not invent credentials, IAM grants or scopes.
- `runtime_root`: absolute existing qualified runtime directory.
- `ownership_profile`: exactly `container-local` for this qualified native route.
- Optional `allowlist_sha256`: exact lowercase digest to bind an already sealed
  manifest. It is not a credential value and is not required as a new approval.

All config/allowlist path components must be real directories, owned by root or
UID1000, without group/other write permission. The actual config/allowlist must be
a single-link regular nonexecutable file with the same protected ownership and
no group/other write permission. Relative paths, symlinks, ambiguous JSON and
unexpected fields/routes/principals/profiles fail closed. File content is read
through a pinned descriptor; the qualified allowlist parser consumes those exact
bytes, not an unpinned path reopened later. Normal nonsecret config reads can
update access time; no retained paper product is read or written by auth setup.

Install the existing runtime root with its already approved exact ownership and
mode; `container-local` does **not** adopt/re-own an unqualified existing root.
The unchanged provisioner validates its root, generation lock, ownership,
metadata/status and requested/resolved resource provenance before publication.
Missing or unsafe configuration returns fixed actionable errors; it does not
fall back to an assistant service or arbitrary environment credentials on the
explicit configured route. Live GCP-runtime process without a config reports
`CREDENTIAL_AUTH_CONFIG_REQUIRED`. Existing unconfigured legacy source behavior
outside that native route remains unchanged for compatibility.

## Automatic acquisition and fixed-generation lifetime

A configured **live process** acquires its generation through packaged native
methods once, before constructing its real credential owner. It then pins
metadata/FDs before potentially long local startup. In stopped-six-seed recovery,
the original R21 root/mode/PAUSE checks and explicit early metadata pin still
apply; the scope defers its automatic pin to that exact existing immediate call.
Actual discovery/OCR/decisions/writeback secret consumption remains after the
original complete cold proof, passive checks and baseline admission. The
provisioner fetching/materializing Secret Manager values is distinct from those
later per-stage credential consumers, as with the formerly separate refresh.

Readonly process/status/resume-plan does not acquire/refresh automatically.
Explicit auth refresh is available when deliberately requested. A missing/stale
readonly generation is reported, not silently repaired through a network call.

One native projection keeps ONE pinned generation, its exact original expiry,
capability custody and monotonic/wall checks. Initial generation age300s and
absolute created+18000s checks are unchanged. Cached stage values are never
replaced by another generation. No timer, assistant refresh loop, renewal thread,
refresh-on-provider-error, TTL extension or paid-work replay exists. Refresh from
inside an active owner scope is denied. A long cold startup is no longer a
five-minute *first-open* race: pinning occurs before it. A projection that actually
exhausts its five-hour lifetime still stops under existing native deadline rules;
a fresh generation does NOT extend the old projection's authority.

Native recovery/orchestration may obtain a new configured scope only after the
old projection/tasks have ended at a genuine supported safe cut and its scope has
closed. Every such new scope acquires/pins itself, so no external refresh script
is required. Auth does not invent that safe cut, override UNKNOWNs, clear holds,
resume paid stages or convert expiry into automatic retry. The independent native
recovery implementation must preserve original85 membership, writer ownership,
four-worker policy and existing provider-effect reconciliation.

## Packaging and scope

The packaged `millefeuille._vendor.qualified_gcp_sm` derives historically from
qualified core SHA256
`e901ce7b29e3ecd0188b9523fa6c74f8323c6ff35bf3273e01d91eab70967e47`.
That is historical provenance, not a byte-identity or current-runtime claim.
The materially changed R2 candidate module has SHA256
`2f1350ef5eb81f6f83b70e443c997f9d401c0b8cb15ab77540453ee0349aa5de`;
its current exact bytes are tracked by the source overlay. Public native auth
uses only its `load_allowlist`, `MetadataRestReader` and `materialize` APIs (plus
its explicit legacy-transition validator). It never calls its script main,
protocol, gcloud helper, subprocess or workspace source path. Retained private
legacy functions are provenance, not a supported native auth route. Standard
setuptools package discovery includes the module/subpackage in the wheel; no
external resolver executable must exist at runtime. No new library dependency is
introduced. The existing native progress emitter reports actual acquisition
start/return/failure without provisioner output.

Source/static checks do not prove real authentication, installed-wheel execution,
safe-cut recovery, provider operation or85 completion. Those require the genuine
installed CLI with approved real inputs and independent runtime readback.
