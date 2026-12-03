# PackGuard AI

Evidence-backed, deterministic packaging-artwork compliance checks.

## Run the MVP interface

```powershell
uv run streamlit run src/packguard/ui.py
```

The interface accepts already-extracted artwork text, an approved product
specification, and an optional JSON rulebook. It produces product-validation
findings, source-backed candidate rules, and a downloadable JSON report.

It does not perform OCR or decide legal rule applicability.
