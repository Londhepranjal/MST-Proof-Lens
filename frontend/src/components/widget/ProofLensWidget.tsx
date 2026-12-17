"use client";

import React, { useEffect, useRef, useState } from "react";
import { ForensicModelsPanel } from "@/components/ForensicModelsPanel";
import { MetadataPanel } from "@/components/MetadataPanel";
import { ResultCard } from "@/components/ResultCard";
import { useDocumentAnalysis } from "@/hooks/useDocumentAnalysis";
import { APP_CONFIG } from "@/lib/config";
import styles from "./ProofLensWidget.module.css";

export function ProofLensWidget() {
  const rootRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [samples, setSamples] = useState<Array<{ name: string; url: string }>>([]);

  const {
    selectedFile,
    previewUrl,
    result,
    showMask,
    isLoading,
    error,
    setError,
    handleFileSelected,
    handleClear,
    handleAnalyze,
    toggleMask,
  } = useDocumentAnalysis();

  useEffect(() => {
    if (typeof window === "undefined" || window.parent === window) return;
    const notifyResize = () => {
      const height = rootRef.current?.scrollHeight ?? document.body.scrollHeight;
      window.parent.postMessage({ type: "proof-lens:resize", height }, "*");
    };
    notifyResize();
    const observer = new ResizeObserver(notifyResize);
    if (rootRef.current) observer.observe(rootRef.current);
    return () => observer.disconnect();
  }, [result, isLoading, error, previewUrl]);

  useEffect(() => {
    let mounted = true;
    fetch("/api/samples")
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (mounted && Array.isArray(data?.samples)) {
          setSamples(data.samples.slice(-6));
        }
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, []);

  const handleSampleClick = async (sample: { name: string; url: string }) => {
    try {
      const res = await fetch(sample.url);
      const blob = await res.blob();
      const file = new File([blob], sample.name, { type: blob.type || "image/jpeg" });
      handleFileSelected(file);
    } catch {
      setError("Failed to load sample image.");
    }
  };

  const validateAndSelect = (file: File) => {
    if (!APP_CONFIG.allowedMimeTypes.includes(file.type as (typeof APP_CONFIG.allowedMimeTypes)[number])) {
      setError("Unsupported file type. Please upload PNG, JPG, or WEBP.");
      return;
    }
    if (file.size > APP_CONFIG.maxFileSizeBytes) {
      setError("File exceeds the 10 MB limit.");
      return;
    }
    handleFileSelected(file);
  };

  const onAnalyzeAndNotify = async () => {
    const data = await handleAnalyze();
    if (data && typeof window !== "undefined" && window.parent !== window) {
      window.parent.postMessage({ type: "proof-lens:result", payload: data }, "*");
    }
  };

  return (
    <div ref={rootRef} className={styles.widgetRoot} style={{ maxWidth: "960px" }}>
      <header className={styles.headerBar}>
        <div className={styles.brandGroup}>
          <div className={styles.brandMark} aria-hidden="true">
            PL
          </div>
          <div>
            <p className={styles.brandSub}>MST ProofLens</p>
            <h1 className={styles.brandTitle}>AI Document Verification</h1>
          </div>
        </div>
      </header>

      {error && (
        <div className={styles.errorBanner} role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      <div className={styles.paperStage} style={{ minHeight: "auto" }}>
        <div className={styles.paperDeckBack2} aria-hidden="true" />
        <div className={styles.paperDeckBack1} aria-hidden="true" />

        <div className={styles.paperSheet} style={{ padding: "1.25rem" }}>
          <div className={styles.widgetGrid}>
            {/* Compact Uploader (no sample gallery) */}
            <div>
              {!selectedFile ? (
                <div
                  className={`${styles.dropZone} ${isDragging ? styles.dropZoneActive : ""}`}
                  onClick={() => fileInputRef.current?.click()}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setIsDragging(true);
                  }}
                  onDragLeave={() => setIsDragging(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setIsDragging(false);
                    const file = e.dataTransfer.files?.[0];
                    if (file) validateAndSelect(file);
                  }}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
                  }}
                >
                  <div className={styles.dropIcon} aria-hidden="true">
                    ↑
                  </div>
                  <p className={styles.dropTitle}>Click or drag document here</p>
                  <p className={styles.dropHint}>PNG, JPG, WEBP up to 10 MB</p>
                </div>
              ) : (
                <div>
                  {previewUrl && (
                    <div className={styles.previewBox} style={{ maxHeight: "220px" }}>
                      <img src={previewUrl} alt="Selected document" className={styles.previewImg} style={{ maxHeight: "220px" }} />
                      {showMask && result?.segformer?.tamper_mask_data_url && (
                        <img
                          src={result.segformer.tamper_mask_data_url}
                          alt="Tamper overlay"
                          className={styles.tamperOverlay}
                        />
                      )}
                    </div>
                  )}
                  <div className={styles.fileMetaRow}>
                    <span className={styles.fileName}>{selectedFile.name}</span>
                  </div>
                  <div className={styles.actionsRow}>
                    <button
                      type="button"
                      className={styles.primaryBtn}
                      onClick={onAnalyzeAndNotify}
                      disabled={isLoading}
                    >
                      {isLoading ? "Analyzing..." : "Analyze Document"}
                    </button>
                    {result?.segformer?.tamper_mask_data_url && (
                      <button type="button" className={styles.secondaryBtn} onClick={toggleMask}>
                        {showMask ? "Hide Mask" : "Show Mask"}
                      </button>
                    )}
                    <button
                      type="button"
                      className={styles.secondaryBtn}
                      onClick={() => {
                        handleClear();
                        if (fileInputRef.current) fileInputRef.current.value = "";
                      }}
                      disabled={isLoading}
                    >
                      Clear
                    </button>
                  </div>
                </div>
              )}

              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) validateAndSelect(file);
                }}
                style={{ display: "none" }}
              />

              {samples.length > 0 && (
                <div style={{ marginTop: "0.9rem" }}>
                  <p style={{ margin: "0 0 0.45rem", fontSize: "0.75rem", color: "var(--pl-muted)", fontWeight: 600 }}>
                    Quick Samples (Last 6)
                  </p>
                  <div className={styles.sampleGrid}>
                    {samples.map((sample) => (
                      <button
                        key={sample.name}
                        type="button"
                        onClick={() => handleSampleClick(sample)}
                        title={sample.name}
                        disabled={isLoading}
                        style={{
                          padding: 0,
                          border: "1px solid var(--pl-border)",
                          borderRadius: "6px",
                          overflow: "hidden",
                          background: "var(--pl-bg)",
                          cursor: "pointer",
                          aspectRatio: "1 / 1",
                        }}
                      >
                        <img
                          src={sample.url}
                          alt={sample.name}
                          style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
                        />
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Results Column */}
            <div className={styles.widgetRightColumn}>
              <ResultCard result={result} isLoading={isLoading} />
              {result && (
                <ForensicModelsPanel
                  convnext={result.convnext}
                  segformer={result.segformer}
                />
              )}
              {result && <MetadataPanel metadata={result.metadata} />}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
