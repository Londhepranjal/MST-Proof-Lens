"use client";

import React, { useEffect, useRef, useState } from "react";

const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif"];
const MAX_SIZE_BYTES = 10 * 1024 * 1024;

interface SampleImageItem {
  name: string;
  url: string;
}

interface ImageUploaderProps {
  selectedFile: File | null;
  previewUrl: string | null;
  tamperMaskUrl?: string | null;
  showMask?: boolean;
  isLoading: boolean;
  onFileSelected: (file: File) => void;
  onClear: () => void;
  onAnalyze: () => void;
  onToggleMask?: () => void;
  onValidationError: (message: string) => void;
}

export function ImageUploader({
  selectedFile,
  previewUrl,
  tamperMaskUrl,
  showMask = true,
  isLoading,
  onFileSelected,
  onClear,
  onAnalyze,
  onToggleMask,
  onValidationError,
}: ImageUploaderProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [samples, setSamples] = useState<SampleImageItem[]>([]);
  const [loadingSample, setLoadingSample] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/samples", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : { samples: [] }))
      .then((data: { samples?: SampleImageItem[] }) => {
        setSamples(data.samples || []);
      })
      .catch(() => {
        setSamples([]);
      });
  }, []);

  const handleCandidateFile = (file: File | undefined) => {
    if (!file) return;

    if (!ACCEPTED_TYPES.includes(file.type)) {
      onValidationError(
        "Unsupported file type. Please upload a JPEG, PNG, WEBP, or GIF image."
      );
      return;
    }

    if (file.size > MAX_SIZE_BYTES) {
      onValidationError("File is larger than 10 MB. Please choose a smaller image.");
      return;
    }

    onFileSelected(file);
  };

  const handleSelectSample = async (sample: SampleImageItem) => {
    if (isLoading || loadingSample) return;
    setLoadingSample(sample.name);
    try {
      const response = await fetch(sample.url);
      if (!response.ok) {
        throw new Error("Could not load sample image.");
      }
      const blob = await response.blob();
      const mimeType =
        blob.type && ACCEPTED_TYPES.includes(blob.type)
          ? blob.type
          : "image/jpeg";
      const file = new File([blob], sample.name, { type: mimeType });
      handleCandidateFile(file);
    } catch (err) {
      onValidationError(
        err instanceof Error ? err.message : "Failed to load sample image."
      );
    } finally {
      setLoadingSample(null);
    }
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (isLoading) return;
    handleCandidateFile(event.dataTransfer.files[0]);
  };

  return (
    <section className="card">
      <div className="card-header">
        <h2>1. Upload Image</h2>
        <span className="hint">JPEG, PNG, WEBP, GIF &bull; Max 10 MB</span>
      </div>

      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_TYPES.join(",")}
        className="sr-only"
        onChange={(e) => handleCandidateFile(e.target.files?.[0])}
        disabled={isLoading}
      />

      {!previewUrl ? (
        <div
          role="button"
          tabIndex={0}
          className={`dropzone ${isDragging ? "dropzone-active" : ""}`}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
        >
          <div className="dropzone-icon" aria-hidden="true">
            &#8682;
          </div>
          <p className="dropzone-title">Drag &amp; drop an image here</p>
          <p className="dropzone-subtitle">or click to browse from your device</p>
        </div>
      ) : (
        <div className="preview-container">
          <div className="preview-frame">
            <div className="preview-stage">
              <img
                src={previewUrl}
                alt={selectedFile?.name || "Uploaded preview"}
                className="preview-image"
              />
              {tamperMaskUrl && showMask && (
                <img
                  src={tamperMaskUrl}
                  alt="SegFormer AI-edited region overlay"
                  className="preview-overlay"
                />
              )}
            </div>
          </div>
          <div className="file-meta">
            <span className="file-name">{selectedFile?.name}</span>
            <span className="file-size">
              {selectedFile ? `${(selectedFile.size / 1024).toFixed(1)} KB` : ""}
            </span>
          </div>
          {tamperMaskUrl && onToggleMask && (
            <div className="mask-toggle-row">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={onToggleMask}
              >
                {showMask ? "Hide SegFormer Edit Mask" : "Show SegFormer Edit Mask"}
              </button>
            </div>
          )}
        </div>
      )}

      <div className="actions">
        {previewUrl && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              if (inputRef.current) inputRef.current.value = "";
              onClear();
            }}
            disabled={isLoading}
          >
            Choose Another
          </button>
        )}
        <button
          type="button"
          className="btn btn-primary"
          onClick={onAnalyze}
          disabled={!selectedFile || isLoading}
        >
          {isLoading ? "Analyzing Image..." : "Analyze Image"}
        </button>
      </div>

      {samples.length > 0 && (
        <div className="samples-section">
          <div className="samples-header">
            <span>Select Image from Gallery</span>
            <span className="muted">Click an image to open it above</span>
          </div>
          <div className="samples-grid">
            {samples.map((sample) => {
              const isSelected = selectedFile?.name === sample.name;
              return (
                <button
                  key={sample.name}
                  type="button"
                  className={`sample-thumb-btn ${
                    isSelected ? "sample-thumb-active" : ""
                  }`}
                  onClick={() => void handleSelectSample(sample)}
                  disabled={isLoading || loadingSample === sample.name}
                  title={`Load ${sample.name}`}
                >
                  <img
                    src={sample.url}
                    alt={sample.name}
                    className="sample-thumb-img"
                  />
                  <span className="sample-thumb-name">{sample.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
