from django.db import migrations
from django.utils import timezone

RETIRED_PERSON_CHECKS = [
    "person_missing_orcid",
    "person_missing_email",
    "person_missing_country",
    "person_missing_continent",
    "person_missing_org",
    "person_no_expertise",
    "person_no_consent",
    "person_stale_profile",
    "person_orcid_sync_stale",
    "person_orcid_name_divergence",
]


def retire_checks(apps, schema_editor):
    MetadataCheck = apps.get_model("metadata", "MetadataCheck")
    MetadataIssue = apps.get_model("metadata", "MetadataIssue")
    checks = MetadataCheck.objects.filter(code__in=RETIRED_PERSON_CHECKS)
    MetadataIssue.objects.filter(metadata_check__in=checks, status="open").update(
        status="resolved",
        resolved_at=timezone.now(),
    )
    checks.update(is_enabled=False)


def restore_checks(apps, schema_editor):
    MetadataCheck = apps.get_model("metadata", "MetadataCheck")
    MetadataCheck.objects.filter(code__in=RETIRED_PERSON_CHECKS).update(is_enabled=True)


class Migration(migrations.Migration):
    dependencies = [
        ("metadata", "0009_metadatasuggestion_suggested_data"),
    ]

    operations = [
        migrations.RunPython(retire_checks, restore_checks),
    ]
