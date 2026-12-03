import json

from packguard.agents import run_compliance_workflow
from packguard.models import ArtworkData, ProductSpecification, RegulatoryRule
from packguard.reporting import ComplianceReport, build_compliance_report


def test_build_compliance_report_preserves_findings_and_rule_sources() -> None:
    workflow_result = run_compliance_workflow(
        artwork=ArtworkData(
            filename="label.pdf",
            page_count=1,
            extracted_text="Example Snack",
        ),
        product=ProductSpecification(product_name="Example Snack", category="Food"),
        rules=[
            RegulatoryRule(
                rule_id="IN-001",
                title="Product Name",
                description="Product name must appear.",
                jurisdiction="IN",
                source_document="standard.pdf",
                source_page=3,
                source_section="2.1",
            )
        ],
        jurisdiction="IN",
    )

    report = build_compliance_report(workflow_result)

    assert isinstance(report, ComplianceReport)
    assert report.findings == workflow_result.findings
    assert report.candidate_rules[0].source_document == "standard.pdf"
    assert report.candidate_rules[0].source_page == 3


def test_compliance_report_json_is_structured_and_serializable() -> None:
    report = ComplianceReport(
        artwork=ArtworkData(filename="label.pdf", page_count=1),
        findings=[],
        candidate_rules=[],
    )

    payload = json.loads(report.to_json())

    assert payload["artwork"]["filename"] == "label.pdf"
    assert payload["findings"] == []
    assert payload["candidate_rules"] == []
