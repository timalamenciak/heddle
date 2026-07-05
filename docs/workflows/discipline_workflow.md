# Discipline suggestions

Heddle offers one broad discipline suggestion from the public works associated with a
person's ORCID iD. The suggestion is guidance: it never replaces a manually selected
discipline.

## Person workflow

1. Add or update the ORCID iD on the person's page and save once.
2. Select **Refresh from ORCID**. Heddle refreshes the cached public ORCID record and
   calculates one discipline suggestion from recent OpenAlex-classified works.
3. Leave the suggestion as guidance, or select **Use suggestion** to make it the current
   discipline.

A manual discipline can be selected in the main person form. Replacing a manual value
with an ORCID suggestion requires the explicitly labelled **Use suggestion** action.
Heddle no longer creates core-area review queues or requires candidates to be rejected.

At least three usable works are required. The current implementation uses the strongest
OpenAlex field across up to ten recent ORCID-linked works, with a mild recency weight.

Batch refresh remains available for maintenance:

```bash
python manage.py infer_disciplines
python manage.py infer_disciplines --person PERSON_UUID
```
