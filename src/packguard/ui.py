from __future__ import annotations

import json
from collections.abc import MutableMapping
from typing import Any, cast

import streamlit as st
from pydantic import TypeAdapter, ValidationError

from packguard.agents import run_compliance_workflow
from packguard.extraction import detect_label_fields, extract_image, extract_pdf
from packguard.models import (
    ArtworkData,
    FindingStatus,
    ProductSpecification,
    RegulatoryRule,
)
from packguard.openrouter import OpenRouterClient, OpenRouterError
from packguard.reporting import build_artwork_analysis, build_compliance_report
from packguard.rules import ingest_rulebook_pdf_bytes, load_standard_rules

_RULE_LIST_ADAPTER: TypeAdapter[list[RegulatoryRule]] = TypeAdapter(
    list[RegulatoryRule]
)
_DEFAULTS = {
    "artwork_filename": "artwork.pdf",
    "artwork_pages": 1,
    "artwork_text": "",
    "product_name": "",
    "category": "",
    "brand_name": "",
    "net_quantity": "",
    "manufacturer": "",
    "country": "",
    "ingredients": "",
    "jurisdiction": "",
    "rule_query": "",
}


def autofill_values(extracted_text: str) -> dict[str, str]:
    """Return non-empty form values detected from extracted artwork text."""
    fields = detect_label_fields(extracted_text)
    return {
        key: value
        for key, value in {
            "product_name": fields.product_name,
            "category": fields.category,
            "brand_name": fields.brand_name,
            "net_quantity": fields.net_quantity,
            "manufacturer": fields.manufacturer,
            "country": fields.country,
            "jurisdiction": fields.jurisdiction,
            "ingredients": "\n".join(fields.ingredients),
        }.items()
        if value
    }


def parse_rules(payload: bytes) -> list[RegulatoryRule]:
    raw_payload: Any = json.loads(payload.decode("utf-8"))
    if isinstance(raw_payload, list):
        records = cast(list[Any], raw_payload)
    elif isinstance(raw_payload, dict):
        rule_records = cast(dict[str, Any], raw_payload).get("rules")
        if not isinstance(rule_records, list):
            raise ValueError("Rulebook JSON must be a list or contain a 'rules' list.")
        records = cast(list[Any], rule_records)
    else:
        raise ValueError("Rulebook JSON must be a list or contain a 'rules' list.")
    return _RULE_LIST_ADAPTER.validate_python(records)


def reset_workflow_state(state: MutableMapping[str, Any]) -> None:
    """Clear a completed review before a different artwork is processed."""
    state.update(_DEFAULTS)
    for key in (
        "extraction_error",
        "extraction_notice",
        "extraction_warnings",
        "rulebook_upload",
        "artwork_analysis",
    ):
        state.pop(key, None)


def _reset_for_new_artwork() -> None:
    """File-uploader callback: a new artwork always starts a fresh review."""
    reset_workflow_state(cast(MutableMapping[str, Any], st.session_state))
    st.session_state["new_artwork_notice"] = (
        "New artwork selected. Previous review data has been cleared."
    )


def _load_artwork(upload: Any) -> None:
    data, name = upload.getvalue(), upload.name
    result = (
        extract_pdf(data, name)
        if name.lower().endswith(".pdf")
        else extract_image(data, name)
    )
    analysis = build_artwork_analysis(result)
    extracted_text = result.extracted_text
    vision_text = ""
    vision_analysis_used = False
    warnings: list[str] = []
    if name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        vision_client = OpenRouterClient()
        try:
            vision = vision_client.analyze_image(data, name)
        except OpenRouterError as exc:
            warnings.append(f"Visual analysis unavailable: {exc}")
            analysis["vision_error"] = str(exc)
        else:
            vision_text = vision.extracted_text.strip()
            if vision_text:
                vision_analysis_used = True
                analysis["visual_analysis_source"] = "openrouter"
            else:
                message = "OpenRouter returned no text; OCR text is shown instead."
                warnings.append(message)
                analysis["vision_error"] = message
            analysis["vision"] = {
                "provider": "openrouter",
                "model": vision_client.model,
                "evidence": vision.model_dump(mode="json"),
            }
    else:
        message = (
            "PDF uploads use text extraction/OCR; image-level vision is not enabled."
        )
        warnings.append(message)
        analysis["vision_warning"] = message
    shown_text = vision_text if vision_analysis_used else extracted_text
    st.session_state.update(
        {
            "artwork_filename": name,
            "artwork_pages": result.page_count,
            "artwork_text": shown_text,
            "artwork_analysis": analysis,
        }
    )
    # Autofill from the exact text shown so checks never mismatch the form.
    st.session_state.update(autofill_values(shown_text))
    st.session_state["extraction_notice"] = (
        "Visual LLM analysis completed (OCR used as fallback for missing fields)."
        if vision_analysis_used
        else "Text extraction completed using OCR."
    )
    st.session_state["extraction_warnings"] = warnings
    st.session_state.pop("new_artwork_notice", None)


def _extract_and_autofill() -> None:
    """Button callback that updates widget state before Streamlit renders it."""
    upload = st.session_state.get("artwork_upload")
    if upload is None:
        return
    try:
        _load_artwork(upload)
    except ValueError as exc:
        st.session_state["extraction_error"] = str(exc)
        st.session_state.pop("extraction_notice", None)
    else:
        st.session_state.pop("extraction_error", None)


def _uploaded_rules(upload: Any, jurisdiction: str) -> list[RegulatoryRule]:
    if upload is None:
        return []
    if upload.name.lower().endswith(".json"):
        return parse_rules(upload.getvalue())
    return ingest_rulebook_pdf_bytes(
        upload.getvalue(), jurisdiction=jurisdiction, source_document=upload.name
    )


def _overall_status(statuses: list[FindingStatus]) -> str:
    if FindingStatus.FAIL in statuses:
        return "FAIL"
    if FindingStatus.REVIEW in statuses:
        return "HUMAN REVIEW"
    return "PASS"


def main() -> None:
    st.set_page_config(page_title="PackGuard AI", page_icon="📦")
    st.title("PackGuard AI")
    st.caption(
        "Upload packaging artwork, extract label data, retrieve source-backed "
        "rules, and review findings."
    )
    for key, value in _DEFAULTS.items():
        st.session_state.setdefault(key, value)

    st.subheader("1. Upload artwork")
    artwork_upload = st.file_uploader(
        "Artwork file",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
        key="artwork_upload",
        on_change=_reset_for_new_artwork,
    )
    st.button(
        "Extract text and auto-fill",
        disabled=artwork_upload is None,
        on_click=_extract_and_autofill,
    )
    if error := st.session_state.get("extraction_error"):
        st.error(error)
    if notice := st.session_state.get("extraction_notice"):
        st.success(notice)
    if notice := st.session_state.get("new_artwork_notice"):
        st.info(notice)
    for warning in st.session_state.get("extraction_warnings", []):
        st.warning(warning)
    if analysis := st.session_state.get("artwork_analysis"):
        st.download_button(
            "Download extracted artwork JSON",
            data=json.dumps(analysis, indent=2),
            file_name="artwork-analysis.json",
            mime="application/json",
        )
        if vision := analysis.get("vision"):
            with st.expander("Visual marks (symbols, colours, layout)", expanded=True):
                st.json(vision["evidence"])

    with st.form("compliance-workflow"):
        st.subheader("2. Review extracted artwork and product details")
        st.text_input("Artwork filename", key="artwork_filename")
        st.number_input("Page count", min_value=1, step=1, key="artwork_pages")
        st.text_area("Extracted artwork text", height=180, key="artwork_text")
        st.text_input("Product name", key="product_name")
        st.text_input("Category", key="category")
        st.text_input("Brand name (optional)", key="brand_name")
        st.text_input("Weight / net quantity (optional)", key="net_quantity")
        st.text_input("Manufacturer (optional)", key="manufacturer")
        st.text_input("Country of origin (optional)", key="country")
        st.text_area("Ingredients, one per line (optional)", key="ingredients")
        st.subheader("3. Retrieve relevant regulations")
        st.text_input(
            "Jurisdiction", key="jurisdiction", placeholder="e.g. India or IN"
        )
        st.text_input(
            "Rule query (optional)",
            key="rule_query",
            placeholder="e.g. net quantity ingredients",
        )
        rulebook = st.file_uploader(
            "Rulebook JSON or text PDF (optional)",
            type=["json", "pdf"],
            key="rulebook_upload",
        )
        submitted = st.form_submit_button("Run compliance workflow")

    if not submitted:
        return
    missing_required = [
        label
        for label, value in {
            "Product name": st.session_state.product_name,
            "Category": st.session_state.category,
        }.items()
        if not value.strip()
    ]
    if missing_required:
        st.subheader("4. Decision")
        st.warning("HUMAN REVIEW")
        st.info(
            "The uploaded artwork does not explicitly identify "
            f"{', '.join(missing_required)}. Enter those values after reviewing "
            "the extracted text, then run the workflow again."
        )
        return
    try:
        rules = _uploaded_rules(rulebook, st.session_state.jurisdiction)
        if rulebook is None:
            rules = load_standard_rules("data/rulebooks")
        artwork = ArtworkData(
            filename=st.session_state.artwork_filename,
            page_count=int(st.session_state.artwork_pages),
            extracted_text=st.session_state.artwork_text,
        )
        product = ProductSpecification(
            product_name=st.session_state.product_name,
            category=st.session_state.category,
            net_quantity=st.session_state.net_quantity or None,
            brand_name=st.session_state.brand_name or None,
            manufacturer=st.session_state.manufacturer or None,
            country=st.session_state.country or None,
            ingredients=[
                x.strip()
                for x in st.session_state.ingredients.splitlines()
                if x.strip()
            ],
        )
        result = run_compliance_workflow(
            artwork=artwork,
            product=product,
            rules=rules,
            jurisdiction=st.session_state.jurisdiction,
            rule_query=st.session_state.rule_query or None,
            artwork_analysis=st.session_state.get("artwork_analysis"),
            vector_index_path=(
                "data/vector_db/openrouter-regulatory-index.json"
                if rulebook is None
                else None
            ),
            openrouter_client=OpenRouterClient(),
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValidationError,
        ValueError,
        FileNotFoundError,
    ) as exc:
        st.error(str(exc))
        return

    report = build_compliance_report(result)
    overall = (
        report.decision.decision.value
        if report.decision is not None
        else _overall_status([finding.status for finding in report.findings])
    )
    st.subheader("4. Decision")
    (
        st.success
        if overall == "PASS"
        else st.error
        if overall == "FAIL"
        else st.warning
    )(overall)
    st.caption(
        report.decision.rationale
        if report.decision is not None
        else (
            "HUMAN REVIEW means text could not be extracted or a required "
            "value needs verification."
        )
    )
    if report.selected_sources:
        st.caption("Selected rule sources: " + ", ".join(report.selected_sources))
    st.caption(f"Rule retrieval: {report.retrieval_method}")
    for warning in report.workflow_warnings:
        st.warning(warning)
    st.subheader("Compliance findings")
    st.json(
        [
            {
                "check": f.check_id,
                "status": f.status,
                "severity": f.severity or "",
                "explanation": f.explanation,
                "evidence": " | ".join(f.evidence),
            }
            for f in report.findings
        ]
    )
    st.subheader("Retrieved candidate rules")
    st.json(
        [
            {
                "rule": r.rule_id,
                "title": r.title,
                "source": r.source_document,
                "page": r.source_page,
                "section": r.source_section,
            }
            for r in report.candidate_rules
        ]
    )
    if report.rule_findings:
        st.subheader("Rule evaluation findings")
        st.caption(
            "Retrieval relevance ranks source material; it is not a compliance "
            "probability. Semantic-only rules require human review."
        )
        st.json(
            [
                {
                    "rule": finding.rule_id or finding.check_id,
                    "status": finding.status,
                    "retrieval relevance": (
                        f"{finding.similarity_score:.1%}"
                        if finding.similarity_score is not None
                        else "Deterministic check"
                    ),
                    "calibration": finding.calibration_state or "N/A",
                    "explanation": finding.explanation,
                }
                for finding in report.rule_findings
            ]
        )
        with st.expander("Rule evidence and source details"):
            st.json(
                [finding.model_dump(mode="json") for finding in report.rule_findings]
            )
    elif rules:
        st.info("No rules matched the current artwork/query, so no score is available.")
    else:
        st.info("Upload a rulebook to calculate semantic probabilities.")
    st.download_button(
        "Download report JSON",
        data=report.to_json(),
        file_name="packguard-compliance-report.json",
        mime="application/json",
    )


if __name__ == "__main__":
    main()
