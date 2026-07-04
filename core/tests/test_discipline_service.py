from __future__ import annotations

import pytest
from django.test import override_settings

from core.discipline_service import run_discipline_inference
from core.models import (
    CandidateKind,
    DisciplineInferenceRun,
    ExpertiseTerm,
    InferenceRunStatus,
    Person,
)


def _topic(
    *,
    field_id: str,
    field: str,
    subfield_id: str,
    subfield: str,
    score: float = 0.9,
) -> dict:
    return {
        "id": f"T-{subfield_id}",
        "display_name": f"Topic for {subfield}",
        "score": score,
        "field": {"id": field_id, "display_name": field},
        "subfield": {"id": subfield_id, "display_name": subfield},
    }


def _work(number: int, topics: list[dict], **overrides) -> dict:
    work = {
        "id": f"W{number}",
        "doi": f"https://doi.org/10.1/{number}",
        "title": f"Paper {number}",
        "publication_date": f"202{number}-01-01",
        "type": "article",
        "is_retracted": False,
        "is_paratext": False,
        "topics": topics,
        "keywords": [{"display_name": "restoration", "score": 0.8}],
    }
    work.update(overrides)
    return work


@pytest.fixture
def person(db):
    return Person.objects.create(
        given_name="Ada",
        family_name="Lovelace",
        orcid="0000-0001-2345-6789",
    )


@pytest.mark.django_db
def test_inference_creates_ranked_discipline_and_core_areas(person):
    ecology = _topic(
        field_id="F1",
        field="Environmental Science",
        subfield_id="S1",
        subfield="Ecology",
    )
    restoration = _topic(
        field_id="F1",
        field="Environmental Science",
        subfield_id="S2",
        subfield="Nature and Landscape Conservation",
        score=0.8,
    )
    computing = _topic(
        field_id="F2",
        field="Computer Science",
        subfield_id="S3",
        subfield="Information Systems",
        score=0.4,
    )
    works = [
        _work(4, [ecology, restoration]),
        _work(3, [ecology, computing]),
        _work(2, [restoration]),
        _work(1, [ecology]),
    ]

    run = run_discipline_inference(person, fetcher=lambda orcid, limit: {"results": works})

    assert run.status == InferenceRunStatus.COMPLETED
    assert run.works_used == 4
    top = run.candidates.get(kind=CandidateKind.DISCIPLINE, rank=1)
    assert top.label == "Environmental Science"
    assert top.works_supported == 4
    assert list(
        run.candidates.filter(kind=CandidateKind.CORE_AREA).values_list("label", flat=True)
    )[:2] == ["Ecology", "Nature and Landscape Conservation"]
    assert run.evidence["top_keywords"][0]["label"] == "restoration"
    assert ExpertiseTerm.objects.count() == 0


@pytest.mark.django_db
def test_recency_weight_breaks_otherwise_equal_tie(person):
    newer = _topic(
        field_id="F1", field="Biology", subfield_id="S1", subfield="Ecology"
    )
    older = _topic(
        field_id="F2",
        field="Computer Science",
        subfield_id="S2",
        subfield="Information Systems",
    )
    works = [_work(4, [newer]), _work(3, [newer]), _work(2, [older]), _work(1, [older])]

    run = run_discipline_inference(person, fetcher=lambda orcid, limit: {"results": works})

    assert run.candidates.get(kind=CandidateKind.DISCIPLINE, rank=1).label == "Biology"


@pytest.mark.django_db
def test_retracted_and_unclassified_works_are_excluded(person):
    topic = _topic(field_id="F1", field="Biology", subfield_id="S1", subfield="Ecology")
    works = [
        _work(3, [topic]),
        _work(2, [topic], is_retracted=True),
        _work(1, []),
    ]

    run = run_discipline_inference(person, fetcher=lambda orcid, limit: {"results": works})

    assert run.status == InferenceRunStatus.INSUFFICIENT
    assert run.works_retrieved == 3
    assert run.works_used == 1
    assert run.evidence["works"][1]["exclusion_reason"] == "Retracted work"
    assert run.evidence["works"][2]["exclusion_reason"] == "No OpenAlex topics available"


@pytest.mark.django_db
def test_missing_orcid_creates_insufficient_run_without_fetching(db):
    person = Person.objects.create(given_name="No", family_name="ORCID")

    run = run_discipline_inference(
        person,
        fetcher=lambda orcid, limit: pytest.fail("fetcher should not be called"),
    )

    assert run.status == InferenceRunStatus.INSUFFICIENT
    assert "ORCID" in run.error_message


@pytest.mark.django_db
@override_settings(OPENALEX_API_KEY="super-secret-key")
def test_failed_run_redacts_api_key(person):
    def failing_fetcher(orcid, limit):
        raise RuntimeError("request failed for api_key=super-secret-key")

    with pytest.raises(RuntimeError):
        run_discipline_inference(person, fetcher=failing_fetcher)

    run = DisciplineInferenceRun.objects.get(person=person)
    assert run.status == InferenceRunStatus.FAILED
    assert "super-secret-key" not in run.error_message
    assert "[redacted]" in run.error_message
