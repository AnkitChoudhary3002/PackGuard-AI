from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pymupdf
import pytest
from PIL import Image

from packguard.extraction import extract_image, extract_pdf


def create_sample_pdf(path: Path) -> None:
    document: Any = pymupdf.open()

    page1 = document.new_page()
    page1.insert_text((72, 72), "Product Name: Example")
    page1.insert_text((72, 100), "Net Quantity: 500 g")

    page2 = document.new_page()
    page2.insert_text((72, 72), "Manufacturer: Example Company")

    document.save(path)
    document.close()


def test_extract_pdf_returns_page_text_and_coordinates(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    create_sample_pdf(pdf_path)

    artwork = extract_pdf(pdf_path)

    assert artwork.filename == "sample.pdf"
    assert artwork.page_count == 2
    assert len(artwork.pages) == 2

    assert artwork.pages[0].page_number == 1
    assert artwork.pages[1].page_number == 2

    assert "Product Name: Example" in artwork.extracted_text
    assert "Net Quantity: 500 g" in artwork.extracted_text

    block = artwork.pages[0].text_blocks[0]

    assert block.text == "Product Name: Example"
    assert len(block.bbox) == 4
    assert block.bbox[2] > block.bbox[0]
    assert block.bbox[3] > block.bbox[1]


def test_extract_pdf_rejects_invalid_pdf(tmp_path: Path) -> None:
    pdf_path = tmp_path / "invalid.pdf"
    pdf_path.write_text("This is not a PDF file.")

    with pytest.raises(ValueError, match="Unable to read PDF"):
        extract_pdf(pdf_path)


def test_extract_pdf_returns_empty_text_for_blank_page(tmp_path: Path) -> None:
    pdf_path = tmp_path / "empty.pdf"

    document: Any = pymupdf.open()
    document.new_page()
    document.save(pdf_path)
    document.close()

    artwork = extract_pdf(pdf_path)

    assert artwork.page_count == 1
    assert artwork.extracted_text == ""
    assert artwork.pages[0].text_blocks == []


def test_extract_pdf_rejects_password_protected_pdf(tmp_path: Path) -> None:
    pdf_path = tmp_path / "protected.pdf"
    document: Any = pymupdf.open()
    document.new_page()
    encryption: int = pymupdf.PDF_ENCRYPT_AES_256  # type: ignore[reportUnknownMemberType]
    document.save(
        pdf_path,
        encryption=encryption,
        owner_pw="owner-password",
        user_pw="user-password",
    )
    document.close()

    with pytest.raises(ValueError, match="Password-protected PDFs"):
        extract_pdf(pdf_path)


def test_extract_image_uses_tesseract_sparse_text_mode() -> None:
    image = Image.new("RGB", (10, 10), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")

    with patch(
        "packguard.extraction.image.pytesseract.image_to_string",
        return_value="Example Snack\n",
    ) as ocr:
        artwork = extract_image(buffer.getvalue(), "label.png")

    assert artwork.filename == "label.png"
    assert artwork.page_count == 1
    assert artwork.extracted_text == "Example Snack"
    assert ocr.call_args.kwargs["config"] == (
        "--oem 3 --psm 11 -c preserve_interword_spaces=1"
    )


def test_extract_image_removes_obvious_edge_noise() -> None:
    image = Image.new("RGB", (10, 10), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")

    with patch(
        "packguard.extraction.image.pytesseract.image_to_string",
        return_value="ee TT\na\nCURD\na Nea ai ia i i i ia i i a i ee\nNet Wt: 100 g\n",
    ):
        artwork = extract_image(buffer.getvalue(), "label.png")

    assert artwork.extracted_text == "CURD\nNet Wt: 100 g"
