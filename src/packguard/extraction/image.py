from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from liteparse.parser import LiteParse
from liteparse.types import ParseError
from PIL import Image, UnidentifiedImageError

from packguard.models import ArtworkData

_TOKEN_RE = re.compile(r"[A-Za-z0-9%]+")
_SHORT_LABEL_VALUES = {"g", "kg", "mg", "ml", "l", "%", "₹"}


def _is_ocr_noise_line(line: str) -> bool:
    """Reject obvious edge and texture artifacts without removing label units."""
    stripped = line.strip()
    if stripped.casefold() in _SHORT_LABEL_VALUES:
        return False

    tokens = _TOKEN_RE.findall(stripped)
    if not tokens:
        return True
    if all(len(token) <= 2 for token in tokens) and not any(
        character.isdigit() for character in stripped
    ):
        return True

    single_character_tokens = sum(len(token) == 1 for token in tokens)
    return single_character_tokens >= 3 and single_character_tokens * 2 >= len(tokens)


def _clean_ocr_text(text: str) -> str:
    """Remove clearly implausible OCR noise while retaining meaningful text."""
    return "\n".join(
        line.strip() for line in text.splitlines() if not _is_ocr_noise_line(line)
    )


def extract_image(data: bytes, filename: str) -> ArtworkData:
    """Extract text from an uploaded raster artwork image using LiteParse OCR."""
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format is None:
                raise ValueError(f"Unable to read image: {filename}")

            with TemporaryDirectory() as temp_dir:
                image_path = Path(temp_dir) / f"artwork.{image.format.lower()}"
                image_path.write_bytes(data)
                raw_text = (
                    LiteParse(
                        ocr_backend="ocria-nano",
                        output_format="markdown",
                    )
                    .parse(image_path)
                    .text
                )
            text = _clean_ocr_text(raw_text)
    except UnidentifiedImageError as exc:
        raise ValueError(f"Unable to read image: {filename}") from exc
    except ParseError as exc:
        raise ValueError(f"Unable to OCR image {filename}: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"Unable to read image: {filename}") from exc

    return ArtworkData(
        filename=filename,
        page_count=1,
        extracted_text=text,
    )
