"use client";

import { useCallback, useEffect, useState } from "react";
import { analyzeImage, checkBackendHealth } from "@/lib/api";
import type { AnalysisResponse, HealthResponse } from "@/types/analysis";

export interface UseDocumentAnalysisOptions {
  /** Whether to automatically check backend health on mount. */
  checkHealth?: boolean;
}

/**
 * Shared hook encapsulating document selection, preview URL lifecycle,
 * backend health status, and forensic analysis execution.
 */
export function useDocumentAnalysis(options: UseDocumentAnalysisOptions = {}) {
  const { checkHealth = false } = options;

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthChecked, setHealthChecked] = useState(false);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const [showMask, setShowMask] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!checkHealth) return;
    let mounted = true;
    checkBackendHealth().then((data) => {
      if (mounted) {
        setHealth(data);
        setHealthChecked(true);
      }
    });
    return () => {
      mounted = false;
    };
  }, [checkHealth]);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const handleFileSelected = useCallback(
    (file: File) => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
      setResult(null);
      setShowMask(true);
      setError(null);
    },
    [previewUrl],
  );

  const handleClear = useCallback(() => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setSelectedFile(null);
    setPreviewUrl(null);
    setResult(null);
    setShowMask(true);
    setError(null);
  }, [previewUrl]);

  const handleAnalyze = useCallback(async (): Promise<AnalysisResponse | null> => {
    if (!selectedFile) return null;

    setIsLoading(true);
    setError(null);

    try {
      const data = await analyzeImage(selectedFile);
      setResult(data);
      setShowMask(true);
      return data;
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to analyze image.";
      setError(message);
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [selectedFile]);

  const toggleMask = useCallback(() => {
    setShowMask((prev) => !prev);
  }, []);

  return {
    health,
    healthChecked,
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
  };
}
