from django import forms
from django.core.exceptions import ValidationError

from .identifiers import normalize_orcid
from .models import (
    AssignmentMethod,
    ExpertiseLevel,
    ExpertiseTerm,
    Organization,
    Person,
    PersonDiscipline,
)


class PersonForm(forms.ModelForm):
    organization = forms.ModelChoiceField(
        queryset=Organization.objects.order_by("name"),
        required=False,
        help_text="Primary organization",
    )
    organization_role = forms.CharField(
        label="Position",
        max_length=150,
        required=False,
        help_text="Position at the primary institution",
    )
    discipline = forms.CharField(
        label="Manual discipline",
        max_length=255,
        required=False,
        help_text="Use the specific wording that best describes this person's work.",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. Social-ecological systems",
                "list": "discipline-options",
            }
        ),
    )

    class Meta:
        model = Person
        fields = [
            "given_name",
            "family_name",
            "email",
            "orcid",
        ]
        help_texts = {
            "orcid": "Format: 0000-0000-0000-000X",
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.discipline_options = (
            ExpertiseTerm.objects.filter(
                classification_level=ExpertiseLevel.DISCIPLINE,
                discipline_assignments__assignment_method=AssignmentMethod.MANUAL,
            )
            .distinct()
            .order_by("term")
        )
        # Pre-populate org fields from existing primary affiliation
        if self.instance.pk:
            primary_org = self.instance.primary_organization
            if primary_org:
                self.fields["organization"].initial = primary_org
                aff = self.instance.affiliations.filter(organization=primary_org).first()
                if aff:
                    self.fields["organization_role"].initial = aff.role
            try:
                assignment = self.instance.discipline_assignment
                if assignment.assignment_method == "manual":
                    self.fields["discipline"].initial = assignment.term.term
            except PersonDiscipline.DoesNotExist:
                pass

    def clean_orcid(self):
        value = self.cleaned_data.get("orcid")
        if not value:
            return None
        normalized = normalize_orcid(value)
        if normalized is None:
            raise ValidationError("Enter an ORCID with a valid MOD 11-2 check digit.")
        return normalized

    def clean_discipline(self):
        return (self.cleaned_data.get("discipline") or "").strip()


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = [
            "name",
            "country",
            "continent",
            "website",
            "org_type",
            "ror_id",
            "metadata_status",
            "source",
        ]
        widgets = {
            "country": forms.TextInput(attrs={"placeholder": "CA", "maxlength": 2}),
        }
        help_texts = {
            "country": "ISO 3166-1 alpha-2 code",
            "ror_id": "Research Organization Registry identifier (e.g. 03rmrcq20)",
        }


class PersonFilterForm(forms.Form):
    q = forms.CharField(
        required=False,
        label="Search",
        widget=forms.TextInput(attrs={"placeholder": "Name, institution, email, ORCID…"}),
    )
    country = forms.CharField(
        required=False,
        max_length=2,
        label="Institution country",
        widget=forms.TextInput(attrs={"placeholder": "CA", "maxlength": 2}),
    )
    organization = forms.ModelChoiceField(
        queryset=Organization.objects.order_by("name"),
        required=False,
        empty_label="Any organization",
    )
    discipline = forms.ModelChoiceField(
        queryset=ExpertiseTerm.objects.filter(
            classification_level=ExpertiseLevel.DISCIPLINE
        ).order_by("term"),
        required=False,
        empty_label="Any discipline",
    )
    missing_orcid = forms.BooleanField(required=False, label="Missing ORCID")
