import React from "react";
import type { AnalysisResponse, VerdictType } from "@/types/analysis";

const VERIFY_TOKEN_BASE_URL =
  "https://mstscan.com/token/0x74b20Bf37041e45702B4C8734497584f0794bE7A/instance";
const FALLBACK_VERIFY_URL = "https://mstscan.com/";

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

export function ResultCard({ result, isLoading }: ResultCardProps) {
  if (isLoading) {
    return (
      <section className="card">
        <div className="card-header">
          <h2>Detection Result</h2>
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
          <h2>Detection Result</h2>
        </div>
        <p className="empty-state">
          Upload an image and click <strong>Analyze Image</strong> to see whether it is
          AI-generated or real.
        </p>
      </section>
    );
  }

  const confidencePercent = Math.round(result.confidence * 100);
  const verifyUrl =
    result.blockchain?.verify_url ||
    (result.blockchain?.token_id
      ? `${VERIFY_TOKEN_BASE_URL}/${encodeURIComponent(result.blockchain.token_id)}`
      : FALLBACK_VERIFY_URL);

  return (
    <section className={`card ${getCardAccentClass(result.verdict)}`}>
      <div className="card-header">
        <h2>Detection Result</h2>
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
                        className={`confidence-fill ${aiPct >= 55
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

      <div className="blockchain-box">
        <div className="blockchain-header">
          <h3>On-Chain Proof</h3>
          {result.blockchain?.token_id ? (
            <span className="blockchain-token-pill">
              NFT #{result.blockchain.token_id}
            </span>
          ) : result.blockchain ? (
            <span className="muted blockchain-status-text">
              {result.blockchain.status.replace("_", " ")}
            </span>
          ) : null}
        </div>

        {result.blockchain?.image_hash && (
          <p className="blockchain-hash muted" title={result.blockchain.image_hash}>
            SHA-256:{" "}
            <code>
              {result.blockchain.image_hash.slice(0, 14)}...
              {result.blockchain.image_hash.slice(-8)}
            </code>
          </p>
        )}

        {result.blockchain?.verdict_label && result.blockchain?.score_band_label && (
          <p className="blockchain-meta muted">
            {result.blockchain.verdict_label} &bull; {result.blockchain.score_band_label}
          </p>
        )}

        {result.blockchain?.message && (
          <p className="blockchain-message muted">{result.blockchain.message}</p>
        )}

        <div className="blockchain-actions">
          <a
            href={verifyUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-primary btn-sm verify-btn"
          >
            Verify
          </a>
          {result.blockchain?.tx_url && (
            <a
              href={result.blockchain.tx_url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-secondary btn-sm verify-btn"
            >
              View Tx
            </a>
          )}
        </div>
      </div>
    </section>
  );
}
