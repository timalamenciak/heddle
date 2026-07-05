# Heddle

Heddle is a self-hosted engagement manager made for the EcoWeaver project. 
It keeps provenance-tracked records of people, organizations, expertise, 
events, participation, publications, and
collaborations, then produces privacy-aware CSV and KGX exports for research
workflows.

The intended users are research data managers, workshop organizers, and
EcoWeaver contributors. Heddle addresses a scientific-infrastructure problem:
contact and collaboration metadata becomes stale, inconsistent, or
untraceable, which undermines reproducible network analysis and responsible
engagement. Unlike general-purpose CRMs, Heddle makes provenance, verification,
consent, and explainable quality scores part of the workflow.

This is mainly an internal tool, but putting here in case others want it.

## Quick start with Docker

Requirements: Docker Engine with Compose v2.

```bash
cp .env.example .env
# Replace SECRET_KEY with a random value for any non-throwaway environment.
docker compose up --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
```

Open `http://127.0.0.1:8000/`. The development Compose file binds the web and
database ports to localhost only.

## Add Heddle to an existing Compose stack

If the stack already runs PostgreSQL, add only the Heddle service. The example
below assumes that the PostgreSQL service is named `postgres` and that this
repository is in `./heddle` relative to the existing `docker-compose.yml`.
Replace those names to match the stack. Do not use `localhost` as the database
host: inside the Heddle container, use the PostgreSQL Compose service name.

First, create a dedicated role and database in the existing PostgreSQL
instance. Adding `POSTGRES_DB` or `POSTGRES_USER` to an existing service does
not initialize them when its data volume already exists.

```bash
docker compose exec postgres psql -U postgres -d postgres
```

Then run the following SQL, substituting a strong, URL-safe password and the
stack's PostgreSQL administrator if it is not `postgres`:

```sql
CREATE ROLE heddle LOGIN PASSWORD 'replace-with-a-strong-url-safe-password';
CREATE DATABASE heddle OWNER heddle;
```

Create a `heddle.env` file beside the existing Compose file. Keep it out of
version control.

```dotenv
DJANGO_SETTINGS_MODULE=config.settings.production
SECRET_KEY=replace-with-at-least-50-random-characters
DATABASE_URL=postgresql://heddle:replace-with-the-same-password@postgres:5432/heddle
ALLOWED_HOSTS=heddle.example.org
CSRF_TRUSTED_ORIGINS=https://heddle.example.org
USE_SECURE_PROXY_SSL_HEADER=True
```

Add this service to the existing `services` mapping; leave the existing
PostgreSQL service unchanged:

```yaml
services:
  # postgres: ...  # existing service

  heddle:
    build:
      context: ./heddle
    restart: unless-stopped
    init: true
    env_file:
      - ./heddle.env
    expose:
      - "8000"
    depends_on:
      - postgres
    security_opt:
      - no-new-privileges:true
```

Services in one Compose file share its default network, so Heddle can resolve
`postgres` without publishing the database port. If the stack uses explicit
networks, attach both services to the same private network. Point the stack's
TLS-terminating reverse proxy at `heddle:8000` and ensure it sends
`X-Forwarded-Proto`. For local-only testing without a proxy, replace `expose`
with `ports: ["127.0.0.1:18484:8000"]`, use the development settings, and set
the host/origin values accordingly.

Build the image, apply migrations, start Heddle, and create its first admin:

```bash
docker compose build heddle
docker compose run --rm heddle python manage.py migrate
docker compose up -d heddle
docker compose exec heddle python manage.py createsuperuser
```

## Local development

Heddle supports Python 3.12 and PostgreSQL 16. Tests use SQLite for speed.

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows PowerShell
python -m pip install --require-hashes -r requirements-dev.txt
pytest
ruff check .
mypy .
```

On POSIX shells, activate with `source .venv/bin/activate`. Direct dependency
intent lives in `requirements.in` and `requirements-dev.in`; the corresponding
`.txt` files are complete hash-locked environments generated with `uv`.

## Core workflow

1. Create users and assign the least-privileged role needed.
2. Import a bounded UTF-8 or BOM-marked UTF-16 CSV and review its dry-run diff.
3. Apply the import; raw uploaded PII is erased after a successful apply.
4. Maintain a compact person profile: name, position, institution, email, and ORCID.
5. Refresh an ORCID to see a one-step discipline suggestion when useful.
6. Build an event segment and export a consent-filtered invite list or validated KGX data.

See `docs/workflows/` for detailed examples.
Front-end asset provenance and rebuild instructions are in
`docs/frontend_assets.md`.

## Inputs and outputs

- Input: CSV contact/affiliation data; public ORCID, Crossref, OpenAlex, and
  Wikidata records fetched from fixed HTTPS hosts.
- Output: formula-injection-safe CSV, invite ZIPs with manifests, badge-tool
  CSV, and validated KGX `nodes.tsv`/`edges.tsv` ZIPs.
- Persistent data: PostgreSQL records plus append-oriented audit events.

Management commands include `run_metadata_checks`, `sync_orcid`,
`import_orcid_publications`, and the enrichment commands under
`enrichment/management/commands/`. Run `python manage.py help` for the complete
command list and `python manage.py help <command>` for arguments.

## Security and operations

Read `SECURITY.md`, `docs/threat_model.md`, `docs/deployment_security_checklist.md`,
and `docs/operations.md` before deployment. Production requires explicit strong
secrets, host allowlists, TLS, backups, and reverse-proxy rate limiting.

## Limitations

Heddle is single-organization software, not a multi-tenant service. External
metadata can be wrong and always requires human review. The SQLite test backend
does not replace PostgreSQL acceptance testing. See `docs/limitations.md`.

## Citation and license

Until a release archive and `CITATION.cff` are approved, cite the exact Heddle
version (`config/version.py`), repository commit, access date, and project title.
Heddle is released under the MIT License. Formal author metadata must still be
approved before JOSS submission.
