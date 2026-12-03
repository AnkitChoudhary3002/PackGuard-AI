from __future__ import annotations

import json
from typing import Any, cast

import streamlit as st
from pydantic import TypeAdapter, ValidationError

from packguard.agents import run_compliance_workflow
from packguard.models import ArtworkData, ProductSpecification, RegulatoryRule
from packguard.reporting import build_compliance_report

_RULE_LIST_ADAPTER: TypeAdapter[list[RegulatoryRule]] = TypeAdapter(
    list[RegulatoryRule]
)


def parse_rules(payload: bytes) -> list[RegulatoryRule]:
    raw_payload: Any = json.loads(payload.decode("utf-8"))
    if isinstance(raw_payload, list):
        records = cast(list[Any], raw_payload)
    elif isinstance(raw_payload, dict):
        payload_dict = cast(dict[str, Any], raw_payload)
        raw_rules = payload_dict.get("rules")
        if not isinstance(raw_rules, list):
            raise ValueError("Rulebook JSON must be a list or contain a 'rules' list.")
        records = cast(list[Any], raw_rules)
    else:
        raise ValueError("Rulebook JSON must be a list or contain a 'rules' list.")
    return _RULE_LIST_ADAPTER.validate_python(records)


def main() -> None:
    st.set_page_config(page_title="PackGuard AI", page_icon="📦")
    st.title("PackGuard AI")
    st.caption("Deterministic packaging checks with source-backed rule candidates.")
    st.info(
        "Paste text produced by artwork extraction. This MVP does not perform "
        "OCR or determine legal rule applicability."
    )

    with st.form("compliance-workflow"):
        st.subheader("Artwork")
        filename = st.text_input("Artwork filename", value="artwork.pdf")
        page_count = st.number_input("Page count", min_value=1, value=1, step=1)
        extracted_text = st.text_area("Extracted artwork text", height=180)

        st.subheader("Approved product specification")
        product_name = st.text_input("Product name")
        category = st.text_input("Category")
        net_quantity = st.text_input("Net quantity (optional)")
        manufacturer = st.text_input("Manufacturer (optional)")
        ingredient_text = st.text_area("Ingredients, one per line (optional)")

        st.subheader("Rule retrieval")
        jurisdiction = st.text_input("Jurisdiction")
        rule_query = st.text_input("Rule query (optional)")
        rulebook = st.file_uploader("Rulebook JSON (optional)", type="json")
        submitted = st.form_submit_button("Run compliance workflow")

    if not submitted:
        return

    try:
        rules = parse_rules(rulebook.getvalue()) if rulebook is not None else []
        artwork = ArtworkData(
            filename=filename,
            page_count=int(page_count),
            extracted_text=extracted_text,
        )
        product = ProductSpecification(
            product_name=product_name,
            category=category,
            net_quantity=net_quantity or None,
            manufacturer=manufacturer or None,
            ingredients=[
                item.strip() for item in ingredient_text.splitlines() if item.strip()
            ],
        )
        workflow_result = run_compliance_workflow(
            artwork=artwork,
            product=product,
            rules=rules,
            jurisdiction=jurisdiction,
            rule_query=rule_query or None,
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValidationError,
        ValueError,
    ) as exc:
        st.error(str(exc))
        return

    report = build_compliance_report(workflow_result)
    st.subheader("Compliance findings")
    st.json(
        [
            {
                "check": finding.check_id,
                "status": finding.status,
                "severity": finding.severity or "",
                "explanation": finding.explanation,
                "evidence": " | ".join(finding.evidence),
            }
            for finding in report.findings
        ]
    )

    st.subheader("Candidate rules")
    st.json(
        [
            {
                "rule": rule.rule_id,
                "title": rule.title,
                "source": rule.source_document,
                "page": rule.source_page,
                "section": rule.source_section,
            }
            for rule in report.candidate_rules
        ]
    )
    st.download_button(
        "Download report JSON",
        data=report.to_json(),
        file_name="packguard-compliance-report.json",
        mime="application/json",
    )


if __name__ == "__main__":
    main()
