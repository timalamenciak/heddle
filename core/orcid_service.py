"""ORCID public-API integration. No tokens stored or logged. Derived data
becomes MetadataSuggestion records; it never overwrites human-entered fields."""

from typing import Any

from django.utils import timezone

from .identifiers import normalize_orcid as normalize_orcid
from .identifiers import validate_orcid
from .models import ORCIDProfile, ORCIDWork

# ---------------------------------------------------------------------------
# HTTP fetcher (injectable for tests)
# ---------------------------------------------------------------------------


def _default_fetcher(orcid: str) -> dict[str, Any]:
    from enrichment.adapters.http import get_json

    url = f"https://pub.orcid.org/v3.0/{orcid}"
    return get_json(url)


def fetch_orcid_record(orcid: str, *, fetcher=None) -> dict[str, Any]:
    """Fetch the ORCID 3.0 public record. Pass *fetcher* in tests to avoid HTTP."""
    fn = fetcher or _default_fetcher
    return fn(orcid)


# ---------------------------------------------------------------------------
# Record parsing helpers
# ---------------------------------------------------------------------------


def _extract_given_name(record: dict) -> str:
    try:
        return record["person"]["name"]["given-names"]["value"] or ""
    except (KeyError, TypeError):
        return ""


def _extract_family_name(record: dict) -> str:
    try:
        return record["person"]["name"]["family-name"]["value"] or ""
    except (KeyError, TypeError):
        return ""


def _extract_works(record: dict) -> list[dict]:
    try:
        groups = record["activities-summary"]["works"]["group"]
    except (KeyError, TypeError):
        return []
    results = []
    for group in groups:
        summaries = group.get("work-summary", [])
        if summaries:
            results.append(summaries[0])  # first summary = most-recent version in group
    return results


def _date_value(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    parts = []
    for key in ("year", "month", "day"):
        part = value.get(key)
        if not isinstance(part, dict) or not part.get("value"):
            break
        parts.append(str(part["value"]).zfill(2) if key != "year" else str(part["value"]))
    return "-".join(parts)


def _int_value(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _extract_employments(record: dict) -> list[dict[str, Any]]:
    """Return normalized public ORCID employment summaries, newest/current first."""
    try:
        groups = record["activities-summary"]["employments"]["affiliation-group"]
    except (KeyError, TypeError):
        return []

    employments = []
    for group in groups or []:
        summaries = []
        for wrapper in group.get("summaries", []) or []:
            if isinstance(wrapper, dict):
                summaries.append(wrapper.get("employment-summary", wrapper))
        summaries.extend(group.get("employment-summary", []) or [])
        for summary in summaries:
            if not isinstance(summary, dict):
                continue
            organization = summary.get("organization") or {}
            name = str(organization.get("name") or "").strip()
            if not name:
                continue
            address = organization.get("address") or {}
            disambiguated = organization.get("disambiguated-organization") or {}
            identifier = str(
                disambiguated.get("disambiguated-organization-identifier") or ""
            ).strip()
            identifier_source = str(disambiguated.get("disambiguation-source") or "").strip()
            ror_id = ""
            if identifier_source.upper() == "ROR":
                ror_id = identifier.rstrip("/").rsplit("/", 1)[-1]
            employments.append(
                {
                    "put_code": summary.get("put-code"),
                    "organization_name": name,
                    "organization_country": str(address.get("country") or "").upper(),
                    "organization_city": str(address.get("city") or ""),
                    "organization_region": str(address.get("region") or ""),
                    "organization_identifier": identifier,
                    "organization_identifier_source": identifier_source,
                    "ror_id": ror_id,
                    "department_name": str(summary.get("department-name") or ""),
                    "role_title": str(summary.get("role-title") or ""),
                    "start_date": _date_value(summary.get("start-date")),
                    "end_date": _date_value(summary.get("end-date")),
                    "display_index": _int_value(summary.get("display-index")),
                }
            )
    return sorted(
        employments,
        key=lambda item: (
            bool(not item["end_date"]),
            item["start_date"],
            item["display_index"],
        ),
        reverse=True,
    )


# ---------------------------------------------------------------------------
# Work sync
# ---------------------------------------------------------------------------


def _sync_works(person, profile: ORCIDProfile, record: dict) -> None:
    for ws in _extract_works(record):
        put_code = ws.get("put-code")
        if not put_code:
            continue
        title = ""
        try:
            title = ws["title"]["title"]["value"] or ""
        except (KeyError, TypeError):
            pass
        work_type = ws.get("type", "")
        pub_year = None
        try:
            pub_year = int(ws["publication-date"]["year"]["value"])
        except (KeyError, TypeError, ValueError):
            pass
        doi = ""
        try:
            for ext_id in ws["external-ids"]["external-id"]:
                if ext_id.get("external-id-type") == "doi":
                    doi = ext_id.get("external-id-value", "")
                    break
        except (KeyError, TypeError):
            pass
        ORCIDWork.objects.update_or_create(
            person=person,
            put_code=put_code,
            defaults={
                "profile": profile,
                "title": title[:500],
                "work_type": work_type,
                "publication_year": pub_year,
                "doi": doi,
                "raw_work": ws,
            },
        )


# ---------------------------------------------------------------------------
# Suggestion generation
# ---------------------------------------------------------------------------


def _names_differ(a: str, b: str) -> bool:
    return a.strip().lower() != b.strip().lower()


def _generate_suggestions(person, profile: ORCIDProfile, record: dict) -> list:
    from metadata.models import MetadataSuggestion, SuggestionStatus

    created = []
    for field, current, remote in [
        ("given_name", person.given_name, profile.given_name_remote),
        ("family_name", person.family_name, profile.family_name_remote),
    ]:
        if not remote:
            continue
        if not _names_differ(current, remote):
            continue
        if MetadataSuggestion.objects.filter(
            person=person, field_name=field, status=SuggestionStatus.OPEN
        ).exists():
            continue
        sug = MetadataSuggestion.objects.create(
            person=person,
            field_name=field,
            current_value=current,
            suggested_value=remote,
            source="orcid_sync",
            confidence_score=0.9,
            detail=(f"ORCID public record shows '{remote}' but the stored value is '{current}'."),
        )
        created.append(sug)

    current_employments = [item for item in _extract_employments(record) if not item["end_date"]]
    if current_employments:
        employment = current_employments[0]
        current_org = person.primary_organization
        current_name = current_org.name if current_org else ""
        suggested_name = employment["organization_name"]
        already_matches = " ".join(current_name.lower().split()) == " ".join(
            suggested_name.lower().split()
        )
        has_open_suggestion = MetadataSuggestion.objects.filter(
            person=person,
            field_name="primary_organization",
            status=SuggestionStatus.OPEN,
        ).exists()
        if not already_matches and not has_open_suggestion:
            detail_parts = [f"ORCID lists a current employment at {suggested_name}."]
            if employment["role_title"]:
                detail_parts.append(f"Role: {employment['role_title']}.")
            if employment["department_name"]:
                detail_parts.append(f"Department: {employment['department_name']}.")
            if employment["ror_id"]:
                detail_parts.append(f"ROR: {employment['ror_id']}.")
            created.append(
                MetadataSuggestion.objects.create(
                    person=person,
                    field_name="primary_organization",
                    current_value=current_name,
                    suggested_value=suggested_name,
                    suggested_data=employment,
                    source="orcid_sync",
                    confidence_score=0.85 if employment["ror_id"] else 0.7,
                    detail=" ".join(detail_parts),
                )
            )
    return created


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def sync_person_orcid(person, *, fetcher=None, create_suggestions: bool = True) -> list:
    """Fetch ORCID public record, cache it, and return any new MetadataSuggestions.

    Returns an empty list if person has no ORCID or if validation fails.
    Derived data is NEVER written directly to Person fields.
    """
    if not person.orcid or not validate_orcid(person.orcid):
        return []

    record = fetch_orcid_record(person.orcid, fetcher=fetcher)

    given_remote = _extract_given_name(record)
    family_remote = _extract_family_name(record)

    profile, _ = ORCIDProfile.objects.update_or_create(
        person=person,
        defaults={
            "fetched_at": timezone.now(),
            "given_name_remote": given_remote,
            "family_name_remote": family_remote,
            "raw_record": record,
        },
    )

    _sync_works(person, profile, record)
    return _generate_suggestions(person, profile, record) if create_suggestions else []
