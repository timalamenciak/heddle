# Discipline suggestions

Heddle shows two discipline descriptions side by side:

- a broad OpenAlex classification derived from public works associated with the ORCID iD;
- a human-entered manual discipline using the wording that best describes the scholar.

## Person workflow

1. Add or update the ORCID iD on the person's page and save once.
2. Select **Refresh from ORCID**. Heddle refreshes the cached public ORCID record and
   calculates one discipline suggestion from recent OpenAlex-classified works.
3. Enter a more specific manual discipline when useful. The field suggests disciplines
   already used for other people while still accepting new text.

A new manual value creates a reusable local discipline term. Matching an existing term
reuses it, so wording becomes more consistent over time without forcing everyone into a
fixed vocabulary. OpenAlex refreshes never replace the manual value.

At least three usable works are required. The current implementation uses the strongest
OpenAlex field across up to ten recent ORCID-linked works, with a mild recency weight.

Batch refresh remains available for maintenance:

```bash
python manage.py infer_disciplines
python manage.py infer_disciplines --person PERSON_UUID
```
