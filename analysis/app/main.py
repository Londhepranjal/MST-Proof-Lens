"""FastAPI entry point for the AI Image Detector analysis service."""

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.blockchain_service import mint_or_get_proof
from app.config import (
    get_settings,
    is_blockchain_configured,
    is_blockchain_read_configured,
    is_openai_configured,
)
from app.convnext_detector import analyze_with_convnext, is_ml_runtime_available
from app.metadata_checker import InvalidImageError, inspect_image
from app.openai_detector import analyze_image_with_openai
from app.prompts import AnalysisServiceError
from app.schemas import AnalysisResponse
from app.score_combiner import combine_model_scores
from app.segformer_detector import analyze_with_segformer

settings = get_settings()

app = FastAPI(
    title="AI Image Detector Analysis API",
    description=(
        "Inspects image metadata, runs ConvNeXt classification and SegFormer "
        "tampering localization, calls OpenAI Vision API, and combines all scores."
    ),
    version="1.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=settings.allowed_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, object]:
    """Readiness check for OpenAI, ConvNeXt, and SegFormer models."""
    current = get_settings()
    configured = is_openai_configured(current)
    ml_ready = is_ml_runtime_available()
    return {
        "status": "ok",
        "provider": "openai",
        "model": current.openai_model,
        "api_configured": configured,
        "openai_configured": configured,
        "ml_runtime_available": ml_ready,
        "convnext": {
            "enabled": current.enable_convnext,
            "model": current.convnext_model,
            "ready": bool(current.enable_convnext and current.convnext_model and ml_ready),
        },
        "segformer": {
            "enabled": current.enable_segformer,
            "model": current.segformer_model or "builtin/ela-noise-fallback",
            "ready": bool(current.enable_segformer),
        },
        "blockchain": {
            "read_configured": is_blockchain_read_configured(current),
            "mint_configured": is_blockchain_configured(current),
            "chain_id": current.prooflens_chain_id,
            "contract": current.prooflens_contract or None,
        },
    }


@app.post("/api/analyze", response_model=AnalysisResponse)
async def analyze_image(file: UploadFile = File(...)) -> AnalysisResponse:
    """Validate an image, run ConvNeXt + SegFormer + OpenAI, and combine scores."""
    current = get_settings()
    image_bytes = await file.read()

    if len(image_bytes) > current.max_file_size_bytes:
        max_mb = current.max_file_size_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds maximum allowed size of {max_mb} MB.",
        )

    try:
        metadata = inspect_image(image_bytes)
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    convnext_report = analyze_with_convnext(image_bytes, current)
    segformer_report = analyze_with_segformer(image_bytes, current)

    try:
        openai_verdict = analyze_image_with_openai(
            image_bytes,
            metadata,
            current,
            convnext=convnext_report,
            segformer=segformer_report,
        )
    except AnalysisServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    final_verdict, final_is_ai, final_confidence, breakdown = combine_model_scores(
        openai_verdict,
        convnext_report,
        segformer_report,
    )
    blockchain_report = mint_or_get_proof(
        image_bytes=image_bytes,
        is_ai=final_is_ai,
        breakdown=breakdown,
        settings=current,
    )

    return AnalysisResponse(
        filename=file.filename or "uploaded-image",
        verdict=final_verdict,
        is_ai=final_is_ai,
        confidence=final_confidence,
        summary=openai_verdict.summary,
        visual_clues=openai_verdict.visual_clues,
        metadata=metadata,
        convnext=convnext_report,
        segformer=segformer_report,
        score_breakdown=breakdown,
        blockchain=blockchain_report,
        model_used=" + ".join(breakdown.models_used) if breakdown.models_used else current.openai_model,
    )
