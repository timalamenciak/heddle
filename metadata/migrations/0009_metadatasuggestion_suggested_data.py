from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("metadata", "0008_metadatacheck_metadata_check_weight_0_100_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="metadatasuggestion",
            name="suggested_data",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text=(
                    "Structured, source-specific evidence needed to apply this suggestion safely."
                ),
            ),
        ),
    ]
