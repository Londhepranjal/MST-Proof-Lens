"use client";

import React from "react";
import { ForensicModelsPanel } from "@/components/ForensicModelsPanel";
import { ImageUploader } from "@/components/ImageUploader";
import { MetadataPanel } from "@/components/MetadataPanel";
import { ResultCard } from "@/components/ResultCard";
import { useDocumentAnalysis } from "@/hooks/useDocumentAnalysis";

export default function HomePage() {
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

  return (
    <main className="page-shell">
      <header className="hero">
        <h1>MST ProofLens</h1>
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
          onToggleMask={toggleMask}
          onValidationError={setError}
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
