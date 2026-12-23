# PackGuard AI

**Evidence-backed packaging-artwork checks with source-traceable rule matching.**

PackGuard AI extracts readable packaging text, compares it with approved product
data, retrieves relevant regulatory and company rules via RAG, evaluates them
with an LLM, and produces a reviewable JSON report inside a Streamlit app. Every
rule finding is linked to its source and artwork evidence.

> PackGuard AI is a first-pass aid and does not replace legal or regulatory
> review.

## What it does

- Extracts text and text-block locations from PDFs (PyMuPDF) and OCR-supported
  images/scanned PDFs (LiteParse with OCRia-nano).
- Performs deterministic comparisons against product name, net quantity,
  manufacturer, country of origin, and ingredients.
- Routes rule sources by market:
  - `India` / `IN` selects FSSAI rules plus every company rule.
  - `United States` / `USA` / `US` selects FDA rules plus every company rule.
- Embeds source-traceable rule chunks with OpenRouter embeddings and retrieves
  relevant passages using a local JSON-persisted vector index (`data/vector_db/`).
- Uses OpenRouter for raster image vision analysis and cited compliance findings.
- Evaluates structured mandatory rule conditions for licence number, net
  quantity, ingredients, allergens, and manufacturer address.
- Validates every model citation against extracted artwork text and retrieved
  rule text before recording a finding.
- Records the reason, evidence, source citation, retrieval method, and any
  provider fallback in the downloadable JSON report.

## Decision policy

Deterministic product and structured-rule checks remain authoritative.
Retrieved semantic rules are assessed by OpenRouter, but a `PASS` or `FAIL` is
recorded only when both the artwork quote and rule quote are verified against
their source text. Missing, invalid, or unavailable evidence produces
`HUMAN REVIEW`; retrieval similarity is never treated as compliance proof.

## Architecture

```mermaid
flowchart LR
    subgraph Streamlit["Streamlit UI (src/packguard/ui.py)"]
        upload["Upload artwork & rulebook"]
        extract["PDF extraction / OCRia-nano"]
        form["Product details & jurisdiction"]
        report["Review findings & JSON download"]
    end

    subgraph RAG["RAG (src/packguard/rules/)"]
        loader["Rulebook loader (JSON / PDF)"]
        router["Market router (FSSAI / FDA + Company)"]
        index["Local vector index (data/vector_db/)"]
        retrieve["Rule retrieval"]
    end

    subgraph LLM["LLM & Vision (src/packguard/openrouter.py)"]
        embed["OpenRouter embeddings"]
        vision["Artwork vision analysis"]
        semantic["Cited compliance evaluation"]
    end

    upload --> extract
    extract --> form
    upload --> vision

    form -->|"jurisdiction & query"| router
    loader --> router
    router --> embed
    embed --> index
    index --> retrieve

    retrieve -->|"candidate rules"| semantic
    vision -->|"visual evidence"| semantic
    extract -->|"artwork text"| semantic

    form -->|"deterministic checks"| decision["Decision Engine: PASS / FAIL / HUMAN REVIEW"]
    semantic -->|"verified citations"| decision
    decision --> report
```

## Project structure

```text
PackGuard-AI/
├── data/
│   ├── artwork/          # Sample packaging PDFs and images
│   ├── cases/            # Case-specific inputs and supporting evidence
│   ├── product_specs/    # Approved product specifications
│   ├── rulebooks/        # Bundled FDA, FSSAI, and company rulebooks
│   ├── samples/          # Sample upload templates
│   └── vector_db/        # Local JSON-persisted vector indexes
├── src/
│   ├── packguard/
│   │   ├── agents/       # Compliance workflow orchestration
│   │   ├── extraction/   # PDF, image/OCR, and label field extraction
│   │   ├── models/       # Pydantic contracts (artwork, product, findings)
│   │   ├── rules/        # Rulebook loading, routing, vector index, retrieval
│   │   ├── validation/   # Deterministic and semantic citation checks
│   │   ├── openrouter.py # OpenRouter chat, vision, and embeddings client
│   │   ├── reporting.py  # Artwork analysis and JSON report builder
│   │   └── ui.py         # Streamlit application entrypoint
│   └── packguard_ai/
├── pyproject.toml
├── requirements.txt
└── README.md
```

## Tech stack

| Area | Technology |
| --- | --- |
| Application UI | Streamlit |
| Models and validation | Python 3.11+, Pydantic |
| PDF extraction | PyMuPDF |
| Image and scanned-PDF OCR | LiteParse with OCRia-nano |
| Image handling | Pillow |
| RAG / Semantic retrieval | OpenRouter embeddings + local JSON vector index |
| LLM and artwork vision | OpenRouter |
| Dependency management | uv |
| Quality checks | Ruff, Pyright |

## Getting started

### Prerequisites

Install [uv](https://docs.astral.sh/uv/) and Python 3.11 or later.

### Install and run

```powershell
uv sync
uv run python -c "from liteparse import models; models.pull('ocria-nano')"
uv run streamlit run src/packguard/ui.py
```

The OCRia model and ONNX Runtime are downloaded once by the `models.pull`
command. Raster-image uploads and scanned PDFs use that local model after
installation; PDFs with selectable text keep using the existing text extractor.

### Configure OpenRouter

Create a `.env` file in the project root with your OpenRouter API key:

```text
OPENROUTER_API_KEY=your_openrouter_api_key_here
OPENROUTER_MODEL=openrouter/free
OPENROUTER_EMBEDDING_MODEL=openrouter/free
```

`OPENROUTER_MODEL` must name an image-capable chat model that supports
structured JSON output. `OPENROUTER_EMBEDDING_MODEL` selects the model used to
build and query the RAG index. Model availability and pricing depend on your
OpenRouter account. `.env` is ignored by Git.

### Run a review

1. Upload packaging artwork and choose **Extract text and auto-fill**.
2. Review the extracted data and provide approved product details.
3. Enter a jurisdiction: `India`/`IN` or `United States`/`USA`/`US`.
4. Optionally provide a rule query to focus retrieval.
5. Upload a JSON or text-PDF rulebook.
6. Select **Run compliance workflow**.
7. Review the decision, findings, source citations, and any fallback warnings.
   Download the JSON report when needed.

If no rulebook is uploaded, the app loads bundled FDA, FSSAI, and company
sources. When OpenRouter is unavailable, OCRia text and deterministic product
checks remain available; semantic findings are marked for human review.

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
another service. Pass an `OpenRouterClient` and `vector_index_path` to enable
OpenRouter embeddings and persist the local rule index.

```python
from packguard.openrouter import OpenRouterClient
from packguard.agents import run_compliance_workflow

result = run_compliance_workflow(
    artwork=artwork,
    product=product,
    rules=rules,
    jurisdiction="India",
    openrouter_client=OpenRouterClient(),
    vector_index_path="data/vector_db/regulatory-index.json",
)

print(result.decision)
```

## Data layout

Reusable rulebooks belong in `data/rulebooks/`. Product inputs and supporting
review evidence can be grouped under `data/cases/<case-id>/`. See
[data/README.md](data/README.md) for the intended structure.

## Development

```powershell
uv run ruff check .
uv run pyright
```
