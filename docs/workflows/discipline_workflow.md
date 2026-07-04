# Research discipline workflow

Heddle can propose a researcher's broad discipline and three core research areas from
the OpenAlex topics on their ten most recent works. The result is evidence for review,
not an automatic profile edit.

## Configuration

Create a free OpenAlex API key and set it only through the environment:

```dotenv
OPENALEX_API_KEY=replace-with-your-key
```

The key is never stored in a model or included in an audit event. Failed inference
runs store a redacted error summary.

## Review one person

1. Ensure the person has a validated ORCID iD.
2. Open the person record and select **Find research areas**. Heddle first refreshes the
   public ORCID record, including works and current employment suggestions, then queries
   OpenAlex for the topic evidence.
3. Review the recommended discipline, confidence breakdown, three core areas, and
   the expandable publication evidence.
4. Accept or reject the discipline recommendation. Acceptance creates the current
   approved discipline; rejection leaves the record unchanged.
5. Optionally add individual core areas to the person's expertise.

An Organizer can instead select an existing discipline or enter a local discipline.
A later inference run never replaces that manual value. Replacing a manual value with
an inferred recommendation requires the explicitly labelled replacement action.

## Batch calculation

Create new reviewable inference runs without accepting any values:

```bash
python manage.py infer_disciplines
python manage.py infer_disciplines --person PERSON_UUID
python manage.py infer_disciplines --limit 25
```

## Scoring and limitations

For each work, Heddle takes the strongest OpenAlex topic contribution for each field
and subfield. It multiplies the OpenAlex topic score by a mild recency weight: 1.00
for the newest work, decreasing by 0.05 for each subsequent work. It then normalizes
the totals into evidence shares.

The broad OpenAlex field with the largest share is the discipline recommendation;
the three strongest subfields are the core areas. Confidence is the top field's share
multiplied by topic coverage across retrieved works. The UI also shows the runner-up
margin, work count, supporting keywords, excluded works, and per-work topics.

At least three usable works are required before Heddle offers an accept-ready
recommendation. Citation counts are deliberately excluded. OpenAlex classifications
can still be wrong or incomplete, so every accepted value requires a human decision.
