# Positively reconciled legacy source → one new native source attempt

`millefeuille.domain.known_partial_source` is a typed intake producer, not a
recovery launcher, credential helper, alternative provider, or dispatch grant.
It owns no worker pool. Its execution body runs inside the existing
`NativeStageDriver` intake/item capability and credential epoch.

## Read-only qualification

```python
assessment = assess(legacy_paper, {
    "path": original_pdf, "sha256": original_sha256,
    "md5": attachment_md5, "bytes": original_size,
})
facts_for_reporting_only = describe(assessment)
```

`assess` authenticates the original manifest/selected attachment, original OCR
reservation/raw response/exact fulltext, upload identity and settled deletion,
both saved OAuth summary/classification request/response identities and artifact
hashes, exactly one acknowledged note POST and its independent note readback,
settled additive tag PATCH, and original PDF-retirement/cloud-readback witnesses.
It requires the complete bounded legacy artifact grammar (including empty
attempt directories); additional, missing, changed or unresolved effects fail
closed. There is no item-key/source-hash whitelist. All identities derive from
the actual artifact chain, not a diagnostic JSON report.

The old OAuth records are explicitly **adapter-attested, not provider-verified**;
no historical usage or scientific-quality PASS is invented. Old weak OCR and its
science are not imported into the new scientific analysis, and historical
classification is never an authoritative taxonomy prior.

File reads and directory enumeration require NOATIME; full ten-field inode,
mode/ownership/link/size/time metadata and file hashes are checked. An owner-owned
0644 diagnostic original is read through the existing bounded stable NOATIME
reader, without chmod or touching its metadata. The assessment cannot be copied,
pickled, constructed from a dict, or reconstructed from `describe`. It is an
observation, not an execution capability; its lifecycle state is process-local.

## Claimed execution and budget

`execute(args, row, campaign, assessment)` returns the standard process result
containing its new deferred science receipt. It requires:

- The real current native intake capability, live registered campaign,
  `kind == "known-partial-source"`, exact immutable selected row, correct
  singleton explicit-scope arguments and distinct new output namespace.
- Current callback/item claim, effect proof, source pins, expiry, credential
  generation, pause/resource guards and retention callback. A JSON descriptor
  cannot satisfy any of those requirements.
- The selected packaged native OpenClaw SDK OAuth science profile. There is no
  executor command, legacy token/HTTP or API-key science fallback. The existing
  Decision API credential and taxonomy preflight remain required before OCR.
- Fresh supported native Zotero parent/complete-children/attachment discovery,
  the existing note's exact data **and version**, and authenticated cloud download
  of the original attachment with matching SHA256, MD5 and length. Local
  assessment alone is never described as live cloud reconciliation.

The assessment is consumed once before exclusive new paper reservation. A
failed attempt is not refunded. The original namespace, receipts, notes, tags,
PDF-retirement evidence and source metadata stay unchanged.

The new original `paper/source.pdf` retains the original attachment identity.
The unchanged isolated `oversized_pdf_ocr.materialize` runs with the supported
16 MiB `original-pdf-v1` boundary. It produces a separately identified derivative
and an exact original-page/viewport map, preserving encoded content/resources.
The derivative must differ from the original and require exactly **one** OCR
request. Its verified native chunk plan binds the actual bytes, pages and
upload/OCR/delete request budget.

Only those verified in-memory derivative bytes enter the existing native
single-request Mistral primitive's prepared-input path; PDF parsing is not moved
outside the isolation boundary. The primitive persistently reserves its output,
does not retry or resume, and records each upload/OCR intent plus cleanup. A
fixed in-product callback revalidates the same actual current native
claim/campaign/credential scope and resources before the one upload and one OCR
handoff; a third admission refuses. Unknown upload/OCR/cleanup stays held.
Cleanup of a known upload uses the primitive's existing separately bounded
settlement policy, rather than abandoning it on an expired work budget.

New science uses `clean_evidence.analyze(..., executor_argv=None)` through the
selected packaged SDK OAuth route, then the ordinary deferred science seal.
Final classification remains the existing native Decision API stage; no old
classification, fabricated OCR text or new science PASS is substituted.

## Small shared caller hooks

This module intentionally does not modify the shared callers. They must select
this typed path instead of broadening ordinary singleton/legacy acceptance:

1. Campaign qualification stores the actual `KnownPartialAssessment` separately
   from serializable dispositions. The report projection is never authority.
   Campaign/passive/lifecycle/item admission permits this positively qualified
   KIND, and `produce_intake` calls `execute` within the existing intake scope.
2. `manifest_lineage.validate` delegates MANIFEST to
   `validate_manifest(run, require_pdf=...)`; the returned source remains the
   original Zotero attachment/PDF, not the derivative upload.
3. `completed_ocr.resolve` delegates NAME to `resolve_ocr(run, record=...)`.
   This authenticates the actual derived OCR, original identity, native transform
   evidence, exact provider pages/fulltext, settled cleanup and source map.
   Ordinary `clean_evidence.project` then verifies the fresh science normally.
4. The actual independent review packet includes `review_paths(run)`:
   OCR evidence/response, `original_transform`, and `original_page_map`.
   The page map explicitly labels fulltext page markers as **derivative** pages,
   not original PDF pages. Each exact UTF-8 block range and markdown digest maps
   to the original page and viewport; no word boxes/citations are fabricated.
   Actual provider pixel boxes, when available, can use the existing
   `oversized_pdf_ocr.ocr_box_to_source` with observed rendering dimensions.
5. Native publication selects `native_prior_note_update.execute` for NAME.
   Its `original()` delegates to `original_note(run)`. That existing transaction
   requires the current publication claim/epoch, independent exact review,
   pre-dispatch admission, exact existing note-version CAS and fresh readback.
   A changed note, conflict or unknown response holds. **Never use note POST.**
6. Source producer/custody accepts the finite new descriptor and `ocr-input`
   grammar in its actual registered first-write transitions. New write order:
   paper/runs/run and reservation/selected/download-start → original PDF →
   `ocr-input/{ocr-tiles.pdf,transform.json}` → descriptor NAME → typed manifest
   MANIFEST → ordinary OCR → source-map → ordinary science/seal.
7. Typed retention uses the complete `physical_sources(run)` list:
   original `paper/source.pdf`, derivative `ocr-input/ocr-tiles.pdf`, and the
   primitive's retained `ocr/direct-mistral/original.pdf` (also derivative).
   Each has its own SHA256/size/role; the last two are **not** original bytes.
   Native retired-custody, seal reconstruction and no-local-PDF validation must
   preserve those individual identities, not assume two original-sized PDFs.
   Missing physical files require the genuine native retired-source witness.

Constants: NAME=`known-partial-source.json`,
SCHEMA=`millefeuille-known-partial-source/v1`,
MANIFEST=`millefeuille-native-known-partial-source-pack/v1`,
KIND=`known-partial-source`.

## What offline proof does not establish

A real unchanged legacy assessment and a genuine isolated original-PDF transform
can qualify locally without auth/provider/private-store writes. They do not
establish fresh cloud reconciliation, a live C4 claim or credential epoch,
transformed-source OCR quality/cost, new OAuth science, current Decision API
classification, independent review, existing-note CAS/readback, or complete
native retirement. Those require the integrated supported product path with
actual authorized inputs. No synthetic responses, mocked providers or serialized
authority receipts are suitable substitutes. The unmodified base intentionally
refuses this campaign kind until its narrow shared hooks are integrated.
