from __future__ import annotations

import re

from packguard.models import (
    ArtworkData,
    ArtworkTextBlock,
    ComplianceFinding,
    FindingSeverity,
    FindingStatus,
    ProductSpecification,
)

_NON_ALPHANUMERIC_RE = re.compile(r"[^a-z0-9]+")
_NUMERIC_UNIT_SPACE_RE = re.compile(r"(?<=\d)\s+(?=[a-z])")
_COUNTRY_ALIASES = {
    "united states": ("united states", "united states of america", "usa", "us"),
    "india": ("india", "bharat"),
}


def _normalize(text: str) -> str:
    normalized = " ".join(_NON_ALPHANUMERIC_RE.sub(" ", text.casefold()).split())
    return _NUMERIC_UNIT_SPACE_RE.sub("", normalized)


def _contains(artwork_text: str, expected_value: str) -> bool:
    return _normalize(expected_value) in _normalize(artwork_text)


def _contains_country(artwork_text: str, expected_country: str) -> bool:
    """Match supported country aliases without treating short codes as substrings."""
    expected = _normalize(expected_country)
    aliases = _COUNTRY_ALIASES.get(expected, (expected,))
    normalized_artwork = f" {_normalize(artwork_text)} "
    return any(f" {_normalize(alias)} " in normalized_artwork for alias in aliases)


def _matching_block(
    artwork: ArtworkData, expected_value: str
) -> tuple[int, ArtworkTextBlock] | None:
    for page in artwork.pages:
        for block in page.text_blocks:
            if _contains(block.text, expected_value):
                return page.page_number, block
    return None


def _observed_evidence(
    artwork: ArtworkData, expected_value: str
) -> tuple[list[str], int | None, tuple[float, float, float, float] | None]:
    match = _matching_block(artwork, expected_value)
    if match is not None:
        page_number, block = match
        return [f"Artwork text: {block.text}"], page_number, block.bbox
    return [f"Artwork text: {artwork.extracted_text}"], None, None


def _review_finding(check_id: str, field_name: str) -> ComplianceFinding:
    return ComplianceFinding(
        check_id=check_id,
        status=FindingStatus.REVIEW,
        explanation=(
            f"Cannot verify {field_name} because the artwork contains no "
            "extractable text."
        ),
        evidence=[],
    )


def _match_finding(
    *,
    check_id: str,
    field_name: str,
    expected_value: str,
    artwork: ArtworkData,
) -> ComplianceFinding:
    matches = (
        _contains_country(artwork.extracted_text, expected_value)
        if check_id == "PRODUCT-COUNTRY"
        else _contains(artwork.extracted_text, expected_value)
    )
    if matches:
        evidence, page_number, bbox = _observed_evidence(artwork, expected_value)
        return ComplianceFinding(
            check_id=check_id,
            status=FindingStatus.PASS,
            explanation=f"Artwork text contains the approved {field_name}.",
            evidence=[f"Approved {field_name}: {expected_value}", *evidence],
            artwork_page=page_number,
            artwork_bbox=bbox,
        )

    return ComplianceFinding(
        check_id=check_id,
        status=FindingStatus.FAIL,
        severity=FindingSeverity.MEDIUM,
        explanation=f"Artwork text does not contain the approved {field_name}.",
        evidence=[
            f"Approved {field_name}: {expected_value}",
            f"Artwork text inspected: {artwork.extracted_text}",
        ],
    )


def validate_product_specification(
    artwork: ArtworkData,
    product: ProductSpecification,
) -> list[ComplianceFinding]:
    """Compare supported product fields against extracted artwork text.

    This is a deterministic text comparison only. It returns ``REVIEW`` when
    no text was extracted, and does not infer visual content or regulatory
    applicability.
    """
    checks: list[tuple[str, str, str]] = [
        ("PRODUCT-NAME", "product name", product.product_name),
    ]
    if product.net_quantity is not None:
        checks.append(("PRODUCT-NET-QUANTITY", "net quantity", product.net_quantity))
    if product.manufacturer is not None:
        checks.append(("PRODUCT-MANUFACTURER", "manufacturer", product.manufacturer))
    if product.country is not None:
        checks.append(("PRODUCT-COUNTRY", "country of origin", product.country))

    if not artwork.extracted_text.strip():
        return [
            _review_finding(check_id, field_name) for check_id, field_name, _ in checks
        ] + (
            [_review_finding("PRODUCT-INGREDIENTS", "ingredients")]
            if product.ingredients
            else []
        )

    findings = [
        _match_finding(
            check_id=check_id,
            field_name=field_name,
            expected_value=expected_value,
            artwork=artwork,
        )
        for check_id, field_name, expected_value in checks
    ]

    if product.ingredients:
        missing_ingredients = [
            ingredient
            for ingredient in product.ingredients
            if not _contains(artwork.extracted_text, ingredient)
        ]
        if missing_ingredients:
            findings.append(
                ComplianceFinding(
                    check_id="PRODUCT-INGREDIENTS",
                    status=FindingStatus.FAIL,
                    severity=FindingSeverity.MEDIUM,
                    explanation="Artwork text is missing approved ingredient entries.",
                    evidence=[
                        "Missing approved ingredients: "
                        + ", ".join(missing_ingredients),
                        f"Artwork text inspected: {artwork.extracted_text}",
                    ],
                )
            )
        else:
            findings.append(
                ComplianceFinding(
                    check_id="PRODUCT-INGREDIENTS",
                    status=FindingStatus.PASS,
                    explanation="Artwork text contains all approved ingredients.",
                    evidence=[
                        "Approved ingredients: " + ", ".join(product.ingredients),
                        *_observed_evidence(artwork, product.ingredients[0])[0],
                    ],
                )
            )

    return findings
