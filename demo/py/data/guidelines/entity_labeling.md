# Named Entity Recognition (NER) Annotation Guidelines

Version: 1.0 (Sample Data Only)
Scope: English customer support tickets and product reviews.

## 1.1 Person Names (PER)

Label full and partial names of real or fictional individuals as `PER`.
Do not include honorific titles (`Dr.`, `Mr.`, `Ms.`, `Prof.`) or job titles (`CEO`, `Manager`) inside the `PER` span.
Possessive suffixes (`'s`) must be excluded from the entity span; for example, annotate `[Maria Lopez]` in `Maria Lopez's account`.
Anonymous role references such as "the driver", "a customer", or "my friend" are not labeled as `PER`.

## 1.2 Organizations (ORG)

Label companies, government agencies, non-profits, universities, and sports teams as `ORG`.
When an organization name includes a legal suffix (`Inc.`, `LLC`, `Ltd.`, `Corp.`), include the suffix inside the `ORG` span.
Internal department names (`Billing`, `IT Helpdesk`) are labeled as `ORG` only when explicitly paired with the parent organization (for example, `Acme Billing`), otherwise leave them unlabeled.
Stock ticker symbols (`$ACME`, `NASDAQ: ACM`) are tagged as `ORG` only when referring to the company itself, not as currency amounts.

## 1.3 Locations (LOC)

Label cities, countries, states, regions, rivers, mountains, and street names as `LOC`.
Geopolitical entities acting as organizations (for example, "France signed the agreement") are still labeled `LOC` in this schema; do not create a separate `GPE` tag.
Mailing addresses should be split into granular spans rather than wrapped in a single `LOC` span, and postal codes are handled under PII rules rather than `LOC`.
Web URLs and email domains are never labeled as `LOC`.

## 2.1 Nested and Overlapping Entities

This schema uses flat (non-overlapping) spans only.
When a shorter entity appears inside a longer entity (for example, `University of California, Berkeley`), label only the outermost span (`ORG`) instead of nesting `LOC` inside `ORG`.
If two annotators disagree on a boundary, prefer the longest valid entity span supported by the surrounding context.

## 2.2 Product Names and Brands

Brand names standing alone as a company reference are labeled `ORG` (for example, "I contacted Apple").
Specific product models or software packages (for example, `Pixel 9`, `Office 365`) are labeled `PROD`.
Do not merge a version number into `ORG`; label `Windows 11` as `PROD`.
Generic item nouns (`laptop`, `headphones`, `mobile app`) are never labeled as `PROD`.

## 2.3 Dates, Times, and Monetary Values

Absolute dates (`March 12, 2026`, `2026-03-12`) and relative calendar expressions (`yesterday`, `next Tuesday`) are labeled `DATE`.
Clock times (`3:30 PM UTC`, `noon`) are labeled `TIME`.
Monetary amounts (`$49.99`, `EUR 120`, `25 dollars`) are labeled `MONEY`, including the currency symbol or currency word.
Standalone percentages (`15% off`) are not labeled as `MONEY`; leave them unlabeled.

## 3.1 Ambiguous Mentions and Typos

Keep original misspellings in the text span if the intended entity is unambiguous (for example, label `Microsfot` as `ORG`).
Do not correct spelling or modify the source text file.
If an acronym or name cannot be resolved from the document context (for example, isolated `AA` with no clue), apply the `REVIEW` flag and leave the entity tag blank.

## 3.2 Quality Threshold and Adjudication

Inter-annotator agreement is measured using span-level F1 score.
Batches require an exact-match span F1 of at least 0.85 before release.
Any item flagged with `REVIEW` must be routed to a lead annotator for adjudication within 2 business days.
