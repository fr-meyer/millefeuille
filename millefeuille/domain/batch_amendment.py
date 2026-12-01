"""Read-only native owner-envelope arithmetic; never executable authority."""

from millefeuille.domain import standalone_writeback as n

FIELDS = {"pages", "money", "tokens", "physical_requests", "nodes"}

CONSTRAINTS = {
    "actualTaxonomyCreationLimitsUnchanged",
    "existingSDKBoundedLogicalSpendingDeferralUnchanged",
    "SDKNominalExposureIsNotBilling",
    "allOtherHistoricalUnknownHoldsPreserved",
    "serviceAccountQuotasOrCreditsNotIncreasedOrClaimed",
    "modelAuthProviderRouteUnchanged",
}


def dimensions(value, prospective=False):
    names = {
        "pages": "OCRPages",
        "money": "externalOCRDecisionReserveUSD"
        if prospective
        else "externalReserveUSD",
        "tokens": "externalTokenReservationUnits"
        if prospective
        else "tokenReservationUnits",
        "physical_requests": "externalHTTPRequestReservationUnits"
        if prospective
        else "HTTPRequestReservationUnits",
        "nodes": "classificationNodeReservationUnits",
    }
    n.require(set(value) == set(names.values()))
    out = {}
    for dim, name in names.items():
        n.require(type(value[name]) is int and 0 <= value[name] <= 10**12)
        out[dim] = value[name] * (10**6 if dim == "money" else 1)
    n.require(all(v <= 2**53 - 1 for v in out.values()))
    return out


def approved(ref):
    """Read real owner record and proposal only; issues no executable admission."""
    from millefeuille.domain.batch_policy import checked

    a = checked(ref)
    p = checked(a["approvedProposal"])
    manifest = checked(a["manifest"])
    n.require(a["schema"] == "millefeuille-owner-envelope-approval/v1")
    n.require(a["kind"] == "GENUINE_OWNER_SCOPE_RECORD_NOT_EXECUTABLE_GRANT")
    n.require(
        a["approved"] is True
        and a["owner"] == a["verifiedRequester"]
        and bool(a["owner"])
    )
    n.require(
        a["automaticRetry"] is False
        and a["authorizationDoesNotProveSourceAcceptanceOrRuntimeQualification"] is True
    )
    n.require(
        set(a["constraints"]) == CONSTRAINTS
        and all(v is True for v in a["constraints"].values())
    )
    n.require(
        p["kind"] == "OWNER_APPROVAL_REQUEST_NOT_AUTHORITY" and p["approved"] is False
    )
    n.require(p["manifest"] == a["manifest"] and p["scope"] == a["scope"])
    n.require(all(p[k] is True for k in CONSTRAINTS))
    for x, y in (
        ("prospectiveEnvelope", "requestedProspectiveEnvelope"),
        ("retainedKnownExternalDebt", "existingKnownExternalHoldsPreserved"),
        ("combinedReservationCeilings", "derivedCombinedReservationCeilings"),
    ):
        n.require(a[x] == p[y])
    from millefeuille.cli.batch import load_manifest

    n.require(load_manifest(a["manifest"]["path"]) == manifest)
    count = manifest["batch_size"]
    n.require(type(count) is int and count > 0)
    prospective = dimensions(a["prospectiveEnvelope"], True)
    retained = dimensions(a["retainedKnownExternalDebt"])
    full = dimensions(a["combinedReservationCeilings"])
    n.require(all(full[k] == retained[k] + prospective[k] for k in FIELDS))
    n.require(all(prospective[k] % count == 0 for k in FIELDS))
    per_paper = {k: prospective[k] // count for k in FIELDS}
    n.require(all(v > 0 for v in per_paper.values()))
    return {
        "approval": a,
        "manifest": manifest,
        "prospective": prospective,
        "retained": retained,
        "full": full,
        "per_paper": per_paper,
        "first": {k: retained[k] + per_paper[k] for k in FIELDS},
    }
