# Metadata workflow

The main person profile is intentionally small: name, position, institution, email, and
ORCID. Position and institution are the primary affiliation. Country is read from that
institution and is never entered separately on a person.

Person records receive only automatic conflict checks:

- invalid ORCID format;
- duplicate email;
- duplicate normalized name when neither record has an ORCID.

These checks support duplicate detection and export safety without turning ordinary
profile maintenance into a review queue. The person page does not show a completeness
score, metadata status, or resolve/ignore controls.

Organization and publication quality checks remain available from the Quality dashboard.
Open critical issues continue to exclude a person from clean invite exports. Audit events,
source labels, timestamps, and privacy consent remain operational records rather than main
profile fields.

## Institution-derived country

Country belongs to `Organization`. People lists, segment filters, invite exports, badge
input, and KGX exports all read the country of the person's primary institution. If an
institution has no country, update the institution once; every affiliated person then uses
the corrected value.
