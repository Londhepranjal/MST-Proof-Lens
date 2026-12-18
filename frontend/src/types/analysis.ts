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

export type BlockchainStatus =
  | "minted"
  | "already_minted"
  | "not_approved"
  | "not_configured"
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

export interface BlockchainProofReport {
  status: BlockchainStatus;
  image_hash: string;
  approved: boolean;
  token_id: string | null;
  contract_address: string | null;
  verdict_code: number | null;
  verdict_label: string | null;
  score_band_code: number | null;
  score_band_label: string | null;
  openai_level_code: number | null;
  convnext_level_code: number | null;
  segformer_level_code: number | null;
  tx_hash: string | null;
  tx_url: string | null;
  verify_url: string | null;
  image_url: string | null;
  message: string | null;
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
  blockchain?: BlockchainProofReport | null;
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
