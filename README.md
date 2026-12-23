# PackGuard AI

**Evidence-backed packaging-artwork compliance checks for food & consumer brands.**

> PackGuard AI is a first-pass compliance aid and does not replace legal or
> regulatory review.

---

## 1. The Problem

Launching a packaged product across markets means checking every label against
both **product specifications** and **hundreds of regulatory and internal brand
rules** (such as FSSAI in India and FDA in the United States).

For companies, manual artwork review creates three major bottlenecks:

- **Slow, repetitive review cycles:** Compliance and QA teams manually compare
  PDFs/images line by line for product name, net quantity, ingredients,
  allergens, licence numbers, manufacturer details, and country of origin.
- **High cost of missed errors:** A single missing or mismatched declaration can
  cause costly reprints, shipment holds, recalls, or regulatory penalties.
- **Unreliable generic AI tools:** Standard LLM checks can hallucinate rules
  or pass non-compliant artwork without pointing to actual text on the label or
  the exact regulatory clause.

---

## 2. The Solution

**PackGuard AI** gives compliance teams a fast, auditable, **first-pass
packaging review** that pairs deterministic checks with Retrieval-Augmented
Generation (RAG) and a local Ollama vision/chat model.

### How it helps the company

- **Saves review time:** Automatically extracts text from artwork PDFs (PyMuPDF)
  and images/scanned PDFs (LiteParse + OCRia-nano) and auto-fills product fields.
- **Market-aware rule routing:** Automatically applies the right rules per
  market:
  - `India` / `IN` → FSSAI regulatory rules + **every** company rule.
  - `United States` / `USA` / `US` → FDA regulatory rules + **every** company rule.
- **No blind AI guesses (Strict Evidence Policy):**
  - Deterministic product and structured rule checks remain authoritative.
  - Semantic rules evaluated by Ollama receive `PASS` or `FAIL` **only** when
    both the artwork quote and the rule quote are verified against source text.
  - Missing, invalid, or unavailable evidence is automatically flagged as
    `HUMAN REVIEW`. Retrieval similarity is never treated as compliance proof.
- **Audit-ready output:** Generates a downloadable JSON report containing the
  overall decision, individual findings, exact source citations, retrieval
  method, and any provider fallback warnings.
- **Runs privately with local models:** Uses local Ollama models for embeddings,
  vision analysis, and semantic compliance checks—keeping packaging artwork and
  internal brand rulebooks off third-party APIs.

---

## 3. Architecture

PackGuard AI is organized into three connected layers: **Streamlit** (user
interface & extraction), **RAG** (rule routing, local vector storage, and
retrieval), and **LLM** (Ollama embeddings, vision, and cited evaluation).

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

    subgraph LLM["LLM & Vision (Ollama)"]
        embed["Ollama embeddings"]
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

### How the layers connect

1. **Streamlit (`src/packguard/ui.py`)** accepts packaging artwork and
   rulebooks, extracts text via PyMuPDF / OCRia-nano, collects approved product
   details and target jurisdiction, and displays the final report.
2. **RAG (`src/packguard/rules/`)** loads bundled or uploaded JSON/PDF
   rulebooks, filters rules by market (`FSSAI` / `FDA`) plus all `company`
   rules, stores embeddings in `data/vector_db/`, and retrieves the top relevant
   rule chunks.
3. **LLM (Ollama)** generates embeddings for the RAG index, analyzes raster
   packaging images for visual cues, and evaluates candidate semantic rules with
   verified quotes.
4. **Decision Engine (`src/packguard/validation/`)** merges deterministic checks
   and verified semantic findings into `PASS`, `FAIL`, or `HUMAN REVIEW`.

---

## 4. How to Use

### Prerequisites

- Python **3.11+**
- [uv](https://docs.astral.sh/uv/) (recommended) or `pip`
- [Ollama](https://ollama.com/) installed and running locally

### Step 1: Install dependencies

```powershell
uv sync
uv run python -c "from liteparse import models; models.pull('ocria-nano')"
```

*(Alternatively, install Python packages with `pip install -r requirements.txt`.)*

The `models.pull` command downloads the local OCRia-nano model and ONNX Runtime
once for image and scanned-PDF OCR. PDFs with selectable text continue using
PyMuPDF directly.

### Step 2: Configure Ollama

Create a `.env` file in the project root:

```text
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=your_ollama_vision_model
OLLAMA_EMBEDDING_MODEL=your_ollama_embedding_model
```

- `OLLAMA_MODEL` should be an image-capable model that supports structured JSON
  output.
- `OLLAMA_EMBEDDING_MODEL` selects the model used to build and query the RAG
  index.
- `.env` is ignored by Git.

### Step 3: Launch the app

```powershell
uv run streamlit run src/packguard/ui.py
```

### Step 4: Run a compliance review

1. Upload packaging artwork (PDF or image) and click **Extract text and auto-fill**.
2. Review the extracted text and enter/confirm the approved product details.
3. Enter the target jurisdiction (`India`/`IN` or `United States`/`USA`/`US`).
4. *(Optional)* Enter a rule query to focus RAG retrieval.
5. *(Optional)* Upload a custom JSON or text-PDF rulebook. If none is uploaded,
   bundled FDA, FSSAI, and company rules are loaded automatically.
6. Click **Run compliance workflow**.
7. Review the decision (`PASS` / `FAIL` / `HUMAN REVIEW`), source citations, and
   any warnings. Download the **JSON report** for audit records.

> If Ollama is unavailable, OCRia text extraction and deterministic product
> checks still run; semantic findings are safely marked `HUMAN REVIEW`.

### Programmatic usage (Python)

Integrate PackGuard AI into an internal pipeline using `run_compliance_workflow`:

```python
from packguard.ollama import OllamaClient
from packguard.agents import run_compliance_workflow

result = run_compliance_workflow(
    artwork=artwork,
    product=product,
    rules=rules,
    jurisdiction="India",
    ollama_client=OllamaClient(),
    vector_index_path="data/vector_db/regulatory-index.json",
)

print(result.decision)
```

---

## 5. Rulebook JSON Format

Custom rulebook uploads accept either a JSON list of rules or an object with a
`rules` key:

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

- Set `source_type: "company"` for rules evaluated in **every** market.
- Set `jurisdiction: "FSSAI"` for Indian rules or `"FDA"` for US rules.

---

## 6. Project Structure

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
│   │   ├── ollama.py     # Ollama chat, vision, and embeddings client
│   │   ├── reporting.py  # Artwork analysis and JSON report builder
│   │   └── ui.py         # Streamlit application entrypoint
│   └── packguard_ai/
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## 7. Tech Stack

| Layer | Technology |
| --- | --- |
| Application UI | Streamlit |
| Models & Validation | Python 3.11+, Pydantic |
| PDF Extraction | PyMuPDF |
| Image & Scanned-PDF OCR | LiteParse with OCRia-nano |
| Image Handling | Pillow |
| RAG / Vector Retrieval | Ollama embeddings + local JSON vector index |
| LLM & Vision | Ollama |
| Dependency Management | uv (`pyproject.toml` / `requirements.txt`) |
| Quality Checks | Ruff, Pyright |

---

## 8. Development

```powershell
uv run ruff check .
uv run pyright
```
