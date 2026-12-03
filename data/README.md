# Data layout

Store reusable regulatory material in `rulebooks/`. Keep an individual
product's inputs and review material together in a case directory.

```text
data/
  rulebooks/
    fda/                 # FDA source PDFs or normalized rulebooks
    fssai/               # FSSAI source PDFs or normalized rulebooks
    company/             # Approved PackGuard rulebooks
  cases/
    <case-id>/
      artwork/           # Original artwork PDFs or extracted-text inputs
      product_specs/     # Approved product-specification inputs
      evidence/          # Supporting review documents and matrices
```

For the current workflow, provide extracted artwork text and an approved
product specification. PDF rulebooks can be ingested by the backend; the MVP
UI currently accepts normalized JSON rulebooks only.

Data files are ignored by Git. The `.gitkeep` files retain the empty folder
structure only.
