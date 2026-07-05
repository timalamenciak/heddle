"""Infer reviewable disciplines from researchers' recent OpenAlex works."""

from django.core.management.base import BaseCommand, CommandError

from core.discipline_service import run_discipline_inference
from core.models import Person


class Command(BaseCommand):
    help = "Create reviewable discipline inferences for people with ORCID iDs."

    def add_arguments(self, parser):
        parser.add_argument("--person", help="Infer only this person UUID.")
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Maximum people to process (0 = all with ORCID).",
        )

    def handle(self, *args, **options):
        qs = Person.objects.exclude(orcid__isnull=True).exclude(orcid="")
        if options["person"]:
            qs = qs.filter(pk=options["person"])
            if not qs.exists():
                raise CommandError("No person with that UUID and an ORCID iD was found.")
        if options["limit"]:
            qs = qs[: options["limit"]]

        completed = insufficient = failed = 0
        for person in qs:
            try:
                run = run_discipline_inference(person)
            except Exception:  # noqa: BLE001
                failed += 1
                self.stderr.write(f"Inference failed for person {person.pk}; see stored run.")
                continue
            if run.status == "completed":
                completed += 1
            else:
                insufficient += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Completed: {completed}; insufficient: {insufficient}; failed: {failed}."
            )
        )
