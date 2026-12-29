# Sentiment Annotation Guidelines

Version: 1.0 (Sample Data Only)
Scope: English customer feedback, product reviews, and chat transcripts.

## 1.1 Sentiment Label Definitions

Assign exactly one document-level label from: `POSITIVE`, `NEGATIVE`, `NEUTRAL`, or `MIXED`.
Use `POSITIVE` when the author expresses overall satisfaction, praise, or a clear recommendation without major complaints.
Use `NEGATIVE` when the author expresses dissatisfaction, frustration, malfunction, or advises others not to buy.
Use `NEUTRAL` when the text is purely factual, a question, a status update, or contains no emotional polarity.
Use `MIXED` when both distinct positive and distinct negative opinions of comparable weight appear in the same text.

## 1.2 Star Ratings vs Text Content

Always label sentiment based on the written text, not the numeric star rating.
If a review has 5 stars but writes "Arrived broken and refund took weeks", label it `NEGATIVE`.
If a review has 1 star with no text or only punctuation, mark it `UNLABELABLE` instead of guessing sentiment from the star count.

## 2.1 Sarcasm and Irony

Label sarcastic praise as `NEGATIVE` when context shows the author means the opposite (for example, "Great job losing my luggage again").
If sarcasm is genuinely ambiguous without external context, choose `NEUTRAL` and add the `AMBIGUOUS` note rather than assuming negative intent.
Explicit laughing cues (`lol`, `yeah right`) alone do not automatically flip a positive statement; inspect the factual event described.

## 2.2 Negation and Double Negatives

Evaluate the polarity after applying negation (for example, "not bad" is mildly `POSITIVE`; "never works" is `NEGATIVE`).
Hedging phrases like "I suppose it's fine" or "could be worse" default to `NEUTRAL` unless accompanied by clearer praise or criticism.
Do not use keyword spotting alone; read the full sentence before assigning a label.

## 2.3 Comparative Statements

When a customer compares two products, label sentiment toward the target brand or reviewed item, not the competitor.
For example, "This blender is much quieter than Brand X" is `POSITIVE` for the reviewed blender.
If the text compares two options without saying which product is the subject of the review, label it `NEUTRAL` and add the `AMBIGUOUS` note.

## 3.1 Conditional and Hypothetical Praise

Hypothetical future satisfaction ("I would love this if it had dark mode") is NOT `POSITIVE` when it signals a missing feature; label it `NEGATIVE` if phrased as a complaint, or `NEUTRAL` if phrased as a polite suggestion.
Questions asking for pre-purchase advice ("Is the battery good?") are always `NEUTRAL`.

## 3.2 Multi-Language and Non-Text Inputs

This guideline covers English text only.
Texts written mostly in another language should be skipped with the `NON_ENGLISH` flag and must not receive a sentiment label.
Emoji-only messages are labeled `POSITIVE` only for unambiguous praise emojis (such as thumbs up or heart) and `NEGATIVE` for unambiguous complaint emojis (such as thumbs down or angry face); otherwise mark them `UNLABELABLE`.
