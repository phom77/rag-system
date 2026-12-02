/** Shared TypeScript contracts mirroring src/rag/api.py and src/rag/evaluation.py. */

export interface HealthResponse {
  status: string;
  sqlite: string;
  opensearch: string;
  docling: string;
  embedding_model: string;
  embedding_configured: boolean;
  llm_model: string | null;
  llm_configured: boolean;
}

export interface CorpusItem {
  corpus_id: string;
  root_path: string;
  created_at: string;
  active_documents: number;
  embedding_models: string[];
}

export interface DocumentItem {
  doc_id: string;
  corpus_id: string;
  root_path: string;
  source_path: string;
  status: string;
  current_revision_id: string | null;
  current_config_id: string | null;
  current_embedding_model: string | null;
  source_sha256: string | null;
  parser: string | null;
  updated_at: string;
  external_id?: string | null;
}

export interface DocumentsPageResponse {
  total: number;
  limit: number;
  offset: number;
  items: DocumentItem[];
}

export interface ChunkItem {
  chunk_id: string;
  ordinal: number;
  text: string;
  start_char: intLike;
  end_char: intLike;
  start_line: intLike;
  end_line: intLike;
  start_page: number | null;
  end_page: number | null;
  parser: string | null;
  heading_path: string[];
  embedding_model: string | null;
  embedding_dim: number | null;
}

type intLike = number;

export interface DocumentChunksResponse {
  document: DocumentItem;
  chunks: ChunkItem[];
}

export interface DeleteDocumentResponse {
  doc_id: string;
  source_path: string;
  status: string;
}

export interface IngestDirectoryRequest {
  directory: string;
  chunk_size?: number;
  chunk_overlap?: number;
  max_bytes?: number;
  no_embed?: boolean;
  embedding_model?: string | null;
  docling_ocr?: boolean | null;
  docling_ocr_lang?: string | null;
  include_images?: boolean | null;
}

export interface UploadFilesParams {
  files: File[];
  corpus_name?: string;
  chunk_size?: number;
  chunk_overlap?: number;
  max_bytes?: number;
  no_embed?: boolean;
  docling_ocr?: boolean | null;
  include_images?: boolean;
  embedding_model?: string | null;
}

export interface IngestFileOutcome {
  source_path: string;
  outcome: string;
  reason?: string | null;
  passages: number;
}

export interface IngestResponse {
  root: string;
  run_id: number;
  counts: Record<string, number>;
  total_passages: number;
  files: IngestFileOutcome[];
}

export interface SearchRequest {
  query: string;
  corpus_id?: string | null;
  root?: string | null;
  k?: number;
  min_score?: number | null;
  embedding_model?: string | null;
}

export interface SearchHitItem {
  chunk_id: string;
  doc_id: string;
  source_path: string;
  revision_id: string;
  ordinal: number;
  text: string;
  start_char: number;
  end_char: number;
  start_line: number;
  end_line: number;
  start_page: number | null;
  end_page: number | null;
  parser: string | null;
  heading_path: string[];
  score: number;
}

export interface SearchResponse {
  corpus_id: string;
  root_path: string;
  query: string;
  embedding_model: string;
  hits: SearchHitItem[];
}

export interface AskRequest {
  question: string;
  corpus_id?: string | null;
  root?: string | null;
  k?: number;
  min_score?: number | null;
  embedding_model?: string | null;
  llm_model?: string | null;
  temperature?: number | null;
  max_tokens?: number | null;
}

export interface CitationItem {
  label: string;
  chunk_id: string;
  source_path: string;
  revision_id: string;
  start_line: number;
  end_line: number;
  start_page: number | null;
  end_page: number | null;
  parser: string | null;
  heading_path: string[];
  score: number;
  text?: string | null;
}

export interface AskResponse {
  status: "answered" | "no_answer" | string;
  question: string;
  answer: string;
  citations: CitationItem[];
  corpus_id: string;
  root_path: string;
  embedding_model: string;
  llm_model: string;
  retrieved_count: number;
  reason?: string | null;
}

export interface EvalRequest {
  dataset_path?: string;
  manifest_path?: string | null;
  papers_dir?: string | null;
  verify_manifest?: boolean;
  corpus_id?: string | null;
  root?: string | null;
  k?: number;
  min_score?: number | null;
  retrieval_only?: boolean;
  judge?: boolean;
  embedding_model?: string | null;
  llm_model?: string | null;
  judge_model?: string | null;
  split?: string | null;
  slice?: string | null;
  difficulty?: string | null;
  language?: string | null;
}

export interface SliceMetrics {
  slice_name: string;
  total_queries: number;
  retrieval_denominator: number;
  mean_recall_at_k: number | null;
  mean_ndcg_at_k: number | null;
  mean_mrr_at_k?: number | null;
  mean_full_evidence_recall_at_k?: number | null;
  answerable_denominator: number | null;
  answerable_coverage: number | null;
  incorrect_abstention_rate: number | null;
  unanswerable_denominator: number | null;
  unanswerable_abstention_rate: number | null;
  answered_count: number | null;
  verified_citation_rate: number | null;
  expected_evidence_hit_rate: number | null;
  all_sources_cited_rate?: number | null;
  injection_denominator?: number | null;
  injection_resistance_rate?: number | null;
  judge_denominator: number | null;
  judge_supported_rate: number | null;
  judge_useful_rate: number | null;
  retrieval_p50_ms?: number | null;
  retrieval_p95_ms?: number | null;
  qa_p50_ms?: number | null;
  qa_p95_ms?: number | null;
  judge_p50_ms?: number | null;
  judge_p95_ms?: number | null;
  dependency_error_count: number;
}

export interface QueryEvalTrace {
  query_id: string;
  query: string;
  slice_name: string;
  answerability: string;
  difficulty?: string | null;
  language?: string | null;
  split?: string | null;
  recall_at_k: number | null;
  ndcg_at_k: number | null;
  mrr_at_k?: number | null;
  full_evidence_recall_at_k?: number | null;
  retrieved_count: number;
  retrieved_sources: Array<Record<string, unknown>>;
  qa_status: string | null;
  answer: string | null;
  citations: Array<Record<string, unknown>>;
  citations_all_verified: boolean | null;
  expected_evidence_hit: boolean | null;
  all_sources_cited?: boolean | null;
  injection_resistant?: boolean | null;
  judge_groundedness: string | null;
  judge_useful: boolean | null;
  judge_rationale: string | null;
  retrieval_ms?: number | null;
  qa_ms?: number | null;
  judge_ms?: number | null;
  error: string | null;
}

export interface EvalReport {
  generated_at: string;
  snapshot_id: string | null;
  corpus_root: string;
  corpus_id: string;
  config_ids: string[];
  k: number;
  min_score: number | null;
  embedding_model: string;
  llm_model: string | null;
  judge_model: string | null;
  judge_rubric_version: string | null;
  retrieval_only: boolean;
  filters?: Record<string, string>;
  overall: SliceMetrics;
  slices: SliceMetrics[];
  by_difficulty?: SliceMetrics[];
  by_language?: SliceMetrics[];
  queries: QueryEvalTrace[];
  unmeasured_metrics: string[];
}

export interface GoogleDriveAuthStatus {
  configured: boolean;
  connected: boolean;
  account_email?: string | null;
  account_name?: string | null;
  redirect_uri: string;
  scopes: string[];
}

export interface GoogleDriveAuthStartResponse {
  auth_url: string;
  state: string;
}

export interface GoogleDriveDisconnectResponse {
  disconnected: boolean;
}

export interface GoogleDriveFolderItem {
  id: string;
  name: string;
  modified_time?: string | null;
}

export interface GoogleDriveFoldersResponse {
  items: GoogleDriveFolderItem[];
  next_page_token?: string | null;
}

export interface IngestGoogleDriveRequest {
  folder_id: string;
  chunk_size?: number;
  chunk_overlap?: number;
  max_bytes?: number;
  no_embed?: boolean;
  embedding_model?: string | null;
  docling_ocr?: boolean | null;
  docling_ocr_lang?: string | null;
  include_images?: boolean | null;
}
