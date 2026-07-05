import pytest

from core.models import Person
from metadata.checks import check_person_dup_email, check_person_invalid_orcid
from metadata.services import compute_person_quality


@pytest.mark.django_db
def test_unique_compact_profile_has_no_review_penalty():
    person = Person.objects.create(given_name="A", family_name="B")
    score, breakdown = compute_person_quality(person)
    assert score == 100
    assert breakdown == []


@pytest.mark.django_db
def test_invalid_orcid_reduces_score():
    person = Person.objects.create(given_name="A", family_name="B", orcid="invalid")
    check_person_invalid_orcid(person)
    score, breakdown = compute_person_quality(person)
    assert score < 100
    assert breakdown[0]["check_code"] == "person_invalid_orcid"


@pytest.mark.django_db
def test_duplicate_email_reduces_score():
    first = Person.objects.create(given_name="A", family_name="B", email="dup@example.com")
    Person.objects.create(given_name="C", family_name="D", email="dup@example.com")
    check_person_dup_email(first)
    score, breakdown = compute_person_quality(first)
    assert score < 100
    assert breakdown[0]["check_code"] == "person_dup_email"
