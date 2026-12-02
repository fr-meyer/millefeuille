# Oversized PDF OCR source transform

`millefeuille.domain.oversized_pdf_ocr` is a local, bounded source-evidence API.
It does not dispatch OCR, admit a retry, replace historical source identity, or
change a prior provider/writeback outcome. No item key, article or provider
response is hardcoded.

## Why a separate OCR input

A PDF page can be extremely tall even when its file and page count fit ordinary
OCR request limits. A provider may downsample the full page to an unreadable
raster. Complete-page request chunking alone does not fix this case.

The transform partitions each original visible page rectangle (the intersection
of MediaBox and CropBox) into top-to-bottom, left-to-right rectangles no larger
than 1440 by 1440 PDF user-space points. The original content streams and encoded
resources are retained; only the derivative page viewports change. It does not
render, resample, guess text, reconstruct an article, or substitute HTML. There
is no padding, overlap, crop gap or coordinate-system normalization. Rotation
other than zero and UserUnit other than one currently refuse rather than guess.
Original and derivative source identities are necessarily different.

## Supported product API

```python
from millefeuille.domain.oversized_pdf_ocr import transform, materialize

source = {"path": absolute_original_path, "sha256": verified_original_sha256}
# Optional historical md5 and bytes fields are checked, never rewritten.
geometry, empty = transform(source)  # real isolated geometry, no output artifact
manifest = materialize(source, absolute_new_evidence_directory)
```

`transform(source, materialize=True)` returns `(manifest, derivative_bytes)` for
an owning source-pack writer that already has custody of its output directory.
`materialize` writes only into a newly created private directory, with exclusive
no-follow files, a 32 MiB derivative ceiling, and the existing 20 GiB disk floor
plus bounded transform headroom. Existing output directories refuse. Original
PDF bytes and metadata are never intentionally changed.

Each manifest retains original SHA256/MD5/size and all original page MediaBox,
CropBox, visible geometry, encoded content/resource fingerprints; every
derivative page names its original page and exact rectangle. Coverage is
independently checked both inside and outside the child. The serialized
actual derivative is reparsed in isolation and compared against original
encoded content and resources, not merely an estimated page count.

`ocr_box_to_source(tile, [left, top, right, bottom], rendered_width=...,
rendered_height=...)` maps a provider's actual rendered-pixel box into original
unrotated PDF coordinates. Use the provider's actual page dimensions, never an
assumed DPI. The manifest's PDF-to-source transform is the identity because
nonzero crop origins are deliberately retained in the PDF.

## Isolation and finite limits

PDF parsing and writing occur only after the existing Linux x86-64 native
sandbox's disposable kernel-filter installation probe, verified original input
staging and sealing, closure of every FD and final zero-I/O seccomp filter. The
parent uses `copy_verified_file_no_follow` and the supported **original-pdf-v1**
16 MiB profile, not the legacy 1 MiB profile. A legacy size refusal is not proof
that this explicitly supported original profile is unavailable.

The adapter is pinned to the exact shared native child-template SHA256 and
fails closed if it changes. It composes only a preloaded geometry/serialization
operation and an additional fixed-size shared output map into that template;
input staging, kernel filter, sealing and post-filter FD denial are not relaxed.
This bounded adapter avoids an unisolated generic parser while ownership rules
prevent changes to the shared native boundary. A future shared extension API
should replace this version-pinned adapter, with the same executable evidence.

Limits: source <=16 MiB/32 pages; <=64 derivative tiles; derivative <=32 MiB;
control <=256 KiB; 10 CPU seconds/20 wall seconds; 256 MiB address space; no
post-filter filesystem/network/process/FD I/O. Source and derivative-verifier
streams charge a 64 MiB logical-read ceiling per stream. The existing complete
page OCR planner runs inside the same kernel/CPU/memory envelope against the
bounded derivative; its internal in-memory parsers are not claimed to provide
additional logical-read counters. No unbounded parser runs in the parent.

The existing `pdf_chunks.plan_pdf` is invoked on the actual serialized derivative
inside isolation. This version conservatively requires its single-request
result (at most 64 tiles and 32 MiB, below ordinary provider request ceilings).
The manifest includes the normal chunk plan and upload/OCR/delete request
budget, actual upload bytes and billable-page estimate. Monetary spending and
science-stage budgets remain the owning pipeline's separate admission policy.

## Required live integration: known partial effects are not first admission

An evidence transform is **not** a retry authorization. In particular, an old
settled-but-inadequate OCR/science attempt with a known Zotero note must not be
fed into the existing false-local-refusal readmission path: that path requires
no prior paid dispatch, which is false in this situation.

The multi-PDF/source-pack and ordinary CLI owners must, before dispatch:

1. Independently reconcile the original known OCR/science/writeback receipts,
   including known note/attachment identity and current readback. UNKNOWN paid
   or writeback effects remain held. Do not erase history or replay old effects.
2. Journal an explicit, source-quality known-partial adjudication under native
   product locks/authority. The transform manifest has `provider_admission:false`
   and cannot replace this operation; no new provider admission API is supplied
   by this local-only module.
3. Preserve the original attachment/PDF identity. Register the derived OCR-input
   identity, exact transform-manifest pin, page maps and new request identities
   as a new, explicitly authorized source attempt, not as an original-page
   response or a byte-identical retry. Retain current per-item holds.
4. Admit the manifest's actual page/request/upload budget through ordinary
   resource/spend/credential guards, with explicit new-attempt scope.
5. Use the existing chunked OCR machinery on the derived PDF, retaining original
   page/crop mappings alongside normalized derivative-page OCR results. Do not
   relabel tile indexes as original page indexes or double-count text at joins.
6. Require actual section/coverage/quality review before science/classification,
   and independently verify the intended writeback without duplicating known
   notes or attachments. Better geometry is not proof of adequate OCR.

No assistant launcher, credential refresher, external worker or model decision
is a runtime dependency. Until that owning CLI integration and real acceptance
exist, this is a source-transform building block with executable local evidence,
not a claim that the affected paper or complete pipeline has finished.
