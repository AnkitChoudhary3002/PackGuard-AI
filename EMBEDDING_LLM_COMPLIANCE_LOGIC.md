# Embedding Retrieval and Evidence-Safe LLM Compliance Logic

## Purpose

Replace hashed-token similarity with real semantic embeddings for rule-passage
retrieval. Use an LLM only to extract label details and draft rule findings from
retrieved material. A model response is never compliance proof by itself.

## Processing flow

```text
Artwork PDF/image
  -> PDF text extraction or OCR
  -> page-aware artwork text blocks
  -> real-embedding query
  -> source-traceable retrieved rule passages
  -> LLM structured extraction and per-rule draft finding
  -> deterministic evidence and citation validation
  -> PASS / FAIL / REVIEW decision
```

1. Extract artwork text and retain page number and bounding-box metadata where
   available.
2. Route rules by jurisdiction, including applicable company rules.
3. Embed the artwork query and each source-traceable rule passage using the
   configured embedding model.
4. Retrieve the highest-ranked rule passages. Retrieval score is ranking
   metadata only; it is not a compliance score and cannot produce PASS or FAIL.
5. Give the LLM only the OCR/PDF artwork text and the retrieved rule passages.
6. Request one structured extraction and one draft finding for each retrieved
   rule.
7. Validate every model-produced citation against the supplied artwork and
   retrieved rule metadata before recording the finding.
8. Combine validated LLM findings with existing deterministic findings.

## Required structured output

Each LLM result must validate against a strict schema with these fields:

```json
{
  "rule_id": "FSSAI-NET-001",
  "status": "PASS | FAIL | REVIEW",
  "explanation": "plain-language explanation tied to the quoted text",
  "artwork_quote": "Net quantity: 100 g",
  "rule_quote": "Net quantity must be displayed on packaging."
}
```

The model must return one finding per retrieved rule. The application, not the
model, supplies the rule source document, rule source page, section, and
artwork location. Unknown fields must be rejected.

## Deterministic citation validation

The application must independently verify all of the following:

1. Each `rule_id` exactly matches one retrieved candidate rule, with no
   missing or duplicate findings.
2. `rule_quote` is present in the selected rule text, using only whitespace
   and Unicode normalization.
3. A non-review status requires an `artwork_quote` present in the OCR text.
   It must not be fabricated or inferred from the model's own vision output.
4. The application supplies source document/page/section and artwork page
   metadata from stored source records and extracted text blocks.
5. The explanation does not claim evidence beyond the cited rule and artwork
   text.

If any check fails, the citation is invalid, the model output is malformed, the
OCR text is unavailable, or the LLM/embedding provider fails, create a
`REVIEW` finding. Do not retry by inventing a citation or by treating the
retrieval score as evidence.

## Decision authority and fail-safe behavior

- Deterministic product and structured-rule checks remain authoritative.
- An LLM may draft a finding but may not override a deterministic `FAIL`.
- A deterministic failure remains `FAIL` even if the LLM returns `PASS`.
- Missing or unverifiable evidence always results in `REVIEW`, never `PASS`.
- A retrieval result only identifies material for review; it does not establish
  legal applicability or compliance.
- A valid citation does not by itself mean that the rule applies; the finding
  must explain the relationship to the rule passage.

Overall decision precedence:

```text
any deterministic FAIL -> FAIL
otherwise any FAIL      -> FAIL
otherwise any REVIEW    -> HUMAN REVIEW
otherwise               -> PASS
```

## Provider and persistence requirements

- Store embedding model name and version with each persisted vector index.
- Rebuild or reject an index when its model/version differs from the active
  embedding configuration.
- Keep API credentials in environment variables; never persist them in the
  index, reports, or logs.
- Apply explicit timeout, retry, and error handling. Exhausted retries produce
  `REVIEW` findings.
- Keep a provider interface so embedding and LLM implementations can be mocked
  in tests and replaced without rewriting workflow logic.

## Required tests

1. Semantically related wording retrieves the expected source passage.
2. A returned rule ID that was not retrieved becomes `REVIEW`.
3. A wrong or missing source page becomes `REVIEW`.
4. Fabricated or absent OCR quotation becomes `REVIEW`.
5. Invalid structured output becomes `REVIEW`.
6. Embedding or LLM provider error becomes `REVIEW`.
7. An LLM `PASS` cannot override a deterministic `FAIL`.
8. A valid evidence-backed result preserves the artwork text, artwork page,
   rule ID, rule source page, and explanation in the final report.
