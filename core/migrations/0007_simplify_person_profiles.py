from django.db import migrations, models


def prepare_primary_affiliations(apps, schema_editor):
    Affiliation = apps.get_model("core", "Affiliation")
    Organization = apps.get_model("core", "Organization")

    person_ids = (
        Affiliation.objects.filter(is_primary=True)
        .values_list("person_id", flat=True)
        .distinct()
    )
    for person_id in person_ids.iterator():
        primaries = list(
            Affiliation.objects.filter(person_id=person_id, is_primary=True).order_by(
                "-updated_at", "id"
            )
        )
        if len(primaries) > 1:
            Affiliation.objects.filter(id__in=[item.id for item in primaries[1:]]).update(
                is_primary=False
            )

    for organization in Organization.objects.filter(country="").iterator():
        profile_locations = list(
            Affiliation.objects.filter(
                organization_id=organization.id,
                is_primary=True,
            )
            .exclude(person__country="")
            .values_list("person__country", "person__continent")
            .distinct()
        )
        countries = {country for country, _ in profile_locations if country}
        if len(countries) != 1:
            continue
        organization.country = countries.pop()
        continents = {continent for _, continent in profile_locations if continent}
        if len(continents) == 1:
            organization.continent = continents.pop()
        organization.save(update_fields=["country", "continent"])


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0006_discipline_inference"),
    ]

    operations = [
        migrations.RunPython(prepare_primary_affiliations, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="affiliation",
            constraint=models.UniqueConstraint(
                condition=models.Q(is_primary=True),
                fields=("person",),
                name="unique_primary_affiliation_per_person",
            ),
        ),
    ]
