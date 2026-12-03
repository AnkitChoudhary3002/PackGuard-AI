# PackGuard AI

**Evidence-backed packaging-artwork checks with source-traceable rule matching.**

PackGuard AI extracts readable packaging text, compares it with approved product
data, selects the relevant regulatory and company rules, and produces a
reviewable JSON report. It is designed as a first-pass compliance aid, with
every rule finding linked to its source and artwork evidence.

> PackGuard AI does not replace legal or regulatory review. Its semantic
> thresholds are configured workflow policy, not statistically validated legal
> probabilities.

## What it does

- Extracts text and text-block locations from PDFs and OCR-supported images.
- Performs deterministic comparisons against product name, net quantity,
  manufacturer, country of origin, and ingredients.
- Routes rule sources by market:
  - `India` / `IN` selects FSSAI rules plus every company rule.
  - `United States` / `USA` / `US` selects FDA rules plus every company rule.
- Creates deterministic local hashed-vector embeddings for source-traceable
  rule chunks and retrieves the most relevant artwork/rule matches.
- Supports JSON-persisted local vector indexes when `vector_index_path` is
  supplied to the Python workflow.
- Evaluates structured mandatory rule conditions for licence number, net
  quantity, ingredients, allergens, and manufacturer address.
- Shows source sets, candidate rules, rule evidence, semantic probability,
  calibration state, and final rationale in Streamlit and report JSON.

## Decision policy

Deterministic product and structured-rule checks remain part of every final
decision. For semantic rules, the configured score policy is:

| Semantic probability | Result |
| --- | --- |
| Below 40% | `FAIL` |
| 40% through 70%, inclusive | `HUMAN REVIEW` |
| Above 70% | `PASS` |

The displayed score is a local retrieval-similarity score used by this policy.
It should be validated and recalibrated against labelled compliance decisions
before it is treated as a measured probability.

## Architecture

```mermaid
flowchart LR
    artwork["Artwork PDF or image"] --> extraction["PDF extraction / OCR"]
    extraction --> product["Artwork text and product data"]
    product --> product_checks["Deterministic product checks"]

    market["Jurisdiction"] --> router["FSSAI or FDA router"]
    company["Company rules"] --> router
    rulebook["JSON or text-PDF rulebook"] --> chunks["Source-traceable rule chunks"]
    chunks --> router
    router --> vector["Local vector retrieval"]
    product --> vector
    vector --> rule_checks["Structured + semantic rule evaluation"]

    product_checks --> decision["PASS / FAIL / HUMAN REVIEW"]
    rule_checks --> decision
    decision --> report["Streamlit output + JSON report"]
```

## Tech stack

| Area | Technology |
| --- | --- |
| Application UI | Streamlit |
| Models and validation | Python 3.11+, Pydantic |
| PDF extraction | PyMuPDF |
| Image OCR | Tesseract OCR via pytesseract |
| Image preprocessing | Pillow |
| Local semantic retrieval | Deterministic hashed-vector index |
| Dependency management | uv |
| Quality checks | pytest, Ruff, Pyright |

## Getting started

### Prerequisites

Install [uv](https://docs.astral.sh/uv/) and Python 3.11 or later. For PNG,
JPG, JPEG, or WEBP artwork, install
[Tesseract OCR](https://github.com/tesseract-ocr/tesseract). PDF text
extraction does not require Tesseract.

### Install and run

```powershell
uv sync
uv run streamlit run src/packguard/ui.py
```

### Run a review

1. Upload packaging artwork and choose **Extract text and auto-fill**.
2. Review the extracted data and provide approved product details.
3. Enter a jurisdiction: `India`/`IN` or `United States`/`USA`/`US`.
4. Optionally provide a rule query to focus retrieval.
5. Upload a JSON or text-PDF rulebook.
6. Select **Run compliance workflow**.
7. Review the overall decision, deterministic findings, selected sources,
   semantic probabilities, and source evidence. Download the JSON report when
   needed.

If no rulebook is uploaded, the app still runs product-specification checks,
but it cannot calculate semantic rule probabilities.

## Rulebook JSON format

The uploader accepts either a list of rules or an object containing `rules`.
Required source fields preserve traceability. `source_type`, `mandatory`,
`rule_type`, and `condition` enable source routing and structured evaluation.

```json
{
  "rules": [
    {
      "rule_id": "FSSAI-NET-001",
      "title": "Net quantity declaration",
      "description": "Net quantity must be displayed on packaging.",
      "jurisdiction": "FSSAI",
      "source_document": "fssai-labelling.pdf",
      "source_page": 12,
      "source_section": "3.2",
      "source_type": "regulatory",
      "mandatory": true,
      "rule_type": "net_quantity",
      "condition": {
        "field": "net_quantity",
        "required": true
      }
    },
    {
      "rule_id": "COMPANY-001",
      "title": "Company brand presentation",
      "description": "Approved brand presentation is required.",
      "jurisdiction": "GLOBAL",
      "source_document": "company-brand-standard.json",
      "source_type": "company",
      "mandatory": true,
      "rule_type": "semantic"
    }
  ]
}
```

`source_type: "company"` rules are evaluated for every jurisdiction. Use
`FSSAI` as the jurisdiction for Indian regulatory rules and `FDA` for United
States regulatory rules.

## Python workflow

Use `run_compliance_workflow` directly when integrating PackGuard AI into
another service. Pass a `vector_index_path` to persist the local rule index.

```python
result = run_compliance_workflow(
    artwork=artwork,
    product=product,
    rules=rules,
    jurisdiction="India",
    vector_index_path="data/rulebooks/local-index.json",
)

print(result.decision)
```

## Data layout

Reusable rulebooks belong in `data/rulebooks/`. Product inputs and supporting
review evidence can be grouped under `data/cases/<case-id>/`. See
[data/README.md](data/README.md) for the intended structure.

## Development

```powershell
uv run pytest
uv run ruff check .
uv run pyright
```
