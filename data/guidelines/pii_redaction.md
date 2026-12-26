# PII Redaction Annotation Guidelines

Version: 1.0 (Sample Data Only)
Scope: Masking personally identifiable information prior to model training.

## 1.1 Always-Redact Direct Identifiers

Replace every direct identifier with its typed placeholder token:
- Full personal email addresses -> `[EMAIL]`
- Phone numbers (landline, mobile, international, or extensions) -> `[PHONE]`
- Government-issued ID numbers (SSN, passport number, driver's license) -> `[GOV_ID]`
- Payment card numbers (credit or debit card digits) and CVV codes -> `[CARD]`
- Bank account and routing numbers -> `[BANK_ACCOUNT]`
Do not partially mask these values; replace the entire identifier including hyphens, spaces, and country codes.

## 1.2 Street Addresses and Postal Codes

Redact private residential street addresses, apartment numbers, and home postal codes as `[ADDRESS]`.
City, state, and country names appearing alone without a street or postal code do not need to be redacted as `[ADDRESS]`.
Public store locations and corporate headquarters published on a company's public website are exempt and may remain unredacted.

## 1.3 Usernames, Passwords, and API Keys

Passwords, one-time passcodes (OTPs), session tokens, and API keys must always be replaced with `[SECRET]`.
Private account usernames or customer handles that uniquely identify an individual are replaced with `[USERNAME]`.
Public brand social media handles (for example, `@AcmeSupport`) are exempt from redaction.

## 2.1 Names of Public Figures vs Private Individuals

Private customer names, employee names in private tickets, and minor's names are replaced with `[NAME]`.
Names of widely known public figures (such as heads of state or published authors) appearing in general news context are kept unredacted.
When unsure whether a person is a private individual or a public figure, treat them as private and redact with `[NAME]`.

## 2.2 Dates of Birth and Medical Information

Exact dates of birth (month, day, and year together) are replaced with `[DOB]`.
General non-identifying years or product purchase dates are not redacted unless directly labeled as a birth date.
Specific diagnoses, prescriptions, or patient record numbers are redacted as `[MEDICAL]`.

## 2.3 Partial Masks and Pre-Redacted Text

If the source text already contains placeholder masks like `XXXX-1234` or `***@example.com`, replace the full partially masked string with the matching standard placeholder (such as `[CARD]` or `[EMAIL]`) so format remains uniform.
Preserve the original file untouched; write redacted outputs only to the designated output directory.

## 3.1 Escalation and Retention Rules

Never store unredacted samples in bug reports, screenshots, or Slack messages.
If an unredacted credential or government ID appears in a public training batch, stop labeling that batch, assign the `SECURITY_ESCALATE` flag, and notify the privacy lead immediately.
Annotators must not delete or modify raw input files directly; only automated retention jobs managed by engineering may purge source files.
