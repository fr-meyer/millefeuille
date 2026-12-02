# Native document-local failure boundary

The ordinary parallel coordinator can exclude a positively settled document
failure without pausing unrelated work. This is not a generic exception policy,
a retry engine, or authority to release historical UNKNOWN holds.

## Exactly supported boundaries

1. The existing typed `PaperIneligible` and local `DirectOCRDocumentError` path,
   with its original no-provider-marker, source hash and settled-cleanup checks.
   No provider-stage document error is newly admitted by this repair.
2. A fresh selected-PDF acquisition timeout. The exception must be exactly
   `TimeoutError`, `httpx.ConnectTimeout` or `httpx.ReadTimeout`, and its **current
   real traceback** must contain the actual native `paper_intake._get` code object
   with `pdf=True` and `extract_and_analyze` code object. This is not traceback
   filename/message matching. Original producer locals must bind the exact item,
   library, fresh non-resumed reservation and run. No completed OCR, download
   continuation, PDF readmission or chunk resume can enter this boundary.

For (2), `observe_download` also validates the exact native three-file graph:

- `reservation.json` equals `runs/<run-id>/01-download-started.json`;
- `runs/<run-id>/00-selected.json` has matching native item/attachment/library and
  versions, with that attachment belonging to the same parent;
- the only directories are the paper, `runs`, and that one run;
- there are no extra files, source PDF, download-verified receipt, OCR/upload,
  model/classification request, publication intent or mutation namespace.

The native producer writes these three files before awaiting the read-only GET.
Only after that await returns does it verify and store the PDF and enter OCR.
The literal graph plus live typed producer exception establishes this specific
new attempt's no-provider/no-writeback boundary. Missing paid markers alone,
exception text, an archived traceback, or discovered request counts do not.
All original read-only custody checks remain; the observation is not a new
custody baseline or a capability.

## Outcome and scheduler behavior

The exact added outcome has `failure_schema` equal to
`millefeuille-isolated-document-failure/v1`, `scope=individual_document`,
`outcome=SETTLED_PRE_PROVIDER_NONMUTATING_FAILURE`,
`new_provider_or_writeback_effects=NOT_STARTED`, `prior_effects=not-reclassified`,
`isolated_document_refusal=true`, and `automatic_retry=false`.

It uses the existing `status=ineligible-before-provider` compatibility envelope
so native collection's already-supported `refused` partition preserves complete
membership while excluding this item from epoch collection and finalization.
For an acquisition timeout it explicitly reports
`document_eligibility=NOT_DETERMINED` and
`failure_kind=selected-pdf-read-timeout`: a failed acquisition is not a claim that
the underlying document is corrupt. The authentic per-stage output and failure
observations retain the outcome/evidence. The item is not a publication success
and remains in unresolved accounting. No callback or GET is resubmitted.

The coordinator checks this boundary in its science, stage and future exception
handlers. A failed boundary validation takes the original global PAUSE/UNKNOWN
path. Credential-epoch boundary exceptions and their same-input drained renewal
flow are unchanged. No shared stop is cleared, even if an independent document
failure settles concurrently.

## Always retain shared stop/fences

Credential/auth/resource/integrity failures, cancellation, pool exhaustion,
unknown paid OCR/model requests, CAS conflicts, arbitrary adapter exceptions,
publication/readback failures and incomplete evidence remain fail-closed.
A primary timeout carrying suppressed native custody-settlement diagnostics or
cleanup notes is also rejected; the original exception must not mask a shared
integrity failure during scope exit.
Scientific REVISE/non-PASS retains its existing independent-review path; this
module neither duplicates it nor grants an extra revision.

The genuine historical `5KSRJDQI` and `5N45DDDJ` acquisition graphs can be inspected
read-only with `observe_download`. That returns `execution_authority=false` and
`historical_outcome_not_reclassified=true`. Their existing outer UNKNOWN holds
remain immutable. This prospective exception handler does not accept archived
exception dictionaries and cannot qualify a replay of either item.
