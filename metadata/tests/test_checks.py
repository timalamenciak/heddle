"""Tests for the compact set of automatic conflict checks."""

import datetime

import pytest
from django.utils import timezone

from core.models import Affiliation, Organization, Person
from metadata.checks import (
    check_org_dup_name,
    check_org_missing_country,
    check_org_no_people,
    check_org_stale,
    check_person_dup_email,
    check_person_dup_name,
    check_person_invalid_orcid,
)
from metadata.models import IssueStatus, MetadataIssue


@pytest.mark.django_db
def test_invalid_orcid_opens_issue():
    person = Person.objects.create(given_name="A", family_name="B", orcid="not-valid")
    check_person_invalid_orcid(person)
    assert MetadataIssue.objects.filter(
        person=person,
        metadata_check__code="person_invalid_orcid",
        status=IssueStatus.OPEN,
    ).exists()


@pytest.mark.django_db
def test_valid_orcid_has_no_issue():
    person = Person.objects.create(
        given_name="A", family_name="B", orcid="0000-0001-2345-6789"
    )
    check_person_invalid_orcid(person)
    assert not MetadataIssue.objects.filter(person=person, status=IssueStatus.OPEN).exists()


@pytest.mark.django_db
def test_duplicate_email_opens_issue_on_both_people():
    first = Person.objects.create(given_name="A", family_name="B", email="dup@example.com")
    second = Person.objects.create(given_name="C", family_name="D", email="dup@example.com")
    check_person_dup_email(first)
    check_person_dup_email(second)
    assert MetadataIssue.objects.filter(
        metadata_check__code="person_dup_email", status=IssueStatus.OPEN
    ).count() == 2


@pytest.mark.django_db
def test_duplicate_name_without_orcid_opens_issue():
    first = Person.objects.create(given_name="Ada", family_name="Lovelace")
    second = Person.objects.create(given_name="Ada", family_name="Lovelace")
    check_person_dup_name(first)
    check_person_dup_name(second)
    assert MetadataIssue.objects.filter(
        metadata_check__code="person_dup_name", status=IssueStatus.OPEN
    ).count() == 2


@pytest.mark.django_db
def test_orcid_distinguishes_same_name():
    first = Person.objects.create(
        given_name="Ada", family_name="Lovelace", orcid="0000-0001-2345-6789"
    )
    second = Person.objects.create(
        given_name="Ada", family_name="Lovelace", orcid="0000-0002-3456-7890"
    )
    check_person_dup_name(first)
    check_person_dup_name(second)
    assert not MetadataIssue.objects.filter(status=IssueStatus.OPEN).exists()


@pytest.mark.django_db
def test_organization_country_check():
    organization = Organization.objects.create(name="No Country Org")
    check_org_missing_country(organization)
    assert MetadataIssue.objects.filter(organization=organization, status="open").exists()
    organization.country = "CA"
    organization.save()
    check_org_missing_country(organization)
    assert not MetadataIssue.objects.filter(organization=organization, status="open").exists()


@pytest.mark.django_db
def test_organization_people_check():
    organization = Organization.objects.create(name="Test Org")
    check_org_no_people(organization)
    person = Person.objects.create(given_name="A", family_name="B")
    Affiliation.objects.create(person=person, organization=organization, is_primary=True)
    check_org_no_people(organization)
    assert not MetadataIssue.objects.filter(organization=organization, status="open").exists()


@pytest.mark.django_db
def test_duplicate_organization_name_opens_issue():
    first = Organization.objects.create(name="Duplicate University")
    second = Organization.objects.create(name="Duplicate University")
    check_org_dup_name(first)
    check_org_dup_name(second)
    assert MetadataIssue.objects.filter(metadata_check__code="org_dup_name").count() == 2


@pytest.mark.django_db
def test_stale_organization_opens_issue():
    organization = Organization.objects.create(name="Stale Corp")
    Organization.objects.filter(pk=organization.pk).update(
        updated_at=timezone.now() - datetime.timedelta(days=400)
    )
    organization.refresh_from_db()
    check_org_stale(organization)
    assert MetadataIssue.objects.filter(organization=organization, status="open").exists()
