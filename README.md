# PackGuard AI

**Evidence-backed packaging artwork checks for faster, more consistent review.**

PackGuard AI helps packaging and compliance teams compare label artwork against
an approved product specification. It extracts readable label text, highlights
missing or mismatched product information, retrieves relevant source-backed
rules, and produces a JSON report that a reviewer can inspect.

> PackGuard AI supports review; it does not make legal applicability decisions.

## The problem

Packaging reviews are often manual, repetitive, and difficult to audit. Teams
need to check whether artwork includes approved product details—such as the
product name, net quantity, manufacturer, country of origin, and ingredients—
while also keeping the underlying regulatory source material close at hand.

That process is slow and prone to missed differences when artwork changes late
in the release cycle. PackGuard AI creates a repeatable first-pass check with
clear evidence for every result:

- **PASS** — approved information was found in the extracted artwork text.
- **FAIL** — approved information was not found.
- **HUMAN REVIEW** — text was unavailable or a human needs to confirm it.

## Architecture

```mermaid
flowchart LR
    artwork["Packaging artwork<br/>PDF, PNG, JPG, WEBP"] --> extraction["Extraction"]
    extraction -->|PDF| pdf["PyMuPDF<br/>text and text-block locations"]
    extraction -->|Image| ocr["Tesseract OCR<br/>preprocessing and text"]
    pdf --> artwork_data["Artwork data"]
    ocr --> artwork_data

    specification["Approved product<br/>specification"] --> validator["Deterministic validator"]
    artwork_data --> validator
    validator --> findings["PASS / FAIL / REVIEW<br/>findings and evidence"]

    rulebook["Rulebook<br/>JSON or text PDF"] --> ingestion["Rule ingestion"]
    query["Jurisdiction and optional query"] --> retrieval["Rule retriever"]
    ingestion --> retrieval
    retrieval --> rules["Source-backed<br/>candidate rules"]

    findings --> report["Compliance report"]
    rules --> report
    report --> output["Streamlit interface<br/>and downloadable JSON"]
```

## Tech stack

| Area | Technology |
| --- | --- |
| Application UI | Streamlit |
| Language and data models | Python 3.11+, Pydantic |
| PDF extraction | PyMuPDF |
| Image OCR | Tesseract OCR via pytesseract |
| Image preprocessing | Pillow |
| Dependency management | uv |
| Quality checks | pytest, Ruff, Pyright |

## How to use PackGuard AI

### 1. Install prerequisites

Install [uv](https://docs.astral.sh/uv/) and Python 3.11 or later. For PNG,
JPG, JPEG, or WEBP artwork, install
[Tesseract OCR](https://github.com/tesseract-ocr/tesseract); PDF text
extraction does not require it.

### 2. Install the project dependencies

From the repository root:

```powershell
uv sync
```

### 3. Start the application

```powershell
uv run streamlit run src/packguard/ui.py
```

Streamlit will open the app in your browser.

### 4. Run a compliance review

1. Upload packaging artwork (`.pdf`, `.png`, `.jpg`, `.jpeg`, or `.webp`).
2. Select **Extract text and auto-fill**. Review and correct the extracted
   values—OCR and source PDFs may contain imperfect text.
3. Enter the approved product name and category; add net quantity,
   manufacturer, country of origin, and ingredients when they are available.
4. Enter a jurisdiction (for example, `India` or `IN`) and optionally a rule
   query such as `net quantity ingredients`.
5. Upload an optional rulebook as structured JSON or a text-based PDF.
6. Select **Run compliance workflow**, review the findings and candidate rules,
   then download the JSON report if needed.

## Rulebook JSON format

The rulebook uploader accepts either a list of rules or an object containing a
`rules` list. Each rule retains source information for traceability.

```json
{
  "rules": [
    {
      "rule_id": "IN-001",
      "title": "Net quantity declaration",
      "description": "Example source text for a required declaration.",
      "jurisdiction": "India",
      "source_document": "example-rulebook.pdf",
      "source_page": 12,
      "source_section": "3.2"
    }
  ]
}
```

## What the MVP does—and does not do

The current MVP performs deterministic text comparisons against the approved
product specification and keyword-based retrieval of candidate rules. It does
not infer visual content, interpret legal requirements, or determine whether a
retrieved regulation applies to a specific product. Final compliance decisions
remain with qualified human reviewers.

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
