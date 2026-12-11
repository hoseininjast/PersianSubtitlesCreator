import type { Cue, CueResponse, Job, SystemInfo } from "./types";

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) message = payload.detail;
    } catch {
      // Keep the HTTP status when the response is not JSON.
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export function getSystem(): Promise<SystemInfo> {
  return request<SystemInfo>("/api/system");
}

export function getJobs(): Promise<Job[]> {
  return request<Job[]>("/api/jobs");
}

export function getJob(jobId: string): Promise<Job> {
  return request<Job>(`/api/jobs/${jobId}`);
}

export function createJob(form: FormData): Promise<Job> {
  return request<Job>("/api/jobs", { method: "POST", body: form });
}

export function cancelJob(jobId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/api/jobs/${jobId}/cancel`, { method: "POST" });
}

export function resumeJob(jobId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/api/jobs/${jobId}/resume`, { method: "POST" });
}

export function getCues(jobId: string, itemId: string): Promise<CueResponse> {
  return request<CueResponse>(`/api/jobs/${jobId}/items/${itemId}/cues`);
}

export function saveCues(
  jobId: string,
  itemId: string,
  cues: Cue[],
): Promise<CueResponse> {
  return request<CueResponse>(`/api/jobs/${jobId}/items/${itemId}/cues`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cues }),
  });
}

export function deleteJob(jobId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/api/jobs/${jobId}`, { method: "DELETE" });
}
