/** Identity is independent of the read-only public-snapshot data contract. */
export interface SessionUser {
  issuer: string;
  subject: string;
  display_name: string;
  roles: string[];
}

export type SessionResponse = { runtime_enabled?: boolean } & ({
  mode: 'public' | 'oidc';
  authenticated: false;
  user: null;
  csrf_token: null;
  expires_at: null;
} | {
  mode: 'oidc';
  authenticated: true;
  user: SessionUser;
  csrf_token: string;
  expires_at: string;
});

/** Presentation contract for the read-only public-snapshot API, version 1. */
export interface Meta {
  api_version: '1';
  mode: 'public_snapshot';
  read_only: true;
  live: false;
  loaded_at: string;
  source_revision: string | null;
  source_revision_verified: boolean;
}

export interface SourceRef {
  path: string;
  sha256: string;
  revision: string | null;
  url: string | null;
}

export interface StoredTrust {
  effective_level?: string;
  assessment_status?: string;
  verified_at?: string;
  replay?: string;
  check_summary?: Record<string, number>;
}

export interface OfficialResult {
  status: string;
  pipeline_run_id: string;
  pipeline_run_attempt?: number;
  commit_id: string;
  generated_at: string;
  governance_baseline_ref?: string;
  architecture_baseline_ref?: string;
  source_file?: string;
  control_evaluation_summary?: Record<string, number>;
  architecture_summary?: Record<string, number>;
  trust?: StoredTrust | null;
  source: SourceRef;
}

export interface StoredRun {
  id: string;
  attempt: number;
  commit: string;
  branch?: string;
  event?: string;
  created_at?: string;
  updated_at: string;
}

export interface MeasuredSummary {
  run: StoredRun;
  reference_baseline: string;
  profile: string;
  enforcement: string;
  official_compliance_result: boolean;
  production_approval: boolean;
  risk_acceptance: boolean;
  summary: Record<string, number>;
  evidence_binding: string;
  source: SourceRef;
}

export interface StoredControl {
  control_id: string;
  title: string;
  assessment: string;
  evidence_refs: string[];
  observation: string;
  remaining: string;
  tools: string[];
}

export interface EvidenceSource {
  ref: string;
  artifact_id: string;
  bytes: number;
  sha256: string;
  verification: string;
}

export interface AssuranceEvidence {
  evidence_type?: string;
  status?: string;
  effective_level?: string;
  content_integrity?: string;
  provenance?: string;
  replay?: string;
  freshness?: { result?: string; policy_id?: string };
  typed_source_file?: string;
}

export interface StoredAssuranceControl {
  control_id: string;
  effective_level?: string;
  coverage?: string;
  content_integrity?: string;
  provenance?: string;
  replay?: string;
  custody?: string;
  attestation?: string;
  decision_context?: string;
  subject_binding?: string;
  freshness?: { result?: string; policy_id?: string };
  evidence?: AssuranceEvidence[];
}

export interface RepositorySummary {
  repository_id: string;
  official_results: {
    devsecops: OfficialResult | null;
    architecture: OfficialResult | null;
  };
  measured_l1: MeasuredSummary | null;
}

export interface RepositoryDetail extends RepositorySummary {
  measured_l1: (MeasuredSummary & {
    controls: StoredControl[];
    verification?: Record<string, unknown>;
    assurance_summary?: Record<string, unknown> | null;
  }) | null;
}

export interface RepositoriesResponse { meta: Meta; repositories: RepositorySummary[] }
export interface RepositoryResponse { meta: Meta; repository: RepositoryDetail }
export interface ControlResponse {
  meta: Meta;
  repository_id: string;
  assessment: MeasuredSummary;
  control: StoredControl;
  evidence_sources: EvidenceSource[];
  assurance: StoredAssuranceControl | null;
  assurance_source: SourceRef | null;
}
