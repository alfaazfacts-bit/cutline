import type { AppSettings, ClipItem, ExportRecord, ProjectDetail, ProjectSummary } from './types';

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || data.error || msg;
    } catch {
      // ignore non-json
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  health: () => request<{ ok: boolean; ffmpeg: boolean; ytdlp: boolean }>('/api/health'),

  listProjects: () => request<{ projects: ProjectSummary[] }>('/api/projects'),
  getProject: (id: string) => request<ProjectDetail>(`/api/projects/${id}`),
  restoreDemo: () => request<ProjectDetail>('/api/projects/demo', { method: 'POST' }),
  deleteProject: (id: string) => request<{ deleted: boolean }>(`/api/projects/${id}`, { method: 'DELETE' }),

  uploadVideo: (file: File, title?: string, prompt?: string) => {
    const fd = new FormData();
    fd.append('file', file);
    if (title) fd.append('title', title);
    if (prompt) fd.append('prompt', prompt);
    return request<ProjectDetail>('/api/projects/upload', { method: 'POST', body: fd });
  },

  importUrl: (url: string, title?: string, prompt?: string) =>
    request<ProjectDetail>('/api/projects/import-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, title, prompt }),
    }),

  findClips: (projectId: string, prompt?: string, replaceExisting = false) =>
    request<{ clips: ClipItem[]; added: number }>(`/api/projects/${projectId}/find-clips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt, replaceExisting }),
    }),

  updateTranscript: (projectId: string, text: string) =>
    request<ProjectDetail>(`/api/projects/${projectId}/transcript`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }),

  createClip: (projectId: string, payload: Partial<ClipItem>) =>
    request<ClipItem>(`/api/projects/${projectId}/clips`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  updateClip: (projectId: string, clipId: string, payload: Partial<ClipItem>) =>
    request<ClipItem>(`/api/projects/${projectId}/clips/${clipId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteClip: (projectId: string, clipId: string) =>
    request<{ deleted: boolean }>(`/api/projects/${projectId}/clips/${clipId}`, { method: 'DELETE' }),

  exportClip: (
    projectId: string,
    clipId: string,
    options: {
      aspectRatio?: string;
      quality?: '1080p' | '720p';
      layout?: string;
      focusX?: number;
      burnCaptions?: boolean;
      captionStyle?: string;
      highlightColor?: string;
      captionPosition?: string;
      fontSizeMult?: number;
      burnHookTitle?: boolean;
      hookTitle?: string;
    }
  ) =>
    request<ExportRecord>(`/api/projects/${projectId}/clips/${clipId}/export`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(options),
    }),

  listExports: () => request<{ exports: ExportRecord[] }>('/api/exports'),
  getExport: (exportId: string) => request<ExportRecord>(`/api/exports/${exportId}`),

  subtitleUrl: (projectId: string, clipId: string, fmt: 'srt' | 'vtt' | 'fcpxml') =>
    `/api/projects/${projectId}/clips/${clipId}/subtitles/${fmt}`,

  batchZip: async (projectId: string, clipIds: string[]) => {
    const res = await fetch('/api/exports/batch-zip', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ projectId, clipIds }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || 'Batch download failed');
    }
    return res.blob();
  },

  getSettings: () => request<AppSettings>('/api/settings'),
  updateSettings: (patch: Partial<AppSettings>) =>
    request<AppSettings>('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    }),
};

export function formatTime(sec: number, showTenths = false): string {
  const s = Math.max(0, sec || 0);
  const mins = Math.floor(s / 60);
  const rem = Math.floor(s % 60);
  if (!showTenths) {
    return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
  }
  const tenths = Math.floor((s - Math.floor(s)) * 10);
  return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}.${tenths}`;
}

export function formatBytes(bytes?: number): string {
  if (!bytes) return '—';
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
