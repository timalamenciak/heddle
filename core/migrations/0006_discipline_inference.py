import uuid

import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0005_collaboration_collaboration_people_differ"),
    ]

    operations = [
        migrations.AddField(
            model_name="expertiseterm",
            name="classification_level",
            field=models.CharField(
                choices=[
                    ("general", "General expertise"),
                    ("discipline", "Discipline"),
                    ("core_area", "Core research area"),
                    ("topic", "Research topic"),
                ],
                default="general",
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name="DisciplineInferenceRun",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("provider", models.CharField(default="openalex", max_length=50)),
                ("algorithm_version", models.CharField(max_length=50)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("running", "Running"),
                            ("completed", "Completed"),
                            ("insufficient", "Insufficient evidence"),
                            ("failed", "Failed"),
                        ],
                        db_index=True,
                        default="running",
                        max_length=20,
                    ),
                ),
                ("works_requested", models.PositiveSmallIntegerField(default=10)),
                ("works_retrieved", models.PositiveSmallIntegerField(default=0)),
                ("works_used", models.PositiveSmallIntegerField(default=0)),
                ("evidence", models.JSONField(default=dict)),
                ("error_message", models.TextField(blank=True)),
                ("started_at", models.DateTimeField(auto_now_add=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "person",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="discipline_inference_runs",
                        to="core.person",
                    ),
                ),
            ],
            options={
                "verbose_name": "discipline inference run",
                "verbose_name_plural": "discipline inference runs",
                "ordering": ["-started_at"],
            },
        ),
        migrations.CreateModel(
            name="DisciplineCandidate",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "kind",
                    models.CharField(
                        choices=[("discipline", "Discipline"), ("core_area", "Core area")],
                        max_length=20,
                    ),
                ),
                ("label", models.CharField(max_length=255)),
                ("external_id", models.CharField(max_length=100)),
                ("rank", models.PositiveSmallIntegerField()),
                (
                    "score",
                    models.FloatField(
                        validators=[
                            django.core.validators.MinValueValidator(0.0),
                            django.core.validators.MaxValueValidator(1.0),
                        ]
                    ),
                ),
                ("works_supported", models.PositiveSmallIntegerField(default=0)),
                ("evidence", models.JSONField(default=dict)),
                (
                    "review_status",
                    models.CharField(
                        choices=[
                            ("unreviewed", "Unreviewed"),
                            ("accepted", "Accepted"),
                            ("rejected", "Rejected"),
                        ],
                        default="unreviewed",
                        max_length=20,
                    ),
                ),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "inference_run",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="candidates",
                        to="core.disciplineinferencerun",
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_discipline_candidates",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["kind", "rank"]},
        ),
        migrations.AddConstraint(
            model_name="disciplinecandidate",
            constraint=models.UniqueConstraint(
                fields=("inference_run", "kind", "rank"),
                name="unique_inference_candidate_rank",
            ),
        ),
        migrations.AddConstraint(
            model_name="disciplinecandidate",
            constraint=models.UniqueConstraint(
                fields=("inference_run", "kind", "external_id"),
                name="unique_inference_candidate_external_id",
            ),
        ),
        migrations.CreateModel(
            name="PersonDiscipline",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "assignment_method",
                    models.CharField(
                        choices=[("manual", "Manual"), ("inference", "Accepted inference")],
                        max_length=20,
                    ),
                ),
                ("source", models.CharField(max_length=100)),
                (
                    "confidence_score",
                    models.FloatField(
                        blank=True,
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(0.0),
                            django.core.validators.MaxValueValidator(1.0),
                        ],
                    ),
                ),
                ("assigned_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "assigned_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="assigned_disciplines",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "inference_run",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="accepted_discipline_assignments",
                        to="core.disciplineinferencerun",
                    ),
                ),
                (
                    "person",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="discipline_assignment",
                        to="core.person",
                    ),
                ),
                (
                    "term",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="discipline_assignments",
                        to="core.expertiseterm",
                    ),
                ),
            ],
            options={
                "verbose_name": "person discipline",
                "verbose_name_plural": "person disciplines",
            },
        ),
        migrations.AddField(
            model_name="personexpertise",
            name="confidence_score",
            field=models.FloatField(
                blank=True,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(0.0),
                    django.core.validators.MaxValueValidator(1.0),
                ],
            ),
        ),
        migrations.AddField(
            model_name="personexpertise",
            name="inference_run",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="accepted_expertise",
                to="core.disciplineinferencerun",
            ),
        ),
        migrations.AddField(
            model_name="personexpertise",
            name="verified_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="personexpertise",
            name="verified_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="verified_expertise",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
