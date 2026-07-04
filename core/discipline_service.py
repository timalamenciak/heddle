"""Explainable discipline inference from recent OpenAlex works."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from enrichment.adapters.openalex import fetch_openalex_recent_works

from .models import (
    CandidateKind,
    DisciplineCandidate,
    DisciplineInferenceRun,
    ExpertiseLevel,
    ExpertiseTerm,
    InferenceRunStatus,
    Person,
    Vocabulary,
)

ALGORITHM_VERSION = "openalex-topics-v1"
RECENT_WORK_LIMIT = 10
MIN_WORKS_FOR_RECOMMENDATION = 3
_NON_PAPER_TYPES = frozenset(
    {
        "dataset",
        "editorial",
        "erratum",
        "grant",
        "letter",
        "paratext",
        "peer-review",
        "standard",
    }
)


def _score(value: Any) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(result):
        return 0.0
    return min(1.0, max(0.0, result))


def _fallback_id(level: str, label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    return f"openalex:{level}:{slug or 'unknown'}"


def _classification(topic: dict[str, Any], level: str) -> tuple[str, str] | None:
    value = topic.get(level)
    if not isinstance(value, dict):
        return None
    label = str(value.get("display_name") or "").strip()
    if not label:
        return None
    external_id = str(value.get("id") or _fallback_id(level, label)).strip()
    return external_id, label


def _safe_error_message(exc: Exception) -> str:
    message = str(exc)
    api_key = getattr(settings, "OPENALEX_API_KEY", "")
    if api_key:
        message = message.replace(api_key, "[redacted]")
    return message[:1000]


def _eligible_work(work: dict[str, Any]) -> str:
    if work.get("is_retracted"):
        return "Retracted work"
    if work.get("is_paratext") or str(work.get("type") or "").lower() in _NON_PAPER_TYPES:
        return "Not a research paper"
    if not isinstance(work.get("topics"), list) or not work["topics"]:
        return "No OpenAlex topics available"
    return ""


def _ranked_candidates(
    aggregate: dict[str, dict[str, Any]],
    *,
    limit: int,
) -> list[dict[str, Any]]:
    rows = sorted(
        aggregate.values(),
        key=lambda item: (-item["weighted_score"], item["label"].lower()),
    )
    total = sum(item["weighted_score"] for item in rows)
    output = []
    for item in rows[:limit]:
        share = item["weighted_score"] / total if total else 0.0
        output.append(
            {
                **item,
                "score": round(share, 6),
                "works_supported": len(item["work_ids"]),
            }
        )
    return output


def _aggregate_works(works: list[dict[str, Any]]) -> dict[str, Any]:
    fields: dict[str, dict[str, Any]] = {}
    subfields: dict[str, dict[str, Any]] = {}
    keyword_scores: defaultdict[str, float] = defaultdict(float)
    evidence_works: list[dict[str, Any]] = []
    used = 0

    for index, work in enumerate(works, start=1):
        recency_weight = 1.0 - (0.05 * (index - 1))
        exclusion_reason = _eligible_work(work)
        normalized_topics: list[dict[str, Any]] = []
        field_best: dict[str, tuple[str, float]] = {}
        subfield_best: dict[str, tuple[str, float]] = {}

        if not exclusion_reason:
            for raw_topic in work.get("topics", []):
                if not isinstance(raw_topic, dict):
                    continue
                topic_score = _score(raw_topic.get("score"))
                field = _classification(raw_topic, "field")
                subfield = _classification(raw_topic, "subfield")
                if not field or not subfield or topic_score <= 0:
                    continue
                field_id, field_label = field
                subfield_id, subfield_label = subfield
                if topic_score > field_best.get(field_id, ("", 0.0))[1]:
                    field_best[field_id] = (field_label, topic_score)
                if topic_score > subfield_best.get(subfield_id, ("", 0.0))[1]:
                    subfield_best[subfield_id] = (subfield_label, topic_score)
                normalized_topics.append(
                    {
                        "id": str(raw_topic.get("id") or ""),
                        "label": str(raw_topic.get("display_name") or ""),
                        "score": topic_score,
                        "field": field_label,
                        "subfield": subfield_label,
                    }
                )
            if not field_best or not subfield_best:
                exclusion_reason = "Topics lacked field or subfield classifications"

        work_id = str(work.get("id") or work.get("doi") or f"work-{index}")
        title = str(work.get("title") or "Untitled work")
        if not exclusion_reason:
            used += 1
            for external_id, (label, value) in field_best.items():
                row = fields.setdefault(
                    external_id,
                    {
                        "external_id": external_id,
                        "label": label,
                        "weighted_score": 0.0,
                        "work_ids": set(),
                        "work_titles": [],
                    },
                )
                row["weighted_score"] += value * recency_weight
                row["work_ids"].add(work_id)
                row["work_titles"].append(title)
            for external_id, (label, value) in subfield_best.items():
                row = subfields.setdefault(
                    external_id,
                    {
                        "external_id": external_id,
                        "label": label,
                        "weighted_score": 0.0,
                        "work_ids": set(),
                        "work_titles": [],
                    },
                )
                row["weighted_score"] += value * recency_weight
                row["work_ids"].add(work_id)
                row["work_titles"].append(title)
            for keyword in work.get("keywords", []):
                if isinstance(keyword, dict):
                    label = str(keyword.get("display_name") or "").strip()
                    if label:
                        keyword_scores[label] += _score(keyword.get("score")) * recency_weight

        evidence_works.append(
            {
                "id": work_id,
                "doi": str(work.get("doi") or ""),
                "title": title,
                "publication_date": str(
                    work.get("publication_date") or work.get("publication_year") or ""
                ),
                "type": str(work.get("type") or ""),
                "recency_weight": round(recency_weight, 2),
                "used": not exclusion_reason,
                "exclusion_reason": exclusion_reason,
                "topics": normalized_topics,
            }
        )

    field_rows = _ranked_candidates(fields, limit=3)
    subfield_rows = _ranked_candidates(subfields, limit=3)
    coverage = used / len(works) if works else 0.0
    top_share = field_rows[0]["score"] if field_rows else 0.0
    runner_up_share = field_rows[1]["score"] if len(field_rows) > 1 else 0.0
    confidence = coverage * top_share

    return {
        "works": evidence_works,
        "works_used": used,
        "fields": field_rows,
        "subfields": subfield_rows,
        "coverage_ratio": round(coverage, 6),
        "top_field_share": round(top_share, 6),
        "runner_up_margin": round(top_share - runner_up_share, 6),
        "recommended_confidence": round(confidence, 6),
        "top_keywords": [
            {"label": label, "score": round(value, 4)}
            for label, value in sorted(
                keyword_scores.items(), key=lambda item: (-item[1], item[0].lower())
            )[:10]
        ],
    }


def run_discipline_inference(
    person: Person,
    *,
    fetcher=None,
) -> DisciplineInferenceRun:
    """Fetch recent works, create an immutable run, and persist ranked candidates."""
    run = DisciplineInferenceRun.objects.create(
        person=person,
        algorithm_version=ALGORITHM_VERSION,
        works_requested=RECENT_WORK_LIMIT,
    )
    if not person.orcid:
        run.status = InferenceRunStatus.INSUFFICIENT
        run.error_message = "An ORCID iD is required to find recent works."
        run.completed_at = timezone.now()
        run.save(update_fields=["status", "error_message", "completed_at"])
        return run

    try:
        works = fetch_openalex_recent_works(
            person.orcid,
            limit=RECENT_WORK_LIMIT,
            fetcher=fetcher,
        )
        result = _aggregate_works(works)
        status = (
            InferenceRunStatus.COMPLETED
            if result["works_used"] >= MIN_WORKS_FOR_RECOMMENDATION and result["fields"]
            else InferenceRunStatus.INSUFFICIENT
        )
        with transaction.atomic():
            run.works_retrieved = len(works)
            run.works_used = result["works_used"]
            run.status = status
            run.evidence = {
                "works": result["works"],
                "coverage_ratio": result["coverage_ratio"],
                "top_field_share": result["top_field_share"],
                "runner_up_margin": result["runner_up_margin"],
                "recommended_confidence": result["recommended_confidence"],
                "top_keywords": result["top_keywords"],
            }
            run.completed_at = timezone.now()
            run.save(
                update_fields=[
                    "works_retrieved",
                    "works_used",
                    "status",
                    "evidence",
                    "completed_at",
                ]
            )
            for kind, rows in (
                (CandidateKind.DISCIPLINE, result["fields"]),
                (CandidateKind.CORE_AREA, result["subfields"]),
            ):
                for rank, row in enumerate(rows, start=1):
                    candidate_confidence = (
                        result["recommended_confidence"]
                        if kind == CandidateKind.DISCIPLINE and rank == 1
                        else row["score"] * result["coverage_ratio"]
                    )
                    DisciplineCandidate.objects.create(
                        inference_run=run,
                        kind=kind,
                        label=row["label"],
                        external_id=row["external_id"],
                        rank=rank,
                        score=row["score"],
                        works_supported=row["works_supported"],
                        evidence={
                            "weighted_score": round(row["weighted_score"], 6),
                            "coverage_ratio": result["coverage_ratio"],
                            "confidence": round(candidate_confidence, 6),
                            "work_ids": sorted(row["work_ids"]),
                            "work_titles": row["work_titles"],
                        },
                    )
    except Exception as exc:
        run.status = InferenceRunStatus.FAILED
        run.error_message = _safe_error_message(exc)
        run.completed_at = timezone.now()
        run.save(update_fields=["status", "error_message", "completed_at"])
        raise
    return run


def expertise_term_for_candidate(candidate: DisciplineCandidate) -> ExpertiseTerm:
    """Resolve a candidate to a controlled term only after a human accepts it."""
    level = (
        ExpertiseLevel.DISCIPLINE
        if candidate.kind == CandidateKind.DISCIPLINE
        else ExpertiseLevel.CORE_AREA
    )
    term = ExpertiseTerm.objects.filter(
        source_vocabulary=Vocabulary.OPENALEX,
        external_id=candidate.external_id,
    ).first()
    if term:
        return term
    term = ExpertiseTerm.objects.filter(term__iexact=candidate.label).first()
    if term:
        return term
    return ExpertiseTerm.objects.create(
        term=candidate.label,
        source_vocabulary=Vocabulary.OPENALEX,
        external_id=candidate.external_id,
        classification_level=level,
        description="Accepted from an explainable OpenAlex discipline inference.",
    )
