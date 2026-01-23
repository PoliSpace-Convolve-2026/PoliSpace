/**
 * REST API client for PoliSpace backend
 */

import {
  CaseInfoResponse,
  CaseListResponse,
  EmergencyStateResponse,
  SummaryResponse,
  SimilarCasesResponse,
  MessageResponse,
  ResourceResponse,
  EvidenceResponse,
  InvestigationUpdateResponse,
  ActionResponse,
  AlertResponse,
  KnowledgeGraphResponse,
  SearchSimilarCasesResponse,
  HealthResponse,
  ErrorResponse,
  SendMessageRequest,
  SearchSimilarCasesRequest,
  EvidenceType,
  Role,
  EvidenceFileResponse,
  // Location Map types
  BoundingBoxResponse,
  LocationResponse,
  MapResourceResponse,
  LocationSearchResponse,
  MapDataResponse,
} from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

class APIError extends Error {
  constructor(
    public status: number,
    public detail: string,
    public errorCode?: string
  ) {
    super(detail);
    this.name = "APIError";
  }
}

async function fetchAPI<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_URL}${endpoint}`;

  try {
    const response = await fetch(url, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
    });

    if (!response.ok) {
      let errorDetail = "Request failed";
      try {
        const errorData: ErrorResponse = await response.json();
        errorDetail = errorData.detail;
      } catch {
        errorDetail = response.statusText;
      }
      throw new APIError(response.status, errorDetail);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof APIError) {
      throw error;
    }
    throw new Error(`Network error: ${error}`);
  }
}

// Health Check
export async function checkHealth(): Promise<HealthResponse> {
  return fetchAPI<HealthResponse>("/api/health");
}

// Case Management
export async function createNewCase(): Promise<EmergencyStateResponse> {
  return fetchAPI<EmergencyStateResponse>("/api/cases/new", {
    method: "POST",
  });
}

export async function listCases(limit = 50): Promise<CaseListResponse> {
  return fetchAPI<CaseListResponse>(`/api/cases?limit=${limit}`);
}

export async function getCaseInfo(caseId: string): Promise<CaseInfoResponse> {
  return fetchAPI<CaseInfoResponse>(`/api/cases/${caseId}/info`);
}

export async function getCaseState(
  caseId: string
): Promise<EmergencyStateResponse> {
  return fetchAPI<EmergencyStateResponse>(`/api/cases/${caseId}/state`);
}

export async function getCaseSummary(
  caseId: string,
  role: Role
): Promise<SummaryResponse> {
  return fetchAPI<SummaryResponse>(`/api/cases/${caseId}/summary?role=${role}`);
}

export async function getSimilarCases(
  caseId: string,
  limit = 3
): Promise<SimilarCasesResponse> {
  return fetchAPI<SimilarCasesResponse>(
    `/api/cases/${caseId}/similar?limit=${limit}`
  );
}

// Emergency Calls
export async function startCall(
  caseId: string
): Promise<EmergencyStateResponse> {
  return fetchAPI<EmergencyStateResponse>(`/api/calls/${caseId}/start`, {
    method: "POST",
  });
}

export async function sendMessage(
  caseId: string,
  message: string
): Promise<EmergencyStateResponse> {
  const request: SendMessageRequest = { message };
  return fetchAPI<EmergencyStateResponse>(`/api/calls/${caseId}/message`, {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export async function endCall(caseId: string): Promise<EmergencyStateResponse> {
  return fetchAPI<EmergencyStateResponse>(`/api/calls/${caseId}/end`, {
    method: "POST",
  });
}

export async function getMessages(caseId: string): Promise<MessageResponse[]> {
  return fetchAPI<MessageResponse[]>(`/api/calls/${caseId}/messages`);
}

export async function getResources(
  caseId: string
): Promise<ResourceResponse[]> {
  return fetchAPI<ResourceResponse[]>(`/api/calls/${caseId}/resources`);
}

export async function getAuthorities(caseId: string): Promise<string[]> {
  return fetchAPI<string[]>(`/api/calls/${caseId}/authorities`);
}

// Workflow Logs - fetch updates from background processes
export interface WorkflowLogsResponse {
  case_id: string;
  has_updates: boolean;
  resources_allocated: ResourceResponse[];
  authorities_alerted: string[];
  investigation_updates: InvestigationUpdateResponse[];
  summaries: Record<string, string>;
  workflow_complete: boolean;
  last_updated: string | null;
}

export async function getWorkflowLogs(caseId: string): Promise<WorkflowLogsResponse> {
  return fetchAPI<WorkflowLogsResponse>(`/api/calls/${caseId}/workflow-logs`);
}

// Evidence Management
export async function submitEvidence(
  caseId: string,
  evidenceType: EvidenceType,
  description: string,
  file?: File
): Promise<EmergencyStateResponse> {
  const formData = new FormData();
  formData.append("evidence_type", evidenceType);
  formData.append("description", description);
  if (file) {
    formData.append("file", file);
  }

  const url = `${API_URL}/api/cases/${caseId}/evidence`;
  const response = await fetch(url, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    let errorDetail = "Request failed";
    try {
      const errorData: ErrorResponse = await response.json();
      errorDetail = errorData.detail;
    } catch {
      errorDetail = response.statusText;
    }
    throw new APIError(response.status, errorDetail);
  }

  return await response.json();
}

export async function getEvidenceList(
  caseId: string
): Promise<EvidenceResponse[]> {
  return fetchAPI<EvidenceResponse[]>(`/api/cases/${caseId}/evidence`);
}

export async function getEvidenceMetadata(
  evidenceId: string
): Promise<EvidenceFileResponse> {
  return fetchAPI<EvidenceFileResponse>(`/api/evidence/${evidenceId}`);
}

export async function downloadEvidenceFile(evidenceId: string): Promise<Blob> {
  const url = `${API_URL}/api/evidence/${evidenceId}/file`;
  const response = await fetch(url);

  if (!response.ok) {
    throw new APIError(response.status, "Failed to download file");
  }

  return await response.blob();
}

// Investigation
export async function getInvestigationUpdates(
  caseId: string
): Promise<InvestigationUpdateResponse[]> {
  return fetchAPI<InvestigationUpdateResponse[]>(
    `/api/cases/${caseId}/investigation/updates`
  );
}

// Actions & Alerts
export async function getActions(caseId: string): Promise<ActionResponse[]> {
  return fetchAPI<ActionResponse[]>(`/api/cases/${caseId}/actions`);
}

export async function getAlerts(caseId: string): Promise<AlertResponse[]> {
  return fetchAPI<AlertResponse[]>(`/api/cases/${caseId}/alerts`);
}

// Knowledge Graph
export async function getCaseKnowledgeGraph(
  caseId: string
): Promise<KnowledgeGraphResponse> {
  return fetchAPI<KnowledgeGraphResponse>(`/api/graph/case/${caseId}`);
}

export async function getAllKnowledgeGraph(): Promise<KnowledgeGraphResponse> {
  return fetchAPI<KnowledgeGraphResponse>("/api/graph/all");
}

// Similar Case Search
export async function searchSimilarCases(
  caseId: string,
  request: SearchSimilarCasesRequest
): Promise<SearchSimilarCasesResponse> {
  return fetchAPI<SearchSimilarCasesResponse>(
    `/api/cases/${caseId}/search/similar`,
    {
      method: "POST",
      body: JSON.stringify(request),
    }
  );
}

// Voice Agent API
export async function submitVoiceTranscript(
  caseId: string,
  payload: {
    location?: string;
    emergency_type?: string;
    transcript: Array<{ speaker: string; text: string; isComplete: boolean }>;
    audio_context: {
      emotionalTone?: string;
      backgroundSounds?: string[];
      urgencyIndicators?: string[];
    };
    timestamp?: string;
    trigger_dispatch?: boolean;  // True when enough info to trigger thinking LLM during call
    end_call?: boolean;          // True when voice session ends to store embeddings and run workflow
  }
): Promise<EmergencyStateResponse> {
  // Basic client-side validation & normalization to reduce 422s
  if (!caseId || typeof caseId !== "string") {
    throw new Error("submitVoiceTranscript: missing caseId");
  }

  if (!payload || typeof payload !== "object") {
    throw new Error("submitVoiceTranscript: missing payload");
  }

  const normalized: Record<string, unknown> = { ...payload };

  // Ensure transcript is an array
  if (!Array.isArray(normalized.transcript)) {
    throw new Error("submitVoiceTranscript: transcript must be an array");
  }

  // Ensure audio_context exists and is an object (not an array)
  if (!normalized.audio_context || typeof normalized.audio_context !== "object" || Array.isArray(normalized.audio_context)) {
    normalized.audio_context = {};
  }

  // Ensure timestamp is present and ISO formatted
  if (!normalized.timestamp) {
    normalized.timestamp = new Date().toISOString();
  } else if (typeof normalized.timestamp === "string") {
    // Try to coerce to ISO string if it's a Date
    try {
      const d = new Date(normalized.timestamp);
      if (isNaN(d.getTime())) {
        normalized.timestamp = new Date().toISOString();
      } else {
        normalized.timestamp = d.toISOString();
      }
    } catch {
      normalized.timestamp = new Date().toISOString();
    }
  } else {
    // If it's not a string, try to convert it to ISO format
    normalized.timestamp = new Date().toISOString();
  }

  const body = {
    case_id: caseId,
    ...normalized,
  };

  const res = await fetchAPI<EmergencyStateResponse>(
    `/api/calls/${caseId}/voice-transcript`,
    {
      method: "POST",
      body: JSON.stringify(body),
    }
  ).catch((err) => {
    // Surface fetchAPI errors to caller with more context
    console.error("submitVoiceTranscript error:", err);
    throw err;
  });

  return res;
}

// Location Map API
export async function getMapData(
  locationLimit = 100
): Promise<MapDataResponse> {
  return fetchAPI<MapDataResponse>(`/api/map/data?location_limit=${locationLimit}`);
}

export async function getBoundingBox(): Promise<BoundingBoxResponse> {
  return fetchAPI<BoundingBoxResponse>("/api/map/bounding-box");
}

export async function getAllLocations(
  limit = 100
): Promise<LocationResponse[]> {
  return fetchAPI<LocationResponse[]>(`/api/map/locations?limit=${limit}`);
}

export async function getAllResourcesWithCoordinates(): Promise<
  MapResourceResponse[]
> {
  return fetchAPI<MapResourceResponse[]>("/api/map/resources");
}

export async function searchSimilarLocations(
  query: string,
  topK = 5
): Promise<LocationSearchResponse> {
  return fetchAPI<LocationSearchResponse>("/api/map/search/locations", {
    method: "POST",
    body: JSON.stringify({ query, top_k: topK }),
  });
}

export { APIError };
