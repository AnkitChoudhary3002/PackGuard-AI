from pathlib import Path
from typing import Any

import pymupdf
from liteparse.parser import LiteParse
from liteparse.types import ParseError

from packguard.models.artwork import (
    ArtworkData,
    ArtworkPage,
    ArtworkTextBlock,
)


def extract_pdf(
    pdf_path: str | Path | bytes,
    filename: str | None = None,
) -> ArtworkData:
    """Extract text and bounding boxes from a PDF document."""
    path = Path(pdf_path) if not isinstance(pdf_path, bytes) else None
    display_name = filename or (path.name if path is not None else "artwork.pdf")

    try:
        document: Any = (
            pymupdf.open(stream=pdf_path, filetype="pdf")
            if isinstance(pdf_path, bytes)
            else pymupdf.open(path)
        )
    except (pymupdf.FileDataError, OSError) as exc:
        raise ValueError(f"Unable to read PDF: {display_name}") from exc

    with document:
        if document.needs_pass:
            raise ValueError("Password-protected PDFs are not supported.")

        if len(document) == 0:
            raise ValueError("PDF contains no pages.")

        pages: list[ArtworkPage] = []
        all_text: list[str] = []

        for page_number in range(1, len(document) + 1):
            page: Any = document.load_page(page_number - 1)
            text_blocks: list[ArtworkTextBlock] = []

            for block in page.get_text("blocks"):
                if block[6] != 0:
                    continue

                text = block[4].strip()

                if not text:
                    continue

                text_blocks.append(
                    ArtworkTextBlock(
                        text=text,
                        bbox=(
                            float(block[0]),
                            float(block[1]),
                            float(block[2]),
                            float(block[3]),
                        ),
                    )
                )

            all_text.extend(block.text for block in text_blocks)

            pages.append(
                ArtworkPage(
                    page_number=page_number,
                    text_blocks=text_blocks,
                )
            )

    if not all_text:
        try:
            ocr_text = (
                LiteParse(
                    ocr_backend="ocria-nano",
                    output_format="markdown",
                )
                .parse(pdf_path)
                .text.strip()
            )
        except ParseError as exc:
            raise ValueError(f"Unable to OCR PDF {display_name}: {exc}") from exc
        if ocr_text:
            all_text.append(ocr_text)

    return ArtworkData(
        filename=display_name,
        page_count=len(pages),
        extracted_text="\n".join(all_text),
        pages=pages,
    )
