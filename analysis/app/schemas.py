"""Pydantic schemas for OpenAI output, forensic models, and API responses."""

from typing import Literal
from pydantic import BaseModel, Field

VerdictType = Literal["AI-Generated", "AI Modified", "Likely Real", "Uncertain"]
LocalModelStatus = Literal["completed", "disabled", "not_configured", "unavailable", "error"]
BlockchainStatus = Literal["minted", "already_minted", "not_approved", "not_configured", "error"]


class VisionVerdict(BaseModel):
    """Structured output returned by the OpenAI vision model."""

    verdict: VerdictType = Field(
        description="Overall classification: AI-Generated, Likely Real, or Uncertain."
    )
    is_ai: bool = Field(
        description="True if the image is judged to be AI-generated."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0.0 and 1.0.",
    )
    summary: str = Field(
        description="Concise 1-2 sentence explanation of the judgment."
    )
    visual_clues: list[str] = Field(
        default_factory=list,
        description="Specific visual artifacts or photographic cues observed.",
    )


OpenAIVisionVerdict = VisionVerdict


class MetadataReport(BaseModel):
    """Technical and metadata signals extracted from the image file."""

    format: str
    mime_type: str
    width: int
    height: int
    file_size_bytes: int
    has_exif: bool
    camera_make: str | None = None
    camera_model: str | None = None
    software: str | None = None
    ai_metadata_markers: list[str] = Field(default_factory=list)


class ConvNeXtReport(BaseModel):
    """Whole-image AI-vs-Real classification result from ConvNeXt."""

    status: LocalModelStatus
    model_id: str | None = None
    ai_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    real_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    predicted_label: str | None = None
    message: str | None = None


class SegFormerReport(BaseModel):
    """Pixel-level AI-edited region segmentation result from SegFormer."""

    status: LocalModelStatus
    model_id: str | None = None
    edited_area_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    max_tamper_score: float | None = Field(default=None, ge=0.0, le=1.0)
    tamper_mask_data_url: str | None = None
    message: str | None = None


class ScoreComponent(BaseModel):
    """Individual model contribution to the final combined verdict."""

    name: str
    status: str
    ai_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    weight: float = Field(ge=0.0, le=1.0)


class CombinedScoreReport(BaseModel):
    """Weighted fusion summary across OpenAI, ConvNeXt, and SegFormer."""

    combined_ai_probability: float = Field(ge=0.0, le=1.0)
    combined_real_probability: float = Field(ge=0.0, le=1.0)
    models_used: list[str]
    components: list[ScoreComponent]


class BlockchainProofReport(BaseModel):
    """On-chain ProofLensNFT record or minting status for the analyzed image."""

    status: BlockchainStatus
    image_hash: str
    approved: bool
    token_id: str | None = None
    contract_address: str | None = None
    verdict_code: int | None = Field(default=None, ge=0, le=1)
    verdict_label: str | None = None
    score_band_code: int | None = Field(default=None, ge=0, le=4)
    score_band_label: str | None = None
    openai_level_code: int | None = Field(default=None, ge=0, le=2)
    convnext_level_code: int | None = Field(default=None, ge=0, le=2)
    segformer_level_code: int | None = Field(default=None, ge=0, le=2)
    tx_hash: str | None = None
    tx_url: str | None = None
    verify_url: str | None = None
    image_url: str | None = None
    message: str | None = None


class AnalysisResponse(BaseModel):
    """Full response returned to the Next.js frontend."""

    filename: str
    verdict: VerdictType
    is_ai: bool
    confidence: float
    summary: str
    visual_clues: list[str]
    metadata: MetadataReport
    convnext: ConvNeXtReport | None = None
    segformer: SegFormerReport | None = None
    score_breakdown: CombinedScoreReport | None = None
    blockchain: BlockchainProofReport | None = None
    model_used: str
