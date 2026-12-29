# Millefeuille

![Version](https://img.shields.io/badge/package_version-0.5.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-blue.svg)
![CodeRabbit Pull Request Reviews](https://img.shields.io/coderabbit/prs/github/fr-meyer/millefeuille?utm_source=oss&utm_medium=github&utm_campaign=fr-meyer%2Fmillefeuille&labelColor=171717&color=FF570A&link=https%3A%2F%2Fcoderabbit.ai&label=CodeRabbit+Reviews)

Millefeuille runs the source-pack, extraction, OpenKB handoff, acceptance, and
classification lifecycle for research-paper attachments discovered from Zotero.

## Table of Contents

- [Choosing a Command Surface](#choosing-a-command-surface)
- [Quick Start](#quick-start)
- [Native Notion tables](#native-notion-tables)
- [Installation](#installation)
- [Platform Support](#platform-support)
- [Runtime Prerequisites](#runtime-prerequisites)
- [Configuration](#configuration)
- [Item Selection & Tagging](#item-selection--tagging)
- [Tag Adding](#tag-adding)
- [PDF Download](#pdf-download)
- [OpenKB/Millefeuille Handoff Export](#openkbmillefeuille-handoff-export)
- [Artifact and Status Inspection](#artifact-and-status-inspection)
- [Lifecycle Tag Migration Preview](#lifecycle-tag-migration-preview)
- [Extraction Modes](#extraction-modes)
- [Troubleshooting](#troubleshooting)
- [License](#license)
- [Contributing](#contributing)

## Choosing a Command Surface

`millefeuille classification-operator` provides a distinct exact-scope Astra
classification call and separately approved proposal/evidence publication. See
[the classification operator contract](docs/classification-live-operator.md).
It neither borrows summary/card authority nor enables live Zotero writes.

The installed `millefeuille live-operator` provides explicit summary/card
planning, no-auth scope preflight, and separately approved execution/publication.
See [the bounded operator recipe](docs/live-operator.md). It does not enable
live classification or Zotero writeback, and does not alter offline stage gates.

Millefeuille currently preserves two command surfaces. Root-level Hydra
overrides such as `millefeuille ocr.enabled=true` run the original monolithic
Zotero/OCR workflow. Named commands such as `millefeuille extract-native` and
`millefeuille run` operate on explicit, verified source-pack evidence. New
automation should target the lifecycle commands, while operators migrating an
existing installation should follow the
[legacy-to-lifecycle migration contract](specs/millefeuille-pipeline/legacy-migration.md).

The migration contract includes the exact command/config mapping, artifact and
tag compatibility, the legacy PageIndex API/SDK versus lifecycle MCP-only
boundary, the release-based deprecation timetable, and safe rollback rules. It
does not remove the working legacy path or grant approval for live operations.

## Quick Start

Complete the [Installation](#installation) and [Runtime Prerequisites](#runtime-prerequisites) steps first, then follow this workflow:

1. **Tag items in Zotero:**
   - Tag items you want to process with the configured include tag (default: `millefeuille`)

2. **Run the pipeline:**
   ```bash
   millefeuille ocr.enabled=true
   # or equivalently:
   python -m millefeuille ocr.enabled=true
   ```

3. **Verify results:**
   - Check your Zotero library for newly created notes
   - Successfully processed items are tagged with the configured success tag(s) (default: `millefeuille-processed`)

### Dry-Run Mode

Test your configuration without creating notes:
```bash
millefeuille processing.dry_run=true ocr.enabled=true
# or equivalently:
python -m millefeuille processing.dry_run=true ocr.enabled=true
```

Dry-run mode performs the full item-selection logic but **does not write any tags or notes** to Zotero. For every matched item the following details are logged:

- **Title**
- **Citation key** — displayed as `[none]` when absent
- **DOI** — displayed as `[none]` when absent
- **Author summary** — e.g. `"Smith, Doe, and Lee"` or `[no authors]`
- **PDF attachment count**
- **Current tags** on the item
- **Would-apply tags** — the success tags that would be written on a real run

A summary line is printed at the end showing the total matched items, total PDFs, and total excluded items.

**Export-only dry-run (no OCR key required):** To validate discovery and log attachment URLs without OCR, use:

```bash
millefeuille processing.dry_run=true export.attachment_urls.enabled=true
# or equivalently:
python -m millefeuille processing.dry_run=true export.attachment_urls.enabled=true
```

This mode does **not** require `PAGEINDEX_API_KEY` or `MISTRAL_API_KEY`. It runs discovery, logs one `[DISCOVERY URL]` record per PDF attachment, and exits — no bytes are downloaded, no notes are written, and no OCR credentials are needed.

### Safe Subset Workflow

Use this five-step staging-tag pattern to validate configuration on a small subset before running on your full library:

1. Tag 2–5 items in Zotero with a staging tag (e.g. `millefeuille-test`).
2. Override `tagging.selection.include.values=[millefeuille-test]` on the CLI.
3. Run with `processing.dry_run=true` to preview.
4. Confirm output, then run live on the subset.
5. Only then widen to the full `millefeuille` tag set.

This pattern applies to selection-retagging, OCR, download, and the OpenKB handoff export.

## Native Notion tables

Use `millefeuille notion-table` to export **one reviewed, rectangular table**
for the Notion Markdown connector. The command runs offline and leaves ordinary
Zotero note conversion and fenced CSV output unchanged. It does not upload the
table, fetch a page or use provider credentials.

Start with a UTF-8 CSV. Keep one header row and a unique key in the first column
of each data row. Each field is a single line of text. Empty measurements,
leading zeros and decimal places are preserved. Header labels must be unique
and nonempty. Remove repeated headers and review the data against the PDF.

```sh
millefeuille notion-table prepare table.csv --pdf source.pdf --name "Yield" --pages 5 --part 2:1:4 --part 3:1:2 --out reviewed.json
millefeuille notion-table render reviewed.json --pdf source.pdf --out request.md > receipt.json
millefeuille notion-table verify reviewed.json request.md first.md second.md --pdf source.pdf --receipt receipt.json
```

1. Set `--pages` to the PDF's page count. Repeat `--part PAGE:FIRST_ROW:COUNT`
   for consecutive pages. Pages start at 1. A page's header is physical row 0,
   so data starts at row 1 or later. The example places four data rows on
   page 2 and two on page 3. Inspect the generated JSON, or supply an equivalent
   reviewed JSON with all cell values stored as strings.
2. Render to a new file and save the printed JSON receipt. It binds the PDF
   bytes, page and row assignments, cell values and request. Use a new receipt
   filename when redirecting stdout. The CLI checks the PDF signature and hash.
   It relies on the reviewer for transcription, page numbers and row positions.
3. After placing the request in Notion through the Markdown connector, save
   two separate reads as UTF-8 with LF line endings. Include only the source
   legend through the closing `</table>` tag, with no extra newline. Verification
   checks that the reads agree byte for byte and match every cell, both header
   flags, column widths and the legend. Supply `--receipt` to check the original
   render bindings too. The CLI cannot establish when a saved read was taken.

The exporter accepts 2–100 rows and columns including headers, 2,000 UTF-16
units per cell or legend, and at most 500,000 bytes of markup. It rejects
merged cells in readback, surrounding whitespace, control characters and active
markup. Output files require a local filesystem with hard-link support.

## Installation

### Install the package

```bash
pip install '.[native]'       # native process/batch, including PDF decoding
pip install -e '.[native]'    # editable native / development install
# pip install .              # portable/legacy commands only, not native processing
```

Native processing additionally requires **Linux x86-64**, Python 3.11+, Node.js
and an installed OpenClaw exposing its supported public completion SDK. The
wheel does not install Node/OpenClaw or authenticate an account. Configure the
installed package location and ordinary ChatGPT OAuth as described in
[Native installation](docs/native-installation.md). There is no GPT API-key or
HTTP fallback, auth-store copy, or external runtime launcher.

After installation, verify the actual installed dependencies and public SDK from
any directory, without authentication refresh or model calls:
```bash
millefeuille --help
python -m millefeuille.domain.native_sdk_bridge --preflight
```

The preflight checks installation readiness only, not OAuth validity, native
kernel isolation on a real PDF, or successful paper processing.

### Optional: conda environment

If you prefer using conda for dependency isolation:
```bash
conda env create -f environment.yml
conda activate millefeuille
pip install '.[native]'
```

The `environment.yml` file supplies the base Python environment. Native mode
still requires the `native` extra, Node/OpenClaw and the supported Linux
capabilities documented above; conda does not provision or authenticate them.

## Platform Support

The supported CI matrix is CPython 3.11, 3.12, and 3.13 on current Ubuntu and
Windows GitHub-hosted runners. Portable commands, contract validation, legacy
single-run retrieval, and secure local reads run on both operating systems.

CI runs on pushes and pull requests to `main`. For a pull request from a branch
in this repository to `dev`, include `[run ci]` in the PR description before
opening, reopening or pushing a commit to run the same read-only test matrix.

Some write paths intentionally require filesystem guarantees that Windows does
not expose through Python's POSIX descriptor APIs:

| Capability | Ubuntu | Windows |
| --- | --- | --- |
| Package import, CLI, validation, and portable secure reads | Supported | Supported |
| Legacy single-run retrieval | Supported | Supported |
| Atomic retrieval-batch publication | Supported and fully tested | Fails closed before publication |
| Exclusive no-follow model-provenance output | Supported and fully tested | Fails closed before output creation |
| Metadata/acceptance transactions and artifact/offline-stage persistence | Supported where required POSIX primitives are available | Unsupported; refuses before effects |
| Pinned-root evidence reads and reviewed-summary handoffs | Supported and fully tested | Fails closed before source-pack I/O |
| OCR operation ledgers and owned HTTP worker | POSIX locks/no-follow primitives required | Fails closed before ledger I/O, credentials or worker launch |
| Kernel-isolated native PDF decoding | Linux x86-64 adapter | Explicit unsupported-platform refusal before input read |

Capability-marked tests for POSIX locks, descriptor-relative mutation checks,
and atomic no-replace publication still run in every Ubuntu matrix job. Windows
jobs skip only those unsupported success/race scenarios and instead exercise
the corresponding fail-closed contracts. macOS is not yet part of the supported
CI matrix; its atomic filesystem semantics must be validated before support is
declared.

Unsupported capability scenarios are reported as skips, never feature passes.
Windows executes the corresponding refusal tests; a green matrix would not
claim Windows support for pinned-root evidence, OCR ledgers, or native decoding.
Portable secure-file reads and legacy retrieval retain their existing guarded
Windows path; no POSIX safety check is relaxed to substitute that path for
pinned-root or mutation operations.

## Native ordinary batches

The packaged `millefeuille batch` command includes local `plan`/`status`,
exclusive policy preparation, sequential ordinary processing, and explicit new-attempt
retry/unstarted continuation. It reuses `process --live --writeback`, not a private
CLI or historical provider route. Old effect graphs remain read-only, never
silently upgraded. See [the batch contract and migration boundary](docs/native-batch.md).

## Runtime Prerequisites

The following environment variables must be set **before running** the pipeline.

### Zotero credentials (required)

```bash
export ZOTERO_LIBRARY_ID="your-numeric-library-id"
export ZOTERO_READ_KEY="your-zotero-read-api-key"
```

`ZOTERO_LIBRARY_ID` is your numeric user library ID, visible in your Zotero web
library URL (`https://www.zotero.org/users/{id}`). `ZOTERO_READ_KEY` is
required for discovery, export, dry-run, and other read operations.

Use one of these credential patterns:

```bash
# Read-only
export ZOTERO_LIBRARY_ID="your-numeric-library-id"
export ZOTERO_READ_KEY="your-zotero-read-api-key"

# Writeback
export ZOTERO_LIBRARY_ID="your-numeric-library-id"
export ZOTERO_READ_KEY="your-zotero-read-api-key"
export ZOTERO_WRITE_KEY="your-zotero-write-api-key"

# Single-key writeback
export ZOTERO_LIBRARY_ID="your-numeric-library-id"
export ZOTERO_READ_KEY="your-zotero-write-api-key"
export ZOTERO_WRITE_KEY="your-zotero-write-api-key"
```

`ZOTERO_WRITE_KEY` is required only when write-capable features are active:
tag adding (`tag_adding.enabled=true`), note creation (`ocr.enabled=true`),
selection tagging, and success/error tagging. You may omit `ZOTERO_WRITE_KEY`
for read-only or export-only runs. Obtain API keys from
[Zotero key settings](https://www.zotero.org/settings/keys).

### OCR provider key (required only when OCR is enabled)

```bash
export PAGEINDEX_API_KEY="your-pageindex-api-key"  # For PageIndex OCR
# or
export MISTRAL_API_KEY="your-mistral-api-key"      # For Mistral OCR
```

**Provider Setup:**
- **PageIndex:** Obtain an API key from the [PageIndex dashboard](https://docs.pageindex.ai). The direct HTTP and optional SDK modes are retained for the legacy Hydra workflow. New lifecycle PageIndex ingestion follows the MCP-only boundary in the [migration contract](specs/millefeuille-pipeline/legacy-migration.md).
- **Mistral:** Obtain API key from [Mistral platform](https://docs.mistral.ai).

> **Note:** `PAGEINDEX_API_KEY` and `MISTRAL_API_KEY` are required **only** when `ocr.enabled=true`. The following run modes work **without** any OCR provider key: export-only dry-run (`processing.dry_run=true export.attachment_urls.enabled=true`), tag-adding-only (`tag_adding.enabled=true`), and download-only (`download.enabled=true`).

> **Note:** Missing or invalid environment variables may cause the CLI to error before help text is shown. If you see unexpected errors on startup, verify your environment variables are set correctly.

## Configuration

The pipeline uses Hydra for configuration management. Most settings can be overridden via command-line arguments. This section covers essential options and command-line configuration.

### Essential Configuration Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `ocr.provider` | string | `pageindex` | OCR provider selection (`mistral` or `pageindex`) |
| `ocr.enabled` | boolean | `false` | Enable OCR processing (required to create notes) |
| `download.enabled` | boolean | `false` | Enable PDF download from Zotero |
| `tag_adding.enabled` | boolean | `false` | Enable citationKey-based Zotero tag assignment |
| `tree_structure.enabled` | boolean | `true` | Enable hierarchical tree structure extraction |
| `processing.extraction_mode` | string | `all_at_once` | Note organization mode (`all_at_once` or `page_by_page`) |
| `processing.batch_size` | integer | varies | Batch processing size (provider-dependent) |
| `tagging.selection.include.values` | list | `[millefeuille]` | Tags items must match to be selected for processing |
| `tagging.selection.include.operator` | string | `or` | How include tags are combined (`and` / `or`) |
| `tagging.selection.exclude.values` | list | `[millefeuille-processed]` | Tags that disqualify items from selection |
| `tagging.selection.exclude.operator` | string | `or` | How exclude tags are combined (`and` / `or`) |
| `tagging.apply_on_success.values` | list | `[millefeuille-processed]` | Tags added to items on successful processing |
| `tagging.apply_on_error.values` | list | `[millefeuille-error]` | Tags added to items on failed processing |
| `tagging.include_abstract` | boolean | `false` | Include abstract in `paper_metadata` passed to OCR |
| `zotero.error_tagging_enabled` | boolean | `true` | Whether error tags are applied on failure |
| `download.upload_folder` | string | — | Example: `./downloads`. Must be set to an explicit path when `download.enabled=true` (packaged placeholders are rejected). |
| `download.max_concurrent_downloads` | integer | `5` | Maximum number of concurrent downloads |
| `storage.base_dir` | string | — | Example: `./data/ocr_output`. Must be set to an explicit path when `processing.save_to_disk=true` (packaged placeholders are rejected). |
| `processing.cleanup_uploaded_files` | boolean | `false` | Controls file deletion after processing (default: false = keep files) |

> **Explicit output paths required in path-consuming modes:**
> - `download.enabled=true` requires an explicit `download.upload_folder` override.
> - `processing.save_to_disk=true` requires an explicit `storage.base_dir` override.
>
> The packaged placeholder defaults are rejected; the CLI will exit with an actionable error if they are not overridden.

### Choosing an OCR Provider

The pipeline supports two OCR providers:

| Feature | PageIndex | Mistral |
|---------|-----------|---------|
| Processing Type | Asynchronous | Synchronous |
| Batch Processing | Optimized (FIFO queue) | Single document |
| Tree Structure | ✅ Full support | ⚠️ Requires PageIndex credentials |
| Best For | Batch processing, hierarchical organization | Single documents, fast processing |

**Recommendation:** For existing legacy installations, **PageIndex OCR** remains
supported for batch processing and hierarchical document organization. New
lifecycle automation should not adopt the direct PageIndex API/SDK client; its
production PageIndex connector follows the MCP-only migration contract and is
not implemented by the fixture-only `extract-ocr` stage yet. Use **Mistral OCR**
for the legacy single-document path when tree structure is not needed.

## Artifact and Status Inspection

The read-only artifact commands inspect Millefeuille artifact indexes without
initializing Zotero, OCR providers, OpenKB, PageIndex, ConDB, ChatIndex, or
model clients.

### Operator Preflight

Validate one strict future-operation packet before any adapter or manual
approval step:

```bash
millefeuille operator-preflight \
  --packet operator-preflight.json \
  --mode preview \
  --format json
```

The packet binds exact mode, source selector and resolved count, run and roots,
operations, targets and destinations, provider/model/profile and budgets,
disposal, stop and rollback controls, acceptance, and allowlisted credential
references. The command checks credential presence without returning or hashing
values and performs no Zotero, provider, OpenKB, index, PDF, or source-pack
operation. Approved-live additionally requires a separate exact MF-100 receipt
and still exits `3` after validation because external execution is unsupported.
A receipt cannot promote preview or read-only-live. See
`specs/millefeuille-pipeline/operator-preflight.md` for the packet/result
schemas, reserved receipt-scope binding, deterministic output, and manual
approval rules.

### Preview Stage Commands

For offline artifact-package validation, Millefeuille also exposes preview and
read-only stage commands that operate on a verified source-pack run directory:

```bash
millefeuille extract-native --source-pack-root ./source-packs --paper-id zotero-ITEM1 --run-id run-001 --evidence native-evidence.json
millefeuille acceptance --source-pack-root ./source-packs --paper-id zotero-ITEM1 --run-id run-001 --handoff handoff.jsonl
millefeuille classify --source-pack-root ./source-packs --paper-id zotero-ITEM1 --run-id run-001 --evidence classification-evidence.json
millefeuille writeback --source-pack-root ./source-packs --paper-id zotero-ITEM1 --run-id run-001 --writeback preview
millefeuille retrieve --source-pack-root ./source-packs --paper-id zotero-ITEM1 --run-id run-001
millefeuille retrieve --source-pack-root ./source-packs --doi https://doi.org/10.1234/example --run-id run-001 --section methods --evidence-need classification --json
millefeuille retrieve --source-pack-root ./source-packs --batch-manifest retrieval-batch.json --summary-scope classification --json
millefeuille models
millefeuille models --plan --profile research-default --stage summarize_full_paper --json
millefeuille models --provenance --plan-file model-plan.json --execution-evidence model-execution-evidence.json --output model-provenance.json --json
millefeuille taxonomy validate --registry taxonomy-registry.json
millefeuille lifecycle-tags registry
millefeuille lifecycle-tags validate --registry lifecycle-tag-registry.v0.1.json --plan migration-plan.json --stage-manifest stage-manifest.json --artifact-index artifact-index.json --acceptance-summary reports/acceptance-summary.json --classification-plan classification/classification-plan.json --classification-decision classification/decisions/ITEM1.json --taxonomy-lock taxonomy-lock.json
millefeuille run --source-pack-root ./source-packs --paper-id zotero-ITEM1 --run-id run-001 --stages acceptance,classify,writeback --handoff handoff.jsonl --classification-evidence classification-evidence.json --release-preflight
```

Single-run stage commands may select an external run package created by the
dry-run artifact writer, or an exact custom manifest within that package:

```bash
millefeuille summarize --source-pack-root ./source-packs --artifact-root ./artifacts --paper-id zotero-ITEM1 --run-id run-001 --evidence summary-evidence.json
millefeuille retrieve --source-pack-root ./source-packs --stage-manifest ./artifacts/zotero-ITEM1/run-001/run-state.json --paper-id zotero-ITEM1 --run-id run-001 --json
```

The default remains the canonical source-pack run. `--artifact-root
source-pack` selects it explicitly. A path root must resolve exactly one
declared package layout; `--stage-manifest` must be inside that package and its
filename must match every manifest ref in the sibling artifact index. Parent
traversal, ambiguous roots, symbolic links or Windows reparse points, and
paper/run/source/stage cross-wiring fail before writes. Batch manifests do not
accept these single-run overrides.

These commands stay offline and preview-only in the current contract slice:

- `taxonomy` validates and derives content-addressed registry, lock, proposal,
  review, apply, and forward-only rollback JSON without generating labels,
  replacing registry files, changing active batch locks, or making live calls.
- `lifecycle-tags` prints or validates the immutable lifecycle vocabulary and
  derives a content-addressed, preview-only migration plan from exact local
  run evidence. Existing Zotero tags remain observations and the command does
  not read or mutate Zotero.
- `acceptance` synthesizes a final verdict from handoff, source-pack,
  extraction, route, structure, summary, card, and index evidence.
- `classify` materializes classification plans, decision records, review
  queues, and writeback previews from explicit local evidence.
- `writeback` turns the preview classification output into a governed Zotero
  writeback plan without mutating Zotero.
- `retrieve` resolves verified packages by paper id, Zotero item key, source-pack
  slug, normalized DOI, or normalized exact title, then lists stored artifact
  references for downstream inspection. Optional scope, grain, index-lane,
  section, page, and classification-evidence filters never paste private paper
  content. Corpus ambiguity, identity drift, traversal, and invalid page queries
  fail closed. Batch mode applies the same filters uniformly after preflighting
  every manifest locator and emits only sorted root-relative refs and status
  metadata.
- `models` prints the bundled offline model-profile catalog and
  `models --plan --profile <id> --stage <summary-stage>` resolves a deterministic
  no-call execution plan. The plan exposes the requested model, reasoning and
  fast-mode controls, authentication lane, fallback policy, live blockers, and
  required provenance fields while proving that no credential lookup or
  provider call occurred. The
  `research-default` page, section, and full-paper summary stages select
  `openai/gpt-6-astra` with `reasoning_effort: xhigh` and `fast_mode: off`.
  `models --provenance --plan-file <json> --execution-evidence <json>`
  requires that plan to match the canonical bundled profile, validates exact
  post-execution evidence against it, and materializes a strict
  `millefeuille-model-provenance/v0.1` JSON record only. The
  materializer rejects unknown fields, prompt/provider/paper payloads, secret
  markers, identity/control drift, leading or trailing string whitespace,
  invalid fallback resolution, invalid token totals, unsafe refs, bare namespace
  refs, or refs outside the trusted `structure/` and `summaries/` artifact
  namespaces, common credential-token and provider-payload marker formats even
  when embedded in any evidence string, refs duplicated within or shared across
  input/output lists, and malformed warnings. The existing `summaries/texts`
  directory ref and arbitrary safe descendants under those namespaces remain
  valid. It does not append
  provenance to a run package, look up credentials, call a provider, or approve
  live execution. An explicit `--output` is created only when every parent is
  traversable without symlinks and the final path does not already exist;
  descriptor-bound writes fail closed on concurrent path replacement and
  reject destinations beneath run-package manifest/index markers. The evidence
  and record schemas reject padded strings and final-newline refs/codes and
  publish a mandatory `x-millefeuille-semantic-validation` assertion for token
  addition, which JSON Schema draft 2020-12 cannot express directly. Generic
  schema validation must therefore be paired with that assertion. Token counts
  are capped at `9007199254740991` so exact-integer arithmetic is portable to
  JSON/JavaScript consumers. The schemas also require input/output ref sets to
  be disjoint. The materializer enforces these assertions for execution
  evidence; callers checking an existing record can use
  `validate_model_provenance_record`. Drift errors identify only the field and
  never echo supplied or expected values.
  This profile, its deterministic no-call execution-plan contract, and its
  strict provider-payload-free provenance materializer are merged on `dev`;
  none authorizes a live provider call or a promotion to `main`.
- `extract-native`, `extract-ocr`, `route`, `structure`, `summarize`, `card`,
  and `index` expose the existing fixture writers as explicit single-paper
  stages and update the run manifest and artifact index.
- `run` chains those fixture stages through `acceptance`, `classify`, and
  `writeback` in canonical order, supports `--resume` with output
  revalidation, and can emit optional release-candidate preflight reporting.
- Derived writes and resume fail closed when artifact root, manifest ref,
  paper, run, source-pack ref, source hash, source identity, stage set, or stage
  status differs across the selected package, source-pack manifest, stage
  manifest, and artifact index.
- `--mode approved-live` and approved-live writeback stop at exit code `3`;
  these commands never turn a preview invocation into a live provider or
  Zotero mutation.

### Lifecycle Tag Migration Preview

MF-161 provides an offline control plane for reviewing lifecycle-tag changes
without contacting Zotero:

```bash
millefeuille lifecycle-tags plan \
  --registry specs/millefeuille-pipeline/lifecycle-tag-registry.v0.1.json \
  --plan-id PLAN-ITEM1-42 \
  --item-key ITEM1 \
  --zotero-version 42 \
  --current-tag millefeuille \
  --current-tag millefeuille-processed \
  --stage-manifest stage-manifest.json \
  --artifact-index artifact-index.json \
  --acceptance-summary reports/acceptance-summary.json \
  --classification-plan classification/classification-plan.json \
  --classification-decision classification/decisions/ITEM1.json \
  --taxonomy-lock taxonomy-lock.json \
  --remove-selection-after-terminal-success
```

The plan binds the item key, exact observed item version and tags, paper, run,
source hash, manifest/index identities, and any acceptance, classification, and
released single-run taxonomy-lock evidence. Tags never count as evidence.
`millefeuille-processed` and every `docai`-prefixed tag are observation-only
and preserved; `docai-pageindex` never means indexed. Classification requires
a passing acceptance summary, classified decision, and matching released lock.

The sole possible removal is the exact `millefeuille` selection tag after
terminal success. It remains a proposal: the future MF-160 executor must
re-read the Zotero version and tags, validate separate approved-live authority,
and emit its own result before any mutation. See the normative
[`lifecycle-tag-migration.md`](specs/millefeuille-pipeline/lifecycle-tag-migration.md)
contract.

### Offline Batch Retrieval

To inspect several existing source-pack runs in one deterministic operation,
provide a strict versioned retrieval manifest instead of a single locator. The
v0.1 lane is merged on `dev`; promotion to `main` or a packaged release remains
separately gated.

```bash
millefeuille retrieve \
  --source-pack-root /path/to/source-packs \
  --batch-manifest /path/to/retrieval-batch.json \
  --evidence-need classification \
  --json
```

The manifest uses `millefeuille-retrieval-batch-manifest/v0.1`, supplies one
traversal-safe `batch_id`, and contains a non-empty `runs` array. Every entry
has `run_id` and exactly one of `paper_id`, `item_key`, `slug`, `doi`, or
`title`; unknown fields and non-string locator values are rejected. The usual
scope, grain, index-lane, section, page, and classification-evidence filters
apply coherently to every resolved run. `--batch-manifest` is preview-only:
every non-preview mode is rejected independently of the generic live-mode gate.
It must not be empty and cannot be combined with direct locators or `--run-id`.

Millefeuille resolves and validates the complete manifest before writing. A
missing or ambiguous identity, duplicate resolved paper/run pair, drifted
package, unsafe artifact ref, or malformed later entry prevents all aggregate
writes. Successful preflight emits byte-stable, sorted artifacts at:

- `batches/millefeuille/<batch-id>/retrieval/batch-retrieval-result.json`
- `batches/millefeuille/<batch-id>/retrieval/batch-retrieval-report.md`

The JSON follows `millefeuille-retrieval-batch-result/v0.1`. Both views contain
only portable refs, locator/source/acceptance status, optional
classification/writeback refs, and aggregate counts. Summary matches are
allowlisted to `grain`, `scope`, and portable `text_ref`; artifact-controlled
`summary_id` values are deliberately excluded. Index lanes are allowlisted to
`lane` and `status`. On supported POSIX local filesystems, batch preflight pins
one no-follow source-root descriptor and opens every source-pack manifest, card,
summary, index, optional artifact, and referenced full-text/summary path relative
to it, without path-based reads or symlink following. Stable file identities,
missing optional inputs, and enumerated corpus entries are snapshotted. Only an
actual absent path is optional; an optional path that exists as a directory,
FIFO, or other non-regular entry fails closed. The external batch manifest is
read no-follow and retained byte-for-byte. Publication
then pins the batch-directory inode, locks the batch directory, creates staging files
exclusively by descriptor, and keeps independently opened read-only verification
and private read/write cleanup descriptors for each owned inode. While the
randomized mode-`0700` staging generation is still unpublished,
Millefeuille validates its exact entry set, rereads both expected byte streams,
rechecks names, inode identities, file metadata, and single-link counts, then
changes the files to mode `0444` and the generation directory to mode `0555`.
A second held-descriptor verification follows those permission changes. The
atomic no-replace rename of that complete generation is the publication commit
point; the parent directory is fsynced afterward for durability, with no
post-publication validation window before commit. If any pre-commit step fails,
Millefeuille truncates and fsyncs only the owned staged inodes through their
retained cleanup descriptors, even if a staged name was displaced or replaced,
so a raced external hard link cannot retain aborted aggregate bytes. Failure
cleanup deliberately does not unlink, rename, or remove namespace
entries because an uncooperative same-UID replacement cannot be conditionally
mutated atomically; unverified entries remain untouched. The failed temporary
generation therefore remains in its reached mode (`0700` or `0555`) with owned
output files reduced to zero bytes for explicit operator cleanup. Exact
byte-identical reruns verify opened read-only regular-file descriptors and no-op,
while incomplete, writable, drifted, symlinked, hard-linked, displaced, or
substituted output fails closed instead of being overwritten. Immediately before
the rerun no-op or atomic rename, while the cooperative batch lock is held,
Millefeuille reopens and revalidates every snapshotted input and corpus entry and
rereads the external batch manifest. Namespace, entry-set, hard-link, or
same-inode content changes observed before that final check fail closed.

The lock serializes cooperating Millefeuille writers; POSIX `flock`, mode bits,
and descriptor checks cannot stop an uncooperative same-UID owner from changing
source inputs or staging after the last validation and before the rename, or
from mutating files after publication. The contract therefore requires trusted
ownership, cooperative same-UID writers, or stronger immutable/content-addressed
storage and does not claim protection against that adversary. The atomic rename
is the completed-operation boundary inside this stated trust model. Platforms or
filesystems without the
required POSIX directory-lock, no-replace rename, and descriptor-relative
primitives fail closed before aggregate publication; package import and legacy
single-run retrieval use their portable legacy read fallback when POSIX
`O_NOFOLLOW` is unavailable. That fallback rejects parent traversal, lstat-checks
every parent and target, rejects symbolic links, Windows reparse points, and
non-regular entries, and binds the opened descriptor to the checked identity
before and after an exact binary read. Size and modification-time snapshots
remain enforced on every platform; POSIX also retains change-time checks, while
Windows excludes its inconsistent descriptor-side `ctime` and opens the file
with a kernel handle that permits shared readers but denies concurrent write
and delete access for the descriptor lifetime. This preview-only path never
includes summary or
paper-card prose, PDFs, or provider payloads, and does not read live Zotero,
recover PDFs, call OCR/models/providers, write OpenKB or an index, or grant
approval for publication or release operations.

### Evidence-safe abandoned staging quarantine

MF-106 provides a separate offline maintenance surface for the zero-byte
unpublished retrieval generations left by the failure path above and for a
forward-compatible, explicitly owned temporary bridge namespace. Inspection
and content-addressed planning are read-only:

```bash
millefeuille maintenance staging inspect \
  --source-root /exact/source-pack-root \
  --quarantine-root /exact/quarantine-root \
  --json
```

Only exact `.retrieval.tmp-<16hex>` generations with the two expected
single-link, read-only, zero-byte files are eligible. Future bridge cleanup
requires an exact direct-child `.millefeuille-bridge.tmp-<16hex>` directory and
a content-addressed `ownership.json` proving `unpublished`/`abandoned` state and
the type, size, and SHA-256 of every private file. Current unmarked bridges,
canonical retrieval, source packs, evidence, nonzero bytes, extra entries,
links/reparse points, hard links, drift, and unknown names are preserved.

Apply requires explicit `--mode approved-live`, a strict plan, and an exact
MF-100 receipt binding the maintenance operation, roots, candidate kind/paths,
count, plan-digest selector, `quarantine-until-mf-197` disposition, and complete
stop set. The v0.1 mutation path is Linux-only: it pins roots and candidate
parents, takes persistent advisory locks, reserves consumed audit evidence, and
uses descriptor-relative atomic no-replace renames. Windows and macOS support
inspection/planning but refuse apply before reservation. Failure rolls moved
generations back when the original names remain free; unresolved state requires
a new plan and receipt. Exact completed reruns are no-effect. Nothing is ever
deleted; permanent disposal remains MF-197. See
[`staging-cleanup.md`](specs/millefeuille-pipeline/staging-cleanup.md).

### Offline Batch Acceptance

To validate several existing source-pack runs in one deterministic offline
operation, provide a versioned batch manifest instead of a single paper and run
identifier:

```bash
millefeuille acceptance \
  --source-pack-root /path/to/source-packs \
  --batch-manifest /path/to/acceptance-batch.json \
  --handoff /path/to/handoff.jsonl \
  --json
```

The manifest uses `millefeuille-acceptance-batch-manifest/v0.1`, has one safe
`batch_id`, and lists unique `paper_id` or `item_key` plus `run_id` locators.
Millefeuille verifies every referenced package and the shared handoff before it
writes any acceptance output. Successful preflight writes the existing
per-run summaries plus a sorted aggregate report at
`batches/millefeuille/<batch-id>/reports/acceptance-batch-summary.{json,md}`.
The aggregate passes only when every run passes; otherwise it records
`needs-review` while retaining the valid per-run results.

This path remains local and fixture-only. It does not read or mutate live
Zotero data, recover PDFs, call OCR/model/OpenKB/index providers, execute
worker agents, or approve a release.

### Offline Batch Classification

To route several accepted runs under one locked taxonomy without model or
worker execution, provide a classification batch manifest:

```bash
millefeuille classify \
  --source-pack-root /path/to/source-packs \
  --batch-manifest /path/to/classification-batch.json \
  --json
```

The manifest uses `millefeuille-classification-batch-manifest/v0.1`, supplies
one traversal-safe `batch_id` and `taxonomy_version`, and lists unique
`paper_id` or `item_key` plus `run_id` locators. Each entry also supplies a
traversal-safe `evidence_ref` relative to the manifest. Every run must already
have passing acceptance evidence, and every referenced classification evidence
file must declare `mode: batch` and the locked taxonomy version.

Millefeuille preflights the complete batch before writing. It preserves the
existing per-run classification artifacts and emits deterministic aggregate
routing output at
`batches/millefeuille/<batch-id>/classification/batch-classification-summary.json`
and `batch-classification-report.md`. The aggregate groups decisions by primary
taxonomy path and counts `classified`, `needs-review`, and
`adjudication-required` results. Review and adjudication outcomes return exit
code `2` without suppressing valid per-run outputs.

This path consumes explicit local evidence only. It does not call a model,
execute worker agents, mutate a taxonomy, write Zotero/OpenKB/index state, or
grant approval for any live or release operation.

### Offline Classification Review And Adjudication

To record a deterministic review or adjudication action for one accepted run,
provide a versioned action-evidence file alongside the run locator:

```bash
millefeuille classify \
  --source-pack-root /path/to/source-packs \
  --paper-id zotero-ITEM1 \
  --run-id run-fixture \
  --action-evidence /path/to/classification-action.json \
  --json
```

Action evidence uses
`millefeuille-classification-action-evidence/v0.1`, names a traversal-safe
`action_id`, and identifies an existing run-relative decision record under the
same accepted paper package. Millefeuille validates the prior paper, run,
source hash, taxonomy version, and evidence refs before writing. Review accepts
`no-change`, `corrected`, or `escalated`; adjudication accepts `confirmed`,
`corrected`, or `taxonomy-change-requested`. Adjudication starts only from a
`needs-review` or `adjudication-required` decision.

Each immutable action package is written under
`classification/actions/<action-id>/` with an action record, final decision,
Markdown views, writeback preview, and deterministic queue or taxonomy-request
JSONL when applicable. The current classification plan, artifact-index refs,
stage status, and canonical writeback preview then point to the final action
state while preserving the prior decision. Exact reruns are byte-stable; reuse
of an action ID with drift is rejected before overwrite.

Resolved actions return exit code `0`. `escalated` and
`taxonomy-change-requested` actions materialize their audit artifacts and return
exit code `2`. This path consumes explicit local evidence only: it does not call
a model, execute worker agents, mutate the locked taxonomy, or write live
Zotero/OpenKB/index/source-pack state.

```bash
millefeuille artifacts --index /path/to/artifact-index.json
millefeuille status --index /path/to/artifact-index.json
millefeuille status --artifact-root /path/to/run --strict
millefeuille status --source-pack-root /path/to/source-packs --paper-id zotero-ITEM1 --run-id run-001 --strict
```

These commands are intentionally outside the Hydra pipeline path. They do not
require `ZOTERO_LIBRARY_ID`, `ZOTERO_READ_KEY`, `ZOTERO_WRITE_KEY`,
`MISTRAL_API_KEY`, or `PAGEINDEX_API_KEY`.

Use `--json` when another tool or agent needs machine-readable output:

```bash
millefeuille status --index /path/to/artifact-index.json --json
```

The canonical source-pack form joins the manifest identity, stage manifest,
artifact index, exact index lanes and selected/card/summary refs, acceptance,
single-paper classification, and writeback plan/result refs. Repeat
`--evidence <json>` for strict local Zotero-state, provider-usage,
index-ledger, quality, or writeback-result observations. These envelopes are
non-authoritative, contain sanitized counts/digests/states only, and never
trigger a live call. Missing evidence is `not-observed`; it blocks only when a
canonical passed stage or approved-live writeback claim requires it.
Live-state evidence must match the one exact source-pack Zotero version, or
the exact post-write version in a bound result; missing or conflicting
multi-source versions fail closed.

`millefeuille status --strict` exits with code `2` for any joined blocker, not
only artifact-index status. Contract drift or unsafe paths return `3`.
Approved-live output can be `observational-live-ready`, never an authoritative
or unqualified live completion. See
`specs/millefeuille-pipeline/status-observability.md`.

Dry-run artifact writing can seed the artifact/status surface from the existing
Zotero discovery and OpenKB handoff preview path:

```bash
millefeuille --artifact-root /path/to/millefeuille-artifacts --run-id dry-run-demo \
  processing.dry_run=true export.openkb_handoff.enabled=true
```

This writes `stage-manifest.json` and `artifact-index.json` under
`<artifact-root>/<paper-id>/<run-id>/` for each discovered paper. It does not
download PDFs, recover source packs, call OCR/model/index providers, write
OpenKB/PageIndex/ConDB/ChatIndex data, or mutate Zotero.

When a verified source pack already exists, `--artifact-root source-pack` writes
the same run artifacts into the source pack analysis area:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --run-id dry-run-demo \
  processing.dry_run=true export.openkb_handoff.enabled=true
```

This requires `<source-pack-root>/zotero/<paper-id>/manifest.json` and writes
only under
`<source-pack-root>/zotero/<paper-id>/analyses/millefeuille/<run-id>/`. It does
not create source packs or alter source evidence; a missing manifest is a hard
configuration/evidence error.

To create a source pack from explicit local recovered-PDF fixture evidence, use
the offline intake command:

```bash
millefeuille source-pack intake \
  --evidence /path/to/recovered-pdf-evidence.json \
  --source-pack-root /path/to/source-packs
```

The evidence JSON must include the Zotero item key, attachment key, canonical
filename, local recovered PDF path, and expected SHA-256. The command verifies
the recovered bytes before writing `manifest.json` and either `source.pdf` for
a one-PDF item or deterministic `sources/*.pdf` entries for a same-item
multi-PDF group. It refuses mismatched hashes or existing pack drift. It does
not read Zotero, download PDFs, call OCR/model providers, write OpenKB/index
data, or mutate Zotero.

The staged dry-run handoff path can also create source packs from explicit
fixture evidence before writing the run artifacts:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --source-pack-intake-evidence /path/to/recovered-pdf-evidence.jsonl \
  --run-id dry-run-demo \
  processing.dry_run=true export.openkb_handoff.enabled=true
```

The evidence file may be one JSON object, a JSON array, an object containing
`evidence` or `records`, or JSONL. Each selected PDF handoff row must have a
matching evidence record with the same Zotero item key, attachment key,
canonical filename, file size, and SHA-256. The command preflights every row
before writing any source pack. It then writes only local source-pack evidence
and Millefeuille artifact manifests under the explicit `--source-pack-root`;
it does not write Zotero, OCR/model providers, OpenKB, PageIndex, ConDB, or
ChatIndex.

One-PDF source packs retain the v0.1 `source.pdf` manifest contract. Same-item
multi-PDF handoff groups use the v0.2 manifest contract: each attachment has a
deterministic traversal-safe `sources/*.pdf` ref, per-source identity and hash
evidence, and the pack has a deterministic `sha256-aggregate:<hex>` hash. The
intake result is one source pack per Zotero item and is idempotent regardless of
handoff-row order.

Once a source pack already exists, the dry-run artifact lane can also stage
fixture extraction sidecars before writing the run artifacts:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --native-extraction-evidence /path/to/native-extraction-evidence.jsonl \
  --ocr-extraction-evidence /path/to/ocr-extraction-evidence.jsonl \
  --run-id dry-run-demo \
  processing.dry_run=true
```

Each extraction evidence record points to a local Markdown fixture file and the
same Zotero item key, attachment key, canonical filename, and SHA-256 already
verified by the source-pack manifest. The dry-run path preflights every native
or OCR record before writing any `extractions/native/*`,
`extractions/mistral-ocr/*`, or artifact-index output. It records requested OCR
model plus returned provider model/version in the OCR sidecar, but still does
not call OCR/model providers, write OpenKB/PageIndex/ConDB/ChatIndex, or mutate
Zotero.

Once both extraction sidecars exist, the same dry-run path can stage a route
selection fixture:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --native-extraction-evidence /path/to/native-extraction-evidence.jsonl \
  --ocr-extraction-evidence /path/to/ocr-extraction-evidence.jsonl \
  --route-selection-evidence /path/to/route-selection-evidence.jsonl \
  --run-id dry-run-demo \
  processing.dry_run=true
```

Route fixture evidence writes `selected/route.json` plus `selected/fulltext.md`
only after the source-pack manifest and required extraction sidecars are
verified. `selected_route=native` requires native extraction evidence,
`selected_route=ocr` requires OCR extraction evidence, and
`selected_route=merged-dual` requires both. The dry-run artifact index then
marks `route` passed and exposes the selected fulltext ref without calling
providers or writing OpenKB/index lanes.

Selected Markdown can first be converted into conservative provider-free
structure evidence without touching source packs:

```bash
millefeuille structure-prepare \
  --route-evidence /path/to/route-selection-evidence.jsonl \
  --output-dir /path/to/local-structure-preparation \
  --json
```

The research model preview identifies structure as the local
`local-markdown-headings-v0.1` builder with no model or authentication.
See [component model boundaries](specs/millefeuille-pipeline/component-model-boundaries.md)
for the separate OpenKB, PageIndex and ChatIndex generation routes.

`structure-prepare` detects explicit `# Page N` markers, Markdown headings,
tables, figures, and numbered references. It emits structure JSON, an outline,
and fixture-compatible evidence with source locators and coverage warnings.
The command preflights the whole batch, rejects drift on replay, and records
zero provider calls, source-pack writes, and Zotero writes in `summary.json`.
It does not claim semantic sections when the selected Markdown exposes none.
Repeat `--route-evidence` to prepare several route records in one batch.

Once the route sidecar exists, the dry-run path can stage that structure
fixture evidence:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --structure-evidence /path/to/structure-evidence.jsonl \
  --run-id dry-run-demo \
  processing.dry_run=true
```

Structure fixture evidence writes `structure/structure.json` plus optional
`structure/outline.md` only after the source-pack manifest, selected route, and
selected fulltext are verified. Evidence prepared by `structure-prepare`
retains the `local-markdown-headings-v0.1` backend and
`selected-markdown` coverage source. The dry-run artifact index then marks
`structure` passed and exposes the structure refs without calling model
providers or writing OpenKB/index lanes.

Selected Markdown and local structure evidence can then be bound to the
configured summary model plans without a provider call:

```bash
millefeuille summarize-prepare \
  --route-evidence /path/to/route-selection-evidence.jsonl \
  --structure-evidence /path/to/structure-evidence.jsonl \
  --output-dir /path/to/summary-preparation \
  --profile research-default \
  --json
```

`summarize-prepare` joins the route and structure identities, verifies the
structure payload, hashes the selected Markdown and structure bytes, and emits
one input-bound preparation package per paper. Each package includes
locator-only page, section, and full-paper work units so a later approved
executor does not have to infer summary scope from prose. Per-paper and batch
summaries expose exact work-unit counts for bounded execution planning without
claiming that a work unit equals a provider call. The packages contain no paper
text or section titles and perform no credential lookup, provider call, summary
generation, source-pack write, or Zotero write. They remain explicitly not
ready for live execution until an approved executor and provider authorization
exist. Replay is idempotent and drift fails closed.

Once the structure sidecar exists, the same dry-run path can stage
hierarchical-summary fixture evidence:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --structure-evidence /path/to/structure-evidence.jsonl \
  --summary-evidence /path/to/summary-evidence.jsonl \
  --run-id dry-run-demo \
  processing.dry_run=true
```

Summary fixture evidence points to a local
`millefeuille-hierarchical-summary/v0.1` JSON file whose `text_ref` files
resolve beside the fixture. The dry-run path preflights the source-pack
manifest plus existing structure sidecar, then writes
`analyses/millefeuille/<run-id>/summaries/hierarchical-summary.json` and
`summaries/texts/*.md` under the run directory. The artifact index marks
`summarize` passed and exposes the summary bundle without calling model
providers or writing OpenKB/index lanes.

A separately published GPT summary can also be reused in a distinct paper-card
run through a hash-verified metadata link. The derived view records both the
consuming run and the original generation run, preserving original text and model
provenance. Planning makes no provider call or write; saving the link keeps its
operator approval gate. See [published summary reuse](specs/millefeuille-pipeline/published-summary-run-link.md).

Once the summary bundle exists, the same dry-run path can stage paper-card
fixture evidence:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --summary-evidence /path/to/summary-evidence.jsonl \
  --card-evidence /path/to/card-evidence.jsonl \
  --run-id dry-run-demo \
  processing.dry_run=true
```

Paper-card fixture evidence points to a local JSON file plus Markdown card
content. New fixtures should use `millefeuille-paper-card/v0.2`: they bind the
run id and declare the intended index lanes as `planned`/`pending`. The
dry-run path preflights the source-pack manifest and existing hierarchical
summary bundle, then writes `cards/paper-card.json` and `cards/paper-card.md`
under `analyses/millefeuille/<run-id>/`. The artifact index marks `card`
passed and exposes both refs without calling model providers or writing
OpenKB/index lanes. Legacy v0.1 cards remain readable and are never rewritten
by the index stage.

Once the paper-card bundle exists, the same dry-run path can stage retrieval
and index fixture evidence:

```bash
millefeuille --artifact-root source-pack \
  --source-pack-root /path/to/source-packs \
  --card-evidence /path/to/card-evidence.jsonl \
  --index-evidence /path/to/index-evidence.jsonl \
  --run-id dry-run-demo \
  processing.dry_run=true
```

Index fixture evidence points to a local
`millefeuille-retrieval-index-status/v0.1` JSON file. The dry-run path
preflights the source-pack manifest, selected fulltext, hierarchical summary,
and paper card, then writes `index/index-status.json` under
`analyses/millefeuille/<run-id>/`. The artifact index marks `index` passed and
surfaces the lane statuses without writing OpenKB/PageIndex/ConDB/ChatIndex.
For a v0.2 card, the same commit refreshes only `index_state` to `observed`,
copies the canonical lane outcomes, and records
`../index/index-status.json`. Identity, prose, evidence, and provenance must
remain value-for-value identical; lane or identity conflicts fail closed, and
an exact rerun is a no-op.

The fixture transaction holds one per-run card/index lock for cooperating
writers. Index publication is create-only. One content-addressed transaction
directory under `recovery/card-index/<digest>/` retains the exact staged index
hardlink and card exchange history; exact retries reuse and validate that
deterministic location instead of accumulating random files in `cards/` or
`index/`. Card refresh uses an atomic capture-and-replace operation: the exact
bytes and stable file identity displaced at the commit point are captured,
revalidated immediately before rollback, and checked again at the restored
canonical path. Rejected replacement bytes remain in the same transaction
directory for operator recovery. The lock serializes Millefeuille writers,
while the atomic capture detects an out-of-band mutation immediately before
commit. A hostile same-owner process can still swap a parent or transaction
name after its last binding check, or keep mutating canonical files after
commit; those observed races fail without reporting success, but preventing
them requires trusted ownership, cooperative writers, or stronger immutable
storage.

The v0.2 card schema and runtime accept both `sha256:<hex>` and
`sha256-aggregate:<hex>` identities. The card/index fixture evidence resolvers
now accept a verified whole-pack v0.2 scope for multi-PDF packs; see
[MF-114 whole-pack materialization](specs/millefeuille-pipeline/multi-source-materialization.md).
Live multi-PDF upstream extraction, OCR, and summary generation still require
separate acceptance.

### Command-Line Configuration

Override configuration from the command line:
```bash
# Change OCR provider
millefeuille ocr=pageindex ocr.enabled=true
# or: python -m millefeuille ocr=pageindex ocr.enabled=true

# Enable/disable tree extraction
millefeuille tree_structure.enabled=true ocr.enabled=true
# or: python -m millefeuille tree_structure.enabled=true ocr.enabled=true

# Change extraction mode
millefeuille processing.extraction_mode=page_by_page ocr.enabled=true
# or: python -m millefeuille processing.extraction_mode=page_by_page ocr.enabled=true

# Multiple overrides
millefeuille ocr=pageindex tree_structure.enabled=true processing.dry_run=true ocr.enabled=true
# or: python -m millefeuille ocr=pageindex tree_structure.enabled=true processing.dry_run=true ocr.enabled=true
```

## Item Selection & Tagging

The pipeline uses a flexible, config-driven tagging system to control which items are processed and how they are tagged afterward. All tagging behaviour is defined under the `tagging` config group.

### Item Selection (`tagging.selection`)

Items are selected for processing based on **include** and **exclude** tag rules:

- **`selection.include.values`** — a list of tags an item must carry to be eligible. Multiple tags are combined with the `include.operator` (`and` requires all tags; `or` requires at least one).
- **`selection.exclude.values`** — a list of tags that disqualify an item. Combined with the `exclude.operator` using the same logic.
- **`conflict_resolution`** controls what happens when an item matches both include and exclude rules:
  - **`exclude_wins`** *(default)* — the item is excluded and not processed.
  - **`include_wins`** — the item is included and processed normally.

### Success and Error Tagging

After processing, the pipeline applies outcome-based tags:

- **`apply_on_success.values`** — tags added to items that were processed successfully (default: `[millefeuille-processed]`).
- **`apply_on_error.values`** — tags added to items that failed during processing (default: `[millefeuille-error]`). Error tagging can be disabled globally by setting `zotero.error_tagging_enabled: false`.

### Rich Metadata

Setting `tagging.include_abstract: true` includes the item's abstract in `paper_metadata` passed to the OCR provider, which can improve extraction quality for academic papers.

### Processing Summary Output

Each processed item's entry in `processing_summary.json` contains a nested **`paper_metadata`** block with the following fields:

- `citation_key`, `title`, `doi`, `item_type`, `date`, `year`, `publication_title`
- `authors`, `editors`, `author_count`, `author_string`
- `tags`, `collections`, `zotero_uri`
- `attachments` (PDF-only)

**Omit-missing-keys rule:** optional fields that are absent from the Zotero item are omitted from the JSON entirely — they are never emitted as `null`.

**`tagging.include_abstract` flag:** when `true`, `abstract_note` is included in `paper_metadata`; when `false` (the default), it is omitted.

### Default Configuration

The full default tagging configuration (`millefeuille/conf/tagging/default.yaml`):

```yaml
# Tagging workflow configuration
selection:
  include:
    values:
      - millefeuille
    operator: "or"
  exclude:
    values:
      - millefeuille-processed
    operator: "or"
  conflict_resolution: "exclude_wins"

apply_on_success:
  values:
    - millefeuille-processed

apply_on_error:
  values:
    - millefeuille-error

include_abstract: false
```

### Overriding via CLI

Override tagging settings from the command line:

```bash
millefeuille "tagging.selection.include.values=[my-tag]"
# or: python -m millefeuille "tagging.selection.include.values=[my-tag]"
```

### Selection-Based Retagging

Use `selection_tagging` to add and remove tags on items matched by `tagging.selection` without running OCR or download:

- **`selection_tagging.enabled`** — enable selection-based retagging.
- **`selection_tagging.add.values`** — tags to add to each matched item.
- **`selection_tagging.remove.values`** — tags to remove from each matched item.

Dry-run preview:

```bash
python -m millefeuille \
  processing.dry_run=true \
  selection_tagging.enabled=true \
  "selection_tagging.add.values=[millefeuille-v2]" \
  "selection_tagging.remove.values=[millefeuille]"
```

Live run (same command without `processing.dry_run=true`):

```bash
python -m millefeuille \
  selection_tagging.enabled=true \
  "selection_tagging.add.values=[millefeuille-v2]" \
  "selection_tagging.remove.values=[millefeuille]"
```

`selection_tagging` and `tag_adding` are **mutually exclusive** — the CLI exits with a config error if both are enabled. A live run with `selection_tagging` requires `ZOTERO_WRITE_KEY`.

## Tag Adding

Optional step that applies Zotero tags to items by matching their **citation keys** (no OCR/notes are created in tag-adding-only mode).

### Key configuration
- `tag_adding.enabled`: set to `true` to enable tag adding.
- `tag_adding.assignments`: a dictionary mapping `citation_key -> list[str]` (tags to add).
- `tag_adding.replace_all_existing_tags` (opt-in, destructive): when `true`, all existing tags are replaced with the assigned tags.

### Citation key matching
- Matching is **exact**, **case-sensitive**, and **whitespace-trimmed**.
- The citation key is resolved from Zotero data using this precedence:
  1. `item["data"]["citationKey"]` (preferred when present and non-empty)
  2. a `Citation Key: <key>` line in `item["data"]["extra"]`

### Environment override (recommended for large mappings)
- If you set `TAG_ADDING_ASSIGNMENTS_JSON` to a JSON object of the form `{ "citation_key": ["tag1", "tag2"] }`, the app will enable tag-adding automatically.

Example:
```bash
export TAG_ADDING_ASSIGNMENTS_JSON='{"Smith2020":["millefeuille-tag1","millefeuille-tag2"]}'
millefeuille tag_adding.enabled=true
# or: python -m millefeuille tag_adding.enabled=true
```

## PDF Download

Optional step that downloads PDFs from Zotero items to local disk (used as an input for OCR, and also supported in download-only mode).

### Key configuration
- `download.enabled`: set to `true` to enable PDF downloads.
- `download.upload_folder`: local directory for downloaded PDFs (must be overridden with an explicit path when `download.enabled=true`).
- `download.preserve_filenames`: whether to preserve the original PDF filenames (default: `true`).
- `download.create_subfolders`: whether to create subfolders under `upload_folder` (default: `false`).
- `download.skip_existing`: whether to skip PDFs that already exist locally (default: `true`).
- `download.max_concurrent_downloads`: maximum number of concurrent downloads (default: `5`).
- Retry is configurable via `download.retry.*` (see `millefeuille/conf/download/default.yaml`).

### Important constraint
- `processing.dry_run=true` does not download PDFs. It can be combined with
  `download.enabled=true` only for selection-tagging preview workflows where
  `selection_tagging.enabled=true`.

Examples:
```bash
# Download-only (explicit output path required)
millefeuille download.enabled=true download.upload_folder=/path/to/downloads
# or: python -m millefeuille download.enabled=true download.upload_folder=/path/to/downloads

# Download + OCR
millefeuille download.enabled=true download.upload_folder=/path/to/downloads ocr.enabled=true
# or: python -m millefeuille download.enabled=true download.upload_folder=/path/to/downloads ocr.enabled=true
```

## OpenKB/Millefeuille Handoff Export

Produces a durable, credential-free JSONL file (`openkb-millefeuille-handoff/v0.1`) that an external OpenKB/Millefeuille helper can consume to recover and verify Zotero PDF attachments. No authenticated URLs, API keys, or file payloads are stored.

**Key facts:**

- `ZOTERO_READ_KEY` is sufficient — no write key needed.
- No OCR provider key required.
- Recovery uses Zotero API keys only; no pre-built URLs are stored.
- Optional `export.openkb_handoff.compute_sha256=true` transiently fetches
  attachment bytes in memory to compute SHA-256 and upgrade row verification
  to `full`; no PDF payload is written or stored.
- Live export runs the same validators as dry-run and fails closed on unsafe rows.
- Dry-run first is **recommended** but **not required** by the CLI.

**Validate-only dry-run (no output file):**

```bash
python -m millefeuille \
  processing.dry_run=true \
  export.openkb_handoff.enabled=true \
  "tagging.selection.include.values=[millefeuille-test]"
```

**Explicit preview mode (writes a non-authoritative preview file):**

```bash
python -m millefeuille \
  processing.dry_run=true \
  export.openkb_handoff.enabled=true \
  export.openkb_handoff.preview_jsonl_path=./handoff-dry-run.preview.jsonl \
  "tagging.selection.include.values=[millefeuille-test]"
```

Note: the preview file is non-authoritative and written only to `preview_jsonl_path`. The live `jsonl_path` is never written in dry-run.

**Strong verification preview/readiness run:**

Use this for merge readiness, dogfood, or production verification when Zotero-hosted PDFs should produce `verification_strength=full` and no weak-verification warning. It transiently fetches each PDF in memory to compute SHA-256, but does not write or store PDF payloads.

```bash
python -m millefeuille \
  processing.dry_run=true \
  ocr.enabled=false \
  download.enabled=false \
  tag_adding.enabled=false \
  selection_tagging.enabled=false \
  export.openkb_handoff.enabled=true \
  export.openkb_handoff.compute_sha256=true \
  export.openkb_handoff.preview_jsonl_path=./handoff-dry-run.preview.jsonl \
  "tagging.selection.include.values=[millefeuille-test]"
```

**Live export:**

```bash
python -m millefeuille \
  export.openkb_handoff.enabled=true \
  export.openkb_handoff.jsonl_path=./handoff.jsonl \
  "tagging.selection.include.values=[millefeuille]"
```

For production-grade handoff verification, include `export.openkb_handoff.compute_sha256=true` in the live command as well.

**Configuration reference:**

| Key | Type | Default | Description |
|---|---|---|---|
| `export.openkb_handoff.enabled` | bool | `false` | Enable handoff export |
| `export.openkb_handoff.jsonl_path` | string | `null` | Live output path (required for live export) |
| `export.openkb_handoff.preview_jsonl_path` | string | `null` | Preview output path (dry-run only) |
| `export.openkb_handoff.include_item_type` | bool | `true` | Include parent item type |
| `export.openkb_handoff.include_zotero_version` | bool | `true` | Include Zotero item version |
| `export.openkb_handoff.compute_sha256` | bool | `false` | Transiently fetch PDF bytes and compute SHA-256 for `full` verification |

## Extraction Modes

Choose how pages are organized into notes. Both modes work with all OCR providers. Use `all_at_once` (default) to consolidate all document content in a single note, or `page_by_page` for separate notes per page.

| Feature | All-at-Once (Default) | Page-by-Page |
|---------|----------------------|--------------|
| Notes per PDF | Single note | One note per page |
| Page separators | `--- Page N ---` markers | N/A (each page is separate) |
| Note title format | `"{filename} -\nOCR (All Pages)"` | `"Page N -\n{filename} -\nOCR"` |
| Best for | Single consolidated view, easier searching | Page-by-page organization, large documents |
| Size limits | Auto-splits if content exceeds threshold | Auto-splits per page if needed |

## Troubleshooting

Common issues and solutions when running the pipeline:

### API Key and Tree Extraction Issues

**API keys**: Ensure the correct environment variable is set (see [Runtime Prerequisites](#runtime-prerequisites)):
- `PAGEINDEX_API_KEY` for PageIndex OCR
- `MISTRAL_API_KEY` for Mistral OCR

These keys are only required when `ocr.enabled=true`; non-OCR runs (export-only dry-run, tag-adding, download-only) do not need them.

**Tree extraction**: Requires PageIndex provider (`ocr.provider: pageindex`), valid `PAGEINDEX_API_KEY`, and `tree_structure.enabled: true` (see [Configuration](#configuration)).

### No Items Found

Verify:
- Items are tagged with the configured include tag(s) (see `tagging.selection.include.values`, default: `millefeuille`)
- Items are not already tagged with the configured exclude tag(s) (see `tagging.selection.exclude.values`, default: `millefeuille-processed`)
- `ZOTERO_LIBRARY_ID` env var is set to your correct numeric library ID
- `ZOTERO_READ_KEY` has read access to the specified library

### Note Size Exceeded

If notes exceed Zotero's size limits:
- Adjust `processing.note_size_threshold` to reduce note size
- Enable `processing.auto_split_oversized_notes` to automatically split large notes
- Consider using `extraction_mode: page_by_page` for very large documents (see [Extraction Modes](#extraction-modes))

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request or open an Issue on GitHub.

For major changes, please open an issue first to discuss what you would like to change.

Verified duplicate dispositions are described in the
[reviewed duplicate profile contract](specs/millefeuille-pipeline/duplicate-profile-review.md).

### Classification model request boundary

See [Classification model request boundary](specs/millefeuille-pipeline/classification-model-boundary.md) for accepted-run planning, reuse of published summaries, locked-taxonomy joins and strict transient output validation.

The bundled `research-default.classify` preview matches the accepted-run GPT
request: `openai/gpt-6-astra`, `xhigh`, subscription OAuth and no fallback.
Planning and dispatch reject changed model, authentication or profile defaults
before any provider call.

Multi-PDF downstream card/index evidence is documented in
[MF-114 whole-pack materialization](specs/millefeuille-pipeline/multi-source-materialization.md).

Verified published summaries are available through
[read-only retrieval](specs/millefeuille-pipeline/published-summary-retrieval.md),
with original generation lineage and source integrity checks.

Published GPT summary batches use retrieval manifest/result v0.2 with explicit
published-run refs and complete pinned-root source/publication snapshots. Original
summary identity, locators and lineage are retained; v0.1 inline batches remain
compatible. See [published summary retrieval](specs/millefeuille-pipeline/published-summary-retrieval.md).

### Offline run-package preview

```sh
millefeuille source-pack run-package-preview --source-pack-root /path/to/source-packs --item-key ITEM1234 --run-id saved-run --json
```

Verifies an existing multi-source native run and emits metadata only: planned
files, input inventory and `preview_sha256`, with `status: planned`, `writes: 0`
and `provider_calls: 0`. Omit `--json` for a concise human summary. No content
generation, publication, recovery, approval or provider calls are performed.
See [operator guidance](specs/millefeuille-pipeline/multi-source-run-package.md).

Package metadata is 0.5.0, not a new release claim. CI has no release mutation job.
Promotion, tags, assets, package publication and activation remain separately
approved: see [release policy](specs/millefeuille-pipeline/release-version-policy.md).

### Read-only native fixture inspection

With the optional `native` extra available, use the packaged entrypoint:

```sh
millefeuille inspect-native --pdf original.pdf --sha256 HEX --format json --trusted-original-fixture
```

Restricted to trusted original synthetic fixtures, not untrusted/production PDFs:
no CPU/memory isolation exists. Caps: 1 MiB input, 32 pages, 1 MiB decoded UTF-8
text; oversize content is refused, not truncated. Default stdout contains hashes,
counts, tool/limitations and source-hash-qualified page routes, no source prose.
`--include-text` explicitly authorizes full source plaintext disclosure to stdout
(and caller captures/logs), within those limits. No files, credentials, provider
requests or fallback are used. Empty pages are `needs-ocr`, never success.
All observations remain `needs-review`. A reviewer may explicitly use observations
to prepare existing native evidence inputs; no upstream stages are automatically
fed or altered. Scanned/mixed OCR success remains OPEN_G2; layout fidelity remains
unqualified. See [source limitations](specs/millefeuille-pipeline/supported-sources.md).
