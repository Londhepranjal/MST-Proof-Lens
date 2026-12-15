import React from "react";
import type { MetadataReport } from "@/types/analysis";

interface MetadataPanelProps {
  metadata: MetadataReport;
}

export function MetadataPanel({ metadata }: MetadataPanelProps) {
  const camera =
    [metadata.camera_make, metadata.camera_model].filter(Boolean).join(" ") ||
    "Not present";

  return (
    <section className="card">
      <div className="card-header">
        <h2>Image Metadata &amp; Signals</h2>
      </div>

      <dl className="meta-grid">
        <div>
          <dt>Format</dt>
          <dd>{metadata.format}</dd>
        </div>
        <div>
          <dt>Dimensions</dt>
          <dd>
            {metadata.width} &times; {metadata.height} px
          </dd>
        </div>
        <div>
          <dt>File Size</dt>
          <dd>{(metadata.file_size_bytes / 1024).toFixed(1)} KB</dd>
        </div>
        <div>
          <dt>EXIF Present</dt>
          <dd>{metadata.has_exif ? "Yes" : "No"}</dd>
        </div>
        <div>
          <dt>Camera</dt>
          <dd>{camera}</dd>
        </div>
        <div>
          <dt>Software Tag</dt>
          <dd>{metadata.software || "Not present"}</dd>
        </div>
      </dl>

      <div className="markers-row">
        <span className="markers-label">AI Metadata Markers:</span>
        {metadata.ai_metadata_markers.length > 0 ? (
          <div className="marker-pills">
            {metadata.ai_metadata_markers.map((marker) => (
              <span key={marker} className="marker-pill">
                {marker}
              </span>
            ))}
          </div>
        ) : (
          <span className="muted">None found in file headers</span>
        )}
      </div>
    </section>
  );
}
