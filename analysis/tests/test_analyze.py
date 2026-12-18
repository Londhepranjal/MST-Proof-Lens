"""Unit and endpoint tests for OpenAI, ConvNeXt, SegFormer, and score fusion."""

from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from app.blockchain_service import encode_onchain_codes, hash_image, mint_or_get_proof
from app.config import Settings, is_openai_configured, is_valid_private_key
from app.convnext_detector import _extract_ai_real_probs, build_inference_views
from app.main import app
from app.metadata_checker import InvalidImageError, inspect_image
from app.schemas import (
    CombinedScoreReport,
    ConvNeXtReport,
    ScoreComponent,
    SegFormerReport,
    VisionVerdict,
)
from app.score_combiner import combine_model_scores
from pathlib import Path
from app.segformer_detector import analyze_with_segformer, build_mask_overlay_data_url
from train_convnext import LABEL2ID, collect_labeled_samples, stratified_split
from train_segformer import collect_segmentation_samples, compute_pair_edit_mask

client = TestClient(app)


def _create_png_bytes(text_meta: dict[str, str] | None = None) -> bytes:
    """Generate a tiny in-memory PNG image for testing."""
    buf = BytesIO()
    img = Image.new("RGB", (64, 64), color=(120, 180, 220))
    pnginfo = PngImagePlugin.PngInfo()
    if text_meta:
        for key, value in text_meta.items():
            pnginfo.add_text(key, value)
    img.save(buf, format="PNG", pnginfo=pnginfo)
    return buf.getvalue()


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["provider"] == "openai"
    assert "convnext" in payload
    assert "segformer" in payload


def test_is_openai_configured_rejects_placeholders() -> None:
    placeholder = Settings(
        openai_api_key="sk-your-openai-api-key-here",
        openai_model="gpt-4o",
        max_file_size_bytes=10 * 1024 * 1024,
        allowed_origins=["http://localhost:3000"],
    )
    assert is_openai_configured(placeholder) is False

    valid = Settings(
        openai_api_key="sk-proj-test-key",
        openai_model="gpt-4o",
        max_file_size_bytes=10 * 1024 * 1024,
        allowed_origins=["http://localhost:3000"],
    )
    assert is_openai_configured(valid) is True


def test_convnext_label_mapping() -> None:
    ai_prob, real_prob, label = _extract_ai_real_probs(
        [0.12, 0.88],
        {0: "real_photo", 1: "ai_generated"},
    )
    assert ai_prob == 0.88
    assert real_prob == 0.12
    assert label == "ai_generated"


def test_convnext_build_inference_views_multi_crop() -> None:
    small_img = Image.new("RGB", (224, 224))
    assert len(build_inference_views(small_img, min_crop_dim=224)) == 1

    large_img = Image.new("RGB", (800, 600))
    views = build_inference_views(large_img, min_crop_dim=224)
    assert len(views) == 6
    assert views[0].size == (800, 600)
    assert all(v.size == (300, 300) for v in views[1:])


def test_segformer_uses_ela_fallback_when_model_empty() -> None:
    settings = Settings(
        openai_api_key="sk-test",
        openai_model="gpt-4o",
        max_file_size_bytes=10 * 1024 * 1024,
        allowed_origins=["http://localhost:3000"],
        enable_segformer=True,
        segformer_model="",
    )
    report = analyze_with_segformer(_create_png_bytes(), settings)
    assert report.status == "completed"
    assert report.model_id == "builtin/ela-noise-fallback"
    assert report.edited_area_percent is not None
    assert report.max_tamper_score is not None


def test_segformer_mask_overlay_generation() -> None:
    import numpy as np

    prob_map = np.zeros((16, 16), dtype=np.float32)
    prob_map[4:12, 4:12] = 0.9
    overlay_url, edited_pct, max_score = build_mask_overlay_data_url(
        prob_map,
        target_size=(64, 64),
        threshold=0.5,
    )
    assert overlay_url is not None
    assert overlay_url.startswith("data:image/png;base64,")
    assert edited_pct > 15.0
    assert max_score >= 0.89


def test_combine_model_scores_three_models_ai_verdict() -> None:
    openai_v = VisionVerdict(
        verdict="Likely Real",
        is_ai=False,
        confidence=0.65,  # -> 0.35 AI probability
        summary="Looks mostly clean visually.",
        visual_clues=[],
    )
    convnext_r = ConvNeXtReport(
        status="completed",
        model_id="mmanikanta/ConvNeXT_AI_image_detector",
        ai_probability=0.92,
        real_probability=0.08,
        predicted_label="FAKE",
    )
    segformer_r = SegFormerReport(
        status="completed",
        model_id="models/segformer-tampering",
        edited_area_percent=10.0,
        max_tamper_score=0.65,  # -> 0.55*0.65 + 0.45*(10/20) = 0.5825 (< 0.80)
        tamper_mask_data_url="data:image/png;base64,AAAA",
    )

    verdict, is_ai, confidence, report = combine_model_scores(openai_v, convnext_r, segformer_r)
    assert verdict == "AI-Generated"
    assert is_ai is True
    assert confidence >= 0.61
    assert report.models_used == ["OpenAI Vision", "ConvNeXt", "SegFormer"]
    assert round(sum(c.weight for c in report.components), 4) == 1.0


def test_combine_model_scores_two_models_when_segformer_not_configured() -> None:
    openai_v = VisionVerdict(
        verdict="Likely Real",
        is_ai=False,
        confidence=0.85,  # -> 0.15 AI probability
        summary="Natural sensor grain and authentic lighting.",
        visual_clues=["Consistent shadows"],
    )
    convnext_r = ConvNeXtReport(
        status="completed",
        model_id="mmanikanta/ConvNeXT_AI_image_detector",
        ai_probability=0.10,
        real_probability=0.90,
        predicted_label="REAL",
    )
    segformer_r = SegFormerReport(status="not_configured")

    verdict, is_ai, confidence, report = combine_model_scores(openai_v, convnext_r, segformer_r)
    assert verdict == "Likely Real"
    assert is_ai is False
    assert confidence > 0.85
    assert report.models_used == ["OpenAI Vision", "ConvNeXt"]
    assert round(sum(c.weight for c in report.components), 4) == 1.0


def test_combine_model_scores_uses_all_three_without_single_model_override() -> None:
    openai_v = VisionVerdict(
        verdict="Likely Real",
        is_ai=False,
        confidence=0.91,  # -> 0.09 AI
        summary="Consistent daylight and natural textures.",
        visual_clues=[],
    )
    convnext_r = ConvNeXtReport(
        status="completed",
        model_id="mmanikanta/ConvNeXT_AI_image_detector",
        ai_probability=0.31,
        real_probability=0.69,
        predicted_label="REAL",
    )
    segformer_high = SegFormerReport(
        status="completed",
        model_id="builtin/ela-noise-fallback",
        edited_area_percent=12.0,
        max_tamper_score=0.98,  # -> 0.809 AI
        tamper_mask_data_url="data:image/png;base64,AAAA",
    )
    verdict, is_ai, conf, report = combine_model_scores(openai_v, convnext_r, segformer_high)
    # 0.45*0.09 + 0.40*0.31 + 0.15*0.809 = 0.2859 AI (< 0.50) -> Likely Real
    assert report.combined_ai_probability < 0.50
    assert verdict == "Likely Real"
    assert is_ai is False
    assert conf == report.combined_real_probability


def test_combine_model_scores_three_model_consensus_detects_ai() -> None:
    openai_v = VisionVerdict(
        verdict="Uncertain",
        is_ai=False,
        confidence=0.50,  # -> 0.50 AI
        summary="Subtle texture inconsistencies.",
        visual_clues=[],
    )
    convnext_r = ConvNeXtReport(
        status="completed",
        model_id="models/convnext-custom",
        ai_probability=0.55,
        real_probability=0.45,
        predicted_label="FAKE",
    )
    segformer_r = SegFormerReport(
        status="completed",
        model_id="models/segformer-tampering",
        edited_area_percent=13.41,
        max_tamper_score=0.69,
    )
    verdict, is_ai, confidence, report = combine_model_scores(
        openai_v, convnext_r, segformer_r
    )
    assert report.combined_ai_probability >= 0.50
    assert verdict == "AI Modified"
    assert is_ai is True
    assert confidence == report.combined_ai_probability


def test_metadata_checker_detects_ai_png_marker() -> None:
    raw = _create_png_bytes({"Software": "ComfyUI workflow"})
    report = inspect_image(raw)
    assert report.format == "PNG"
    assert report.width == 64
    assert report.height == 64
    assert "comfyui" in report.ai_metadata_markers


def test_metadata_checker_rejects_invalid_bytes() -> None:
    try:
        inspect_image(b"not-an-image")
        assert False, "Expected InvalidImageError"
    except InvalidImageError:
        pass


def test_analyze_endpoint_returns_combined_score_breakdown() -> None:
    raw = _create_png_bytes()
    mock_verdict = VisionVerdict(
        verdict="AI-Generated",
        is_ai=True,
        confidence=0.80,
        summary="Uniform synthetic texture across background regions.",
        visual_clues=["Over-smoothed gradients", "No optical grain"],
    )
    mock_convnext = ConvNeXtReport(
        status="completed",
        model_id="mmanikanta/ConvNeXT_AI_image_detector",
        ai_probability=0.90,
        real_probability=0.10,
        predicted_label="FAKE",
    )
    mock_segformer = SegFormerReport(
        status="completed",
        model_id="models/segformer-tampering",
        edited_area_percent=12.5,
        max_tamper_score=0.70,  # -> 0.64 (< 0.80)
        tamper_mask_data_url="data:image/png;base64,AAAA",
    )

    with (
        patch("app.main.analyze_with_convnext", return_value=mock_convnext),
        patch("app.main.analyze_with_segformer", return_value=mock_segformer),
        patch("app.main.analyze_image_with_openai", return_value=mock_verdict),
    ):
        response = client.post(
            "/api/analyze",
            files={"file": ("sample.png", raw, "image/png")},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "sample.png"
    assert data["verdict"] == "AI-Generated"
    assert data["is_ai"] is True
    assert data["score_breakdown"]["combined_ai_probability"] > 0.78
    assert data["score_breakdown"]["models_used"] == [
        "OpenAI Vision",
        "ConvNeXt",
        "SegFormer",
    ]
    assert data["convnext"]["ai_probability"] == 0.90
    assert data["segformer"]["edited_area_percent"] == 12.5


def test_analyze_endpoint_rejects_invalid_file() -> None:
    response = client.post(
        "/api/analyze",
        files={"file": ("broken.png", b"invalid-bytes", "image/png")},
    )
    assert response.status_code == 400


def test_train_convnext_collect_and_stratified_split(tmp_path: Path) -> None:
    ai_dir = tmp_path / "ai"
    real_dir = tmp_path / "real"
    ai_dir.mkdir()
    real_dir.mkdir()

    raw = _create_png_bytes()
    for i in range(5):
        (ai_dir / f"ai_{i}.png").write_bytes(raw)
        (real_dir / f"real_{i}.png").write_bytes(raw)

    samples = collect_labeled_samples(tmp_path)
    assert len(samples) == 10
    assert sum(1 for _, y in samples if y == LABEL2ID["FAKE"]) == 5
    assert sum(1 for _, y in samples if y == LABEL2ID["REAL"]) == 5

    train_items, val_items = stratified_split(samples, val_ratio=0.2, seed=42)
    assert len(train_items) == 8
    assert len(val_items) == 2
    assert sum(1 for _, y in val_items if y == LABEL2ID["FAKE"]) == 1
    assert sum(1 for _, y in val_items if y == LABEL2ID["REAL"]) == 1


def test_train_segformer_pair_mask_and_collection(tmp_path: Path) -> None:
    real_img = Image.new("RGB", (64, 64), color=(100, 100, 100))
    ai_img = real_img.copy()
    for x in range(16, 32):
        for y in range(16, 32):
            ai_img.putpixel((x, y), (240, 20, 20))

    mask = compute_pair_edit_mask(real_img, ai_img)
    assert mask is not None
    assert mask[24, 24] == 1
    assert mask[0, 0] == 0

    (tmp_path / "real").mkdir()
    (tmp_path / "ai").mkdir()
    real_img.save(tmp_path / "real" / "real_sample_01.png")
    ai_img.save(tmp_path / "ai" / "ai_sample_01.png")
    collected = collect_segmentation_samples(tmp_path)
    assert len(collected) == 2
    assert collected[1][2] == tmp_path / "real" / "real_sample_01.png"


def test_combine_model_scores_openai_ai_modified_uses_confidence() -> None:
    openai_v = VisionVerdict(
        verdict="AI Modified",
        is_ai=True,
        confidence=0.80,
        summary="Roof rafters edited via AI inpainting.",
        visual_clues=["Localized roof modification"],
    )
    convnext_r = ConvNeXtReport(
        status="completed",
        model_id="models/convnext-custom",
        ai_probability=0.55,
        real_probability=0.45,
        predicted_label="FAKE",
    )
    segformer_r = SegFormerReport(
        status="completed",
        model_id="models/segformer-tampering",
        edited_area_percent=0.0,
        max_tamper_score=0.60,
    )
    verdict, is_ai, confidence, breakdown = combine_model_scores(
        openai_v, convnext_r, segformer_r
    )
    # 0.35*0.80 + 0.35*0.55 + 0.30*(0.55*0.60) = 0.28 + 0.1925 + 0.099 = 0.5715 -> AI Modified
    assert breakdown.combined_ai_probability == 0.5715
    assert verdict == "AI Modified"
    assert is_ai is True
    assert confidence == 0.5715


def test_combine_model_scores_favors_real_when_combined_below_half() -> None:
    openai_v = VisionVerdict(
        verdict="Likely Real",
        is_ai=False,
        confidence=0.78,  # -> 0.22 AI
        summary="Plausible roof damage and consistent daylight.",
        visual_clues=[],
    )
    convnext_r = ConvNeXtReport(
        status="completed",
        model_id="models/convnext-custom",
        ai_probability=0.54,
        real_probability=0.46,
        predicted_label="FAKE",
    )
    segformer_r = SegFormerReport(
        status="completed",
        model_id="models/segformer-tampering",
        edited_area_percent=0.0,
        max_tamper_score=0.69,  # -> 0.3795 AI
    )
    verdict, is_ai, confidence, breakdown = combine_model_scores(
        openai_v, convnext_r, segformer_r
    )
    assert breakdown.combined_ai_probability < 0.50
    assert verdict == "Likely Real"
    assert is_ai is False
    assert confidence == breakdown.combined_real_probability


def test_blockchain_encode_onchain_codes() -> None:
    breakdown = CombinedScoreReport(
        combined_ai_probability=0.52,  # 52% -> band 2 (40-60%)
        combined_real_probability=0.48,
        models_used=["OpenAI Vision", "ConvNeXt", "SegFormer"],
        components=[
            ScoreComponent(name="OpenAI Vision", status="completed", ai_probability=0.20, weight=0.35),
            ScoreComponent(name="ConvNeXt", status="completed", ai_probability=0.50, weight=0.35),
            ScoreComponent(name="SegFormer", status="completed", ai_probability=0.80, weight=0.30),
        ],
    )
    codes = encode_onchain_codes(is_ai=True, breakdown=breakdown)
    assert codes["verdict_code"] == 1
    assert codes["score_band_code"] == 2
    assert codes["openai_level_code"] == 0
    assert codes["convnext_level_code"] == 1
    assert codes["segformer_level_code"] == 2


def test_blockchain_mint_or_get_proof_non_approved_and_unconfigured() -> None:
    raw = _create_png_bytes()
    breakdown = CombinedScoreReport(
        combined_ai_probability=0.15,
        combined_real_probability=0.85,
        models_used=["OpenAI Vision"],
        components=[
            ScoreComponent(name="OpenAI Vision", status="completed", ai_probability=0.15, weight=1.0),
        ],
    )
    settings = Settings(
        openai_api_key="sk-test",
        openai_model="gpt-4o",
        max_file_size_bytes=10 * 1024 * 1024,
        allowed_origins=["http://localhost:3000"],
    )
    report = mint_or_get_proof(raw, is_ai=False, breakdown=breakdown, settings=settings)
    assert report.image_hash == hash_image(raw)
    assert report.image_hash.startswith("0x") and len(report.image_hash) == 66
    assert report.approved is False
    assert report.status == "not_configured"
    assert report.verdict_code == 0
    assert report.score_band_code == 0


def test_analyze_endpoint_returns_blockchain_field() -> None:
    raw = _create_png_bytes()
    mock_verdict = VisionVerdict(
        verdict="Likely Real",
        is_ai=False,
        confidence=0.85,
        summary="Real camera capture.",
        visual_clues=["Natural noise"],
    )
    mock_convnext = ConvNeXtReport(
        status="completed",
        model_id="models/convnext-custom",
        ai_probability=0.20,
        real_probability=0.80,
        predicted_label="REAL",
    )
    with (
        patch("app.main.analyze_with_convnext", return_value=mock_convnext),
        patch("app.main.analyze_with_segformer", return_value=SegFormerReport(status="not_configured")),
        patch("app.main.analyze_image_with_openai", return_value=mock_verdict),
    ):
        response = client.post(
            "/api/analyze",
            files={"file": ("sample.png", raw, "image/png")},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["blockchain"] is not None
    assert data["blockchain"]["image_hash"] == hash_image(raw)
    assert data["blockchain"]["approved"] is False


def test_is_valid_private_key_rejects_placeholders() -> None:
    assert is_valid_private_key("") is False
    assert is_valid_private_key("pk -x") is False
    assert is_valid_private_key("0x" + "ab" * 32) is True
    assert is_valid_private_key("cd" * 32) is True
