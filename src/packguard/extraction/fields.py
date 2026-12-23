from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class LabelFields:
    """Conservative values identified in extracted packaging text."""

    product_name: str = ""
    category: str = ""
    brand_name: str = ""
    net_quantity: str = ""
    manufacturer: str = ""
    country: str = ""
    jurisdiction: str = ""
    ingredients: tuple[str, ...] = ()


def _label_value(text: str, *labels: str) -> str:
    labels_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?:^|\n)[ \t]*(?:{labels_pattern})[ \t]*(?::|\-|\n)[ \t]*([^\n]+)",
        text,
        re.IGNORECASE,
    )
    return match.group(1).strip() if match else ""


def _ingredients(text: str) -> tuple[str, ...]:
    match = re.search(
        r"ingredients?\s*:\s*(.+?)(?=\n\s*\n|(?:^|[\s\n])(?:allergen|nutrition|"
        r"storage|directions|manufactured|produced|packed|once opened|"
        r"keep (?:closed|refrigerated)|consume within|contains\b)|\Z)",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return ()
    ingredient_text = " ".join(match.group(1).split())
    return tuple(
        item.strip(" .")
        for item in ingredient_text.split(",")
        if item.strip(" .") and not re.fullmatch(r"\d+", item.strip(" ."))
    )


def _product_name(text: str) -> str:
    explicit_name = _label_value(text, "product name", "product")
    if explicit_name:
        return explicit_name

    candidates = [" ".join(line.split()).strip(" -:#") for line in text.splitlines()]
    # Design names are often stacked as separate uppercase lines on packaging.
    # Combine a short adjacent stack before considering single-line candidates.
    for start in range(len(candidates)):
        for size in (3, 2):
            words = candidates[start : start + size]
            candidate = " ".join(words)
            if (
                len(words) == size
                and re.fullmatch(r"[A-Za-z][A-Za-z &'\-]{2,60}", candidate)
                and not re.search(
                    r"\b(?:health snack|granola|cereal|biscuit|cookies?|beverage|"
                    r"supplement|cosmetic|dairy|curd|yog(?:u)?rt)\b",
                    candidate,
                    re.IGNORECASE,
                )
                and re.search(
                    r"\b(?:crunch|bar|bites|granola|cookies?|cereal|curd|"
                    r"yog(?:u)?rt|chocolate|sea salt)\b",
                    candidate,
                    re.IGNORECASE,
                )
            ):
                return candidate.title()

    for candidate in candidates:
        if re.fullmatch(r"[A-Za-z][A-Za-z &'\-]{2,60}", candidate) and re.search(
            r"\b(?:crunch|bar|bites|granola|cookies?|cereal|curd|yog(?:u)?rt|"
            r"chocolate|sea salt)\b",
            candidate,
            re.IGNORECASE,
        ):
            return candidate.title()
    return ""


def _manufacturer(text: str) -> str:
    explicit_name = _label_value(text, "manufactured by", "produced by", "packed by")
    if explicit_name:
        return explicit_name
    match = re.search(
        r"\b(?:manufactured|produced|packed)\s+by\s*[:\-]?\s*"
        r"([A-Za-z][A-Za-z &.,'\-]*(?:co\.?|company|ltd\.?|limited|inc\.?))",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    return " ".join(match.group(1).split()) if match else ""


def _brand_name(text: str, manufacturer: str) -> str:
    explicit_name = _label_value(text, "brand", "brand name")
    if explicit_name:
        return explicit_name
    if not manufacturer:
        return ""
    brand = re.sub(
        r"\s+(?:foods?|granola|snacks?|nutrition|bakery)\s+"
        r"(?:co\.?|company|ltd\.?|limited|inc\.?)$",
        "",
        manufacturer,
        flags=re.IGNORECASE,
    )
    return brand if brand != manufacturer else ""


def _normalise_location(value: str) -> str:
    """Retain country codes while making all-caps OCR country names readable."""
    return value.title() if len(value) > 3 and value.isupper() else value


def detect_label_fields(text: str) -> LabelFields:
    """Identify explicitly stated product fields without inferring missing data."""
    clean_text = text.replace("\r", "")
    country = _label_value(clean_text, "country of origin", "country", "made in")
    if not country:
        country_match = re.search(
            r"\b(?:product of|manufactured in|produced in)\s+([A-Za-z][A-Za-z ]+)",
            clean_text,
            re.IGNORECASE,
        )
        country = country_match.group(1).strip(" .") if country_match else ""
    country = _normalise_location(country)
    jurisdiction = (
        _label_value(clean_text, "jurisdiction", "market", "region") or country
    )
    jurisdiction = _normalise_location(jurisdiction)
    if not jurisdiction and re.search(
        r"\bnutrition facts\b|\b%\s*daily value\b", clean_text, re.IGNORECASE
    ):
        jurisdiction = "United States"

    quantity_match = re.search(
        r"\bnet\s*(?:weight|wt\.?|quantity|contents?)\s*[:\-]?\s*"
        r"(\d+(?:[.,]\d+)?\s*(?:kg|g|mg|lb|lbs|oz|l|ml))\b",
        clean_text,
        re.IGNORECASE,
    )
    if quantity_match is None:
        # Skip zero values and nutrition-panel lines when finding net weight.
        for candidate in re.finditer(
            r"\b(\d+(?:[.,]\d+)?\s*(?:kg|g|mg|lb|lbs|oz|l|ml))\b",
            clean_text,
            re.IGNORECASE,
        ):
            before = clean_text[max(0, candidate.start() - 30) : candidate.start()]
            num = re.match(r"\d+(?:[.,]\d+)?", candidate.group(1))
            if num and float(num.group(0).replace(",", ".")) == 0:
                continue
            if not re.search(
                r"(?:serving\s+size|total\s+fat|saturated\s+fat|trans\s+fat|"
                r"cholesterol|sodium|carbohydrate|dietary\s+fi(?:l)?ber|"
                r"sugars?|protein)\s*[\(:]?\s*$",
                before,
                re.IGNORECASE,
            ):
                quantity_match = candidate
                break
    category = _label_value(clean_text, "category", "product category", "product type")
    if not category:
        category_match = re.search(
            r"\b(health snack|snack|granola|cereal|biscuit|cookies?|beverage|"
            r"supplement|cosmetic|dairy|curd|yog(?:u)?rt|chocolate)\b",
            clean_text,
            re.IGNORECASE,
        )
        category = category_match.group(1).title() if category_match else ""

    manufacturer = _manufacturer(clean_text)
    return LabelFields(
        product_name=_product_name(clean_text),
        category=category,
        brand_name=_brand_name(clean_text, manufacturer),
        net_quantity=quantity_match.group(1) if quantity_match else "",
        manufacturer=manufacturer,
        country=country,
        jurisdiction=jurisdiction,
        ingredients=_ingredients(clean_text),
    )
