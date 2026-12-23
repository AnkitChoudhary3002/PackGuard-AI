from __future__ import annotations

import base64
import json
import math
import mimetypes
import os
import time
from collections.abc import Sequence
from io import BytesIO
from typing import Any, TypeVar, cast
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

_API_URL = "https://openrouter.ai/api/v1"
_DEFAULT_MODEL = "openrouter/free"
_DEFAULT_EMBEDDING_MODEL = "openrouter/free"
_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_VISION_DIM = 768
_Model = TypeVar("_Model", bound=BaseModel)

load_dotenv()


class OpenRouterError(ValueError):
    """An OpenRouter request or response could not be used safely."""


def _http_error_detail(exc: HTTPError) -> str:
    try:
        payload: Any = json.loads(exc.read().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return ""
    if isinstance(payload, dict):
        error = cast(dict[str, Any], payload).get("error")
        if isinstance(error, dict):
            message = cast(dict[str, Any], error).get("message")
            if isinstance(message, str):
                return message.strip()[:200]
    return ""


def _shrink_for_vision(data: bytes, mime_type: str) -> tuple[bytes, str]:
    """Resize large images so local vision models stay fast and avoid timeouts."""
    try:
        with Image.open(BytesIO(data)) as image:
            if max(image.size) <= _MAX_VISION_DIM and len(data) <= 1_000_000:
                return data, mime_type
            image.thumbnail((_MAX_VISION_DIM, _MAX_VISION_DIM))
            buffer = BytesIO()
            image.convert("RGB").save(buffer, format="JPEG", quality=85)
            return buffer.getvalue(), "image/jpeg"
    except (UnidentifiedImageError, OSError):
        return data, mime_type


def _extract_json_object(content: str) -> str:
    """Strip markdown fences or surrounding prose free models often add."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else text


class VisualObservation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str = Field(min_length=1)
    description: str
    bbox: tuple[float, float, float, float] | None
    confidence: float = Field(ge=0, le=1)


class VisionAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    extracted_text: str
    symbols: list[VisualObservation]
    colours: list[VisualObservation]
    layout_observations: list[VisualObservation]
    requires_human_review: bool


class OpenRouterClient:
    """OpenRouter chat, vision, and text-embedding client."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        embedding_model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("OPENROUTER_BASE_URL", _API_URL)
        ).rstrip("/")
        self.api_key = (
            api_key if api_key is not None else os.getenv("OPENROUTER_API_KEY")
        )
        self.model = model or os.getenv("OPENROUTER_MODEL", _DEFAULT_MODEL)
        self.embedding_model = embedding_model or os.getenv(
            "OPENROUTER_EMBEDDING_MODEL", _DEFAULT_EMBEDDING_MODEL
        )

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self._post(
            "embeddings",
            {
                "model": self.embedding_model,
                "input": list(texts),
                "encoding_format": "float",
            },
        )
        raw_data = response.get("data")
        if not isinstance(raw_data, list):
            raise OpenRouterError("OpenRouter returned an incomplete embedding batch.")
        embedding_records = cast(list[Any], raw_data)
        if len(embedding_records) != len(texts):
            raise OpenRouterError("OpenRouter returned an incomplete embedding batch.")

        indexed_vectors: list[tuple[int, list[float]]] = []
        for raw_item in embedding_records:
            item = (
                cast(dict[str, Any], raw_item) if isinstance(raw_item, dict) else None
            )
            if item is None:
                raise OpenRouterError("OpenRouter returned an invalid embedding.")
            index = item.get("index")
            vector = item.get("embedding")
            if (
                not isinstance(index, int)
                or not isinstance(vector, list)
                or not all(
                    isinstance(value, (int, float)) and math.isfinite(float(value))
                    for value in cast(list[Any], vector)
                )
            ):
                raise OpenRouterError("OpenRouter returned an invalid embedding.")
            indexed_vectors.append(
                (index, [float(value) for value in cast(list[Any], vector)])
            )

        indexed_vectors.sort(key=lambda item: item[0])
        if [index for index, _ in indexed_vectors] != list(range(len(texts))):
            raise OpenRouterError("OpenRouter returned invalid embedding indexes.")
        dimensions = {len(vector) for _, vector in indexed_vectors}
        if len(dimensions) != 1 or not dimensions or next(iter(dimensions)) == 0:
            raise OpenRouterError("OpenRouter returned inconsistent embeddings.")
        return [vector for _, vector in indexed_vectors]

    def complete_json(
        self,
        *,
        messages: list[dict[str, Any]],
        schema_name: str,
        schema_model: type[_Model],
    ) -> _Model:
        response = self._post(
            "chat/completions",
            {
                "model": self.model,
                "temperature": 0,
                "reasoning_effort": "none",
                "messages": messages,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "strict": True,
                        "schema": schema_model.model_json_schema(),
                    },
                },
            },
        )
        try:
            choices = response["choices"]
            content = choices[0]["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("Response content is not text.")
            return schema_model.model_validate_json(_extract_json_object(content))
        except (
            IndexError,
            KeyError,
            TypeError,
            ValidationError,
        ) as exc:
            detail = str(exc).splitlines()[0][:200] if str(exc) else ""
            suffix = f": {detail}" if detail else ""
            raise OpenRouterError(
                f"OpenRouter returned invalid structured output{suffix}"
            ) from exc

    def analyze_image(self, data: bytes, filename: str) -> VisionAnalysis:
        if not data:
            raise OpenRouterError("Uploaded image is empty.")
        if len(data) > _MAX_IMAGE_BYTES:
            raise OpenRouterError("Uploaded image exceeds the 10 MB vision limit.")

        mime_type = mimetypes.guess_type(filename)[0]
        if mime_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise OpenRouterError(
                "Vision analysis supports PNG, JPEG, and WEBP images."
            )

        data, mime_type = _shrink_for_vision(data, mime_type)
        image_url = "data:{};base64,{}".format(
            mime_type, base64.b64encode(data).decode("ascii")
        )
        return self.complete_json(
            schema_name="packaging_artwork_analysis",
            schema_model=VisionAnalysis,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Inspect packaging artwork and report only directly "
                        "visible evidence. Preserve legible text exactly. Do not "
                        "infer compliance. Use normalized 0-1000 image "
                        "coordinates and request human review when unclear."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Extract visible packaging text and identify "
                                "symbols, colours (including any dietary colour "
                                "mark such as green dot/square for veg or "
                                "red/brown dot/square for non-veg), and layout "
                                "observations."
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                },
            ],
        )

    def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            raise OpenRouterError("OPENROUTER_API_KEY is not configured.")
        request = Request(
            f"{self.base_url}/{endpoint}",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "X-Title": "PackGuard AI",
            },
            method="POST",
        )
        for attempt in range(3):
            try:
                with urlopen(request, timeout=180) as response:  # noqa: S310
                    result: Any = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                if exc.code in {429, 502, 503, 504} and attempt < 2:
                    time.sleep(attempt + 1)
                    continue
                detail = _http_error_detail(exc)
                suffix = f": {detail}" if detail else ""
                raise OpenRouterError(
                    f"OpenRouter request failed (HTTP {exc.code}){suffix}"
                ) from exc
            except (OSError, URLError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise OpenRouterError(f"OpenRouter request failed: {exc}") from exc
        else:
            raise OpenRouterError("OpenRouter request failed.")
        if not isinstance(result, dict):
            raise OpenRouterError("OpenRouter returned an invalid response.")
        return cast(dict[str, Any], result)
