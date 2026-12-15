"""SegFormer pixel-level AI-edited region segmentation detector with ELA fallback."""

import base64
from functools import lru_cache
from io import BytesIO
from PIL import Image, ImageChops, ImageFilter

from app.config import BASE_DIR, Settings
from app.convnext_detector import is_ml_runtime_available
from app.schemas import SegFormerReport


def _resolve_model_source(model_id_or_path: str) -> str:
    """Resolve relative model paths against the analysis root directory."""
    candidate = BASE_DIR / model_id_or_path
    return str(candidate) if candidate.exists() else model_id_or_path


def build_mask_overlay_data_url(
    prob_map,
    target_size: tuple[int, int],
    threshold: float,
) -> tuple[str | None, float, float]:
    """Convert a 2D probability map [0..1] into a transparent crimson overlay PNG data URL."""
    import numpy as np

    width, height = target_size
    prob_img = Image.fromarray(np.clip(prob_map * 255.0, 0, 255).astype("uint8"), mode="L")
    resized = prob_img.resize((width, height), resample=Image.Resampling.BILINEAR)
    resized_probs = np.asarray(resized, dtype=np.float32) / 255.0

    edited_mask = resized_probs >= threshold
    edited_percent = round(float(edited_mask.mean() * 100.0), 2)
    max_score = round(float(resized_probs.max()), 4)

    if not edited_mask.any():
        return None, edited_percent, max_score

    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    rgba[edited_mask, 0] = 220
    rgba[edited_mask, 1] = 38
    rgba[edited_mask, 2] = 38
    alpha = np.clip((resized_probs[edited_mask] * 175.0), 80, 185).astype(np.uint8)
    rgba[edited_mask, 3] = alpha

    out_buf = BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(out_buf, format="PNG")
    encoded = base64.b64encode(out_buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{encoded}", edited_percent, max_score


def _analyze_with_ela_fallback(image_bytes: bytes, threshold: float) -> SegFormerReport:
    """Compute a deterministic Error Level Analysis + high-frequency residual heatmap."""
    import numpy as np

    with Image.open(BytesIO(image_bytes)) as img:
        rgb_img = img.convert("RGB")
        orig_size = rgb_img.size

    recomp_buf = BytesIO()
    rgb_img.save(recomp_buf, format="JPEG", quality=90)
    recomp_buf.seek(0)
    with Image.open(recomp_buf) as recomp_img:
        ela_img = ImageChops.difference(rgb_img, recomp_img.convert("RGB"))

    ela_arr = np.asarray(ela_img.filter(ImageFilter.BoxBlur(6)), dtype=np.float32).mean(axis=2) / 255.0

    gray = rgb_img.convert("L")
    blurred = gray.filter(ImageFilter.GaussianBlur(radius=2))
    hf_arr = np.abs(np.asarray(gray, dtype=np.float32) - np.asarray(blurred, dtype=np.float32)) / 255.0
    hf_smooth = np.asarray(
        Image.fromarray(np.clip(hf_arr * 255.0, 0, 255).astype("uint8"), mode="L").filter(
            ImageFilter.BoxBlur(6)
        ),
        dtype=np.float32,
    ) / 255.0

    combined = (0.65 * ela_arr) + (0.35 * hf_smooth)
    median_val = float(np.median(combined))
    mad = float(np.median(np.abs(combined - median_val))) + 1e-4

    # Robust z-score maps anomalous localized compression/noise residuals to [0..1].
    z_score = (combined - median_val) / (1.4826 * mad)
    prob_map = 1.0 / (1.0 + np.exp(-1.1 * (z_score - 2.6)))

    overlay_url, edited_pct, max_score = build_mask_overlay_data_url(
        prob_map,
        target_size=orig_size,
        threshold=threshold,
    )
    return SegFormerReport(
        status="completed",
        model_id="builtin/ela-noise-fallback",
        edited_area_percent=edited_pct,
        max_tamper_score=max_score,
        tamper_mask_data_url=overlay_url,
        message=(
            "Using built-in ELA + noise-residual fallback (set SEGFORMER_MODEL "
            "in analysis/.env to use fine-tuned SegFormer weights)."
        ),
    )


@lru_cache(maxsize=2)
def _load_segformer(model_source: str):
    """Load and cache SegFormer processor + semantic segmentation model."""
    import torch
    from transformers import AutoImageProcessor, SegformerForSemanticSegmentation

    processor = AutoImageProcessor.from_pretrained(model_source)
    model = SegformerForSemanticSegmentation.from_pretrained(model_source)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    model.eval()
    return processor, model, device


def analyze_with_segformer(image_bytes: bytes, settings: Settings) -> SegFormerReport:
    """Run SegFormer tampering segmentation (or ELA fallback when SEGFORMER_MODEL is unset)."""
    if not settings.enable_segformer:
        return SegFormerReport(
            status="disabled",
            model_id=settings.segformer_model or None,
            message="SegFormer is disabled in configuration.",
        )

    if not settings.segformer_model:
        try:
            return _analyze_with_ela_fallback(image_bytes, settings.segformer_threshold)
        except Exception as exc:
            return SegFormerReport(
                status="error",
                model_id="builtin/ela-noise-fallback",
                message=f"Edit localization fallback failed: {exc}",
            )

    if not is_ml_runtime_available():
        return SegFormerReport(
            status="unavailable",
            model_id=settings.segformer_model,
            message="Install torch and transformers to run SegFormer locally.",
        )

    model_source = _resolve_model_source(settings.segformer_model)
    try:
        import torch

        processor, model, device = _load_segformer(model_source)
        with Image.open(BytesIO(image_bytes)) as img:
            rgb_img = img.convert("RGB")
            orig_size = rgb_img.size

        inputs = processor(images=rgb_img, return_tensors="pt")
        inputs = {k: v.to(device) for k, v in inputs.items()}

        with torch.no_grad():
            logits = model(**inputs).logits[0]  # shape: [C, H', W']
            if logits.shape[0] == 1:
                prob_tensor = torch.sigmoid(logits[0])
            else:
                prob_tensor = torch.softmax(logits, dim=0)[1]
            prob_map = prob_tensor.detach().cpu().numpy()

        overlay_url, edited_pct, max_score = build_mask_overlay_data_url(
            prob_map,
            target_size=orig_size,
            threshold=settings.segformer_threshold,
        )
        return SegFormerReport(
            status="completed",
            model_id=settings.segformer_model,
            edited_area_percent=edited_pct,
            max_tamper_score=max_score,
            tamper_mask_data_url=overlay_url,
        )
    except Exception as exc:
        return SegFormerReport(
            status="error",
            model_id=settings.segformer_model,
            message=f"SegFormer inference failed: {exc}",
        )
