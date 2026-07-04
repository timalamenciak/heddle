from __future__ import annotations

import pytest
from django.urls import reverse

from audit.models import AuditLog
from core.models import (
    AssignmentMethod,
    CandidateKind,
    CandidateReviewStatus,
    DisciplineCandidate,
    DisciplineInferenceRun,
    ExpertiseLevel,
    ExpertiseTerm,
    InferenceRunStatus,
    Person,
    PersonDiscipline,
    PersonExpertise,
    Vocabulary,
)


@pytest.fixture
def person(db):
    return Person.objects.create(
        given_name="Ada",
        family_name="Lovelace",
        orcid="0000-0001-2345-6789",
    )


def _candidate(person, *, kind=CandidateKind.DISCIPLINE, rank=1, label="Biology"):
    run = DisciplineInferenceRun.objects.create(
        person=person,
        algorithm_version="test-v1",
        status=InferenceRunStatus.COMPLETED,
        works_retrieved=4,
        works_used=4,
        evidence={"coverage_ratio": 1.0},
    )
    return DisciplineCandidate.objects.create(
        inference_run=run,
        kind=kind,
        label=label,
        external_id=f"OA-{label}",
        rank=rank,
        score=0.75,
        works_supported=4,
        evidence={"confidence": 0.75},
    )


@pytest.mark.django_db
def test_viewer_cannot_run_inference(client, viewer, person):
    client.force_login(viewer)
    response = client.post(reverse("core:person_infer_discipline", kwargs={"pk": person.pk}))
    assert response.status_code == 403


@pytest.mark.django_db
def test_inference_refreshes_orcid_before_calculating(
    client, organizer, person, monkeypatch
):
    calls = []

    def sync(target):
        calls.append(("orcid", target.pk))
        return []

    def infer(target):
        calls.append(("inference", target.pk))
        return DisciplineInferenceRun.objects.create(
            person=target,
            algorithm_version="test-v1",
            status=InferenceRunStatus.INSUFFICIENT,
        )

    monkeypatch.setattr("core.views.sync_person_orcid", sync)
    monkeypatch.setattr("core.views.run_discipline_inference", infer)
    client.force_login(organizer)

    response = client.post(reverse("core:person_infer_discipline", kwargs={"pk": person.pk}))

    assert response.status_code == 302
    assert calls == [("orcid", person.pk), ("inference", person.pk)]


@pytest.mark.django_db
def test_accept_candidate_creates_approved_assignment(client, organizer, person):
    candidate = _candidate(person)
    client.force_login(organizer)

    response = client.post(
        reverse("core:discipline_candidate_accept", kwargs={"pk": candidate.pk})
    )

    assert response.status_code == 302
    assignment = PersonDiscipline.objects.select_related("term").get(person=person)
    assert assignment.term.term == "Biology"
    assert assignment.term.source_vocabulary == Vocabulary.OPENALEX
    assert assignment.assignment_method == AssignmentMethod.INFERENCE
    assert assignment.assigned_by == organizer
    candidate.refresh_from_db()
    assert candidate.review_status == CandidateReviewStatus.ACCEPTED
    assert AuditLog.objects.filter(action="person.discipline.accept").exists()


@pytest.mark.django_db
def test_manual_assignment_is_not_replaced_without_explicit_flag(client, organizer, person):
    manual_term = ExpertiseTerm.objects.create(
        term="Ecology",
        classification_level=ExpertiseLevel.DISCIPLINE,
    )
    PersonDiscipline.objects.create(
        person=person,
        term=manual_term,
        assignment_method=AssignmentMethod.MANUAL,
        source="manual",
        assigned_by=organizer,
    )
    candidate = _candidate(person, label="Biology")
    client.force_login(organizer)

    client.post(reverse("core:discipline_candidate_accept", kwargs={"pk": candidate.pk}))

    assert PersonDiscipline.objects.get(person=person).term == manual_term
    candidate.refresh_from_db()
    assert candidate.review_status == CandidateReviewStatus.UNREVIEWED


@pytest.mark.django_db
def test_explicit_accept_can_replace_manual_assignment(client, organizer, person):
    manual_term = ExpertiseTerm.objects.create(
        term="Ecology",
        classification_level=ExpertiseLevel.DISCIPLINE,
    )
    PersonDiscipline.objects.create(
        person=person,
        term=manual_term,
        assignment_method=AssignmentMethod.MANUAL,
        source="manual",
        assigned_by=organizer,
    )
    candidate = _candidate(person, label="Biology")
    client.force_login(organizer)

    client.post(
        reverse("core:discipline_candidate_accept", kwargs={"pk": candidate.pk}),
        {"replace_manual": "yes"},
    )

    assignment = PersonDiscipline.objects.select_related("term").get(person=person)
    assert assignment.term.term == "Biology"
    assert assignment.assignment_method == AssignmentMethod.INFERENCE


@pytest.mark.django_db
def test_reject_candidate_does_not_assign_discipline(client, organizer, person):
    candidate = _candidate(person)
    client.force_login(organizer)

    client.post(reverse("core:discipline_candidate_reject", kwargs={"pk": candidate.pk}))

    assert not PersonDiscipline.objects.filter(person=person).exists()
    candidate.refresh_from_db()
    assert candidate.review_status == CandidateReviewStatus.REJECTED


@pytest.mark.django_db
def test_manual_local_discipline_assignment(client, organizer, person):
    client.force_login(organizer)

    response = client.post(
        reverse("core:person_discipline_manual", kwargs={"pk": person.pk}),
        {"custom_discipline": "Restoration ecology"},
    )

    assert response.status_code == 302
    assignment = PersonDiscipline.objects.select_related("term").get(person=person)
    assert assignment.term.term == "Restoration ecology"
    assert assignment.term.source_vocabulary == Vocabulary.LOCAL
    assert assignment.assignment_method == AssignmentMethod.MANUAL


@pytest.mark.django_db
def test_accept_core_area_adds_provenance_tracked_expertise(client, organizer, person):
    candidate = _candidate(
        person,
        kind=CandidateKind.CORE_AREA,
        label="Nature and Landscape Conservation",
    )
    client.force_login(organizer)

    client.post(reverse("core:core_area_candidate_accept", kwargs={"pk": candidate.pk}))

    expertise = PersonExpertise.objects.select_related("term").get(person=person)
    assert expertise.term.term == "Nature and Landscape Conservation"
    assert expertise.source == "accepted_openalex_inference"
    assert expertise.confidence_score == 0.75
    assert expertise.verified_by == organizer


@pytest.mark.django_db
def test_people_can_be_filtered_by_approved_discipline(client, viewer, person):
    term = ExpertiseTerm.objects.create(
        term="Biology",
        classification_level=ExpertiseLevel.DISCIPLINE,
    )
    PersonDiscipline.objects.create(
        person=person,
        term=term,
        assignment_method=AssignmentMethod.MANUAL,
        source="manual",
    )
    Person.objects.create(given_name="Grace", family_name="Hopper")
    client.force_login(viewer)

    response = client.get(reverse("core:person_list"), {"discipline": str(term.pk)})

    assert b"Ada" in response.content
    assert b"Grace" not in response.content


@pytest.mark.django_db
def test_person_detail_renders_recommendation_and_evidence(client, viewer, person):
    discipline = _candidate(person, label="Environmental Science")
    DisciplineCandidate.objects.create(
        inference_run=discipline.inference_run,
        kind=CandidateKind.CORE_AREA,
        label="Ecology",
        external_id="OA-Ecology",
        rank=1,
        score=0.6,
        works_supported=3,
        evidence={"confidence": 0.6},
    )
    client.force_login(viewer)

    response = client.get(reverse("core:person_detail", kwargs={"pk": person.pk}))

    assert response.status_code == 200
    assert b"Recommended discipline" in response.content
    assert b"Environmental Science" in response.content
    assert b"Ecology" in response.content
