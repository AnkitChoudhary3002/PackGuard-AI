from packguard.models import (
    ArtworkData,
    ArtworkPage,
    ArtworkTextBlock,
    FindingSeverity,
    FindingStatus,
    ProductSpecification,
)
from packguard.validation import validate_product_specification


def test_validate_product_specification_returns_passes_for_matching_text() -> None:
    artwork = ArtworkData(
        filename="label.pdf",
        page_count=1,
        extracted_text=(
            "Example Snack | Net Quantity: 500 g | "
            "Example Foods Pvt. Ltd. | Ingredients: Salt, Sugar"
        ),
    )
    product = ProductSpecification(
        product_name="Example Snack",
        category="Food",
        net_quantity="500g",
        manufacturer="Example Foods Pvt Ltd",
        ingredients=["Salt", "Sugar"],
    )

    findings = validate_product_specification(artwork, product)

    assert [finding.check_id for finding in findings] == [
        "PRODUCT-NAME",
        "PRODUCT-NET-QUANTITY",
        "PRODUCT-MANUFACTURER",
        "PRODUCT-INGREDIENTS",
    ]
    assert all(finding.status == FindingStatus.PASS for finding in findings)


def test_validate_product_specification_reports_mismatches_with_evidence() -> None:
    artwork = ArtworkData(
        filename="label.pdf",
        page_count=1,
        extracted_text="Other Snack | Net Quantity: 250 g | Ingredients: Salt",
    )
    product = ProductSpecification(
        product_name="Example Snack",
        category="Food",
        net_quantity="500 g",
        manufacturer="Example Foods",
        ingredients=["Salt", "Sugar"],
    )

    findings = validate_product_specification(artwork, product)

    assert all(finding.status == FindingStatus.FAIL for finding in findings)
    assert all(finding.severity == FindingSeverity.MEDIUM for finding in findings)
    assert findings[-1].evidence == [
        "Missing approved ingredients: Sugar",
        "Artwork text inspected: Other Snack | Net Quantity: 250 g | Ingredients: Salt",
    ]


def test_validate_product_specification_returns_review_without_artwork_text() -> None:
    artwork = ArtworkData(filename="scan.pdf", page_count=1)
    product = ProductSpecification(
        product_name="Example Snack",
        category="Food",
        net_quantity="500 g",
        ingredients=["Salt"],
    )

    findings = validate_product_specification(artwork, product)

    assert [finding.status for finding in findings] == [
        FindingStatus.REVIEW,
        FindingStatus.REVIEW,
        FindingStatus.REVIEW,
    ]
    assert all(finding.evidence == [] for finding in findings)


def test_validate_product_specification_skips_unspecified_optional_fields() -> None:
    artwork = ArtworkData(
        filename="label.pdf",
        page_count=1,
        extracted_text="Example Snack",
    )
    product = ProductSpecification(product_name="Example Snack", category="Food")

    findings = validate_product_specification(artwork, product)

    assert len(findings) == 1
    assert findings[0].check_id == "PRODUCT-NAME"
    assert findings[0].status == FindingStatus.PASS


def test_validate_product_specification_links_a_match_to_its_artwork_block() -> None:
    artwork = ArtworkData(
        filename="label.pdf",
        page_count=1,
        extracted_text="Example Snack",
        pages=[
            ArtworkPage(
                page_number=1,
                text_blocks=[
                    ArtworkTextBlock(
                        text="Example Snack",
                        bbox=(10.0, 20.0, 100.0, 40.0),
                    )
                ],
            )
        ],
    )
    product = ProductSpecification(product_name="Example Snack", category="Food")

    finding = validate_product_specification(artwork, product)[0]

    assert finding.artwork_page == 1
    assert finding.artwork_bbox == (10.0, 20.0, 100.0, 40.0)
    assert "Artwork text: Example Snack" in finding.evidence
