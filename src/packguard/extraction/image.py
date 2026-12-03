from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import cast

import pytesseract  # type: ignore[import-untyped]
from PIL import Image, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from packguard.models import ArtworkData

_WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


def _prepare_for_ocr(image: Image.Image) -> Image.Image:
    """Improve legibility of small packaging text before Tesseract OCR."""
    normalized = ImageOps.exif_transpose(image)
    grayscale = ImageOps.autocontrast(normalized.convert("L"))
    enlarged = grayscale.resize(
        (grayscale.width * 2, grayscale.height * 2), Image.Resampling.LANCZOS
    )
    denoised = enlarged.filter(ImageFilter.MedianFilter(size=3))
    return ImageEnhance.Contrast(denoised).enhance(1.75)


def _configure_tesseract() -> None:
    """Use the standard Windows install location when it is not on PATH."""
    if _WINDOWS_TESSERACT.is_file():
        pytesseract.pytesseract.tesseract_cmd = str(_WINDOWS_TESSERACT)


def extract_image(data: bytes, filename: str) -> ArtworkData:
    """Extract text from an uploaded raster artwork image using OCR."""
    try:
        with Image.open(BytesIO(data)) as image:
            _configure_tesseract()
            # Packaging is a sparse, multi-column layout rather than one text
            # block. PSM 11 avoids interpreting panel borders as characters.
            text = cast(
                str,
                pytesseract.image_to_string(  # type: ignore[reportUnknownMemberType]
                    _prepare_for_ocr(image),
                    config="--oem 3 --psm 11 -c preserve_interword_spaces=1",
                ),
            ).strip()
    except UnidentifiedImageError as exc:
        raise ValueError(f"Unable to read image: {filename}") from exc
    except pytesseract.TesseractNotFoundError as exc:
        raise ValueError(
            "Tesseract OCR is not installed or is not available on the system path."
        ) from exc
    except OSError as exc:
        raise ValueError(f"Unable to read image: {filename}") from exc

    return ArtworkData(
        filename=filename,
        page_count=1,
        extracted_text=text,
    )
