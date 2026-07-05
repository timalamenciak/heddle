import pytest
from django.urls import reverse

from core.models import (
    Affiliation,
    AssignmentMethod,
    ExpertiseLevel,
    ExpertiseTerm,
    Organization,
    Person,
    PersonDiscipline,
    Vocabulary,
)


@pytest.fixture
def person(db):
    return Person.objects.create(given_name="Ada", family_name="Lovelace", email="ada@example.com")


@pytest.fixture
def org(db):
    return Organization.objects.create(name="Test University")


@pytest.mark.django_db
class TestPersonListView:
    def test_requires_login(self, client):
        response = client.get(reverse("core:person_list"))
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]

    def test_viewer_can_access(self, client, viewer, person):
        client.force_login(viewer)
        response = client.get(reverse("core:person_list"))
        assert response.status_code == 200

    def test_shows_people(self, client, viewer, person):
        client.force_login(viewer)
        response = client.get(reverse("core:person_list"))
        assert b"Ada" in response.content

    def test_filter_by_country(self, client, viewer):
        canadian = Person.objects.create(given_name="Canadian", family_name="Researcher")
        american = Person.objects.create(given_name="American", family_name="Researcher2")
        ca_org = Organization.objects.create(name="Canadian University", country="CA")
        us_org = Organization.objects.create(name="American University", country="US")
        Affiliation.objects.create(person=canadian, organization=ca_org, is_primary=True)
        Affiliation.objects.create(person=american, organization=us_org, is_primary=True)
        client.force_login(viewer)
        response = client.get(reverse("core:person_list"), {"country": "CA"})
        assert response.status_code == 200
        assert list(response.context["page"].object_list) == [canadian]

    def test_htmx_returns_partial(self, client, viewer, person):
        client.force_login(viewer)
        response = client.get(reverse("core:person_list"), HTTP_HX_REQUEST="true")
        assert response.status_code == 200
        # Partial should not contain the full HTML skeleton
        assert b"<!DOCTYPE" not in response.content

    def test_filter_missing_orcid(self, client, viewer):
        Person.objects.create(given_name="Has", family_name="ORCID", orcid="0000-0001-2345-6789")
        Person.objects.create(given_name="No", family_name="ORCID")
        client.force_login(viewer)
        response = client.get(reverse("core:person_list"), {"missing_orcid": "on"})
        assert b"No ORCID" in response.content


@pytest.mark.django_db
class TestPersonDetailView:
    def test_requires_login(self, client, person):
        response = client.get(reverse("core:person_detail", kwargs={"pk": person.pk}))
        assert response.status_code == 302

    def test_shows_person(self, client, viewer, person):
        client.force_login(viewer)
        response = client.get(reverse("core:person_detail", kwargs={"pk": person.pk}))
        assert response.status_code == 200
        assert b"Ada" in response.content

    def test_shows_email_to_authenticated_user(self, client, viewer, person):
        client.force_login(viewer)

        response = client.get(reverse("core:person_detail", kwargs={"pk": person.pk}))

        assert b"ada@example.com" in response.content
        assert b"Metadata quality" not in response.content


@pytest.mark.django_db
class TestPersonEditView:
    def test_viewer_cannot_edit(self, client, viewer, person):
        client.force_login(viewer)
        response = client.get(reverse("core:person_edit", kwargs={"pk": person.pk}))
        assert response.status_code == 403

    def test_contributor_can_edit(self, client, contributor, person):
        client.force_login(contributor)
        response = client.get(reverse("core:person_edit", kwargs={"pk": person.pk}))
        assert response.status_code == 302
        assert response["Location"] == reverse("core:person_detail", kwargs={"pk": person.pk})

    def test_edit_saves_changes(self, client, contributor, person):
        client.force_login(contributor)
        response = client.post(
            reverse("core:person_edit", kwargs={"pk": person.pk}),
            {
                "given_name": "Ada",
                "family_name": "Lovelace",
                "email": "ada2@example.com",
                "metadata_status": "verified",
                # omitting consent booleans -> unchecked (False) in Django form
            },
        )
        assert response.status_code == 302
        person.refresh_from_db()
        assert person.email == "ada2@example.com"

    def test_detail_page_saves_primary_fields_in_one_post(
        self, client, contributor, person, org
    ):
        org.country = "CA"
        org.save()
        client.force_login(contributor)

        response = client.post(
            reverse("core:person_detail", kwargs={"pk": person.pk}),
            {
                "given_name": "Ada",
                "family_name": "Lovelace",
                "email": "ada@example.com",
                "orcid": "",
                "organization": str(org.pk),
                "organization_role": "Professor",
                "discipline": "",
            },
        )

        assert response.status_code == 302
        person.refresh_from_db()
        assert person.position == "Professor"
        assert person.primary_organization == org
        assert person.institution_country == "CA"

    def test_free_text_manual_discipline_creates_reusable_local_term(
        self, client, contributor, person
    ):
        client.force_login(contributor)

        response = client.post(
            reverse("core:person_detail", kwargs={"pk": person.pk}),
            {
                "given_name": "Ada",
                "family_name": "Lovelace",
                "email": "ada@example.com",
                "orcid": "",
                "organization": "",
                "organization_role": "",
                "discipline": "Social-ecological systems",
            },
        )

        assert response.status_code == 302
        assignment = PersonDiscipline.objects.select_related("term").get(person=person)
        assert assignment.assignment_method == AssignmentMethod.MANUAL
        assert assignment.term.term == "Social-ecological systems"
        assert assignment.term.source_vocabulary == Vocabulary.LOCAL

    def test_manual_discipline_autocomplete_includes_terms_used_elsewhere(
        self, client, contributor, person
    ):
        term = ExpertiseTerm.objects.create(
            term="Social-ecological systems",
            classification_level=ExpertiseLevel.DISCIPLINE,
        )
        other = Person.objects.create(given_name="Other", family_name="Scholar")
        PersonDiscipline.objects.create(
            person=other,
            term=term,
            assignment_method=AssignmentMethod.MANUAL,
            source="manual",
        )
        client.force_login(contributor)

        response = client.get(reverse("core:person_detail", kwargs={"pk": person.pk}))

        assert b'list="discipline-options"' in response.content
        assert b'value="Social-ecological systems"' in response.content

    def test_free_text_manual_discipline_reuses_existing_term_case_insensitively(
        self, client, contributor, person
    ):
        term = ExpertiseTerm.objects.create(
            term="Social-ecological systems",
            source_vocabulary=Vocabulary.LOCAL,
            classification_level=ExpertiseLevel.DISCIPLINE,
        )
        client.force_login(contributor)

        response = client.post(
            reverse("core:person_detail", kwargs={"pk": person.pk}),
            {
                "given_name": "Ada",
                "family_name": "Lovelace",
                "email": "ada@example.com",
                "orcid": "",
                "organization": "",
                "organization_role": "",
                "discipline": "social-ecological systems",
            },
        )

        assert response.status_code == 302
        assignment = PersonDiscipline.objects.get(person=person)
        assert assignment.term == term
        assert ExpertiseTerm.objects.filter(term__iexact=term.term).count() == 1

    def test_admin_cannot_see_private_notes_in_viewer_form(self, client, viewer, person):
        client.force_login(viewer)
        response = client.get(reverse("core:person_edit", kwargs={"pk": person.pk}))
        # Viewer gets 403, not the form
        assert response.status_code == 403


@pytest.mark.django_db
class TestPersonCreateView:
    def test_viewer_cannot_create(self, client, viewer):
        client.force_login(viewer)
        response = client.get(reverse("core:person_create"))
        assert response.status_code == 403

    def test_contributor_can_access_create_form(self, client, contributor):
        client.force_login(contributor)
        response = client.get(reverse("core:person_create"))
        assert response.status_code == 200

    def test_create_person(self, client, contributor):
        client.force_login(contributor)
        response = client.post(
            reverse("core:person_create"),
            {
                "given_name": "Grace",
                "family_name": "Hopper",
                "metadata_status": "unreviewed",
            },
        )
        assert response.status_code == 302
        assert Person.objects.filter(family_name="Hopper").exists()
