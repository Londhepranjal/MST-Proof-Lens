import React from "react";
import type { ConvNeXtReport, SegFormerReport } from "@/types/analysis";

interface ForensicModelsPanelProps {
  convnext?: ConvNeXtReport | null;
  segformer?: SegFormerReport | null;
}

export function ForensicModelsPanel({
  convnext,
  segformer,
}: ForensicModelsPanelProps) {
  if (!convnext && !segformer) {
    return null;
  }

  const convPct =
    convnext?.ai_probability !== null && convnext?.ai_probability !== undefined
      ? Math.round(convnext.ai_probability * 100)
      : null;

  return (
    <section className="card">
      <div className="card-header">
        <h2>Local Forensic Models</h2>
        <span className="hint">ConvNeXt + SegFormer</span>
      </div>

      <div className="forensic-grid">
        {convnext && (
          <div className="forensic-block">
            <div className="forensic-top">
              <strong>ConvNeXt Classifier</strong>
              <span className="model-tag">{convnext.model_id || "Not set"}</span>
            </div>
            {convnext.status === "completed" && convPct !== null ? (
              <>
                <div className="forensic-score-row">
                  <span>AI Probability</span>
                  <strong>{convPct}%</strong>
                </div>
                <div className="confidence-track">
                  <div
                    className={`confidence-fill ${
                      convPct >= 50 ? "badge-ai" : "badge-real"
                    }`}
                    style={{ width: `${convPct}%` }}
                  />
                </div>
                <span className="muted">
                  Predicted label: {convnext.predicted_label || "N/A"}
                </span>
              </>
            ) : (
              <p className="muted forensic-msg">
                {convnext.message || `Status: ${convnext.status}`}
              </p>
            )}
          </div>
        )}

        {segformer && (
          <div className="forensic-block">
            <div className="forensic-top">
              <strong>SegFormer Edit Localizer</strong>
              <span className="model-tag">{segformer.model_id || "Not set"}</span>
            </div>
            {segformer.status === "completed" ? (
              <>
                <div className="forensic-seg-stats">
                  <div>
                    <span className="muted">Edited Region Area</span>
                    <div>
                      <strong>{segformer.edited_area_percent?.toFixed(2) ?? "0.00"}%</strong>
                    </div>
                  </div>
                  <div>
                    <span className="muted">Max Tamper Score</span>
                    <div>
                      <strong>
                        {segformer.max_tamper_score !== null &&
                        segformer.max_tamper_score !== undefined
                          ? `${Math.round(segformer.max_tamper_score * 100)}%`
                          : "0%"}
                      </strong>
                    </div>
                  </div>
                </div>
                {segformer.message && (
                  <p className="muted forensic-msg">{segformer.message}</p>
                )}
              </>
            ) : (
              <p className="muted forensic-msg">
                {segformer.message || `Status: ${segformer.status}`}
              </p>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
