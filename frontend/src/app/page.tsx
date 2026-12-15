"use client";

import React, { useEffect, useState } from "react";
import { ForensicModelsPanel } from "@/components/ForensicModelsPanel";
import { ImageUploader } from "@/components/ImageUploader";
import { MetadataPanel } from "@/components/MetadataPanel";
import { ResultCard } from "@/components/ResultCard";
import { analyzeImage } from "@/lib/api";
import type { AnalysisResponse } from "@/types/analysis";

export default function HomePage() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const [showMask, setShowMask] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const handleFileSelected = (file: File) => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setResult(null);
    setShowMask(true);
    setError(null);
  };

  const handleClear = () => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setSelectedFile(null);
    setPreviewUrl(null);
    setResult(null);
    setShowMask(true);
    setError(null);
  };

  const handleAnalyze = async () => {
    if (!selectedFile) return;

    setIsLoading(true);
    setError(null);

    try {
      const data = await analyzeImage(selectedFile);
      setResult(data);
      setShowMask(true);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to analyze image.";
      setError(message);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <main className="page-shell">
      <header className="hero">
        <h1>AI Image Detector</h1>
      </header>

      {error && (
        <div className="error-banner" role="alert">
          <strong>Error:</strong> {error}
        </div>
      )}

      <div className="grid-layout">
        <ImageUploader
          selectedFile={selectedFile}
          previewUrl={previewUrl}
          tamperMaskUrl={result?.segformer?.tamper_mask_data_url}
          showMask={showMask}
          isLoading={isLoading}
          onFileSelected={handleFileSelected}
          onClear={handleClear}
          onAnalyze={handleAnalyze}
          onToggleMask={() => setShowMask((prev) => !prev)}
          onValidationError={(msg) => setError(msg)}
        />

        <div className="right-column">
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
    </main>
  );
}
