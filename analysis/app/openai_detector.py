"""OpenAI Vision API integration for AI-generated image detection."""

import base64
from openai import APIError, AuthenticationError, OpenAI, RateLimitError

from app.config import Settings, is_openai_configured
from app.prompts import AnalysisServiceError, SYSTEM_PROMPT, build_user_prompt
from app.schemas import ConvNeXtReport, MetadataReport, SegFormerReport, VisionVerdict


def analyze_image_with_openai(
    image_bytes: bytes,
    metadata: MetadataReport,
    settings: Settings,
    convnext: ConvNeXtReport | None = None,
    segformer: SegFormerReport | None = None,
) -> VisionVerdict:
    """Send the image to OpenAI Responses API and return a structured verdict."""
    if not is_openai_configured(settings):
        raise AnalysisServiceError(
            "OPENAI_API_KEY is not configured in analysis/.env.",
            status_code=503,
        )

    b64_image = base64.b64encode(image_bytes).decode("utf-8")
    data_url = f"data:{metadata.mime_type};base64,{b64_image}"

    client = OpenAI(api_key=settings.openai_api_key)
    try:
        response = client.responses.parse(
            model=settings.openai_model,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": build_user_prompt(
                                metadata,
                                convnext=convnext,
                                segformer=segformer,
                            ),
                        },
                        {
                            "type": "input_image",
                            "image_url": data_url,
                            "detail": "high",
                        },
                    ],
                },
            ],
            text_format=VisionVerdict,
        )
    except AuthenticationError as exc:
        raise AnalysisServiceError(
            "OpenAI API authentication failed. Check OPENAI_API_KEY in analysis/.env.",
            status_code=502,
        ) from exc
    except RateLimitError as exc:
        raise AnalysisServiceError(
            "OpenAI API rate limit or quota exceeded. Please try again later.",
            status_code=429,
        ) from exc
    except APIError as exc:
        raise AnalysisServiceError(
            f"OpenAI API error: {exc.message}",
            status_code=502,
        ) from exc

    parsed = response.output_parsed
    if parsed is None:
        raise AnalysisServiceError(
            "OpenAI did not return a structured analysis result.",
            status_code=502,
        )
    return parsed
