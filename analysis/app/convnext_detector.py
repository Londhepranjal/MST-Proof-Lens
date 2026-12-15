"""ConvNeXt whole-image and multi-crop AI-generated classification detector."""

from functools import lru_cache
import importlib.util
from io import BytesIO
from PIL import Image, ImageOps

from app.config import BASE_DIR, Settings
from app.schemas import ConvNeXtReport

AI_LABEL_TOKENS = ("ai", "fake", "generated", "synthetic", "diffusion", "midjourney", "sdxl")
REAL_LABEL_TOKENS = ("real", "human", "authentic", "natural", "photo", "camera")


def is_ml_runtime_available() -> bool:
    """Return True when torch and transformers are installed in the active environment."""
    return (
        importlib.util.find_spec("torch") is not None
        and importlib.util.find_spec("transformers") is not None
    )


def _resolve_model_source(model_id_or_path: str) -> str:
    """Resolve relative model paths against the analysis root directory."""
    candidate = BASE_DIR / model_id_or_path
    return str(candidate) if candidate.exists() else model_id_or_path


def _extract_ai_real_probs(
    probs: list[float],
    id2label: dict[int, str],
) -> tuple[float, float, str]:
    """Map class probabilities cleanly to (ai_probability, real_probability, predicted_label)."""
    if not probs:
        return 0.5, 0.5, "unknown"

    ai_idx: int | None = None
    real_idx: int | None = None

    for idx in range(len(probs)):
        raw_label = str(id2label.get(idx, f"label_{idx}")).lower()
        if ai_idx is None and any(token in raw_label for token in AI_LABEL_TOKENS):
            ai_idx = idx
        elif real_idx is None and any(token in raw_label for token in REAL_LABEL_TOKENS):
            real_idx = idx

    if ai_idx is None and len(probs) >= 2:
        ai_idx = 1 if real_idx == 0 else 0 if real_idx == 1 else 1
    if real_idx is None and len(probs) >= 2:
        real_idx = 0 if ai_idx == 1 else 1

    ai_prob = float(probs[ai_idx]) if ai_idx is not None else float(probs[0])
    real_prob = (
        float(probs[real_idx])
        if real_idx is not None
        else max(0.0, 1.0 - ai_prob)
    )
    top_idx = max(range(len(probs)), key=lambda i: probs[i])
    predicted_label = str(id2label.get(top_idx, f"class_{top_idx}"))
    return round(ai_prob, 4), round(real_prob, 4), predicted_label


def build_inference_views(rgb_img: Image.Image, min_crop_dim: int = 224) -> list[Image.Image]:
    """Return [full_image, center_crop, 4_corner_crops] for large images to preserve local edits."""
    w, h = rgb_img.size
    views = [rgb_img]
    if min(w, h) < int(min_crop_dim * 1.35):
        return views

    crop_size = max(min_crop_dim, min(w, h) // 2)
    cx = (w - crop_size) // 2
    cy = (h - crop_size) // 2
    boxes = [
        (cx, cy, cx + crop_size, cy + crop_size),
        (0, 0, crop_size, crop_size),
        (w - crop_size, 0, w, crop_size),
        (0, h - crop_size, crop_size, h),
        (w - crop_size, h - crop_size, w, h),
    ]
    for box in boxes:
        views.append(rgb_img.crop(box))
    return views


@lru_cache(maxsize=2)
def _load_convnext(model_source: str):
    """Load and cache ConvNeXt processor + classification model."""
    import torch
    from transformers import AutoImageProcessor, AutoModelForImageClassification

    processor = AutoImageProcessor.from_pretrained(model_source)
    model = AutoModelForImageClassification.from_pretrained(model_source)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    model.eval()
    return processor, model, device


def analyze_with_convnext(image_bytes: bytes, settings: Settings) -> ConvNeXtReport:
    """Run ConvNeXt full-frame + native-patch classification safely."""
    if not settings.enable_convnext:
        return ConvNeXtReport(
            status="disabled",
            model_id=settings.convnext_model or None,
            message="ConvNeXt is disabled in configuration.",
        )

    if not settings.convnext_model:
        return ConvNeXtReport(
            status="not_configured",
            message="Set CONVNEXT_MODEL in analysis/.env to enable ConvNeXt.",
        )

    if not is_ml_runtime_available():
        return ConvNeXtReport(
            status="unavailable",
            model_id=settings.convnext_model,
            message="Install torch and transformers to run ConvNeXt locally.",
        )

    model_source = _resolve_model_source(settings.convnext_model)
    try:
        import torch

        processor, model, device = _load_convnext(model_source)
        with Image.open(BytesIO(image_bytes)) as img:
            rgb_img = ImageOps.exif_transpose(img).convert("RGB")

        image_size = getattr(model.config, "image_size", 224) or 224
        views = build_inference_views(rgb_img, min_crop_dim=image_size)
        inputs = processor(images=views, return_tensors="pt")
        inputs = {k: v.to(device) for k, v in inputs.items()}

        with torch.no_grad():
            logits = model(**inputs).logits
            probs_batch = torch.softmax(logits, dim=-1).detach().cpu().tolist()

        raw_id2label = getattr(model.config, "id2label", {}) or {}
        id2label = {int(k): str(v) for k, v in raw_id2label.items()}

        per_view = [_extract_ai_real_probs(probs, id2label) for probs in probs_batch]
        full_ai = per_view[0][0]
        if len(per_view) == 1:
            ai_prob = full_ai
        else:
            patch_ais = [item[0] for item in per_view[1:]]
            mean_patch = sum(patch_ais) / len(patch_ais)
            max_patch = max(patch_ais)
            ai_prob = round((0.45 * full_ai) + (0.30 * mean_patch) + (0.25 * max_patch), 4)

        real_prob = round(max(0.0, 1.0 - ai_prob), 4)
        predicted_label = "FAKE" if ai_prob >= 0.5 else "REAL"

        return ConvNeXtReport(
            status="completed",
            model_id=settings.convnext_model,
            ai_probability=ai_prob,
            real_probability=real_prob,
            predicted_label=predicted_label,
        )
    except Exception as exc:
        return ConvNeXtReport(
            status="error",
            model_id=settings.convnext_model,
            message=f"ConvNeXt inference failed: {exc}",
        )
