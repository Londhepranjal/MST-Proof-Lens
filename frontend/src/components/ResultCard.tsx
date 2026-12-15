import React from "react";
import type { AnalysisResponse, VerdictType } from "@/types/analysis";

interface ResultCardProps {
  result: AnalysisResponse | null;
  isLoading: boolean;
}

function getVerdictClass(verdict: VerdictType): string {
  switch (verdict) {
    case "AI-Generated":
      return "badge-ai";
    case "AI Modified":
      return "badge-modified";
    case "Likely Real":
      return "badge-real";
    default:
      return "badge-uncertain";
  }
}

function getCardAccentClass(verdict: VerdictType): string {
  switch (verdict) {
    case "AI-Generated":
      return "card-ai";
    case "AI Modified":
      return "card-modified";
    case "Likely Real":
      return "card-real";
    default:
      return "card-uncertain";
  }
}

function formatShortClue(clue: string): string {
  const cleaned = clue.replace(/^[A-H]\.\s*[^:]+:\s*/i, "").trim();
  const firstSentence = cleaned.split(/(?<=[.!?])\s+/)[0] || cleaned;
  if (firstSentence.length <= 95) {
    return firstSentence;
  }
  return `${firstSentence.slice(0, 92).trimEnd()}...`;
}

export function ResultCard({ result, isLoading }: ResultCardProps) {
  if (isLoading) {
    return (
      <section className="card">
        <div className="card-header">
          <h2>2. Detection Result</h2>
        </div>
        <div className="loading-state">
          <div className="spinner" aria-hidden="true" />
          <p>Inspecting metadata &amp; running AI Vision analysis...</p>
        </div>
      </section>
    );
  }

  if (!result) {
    return (
      <section className="card">
        <div className="card-header">
          <h2>2. Detection Result</h2>
        </div>
        <p className="empty-state">
          Upload an image and click <strong>Analyze Image</strong> to see whether it is
          AI-generated or real.
        </p>
      </section>
    );
  }

  const confidencePercent = Math.round(result.confidence * 100);

  return (
    <section className={`card ${getCardAccentClass(result.verdict)}`}>
      <div className="card-header">
        <h2>2. Detection Result</h2>
      </div>

      <div className="verdict-row">
        <span className={`verdict-badge ${getVerdictClass(result.verdict)}`}>
          {result.verdict}
        </span>
        <span className="confidence-label">{confidencePercent}% confidence</span>
      </div>

      <div className="confidence-track" aria-label={`Confidence ${confidencePercent}%`}>
        <div
          className={`confidence-fill ${getVerdictClass(result.verdict)}`}
          style={{ width: `${confidencePercent}%` }}
        />
      </div>

      <p className="summary-text">{result.summary}</p>

      {result.score_breakdown && result.score_breakdown.components.length > 0 && (
        <div className="score-breakdown">
          <h3>Combined Model Score Breakdown</h3>
          <div className="score-list">
            {result.score_breakdown.components.map((item) => {
              const aiPct =
                item.ai_probability !== null && item.ai_probability !== undefined
                  ? Math.round(item.ai_probability * 100)
                  : null;
              const weightPct = Math.round(item.weight * 100);
              return (
                <div key={item.name} className="score-item">
                  <div className="score-item-top">
                    <span>
                      <strong>{item.name}</strong>
                      {weightPct > 0 && (
                        <span className="muted"> &bull; Weight {weightPct}%</span>
                      )}
                    </span>
                    <span className="muted">
                      {aiPct !== null ? `${aiPct}% AI` : item.status.replace("_", " ")}
                    </span>
                  </div>
                  {aiPct !== null && (
                    <div className="confidence-track score-mini-track">
                      <div
                        className={`confidence-fill ${
                          aiPct >= 55
                            ? "badge-ai"
                            : aiPct <= 45
                            ? "badge-real"
                            : "badge-uncertain"
                        }`}
                        style={{ width: `${aiPct}%` }}
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          <p className="muted combined-totals">
            Final Combined Score:{" "}
            <strong>
              {Math.round(result.score_breakdown.combined_ai_probability * 100)}% AI
            </strong>{" "}
            /{" "}
            <strong>
              {Math.round(result.score_breakdown.combined_real_probability * 100)}% Real
            </strong>
          </p>
        </div>
      )}

      {result.visual_clues.length > 0 && (
        <div className="clues-block">
          <h3>Observed Visual Clues</h3>
          <ul className="clues-list">
            {result.visual_clues.slice(0, 4).map((clue, index) => (
              <li key={index}>{formatShortClue(clue)}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
