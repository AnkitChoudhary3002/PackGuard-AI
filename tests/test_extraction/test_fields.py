from packguard.extraction import detect_label_fields


def test_detect_label_fields_extracts_explicit_product_details() -> None:
    fields = detect_label_fields(
        """Brand: NutCure
Product Name: Almond Peanut Crunch
Category: Health Snack
Country of Origin: India
Market: India
NET WEIGHT 250g
INGREDIENTS: Peanuts, Almonds, Sugar, Honey, Salt.
Manufactured By: NutCure Foods Pvt Ltd"""
    )

    assert fields.product_name == "Almond Peanut Crunch"
    assert fields.category == "Health Snack"
    assert fields.brand_name == "NutCure"
    assert fields.country == "India"
    assert fields.jurisdiction == "India"
    assert fields.net_quantity == "250g"
    assert fields.manufacturer == "NutCure Foods Pvt Ltd"
    assert fields.ingredients == ("Peanuts", "Almonds", "Sugar", "Honey", "Salt")


def test_detect_label_fields_does_not_invent_a_country() -> None:
    fields = detect_label_fields(
        """INGREDIENTS: Peanuts, Almonds, Sugar, Milk Powder, Wheat Flour,
Honey, Salt.

HEALTH SNACK
NET WEIGHT 250g"""
    )

    assert fields.category == "Health Snack"
    assert fields.country == ""
    assert fields.ingredients == (
        "Peanuts",
        "Almonds",
        "Sugar",
        "Milk Powder",
        "Wheat Flour",
        "Honey",
        "Salt",
    )


def test_detect_label_fields_uses_a_clear_product_title() -> None:
    fields = detect_label_fields("Almond Crunch\nHEALTH SNACK")

    assert fields.product_name == "Almond Crunch"


def test_detect_label_fields_handles_common_unlabelled_packaging_content() -> None:
    fields = detect_label_fields(
        """BERRY CRUNCH
GRANOLA
PRODUCED BY
DANCING FISH GRANOLA CO.
480g
Nutrition Facts
% Daily Value"""
    )

    assert fields.product_name == "Berry Crunch"
    assert fields.category == "Granola"
    assert fields.brand_name == "DANCING FISH"
    assert fields.manufacturer == "DANCING FISH GRANOLA CO."
    assert fields.net_quantity == "480g"
    assert fields.country == "United States"
    assert fields.jurisdiction == "United States"


def test_detect_label_fields_handles_common_ocr_label_variants() -> None:
    fields = detect_label_fields(
        """Product Name
Oat Energy Bites
Product Category: Snack
Country: India
NET WT. 250 g"""
    )

    assert fields.product_name == "Oat Energy Bites"
    assert fields.category == "Snack"
    assert fields.net_quantity == "250 g"
    assert fields.jurisdiction == "India"


def test_detect_label_fields_handles_dairy_packaging_ocr_output() -> None:
    fields = detect_label_fields(
        """PLAIN DAIRY CURD
INGREDIENTS: Pasteurized Milk, Active Lactic Cultures.
PRODUCED IN INDIA
900g"""
    )

    assert fields.product_name == "Plain Dairy Curd"
    assert fields.category == "Dairy"
    assert fields.net_quantity == "900g"
    assert fields.jurisdiction == "India"
