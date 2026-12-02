import type {
  AskResponse,
  ChunkItem,
  CorpusItem,
  DocumentItem,
  EvalReport,
  GoogleDriveAuthStatus,
  GoogleDriveFolderItem,
  HealthResponse,
  IngestResponse,
  SearchResponse,
} from "@/lib/api/types";

export const healthyResponse: HealthResponse = {
  status: "ok",
  sqlite: "ok",
  opensearch: "ok",
  docling: "ok",
  embedding_model: "text-embedding-3-small",
  embedding_configured: true,
  llm_model: "gpt-4o-mini",
  llm_configured: true,
};

export const degradedHealthResponse: HealthResponse = {
  status: "degraded",
  sqlite: "ok",
  opensearch: "unreachable: connection refused",
  docling: "ok",
  embedding_model: "text-embedding-3-small",
  embedding_configured: true,
  llm_model: null,
  llm_configured: false,
};

export const sampleCorpora: CorpusItem[] = [
  {
    corpus_id: "corpus-alpha",
    root_path: "/data/papers",
    created_at: "2026-11-01T10:00:00Z",
    active_documents: 2,
    embedding_models: ["text-embedding-3-small"],
  },
  {
    corpus_id: "corpus-beta",
    root_path: "/data/notes",
    created_at: "2026-11-02T12:00:00Z",
    active_documents: 1,
    embedding_models: ["text-embedding-3-small"],
  },
];

export const sampleDocumentsAlpha: DocumentItem[] = [
  {
    doc_id: "doc-1",
    corpus_id: "corpus-alpha",
    root_path: "/data/papers",
    source_path: "attention.pdf",
    status: "active",
    current_revision_id: "rev-1",
    current_config_id: "cfg-1",
    current_embedding_model: "text-embedding-3-small",
    source_sha256: "abc123",
    parser: "docling",
    updated_at: "2026-11-01T10:05:00Z",
  },
  {
    doc_id: "doc-2",
    corpus_id: "corpus-alpha",
    root_path: "/data/papers",
    source_path: "notes.md",
    status: "active",
    current_revision_id: "rev-2",
    current_config_id: "cfg-1",
    current_embedding_model: "text-embedding-3-small",
    source_sha256: "def456",
    parser: "markdown",
    updated_at: "2026-11-01T10:06:00Z",
  },
];

export const sampleDocumentsBeta: DocumentItem[] = [
  {
    doc_id: "doc-3",
    corpus_id: "corpus-beta",
    root_path: "/data/notes",
    source_path: "runbook.md",
    status: "active",
    current_revision_id: "rev-3",
    current_config_id: "cfg-1",
    current_embedding_model: "text-embedding-3-small",
    source_sha256: "ghi789",
    parser: "markdown",
    updated_at: "2026-11-02T12:10:00Z",
  },
];

export const sampleChunksDoc1: ChunkItem[] = [
  {
    chunk_id: "chunk-1",
    ordinal: 0,
    text: "Scaled dot-product attention computes compatibility using queries and keys.",
    start_char: 0,
    end_char: 72,
    start_line: 1,
    end_line: 3,
    start_page: 4,
    end_page: 4,
    parser: "docling",
    heading_path: ["3 Model Architecture", "3.2 Attention"],
    embedding_model: "text-embedding-3-small",
    embedding_dim: 1536,
  },
  {
    chunk_id: "chunk-2",
    ordinal: 1,
    text: "Multi-head attention allows attending to information from different subspaces.",
    start_char: 73,
    end_char: 152,
    start_line: 4,
    end_line: 6,
    start_page: 5,
    end_page: 5,
    parser: "docling",
    heading_path: ["3 Model Architecture", "3.2.2 Multi-Head Attention"],
    embedding_model: "text-embedding-3-small",
    embedding_dim: 1536,
  },
];

export const sampleIngestResponse: IngestResponse = {
  root: "/data/uploads/default",
  run_id: 7,
  counts: { ingested: 1, unchanged: 0, skipped: 0, failed: 0 },
  total_passages: 4,
  files: [
    {
      source_path: "paper.pdf",
      outcome: "ingested",
      reason: null,
      passages: 4,
    },
  ],
};

export const sampleSearchResponse: SearchResponse = {
  corpus_id: "corpus-alpha",
  root_path: "/data/papers",
  query: "scaled dot-product attention",
  embedding_model: "text-embedding-3-small",
  hits: [
    {
      chunk_id: "chunk-1",
      doc_id: "doc-1",
      source_path: "attention.pdf",
      revision_id: "rev-1",
      ordinal: 0,
      text: "Scaled dot-product attention computes compatibility using queries and keys.",
      start_char: 0,
      end_char: 72,
      start_line: 1,
      end_line: 3,
      start_page: 4,
      end_page: 4,
      parser: "docling",
      heading_path: ["3 Model Architecture", "3.2 Attention"],
      score: 0.9123,
    },
  ],
};

export const sampleAskAnswered: AskResponse = {
  status: "answered",
  question: "What does scaled dot-product attention do?",
  answer:
    "Scaled dot-product attention computes weights over values from queries and keys [C1].",
  citations: [
    {
      label: "C1",
      chunk_id: "chunk-1",
      source_path: "attention.pdf",
      revision_id: "rev-1",
      start_line: 1,
      end_line: 3,
      start_page: 4,
      end_page: 4,
      parser: "docling",
      heading_path: ["3 Model Architecture", "3.2 Attention"],
      score: 0.9123,
      text: "Scaled dot-product attention computes compatibility using queries and keys.",
    },
  ],
  corpus_id: "corpus-alpha",
  root_path: "/data/papers",
  embedding_model: "text-embedding-3-small",
  llm_model: "gpt-4o-mini",
  retrieved_count: 1,
  reason: null,
};

export const sampleAskNoAnswer: AskResponse = {
  status: "no_answer",
  question: "What is the price of coffee?",
  answer: "",
  citations: [],
  corpus_id: "corpus-alpha",
  root_path: "/data/papers",
  embedding_model: "text-embedding-3-small",
  llm_model: "gpt-4o-mini",
  retrieved_count: 0,
  reason: "No supporting passages met score threshold.",
};

export const sampleEvalRetrievalOnlyReport: EvalReport = {
  generated_at: "2026-11-18T12:00:00Z",
  snapshot_id: "snap-1",
  corpus_root: "/data/papers",
  corpus_id: "corpus-alpha",
  config_ids: ["cfg-1"],
  k: 5,
  min_score: null,
  embedding_model: "text-embedding-3-small",
  llm_model: null,
  judge_model: null,
  judge_rubric_version: null,
  retrieval_only: true,
  overall: {
    slice_name: "overall",
    total_queries: 2,
    retrieval_denominator: 2,
    mean_recall_at_k: 0.85,
    mean_ndcg_at_k: 0.78,
    answerable_denominator: null,
    answerable_coverage: null,
    incorrect_abstention_rate: null,
    unanswerable_denominator: null,
    unanswerable_abstention_rate: null,
    answered_count: null,
    verified_citation_rate: null,
    expected_evidence_hit_rate: null,
    judge_denominator: null,
    judge_supported_rate: null,
    judge_useful_rate: null,
    dependency_error_count: 0,
  },
  slices: [
    {
      slice_name: "single_doc",
      total_queries: 2,
      retrieval_denominator: 2,
      mean_recall_at_k: 0.85,
      mean_ndcg_at_k: 0.78,
      answerable_denominator: null,
      answerable_coverage: null,
      incorrect_abstention_rate: null,
      unanswerable_denominator: null,
      unanswerable_abstention_rate: null,
      answered_count: null,
      verified_citation_rate: null,
      expected_evidence_hit_rate: null,
      judge_denominator: null,
      judge_supported_rate: null,
      judge_useful_rate: null,
      dependency_error_count: 0,
    },
  ],
  queries: [
    {
      query_id: "q1",
      query: "Explain scaled dot-product attention.",
      slice_name: "single_doc",
      answerability: "answerable",
      recall_at_k: 1.0,
      ndcg_at_k: 0.92,
      retrieved_count: 2,
      retrieved_sources: [
        { source_path: "attention.pdf", start_page: 4, end_page: 4, score: 0.91 },
      ],
      qa_status: null,
      answer: null,
      citations: [],
      citations_all_verified: null,
      expected_evidence_hit: null,
      judge_groundedness: null,
      judge_useful: null,
      judge_rationale: null,
      error: null,
    },
  ],
  unmeasured_metrics: ["qa_metrics", "judge_groundedness", "judge_answer_quality"],
};

export const sampleGDriveStatusConnected: GoogleDriveAuthStatus = {
  configured: true,
  connected: true,
  account_email: "operator@example.com",
  account_name: "Operator",
  redirect_uri: "http://localhost:3000/api/v1/connectors/gdrive/auth/callback",
  scopes: ["https://www.googleapis.com/auth/drive.readonly"],
};

export const sampleGDriveStatusDisconnected: GoogleDriveAuthStatus = {
  configured: true,
  connected: false,
  account_email: null,
  account_name: null,
  redirect_uri: "http://localhost:3000/api/v1/connectors/gdrive/auth/callback",
  scopes: ["https://www.googleapis.com/auth/drive.readonly"],
};

export const sampleGDriveStatusUnconfigured: GoogleDriveAuthStatus = {
  configured: false,
  connected: false,
  account_email: null,
  account_name: null,
  redirect_uri: "http://localhost:3000/api/v1/connectors/gdrive/auth/callback",
  scopes: ["https://www.googleapis.com/auth/drive.readonly"],
};

export const sampleGDriveFolders: GoogleDriveFolderItem[] = [
  {
    id: "gdrive_folder_12345",
    name: "Research Papers",
    modified_time: "2026-12-01T10:00:00Z",
  },
  {
    id: "gdrive_folder_67890",
    name: "Engineering Specs",
    modified_time: "2026-12-01T11:00:00Z",
  },
];

export const sampleGDriveIngestResponse: IngestResponse = {
  root: "gdrive://gdrive_folder_12345",
  run_id: 9,
  counts: { new: 2, unchanged: 0, skipped: 0, failed: 0 },
  total_passages: 6,
  files: [
    {
      source_path: "Design Spec.docx",
      outcome: "new",
      reason: null,
      passages: 4,
    },
    {
      source_path: "Sub/paper.pdf",
      outcome: "new",
      reason: null,
      passages: 2,
    },
  ],
};
