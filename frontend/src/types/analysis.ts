export type VerdictType =
  | "AI-Generated"
  | "AI Modified"
  | "Likely Real"
  | "Uncertain";

export type LocalModelStatus =
  | "completed"
  | "disabled"
  | "not_configured"
  | "unavailable"
  | "error";

export interface MetadataReport {
  format: string;
  mime_type: string;
  width: number;
  height: number;
  file_size_bytes: number;
  has_exif: boolean;
  camera_make: string | null;
  camera_model: string | null;
  software: string | null;
  ai_metadata_markers: string[];
}

export interface ConvNeXtReport {
  status: LocalModelStatus;
  model_id: string | null;
  ai_probability: number | null;
  real_probability: number | null;
  predicted_label: string | null;
  message: string | null;
}

export interface SegFormerReport {
  status: LocalModelStatus;
  model_id: string | null;
  edited_area_percent: number | null;
  max_tamper_score: number | null;
  tamper_mask_data_url: string | null;
  message: string | null;
}

export interface ScoreComponent {
  name: string;
  status: string;
  ai_probability: number | null;
  weight: number;
}

export interface CombinedScoreReport {
  combined_ai_probability: number;
  combined_real_probability: number;
  models_used: string[];
  components: ScoreComponent[];
}

export interface AnalysisResponse {
  filename: string;
  verdict: VerdictType;
  is_ai: boolean;
  confidence: number;
  summary: string;
  visual_clues: string[];
  metadata: MetadataReport;
  convnext?: ConvNeXtReport | null;
  segformer?: SegFormerReport | null;
  score_breakdown?: CombinedScoreReport | null;
  model_used: string;
}

export interface HealthResponse {
  status: string;
  provider?: string;
  model: string;
  api_configured?: boolean;
  openai_configured: boolean;
  ml_runtime_available?: boolean;
  convnext?: {
    enabled: boolean;
    model: string | null;
    ready: boolean;
  };
  segformer?: {
    enabled: boolean;
    model: string | null;
    ready: boolean;
  };
}
