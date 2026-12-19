import type { TrajectoryPoint } from '@golf/contracts';
import { Canvas, useThree } from '@react-three/fiber';
import { ArrowDownToLine, Crosshair, Flag, LocateFixed, Map, Pause, Play, RotateCcw, ScanLine } from 'lucide-react';
import { Component, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { CourseLandscape } from './CourseLandscape';
import { FlightProfile } from './FlightProfile';
import { flightCorridor, getTrajectoryBounds, groundContact, type CameraMode, type ReplayClock } from './replay';
import { initialCameraPosition, ShotView } from './ShotView';
import './practice-scene.css';

type Props = {
  points: readonly TrajectoryPoint[];
  comparisonPoints?: readonly TrajectoryPoint[];
  units: 'metric' | 'imperial';
  graphics: 'balanced' | 'low';
  wind?: number;
  darkSky?: boolean;
  resetKey?: string;
  ballDiameterMm?: number;
  autoPlay?: boolean;
};

const noPoints: TrajectoryPoint[] = [];
const cameras = [
  { mode: 'tee', label: 'Vue départ', icon: LocateFixed },
  { mode: 'follow', label: 'Suivi', icon: Crosshair },
  { mode: 'side', label: 'Latérale', icon: ScanLine },
  { mode: 'overhead', label: 'Aérienne', icon: Map },
  { mode: 'landing', label: 'Chute', icon: ArrowDownToLine },
] as const;
const seconds = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

class RendererBoundary extends Component<{ children: ReactNode; onError: () => void }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { this.props.onError(); }
  render() { return this.state.failed ? null : this.props.children; }
}

function hasWebGL() {
  try {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('webgl2');
    context?.getExtension('WEBGL_lose_context')?.loseContext();
    return Boolean(context);
  } catch {
    return false;
  }
}

function DetectContextLoss({ onLoss }: { onLoss: () => void }) {
  const { gl } = useThree();
  useEffect(() => {
    const canvas = gl.domElement;
    canvas.addEventListener('webglcontextlost', onLoss);
    return () => canvas.removeEventListener('webglcontextlost', onLoss);
  }, [gl, onLoss]);
  return null;
}

export function PracticeScene({
  points, comparisonPoints = noPoints, units, graphics, wind = 0, darkSky = false, resetKey, ballDiameterMm = 42.67,
  autoPlay = false,
}: Props) {
  const start = points[0]?.t_s ?? 0;
  const end = points.at(-1)?.t_s ?? start;
  const duration = end - start;
  const [webgl, setWebgl] = useState(hasWebGL);
  const [canvasReady, setCanvasReady] = useState(false);
  const ready = canvasReady || !webgl;
  const [mode, setMode] = useState<CameraMode>('tee');
  const [time, setTime] = useState(autoPlay ? start : end);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const clock = useRef<ReplayClock>({ time: autoPlay ? start : end, mode: 'tee' });
  const invalidate = useRef<(() => void) | null>(null);
  const bounds = useMemo(() => getTrajectoryBounds(points, comparisonPoints), [points, comparisonPoints]);
  const extents = flightCorridor(bounds);
  const corridor = useMemo(() => ({ halfWidth: extents.halfWidth, end: extents.end }), [extents.halfWidth, extents.end]);
  const contact = useMemo(() => groundContact(points), [points]);
  const radius = ballDiameterMm / 2000;

  useEffect(() => {
    clock.current.time = autoPlay ? start : end;
    setTime(clock.current.time);
    setPlaying(autoPlay && ready && end > start);
    invalidate.current?.();
  }, [start, end, resetKey, autoPlay, ready]);

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let previous: number | undefined;
    let lastCommit = performance.now();
    const tick = (now: number) => {
      clock.current.time = Math.min(end, clock.current.time + Math.min(0.15, Math.max(0, now - (previous ?? now)) / 1000) * speed);
      invalidate.current?.();
      previous = now;
      if (now - lastCommit > 30 || clock.current.time >= end) {
        setTime(clock.current.time);
        lastCommit = now;
      }
      if (clock.current.time >= end) setPlaying(false);
      else raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, end, speed]);

  const seek = (value: number) => {
    const tolerance = Math.min(1e-4, duration / 10);
    const clamped = value >= end - tolerance ? end
      : value <= start + tolerance ? start : value;
    clock.current.time = clamped;
    setTime(clamped);
    if (clamped === end) setPlaying(false);
    invalidate.current?.();
  };
  const toggle = () => {
    if (playing) {
      setPlaying(false);
      setTime(clock.current.time);
      return;
    }
    if (clock.current.time >= end) seek(start);
    setPlaying(true);
  };
  const changeMode = (next: CameraMode) => {
    clock.current.mode = next;
    setMode(next);
    invalidate.current?.();
  };
  const loseContext = useCallback(() => {
    invalidate.current = null;
    setWebgl(false);
  }, []);
  const safeTime = Math.max(start, Math.min(time, end));
  const atEnd = safeTime >= end;
  const canReplay = duration > 0;
  const replayLabel = playing ? 'Pause' : atEnd ? 'Rejouer' : 'Lire';
  const ReplayIcon = playing ? Pause : atEnd ? RotateCcw : Play;

  return <section className="practice-scene" aria-label="Simulation de la frappe">
    <div className="course-window">
      {webgl ? <RendererBoundary onError={loseContext}>
        <Canvas className="course-renderer" aria-label="Practice de golf en 3D" role="img"
          camera={{ position: initialCameraPosition, fov: 46, near: 0.07, far: 2200 }}
          frameloop="demand" onCreated={(state) => { invalidate.current = state.invalidate; setCanvasReady(true); }}
          dpr={graphics === 'low' ? 0.85 : [1, 1.35]} shadows={graphics !== 'low'}
          gl={{ alpha: false, antialias: true, powerPreference: 'high-performance' }}>
          <DetectContextLoss onLoss={loseContext} />
          <CourseLandscape units={units} graphics={graphics} wind={wind} darkSky={darkSky} corridor={corridor} />
          <ShotView points={points} comparison={comparisonPoints} clock={clock} bounds={bounds} radius={radius} />
        </Canvas>
      </RendererBoundary> : <FlightProfile points={points} comparison={comparisonPoints} time={safeTime} bounds={bounds} units={units} />}
      {webgl && <div className="course-tools" aria-label="Angle de caméra" role="group">
        {cameras.map(({ mode: value, label, icon: Icon }) => <button key={value} type="button" aria-label={label}
          aria-pressed={mode === value} title={label} disabled={(value === 'follow' && !points.length) || (value === 'landing' && !contact)}
          onClick={() => changeMode(value)}>
          <Icon aria-hidden="true" size={16} /><span>{label}</span>
        </button>)}
      </div>}
      {(!autoPlay && points.length > 0 || comparisonPoints.length > 0) && <div className="course-trace-key" aria-label="Légende des tracés">
        {points.length > 0 && <span><i />Frappe sélectionnée</span>}
        {comparisonPoints.length > 0 && <span className="course-compare-key"><i />Comparaison</span>}
      </div>}
    </div>
    <div className="course-transport">
      {autoPlay && atEnd ? <span className="course-play flight-end" role="img" aria-label="Fin de la trajectoire">
        <Flag size={17} aria-hidden="true" /><span>Fin</span>
      </span> : <button type="button" className="course-play" onClick={toggle} disabled={!canReplay} aria-label={replayLabel}>
        <ReplayIcon aria-hidden="true" size={16} /><span>{replayLabel}</span>
      </button>}
      <input type="range" min={start} max={canReplay ? end : 1} step="any" value={safeTime}
        aria-label="Temps du replay" disabled={!canReplay}
        onChange={(event) => seek(Number(event.target.value))}
        onKeyDown={(event) => {
          if (event.key === 'Home' || event.key === 'End') {
            event.preventDefault();
            seek(event.key === 'End' ? end : start);
          }
        }}
        aria-valuetext={canReplay ? `${seconds.format(safeTime - start)} secondes` : 'Frappe indisponible'} />
      <span className="course-timecode" aria-label="Temps écoulé et durée">
        {canReplay ? `${seconds.format(safeTime - start)} / ${seconds.format(duration)} s` : '— s'}
      </span>
      {autoPlay ? <button className="restart-flight" type="button" onClick={() => { seek(start); setPlaying(true); }}>
        <RotateCcw size={17} /> Rejouer la trajectoire
      </button> : <select aria-label="Vitesse du replay" value={speed} disabled={!canReplay}
        onChange={(event) => setSpeed(Number(event.target.value))}>
        <option value="0.25">0,25×</option><option value="0.5">0,5×</option>
        <option value="1">1×</option><option value="2">2×</option>
      </select>}
    </div>
  </section>;
}
