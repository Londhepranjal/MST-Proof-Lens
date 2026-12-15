"""Combine OpenAI Vision, ConvNeXt, and SegFormer scores into a unified prediction."""

from app.schemas import (
    CombinedScoreReport,
    ConvNeXtReport,
    ScoreComponent,
    SegFormerReport,
    VerdictType,
    VisionVerdict,
)

TRAINED_WEIGHTS = {
    "openai": 0.35,
    "convnext": 0.35,
    "segformer": 0.30,
}

ELA_FALLBACK_WEIGHTS = {
    "openai": 0.45,
    "convnext": 0.40,
    "segformer": 0.15,
}


def openai_verdict_to_ai_score(verdict: VisionVerdict) -> float:
    """Convert OpenAI verdict + confidence into an AI probability in [0.0, 1.0]."""
    conf = max(0.0, min(1.0, float(verdict.confidence)))
    if verdict.verdict in ("AI-Generated", "AI Modified"):
        return round(conf, 4)
    if verdict.verdict == "Likely Real":
        return round(1.0 - conf, 4)
    return 0.5


def segformer_report_to_ai_score(segformer: SegFormerReport) -> float:
    """Convert SegFormer max tamper score + edited area % into an AI-edit score [0.0, 1.0]."""
    max_score = float(segformer.max_tamper_score or 0.0)
    area_pct = float(segformer.edited_area_percent or 0.0)
    area_factor = min(1.0, area_pct / 20.0)
    score = (0.55 * max_score) + (0.45 * area_factor)
    return round(max(0.0, min(1.0, score)), 4)


def _has_partial_edit_signal(
    openai_verdict: VisionVerdict,
    segformer: SegFormerReport | None,
    seg_score: float | None,
    convnext_score: float | None,
    is_ela_fallback: bool,
) -> bool:
    """Distinguish localized AI modification from full-frame generation when AI wins."""
    if openai_verdict.verdict == "AI Modified":
        return True
    if (
        not is_ela_fallback
        and segformer is not None
        and segformer.status == "completed"
        and segformer.edited_area_percent is not None
        and seg_score is not None
    ):
        area = float(segformer.edited_area_percent)
        local_stronger = convnext_score is None or seg_score > convnext_score
        return (0.0 < area < 60.0) and local_stronger
    return False


def combine_model_scores(
    openai_verdict: VisionVerdict,
    convnext: ConvNeXtReport | None,
    segformer: SegFormerReport | None,
) -> tuple[VerdictType, bool, float, CombinedScoreReport]:
    """Analyze OpenAI, ConvNeXt, and SegFormer AI scores together to decide AI vs Real."""
    is_ela_fallback = bool(segformer and segformer.model_id == "builtin/ela-noise-fallback")
    weights = ELA_FALLBACK_WEIGHTS if is_ela_fallback else TRAINED_WEIGHTS

    openai_score = openai_verdict_to_ai_score(openai_verdict)
    raw_entries: list[tuple[str, str, float | None, float]] = [
        ("OpenAI Vision", "completed", openai_score, weights["openai"]),
    ]

    convnext_score: float | None = None
    if convnext and convnext.status == "completed" and convnext.ai_probability is not None:
        convnext_score = round(float(convnext.ai_probability), 4)
        raw_entries.append(("ConvNeXt", "completed", convnext_score, weights["convnext"]))
    else:
        raw_entries.append(
            ("ConvNeXt", convnext.status if convnext else "unavailable", None, 0.0)
        )

    seg_score: float | None = None
    if segformer and segformer.status == "completed" and segformer.max_tamper_score is not None:
        seg_score = segformer_report_to_ai_score(segformer)
        raw_entries.append(("SegFormer", "completed", seg_score, weights["segformer"]))
    else:
        raw_entries.append(
            ("SegFormer", segformer.status if segformer else "unavailable", None, 0.0)
        )

    total_active_weight = sum(
        weight
        for _, status, score, weight in raw_entries
        if status == "completed" and score is not None
    )
    if total_active_weight <= 0.0:
        total_active_weight = 1.0

    components: list[ScoreComponent] = []
    models_used: list[str] = []
    combined_ai = 0.0

    for name, status, score, raw_weight in raw_entries:
        norm_weight = (
            round(raw_weight / total_active_weight, 4)
            if (status == "completed" and score is not None)
            else 0.0
        )
        if status == "completed" and score is not None:
            combined_ai += score * norm_weight
            models_used.append(name)
        components.append(
            ScoreComponent(
                name=name,
                status=status,
                ai_probability=score,
                weight=norm_weight,
            )
        )

    combined_ai = round(max(0.0, min(1.0, combined_ai)), 4)
    combined_real = round(1.0 - combined_ai, 4)

    if combined_ai >= combined_real:
        is_ai = True
        confidence = combined_ai
        final_verdict: VerdictType = (
            "AI Modified"
            if _has_partial_edit_signal(
                openai_verdict,
                segformer,
                seg_score,
                convnext_score,
                is_ela_fallback,
            )
            else "AI-Generated"
        )
    else:
        is_ai = False
        confidence = combined_real
        final_verdict = "Likely Real"

    report = CombinedScoreReport(
        combined_ai_probability=combined_ai,
        combined_real_probability=combined_real,
        models_used=models_used,
        components=components,
    )
    return final_verdict, is_ai, confidence, report
