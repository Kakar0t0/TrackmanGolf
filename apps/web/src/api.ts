import type { Calibration, Club, Correction, Measurement, Origin, PlaneCalibration, Session, Settings, Shot, ShotSummary } from '@golf/contracts';

function messageFromDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => {
      if (!item || typeof item.msg !== 'string') return 'Valeur invalide.';
      const field = Array.isArray(item.loc) ? item.loc.at(-1) : undefined;
      return field ? `${field} · ${item.msg}` : item.msg;
    }).join(' ');
  }
  return 'Le service local a retourné une erreur.';
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { cache: 'no-store', ...init });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new Error('Le service local est inaccessible. Vérifiez le démarrage de l’application.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(messageFromDetail(body?.detail));
  }
  return response.json() as Promise<T>;
}

function post<T>(path: string, data?: object): Promise<T> {
  if (!data || data instanceof FormData) return request<T>(path, { method: 'POST', body: data });
  return request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

export const api = {
  sessions: () => request<Session[]>('/sessions'),
  clubs: () => request<Club[]>('/clubs'),
  calibrations: () => request<Calibration[]>('/calibrations'),
  shots: () => request<ShotSummary[]>('/shots'),
  queryShots: (search: string, signal?: AbortSignal) =>
    request<ShotSummary[]>(`/shots?${search}`, { signal }),
  shot: (id: string, signal?: AbortSignal) => request<Shot>(`/shots/${id}`, { signal }),
  session: (name: string, origin: Origin) => post<Session>('/sessions', { name, origin }),
  club: (name: string, category: Club['category']) => post<Club>('/clubs', { name, category }),
  calibrate: (data: FormData) => post<Calibration>('/calibrations', data),
  calibratePlane: (id: string, data: PlaneCalibration) =>
    post<Calibration>(`/shots/${id}/calibrations/plane`, data),
  analyze: (data: FormData) => post<ShotSummary>('/shots', data),
  measure: (id: string, data: Measurement) => post<Shot>(`/shots/${id}/measure`, data),
  demo: () => post<ShotSummary>('/demo'),
  cancel: (id: string) => post<ShotSummary>(`/shots/${id}/cancel`),
  correct: (id: string, revision: number, correction: Correction) =>
    post<Shot>(`/shots/${id}/corrections`, { revision, ...correction }),
  simulate: (id: string, revision: number, settings: Settings) =>
    post<Shot>(`/shots/${id}/simulate`, { revision, ...settings }),
};

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Une erreur inattendue est survenue.';
}
