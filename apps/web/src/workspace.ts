import { useCallback, useEffect, useRef, useState } from 'react';
import type { Calibration, Club, Session, Shot, ShotSummary } from '@golf/contracts';
import { api, errorMessage } from './api';

export type Workspace = {
  sessions: Session[];
  clubs: Club[];
  calibrations: Calibration[];
  shots: ShotSummary[];
  connection: 'loading' | 'ready' | 'error';
  error: string | null;
  refresh: () => Promise<void>;
};

export function useWorkspace(): Workspace {
  const [snapshot, setSnapshot] = useState<Pick<Workspace, 'sessions' | 'clubs' | 'calibrations' | 'shots'>>({
    sessions: [], clubs: [], calibrations: [], shots: [],
  });
  const [connection, setConnection] = useState<Workspace['connection']>('loading');
  const [error, setError] = useState<string | null>(null);
  const requestId = useRef(0);

  const refresh = useCallback(async () => {
    const id = ++requestId.current;
    try {
      const [sessions, clubs, calibrations, shots] = await Promise.all([
        api.sessions(), api.clubs(), api.calibrations(), api.shots(),
      ]);
      if (id !== requestId.current) return;
      setSnapshot({ sessions, clubs, calibrations, shots });
      setConnection('ready');
      setError(null);
    } catch (failure) {
      if (id !== requestId.current) return;
      setConnection('error');
      setError(errorMessage(failure));
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);
  return { ...snapshot, connection, error, refresh };
}

export function shotPending(shot: { status: ShotSummary['status'] } | null) {
  return shot !== null && (shot.status === 'queued' || shot.status === 'running');
}

export function useShot(id: string, onComplete?: () => Promise<void>) {
  const [shot, setShot] = useState<Shot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const replaceShot = useCallback((next: Shot) => {
    setShot((current) => current?.id === next.id && current.revision <= next.revision ? next : current);
  }, []);
  useEffect(() => {
    setShot(null);
    setError(null);
    if (!id) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function read() {
      try {
        const next = await api.shot(id, controller.signal);
        if (controller.signal.aborted) return;
        setShot(next);
        if (shotPending(next)) {
          timer = setTimeout(() => { void read(); }, 500);
        } else {
          await onComplete?.();
        }
      } catch (failure) {
        if (!controller.signal.aborted) setError(errorMessage(failure));
      }
    }
    void read();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, onComplete]);
  return { shot: shot?.id === id ? shot : null, error, setShot: replaceShot };
}
