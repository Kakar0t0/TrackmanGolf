import { ArrowRight, Check, ChevronDown, CircleAlert, CloudUpload, FileVideo, Plus, SlidersHorizontal, X } from 'lucide-react';
import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import type { Shot } from '@golf/contracts';
import { api, errorMessage } from '../api';
import { Feedback, OriginTag } from '../components/ui';
import { metricLabels, metricUnit, statusLabel } from '../format';
import { useWorkspaceState } from '../state';
import { shotPending, useShot, type Workspace } from '../workspace';
import './practice.css';

const Scene = lazy(() => import('../simulation/PracticeScene').then(({ PracticeScene }) => ({ default: PracticeScene })));
const stages = ['Analyse de la vidéo', 'Détection de la balle', 'Calcul des paramètres', 'Simulation de la trajectoire'];

function ClubIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" width="23" height="23" aria-hidden="true">
    <path d="M17 2 9 17m9-14-2-1-2 4 2 1zM9 17l-5-1q-2 0-2 2l1 2q1 2 4 1l4-1q1-1-2-3Z" />
    <circle cx="18.5" cy="18.5" r="2.5" />
  </svg>;
}

function validateFile(file: File | null) {
  if (!file) return '';
  if (!/\.(mp4|mov)$/i.test(file.name)) return 'Choisissez une vidéo MP4 ou MOV.';
  if (!file.size) return 'Le fichier est vide. Choisissez une autre vidéo.';
  if (file.size > 400 * 1024 ** 2) return 'La vidéo est trop volumineuse. Raccourcissez-la à moins de 400 Mio.';
  return '';
}

function Start({ workspace }: { workspace: Workspace }) {
  const navigate = useNavigate();
  const selectShot = useWorkspaceState((state) => state.selectShot);
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [club, setClub] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const invalid = validateFile(file);
  const blocked = invalid || (workspace.connection === 'error' ? 'Rétablissez la connexion au moteur pour continuer.'
    : !file ? club ? 'Importez une vidéo pour continuer.' : 'Importez une vidéo et choisissez votre club.'
      : !club ? 'Choisissez le club utilisé pour cette frappe.' : '');
  function choose(next: File | null) {
    setError('');
    setFile(next);
    if (input.current) input.current.value = '';
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (blocked || !file || busy) return;
    const body = new FormData();
    body.set('file', file);
    body.set('club_id', club);
    setError('');
    setBusy(true);
    try {
      const ticket = await api.analyze(body);
      selectShot(ticket.id, ticket.session_id);
      navigate(`/practice/${ticket.id}`);
      void workspace.refresh();
    } catch (failure) {
      setError(errorMessage(failure));
      setBusy(false);
    }
  }
  if (busy) return <Progress value={0} />;
  return <form className="start-shot appear" onSubmit={submit} aria-labelledby="new-shot">
    <h1 id="new-shot">Nouvelle <em>frappe</em></h1>
    <div className={`clip-box${dragging ? ' drag-in' : ''}${invalid ? ' invalid' : ''}${file ? ' chosen' : ''}`}
      onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        if (event.dataTransfer.files.length) choose(event.dataTransfer.files[0]);
      }}>
      <label>
        <input ref={input} type="file" name="file" aria-label="Vidéo de frappe" accept=".mp4,.mov,video/mp4,video/quicktime"
          onChange={(event) => choose(event.target.files?.[0] ?? null)} />
        {file ? <FileVideo size={32} /> : <CloudUpload size={36} strokeWidth={1.7} />}
        <strong>{file?.name ?? 'Importer une vidéo'}</strong>
        <small>{file ? 'Choisir une autre vidéo' : <><span>Glissez ici ou cliquez pour choisir · </span>MP4 ou MOV</>}</small>
      </label>
      {file && <button type="button" className="remove-file" aria-label="Retirer la vidéo" onClick={() => choose(null)}><X size={20} /></button>}
    </div>
    <label className="pick-club">
      <ClubIcon />
      <select aria-label="Club utilisé" name="club_id" value={club} required onChange={(event) => setClub(event.target.value)}>
        <option value="" disabled>Choisir un club</option>
        {workspace.clubs.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
      <ChevronDown size={20} />
    </label>
    <button className="swing-button" type="submit" disabled={Boolean(blocked)} aria-describedby="ready">
      Analyser ma frappe <ArrowRight size={21} />
    </button>
    <p id="ready" className={invalid || error ? 'start-error' : 'start-tip'} role={invalid || error ? 'alert' : undefined}
      aria-live="polite">{invalid || error || blocked}
    </p>
  </form>;
}

function Progress({ value, onCancel }: { value: number; onCancel?: () => void }) {
  const step = value < 0.15 ? 0 : value < 0.8 ? 1 : value < 0.92 ? 2 : 3;
  return <section className="shot-progress appear" aria-label="Analyse en cours">
    <p className="shot-kicker">Votre frappe</p>
    <h1 aria-live="polite">{stages[step]}</h1>
    <progress aria-label="Progression de l’analyse" value={value} max={1} />
    <ol>{stages.map((label, index) => <li key={label} aria-current={index === step ? 'step' : undefined} className={index < step ? 'done' : ''}>
      <span>{index < step ? <Check size={17} /> : index + 1}</span>{label}
    </li>)}</ol>
    {onCancel && <button className="button secondary" onClick={onCancel}>Annuler</button>}
  </section>;
}

const mainMetrics = ['total_m', 'carry_m', 'speed_m_s', 'angle_deg', 'apex_m', 'flight_time_s', 'lateral_m'];
const names: Record<string, string> = { speed_m_s: 'Vitesse de balle', angle_deg: 'Angle de lancement' };

function explanation(shot: Shot) {
  const vision = shot.vision;
  if (shot.status === 'cancelled') return 'Analyse annulée. Vous pouvez choisir une autre vidéo.';
  if (shot.error) return shot.error;
  if (!vision) return 'Impossible de lire la vidéo. Essayez le fichier original.';
  if (vision.quality.dark) return 'La vidéo est trop sombre. Éclairez la balle et filmez de côté.';
  if (vision.quality.unstable) return 'Le téléphone bouge. Posez-le sur un support stable et filmez de côté.';
  if (vision.quality.departure_candidate) return vision.reason;
  if (vision.reason_code === 'inadequate_track') return 'La balle disparaît trop vite. Filmez au ralenti, de côté, en laissant de la place devant elle.';
  if (vision.reason_code === 'no_ball_reference') return 'La balle n’est pas assez visible. Cadrez-la avant de frapper et filmez de côté.';
  if (vision.reason) return vision.reason;
  if (vision.launch) return shot.metrics.carry_m?.quality[0];
  return vision.measurement_issues?.[0]?.message ?? 'Filmez de côté en laissant la balle visible avant et après le départ.';
}

function ObservedFrame({ shot }: { shot: Shot }) {
  const vision = shot.vision!;
  const points = vision.frames.filter((frame) => frame.accepted && frame.point_px);
  const current = points[Math.min(2, points.length - 1)];
  const candidate = vision.quality.departure_candidate;
  const { width, height } = vision.metadata;
  const [failed, setFailed] = useState(false);
  if (failed) return <Feedback text="L’image de la vidéo n’est plus disponible." error />;
  return <figure className="observed-preview">
    <div style={{ aspectRatio: `${width} / ${height}` }}>
      <img src={`/api/shots/${shot.id}/frames/${current?.index ?? candidate?.interval_frames[0] ?? 0}`} alt="Image originale de la frappe" onError={() => setFailed(true)} />
      {candidate && <svg viewBox={`0 0 ${width} ${height}`} aria-label="Balle probable avant le départ" role="img">
        <circle cx={candidate.start_px[0]} cy={candidate.start_px[1]} r={Math.max(width / 65, candidate.diameter_px)}
          fill="none" stroke="#ddff68" strokeWidth={width / 400} />
      </svg>}
      {current?.point_px && vision.observed && <svg viewBox={`0 0 ${width} ${height}`} aria-label="Trajectoire observée" role="img">
        <polyline fill="none" stroke="#ddff68" strokeWidth={width / 330} points={[vision.observed.start_px, ...points.map((frame) => frame.point_px)].join(' ')} />
        <circle cx={current.point_px[0]} cy={current.point_px[1]} r={Math.max(width / 65, vision.observed.diameter_px ?? 0)} fill="none" stroke="white" strokeWidth={width / 400} />
      </svg>}
    </div>
    {points.length > 0 && <figcaption>{points.length} images de la balle en mouvement · Tracé observé</figcaption>}
    {candidate && <figcaption>Balle probable avant le départ · Image {candidate.interval_frames[0] + 1}</figcaption>}
  </figure>;
}

function Results({ shot, workspace }: { shot: Shot; workspace: Workspace }) {
  const { graphics, units, cloudy } = useWorkspaceState();
  const simulation = shot.simulations.medium;
  const club = workspace.clubs.find((item) => item.id === shot.club_id);
  const diameter = workspace.calibrations.find((item) => item.id === shot.calibration_id)?.camera.ball_diameter_mm;
  const partial = !!(shot.vision?.observed || shot.vision?.quality.departure_candidate) && !simulation;
  const reliability = !simulation ? 'insuffisante pour le vol'
    : shot.vision?.quality.indicator === 'usable' && !shot.vision.automatic ? 'modérée' : 'limitée';
  return <article className="shot-results appear">
    <header className="result-title">
      <div>
        <p className="shot-kicker">{club?.name ?? 'Practice'} {shot.origin === 'SYNTHETIC' && <OriginTag origin={shot.origin} />}</p>
        <h1>{simulation ? 'Votre frappe' : partial ? 'Résultats partiels' : shot.status === 'cancelled' ? 'Analyse annulée'
          : shot.status === 'failed' ? 'Analyse impossible' : 'Frappe non détectée'}</h1>
      </div>
      <Link to="/practice" className="swing-button new-link"><Plus size={19} /> Nouvelle frappe</Link>
    </header>
    {!simulation && <div className="shot-advice" role={shot.status === 'failed' ? 'alert' : 'status'}><CircleAlert size={20} />{explanation(shot)}</div>}
    <div className="result-layout">
      {simulation ? <Suspense fallback={<div className="scene-loading" role="status">Ouverture du practice…</div>}>
        <Scene key={`${shot.id}-${shot.revision}`} points={simulation.points} autoPlay graphics={graphics} units={units}
          darkSky={cloudy} ballDiameterMm={diameter} wind={Math.hypot(shot.simulation_settings?.wind_x_m_s ?? 0, shot.simulation_settings?.wind_z_m_s ?? 0)} />
      </Suspense> : shot.vision ? <ObservedFrame shot={shot} /> : null}
      {shot.vision && <section className="shot-score" aria-label="Résultats de la frappe">
        <p className={`confidence${simulation ? '' : ' insufficient'}`}><i aria-hidden="true" />Fiabilité {reliability}</p>
        <dl>{mainMetrics.map((key) => {
          const metric = shot.metrics[key];
          const unit = metricUnit(metric?.unit ?? '', units);
          const value = metric?.value != null ? (metric.value * unit.factor).toLocaleString('fr-FR', {
            maximumFractionDigits: key === 'angle_deg' || key === 'flight_time_s' ? 1 : 0,
          }) : null;
          return <div key={key} className={value != null ? metric.status.toLowerCase() : 'unavailable'}>
            <dt>{names[key] ?? metricLabels[key]}</dt>
            <dd>{value != null ? <>
              <strong>{value} <small>{unit.label}</small></strong>
              <span>{statusLabel[metric.status]}</span>
            </> : <span>Indisponible</span>}</dd>
          </div>;
        })}</dl>
        <p className="score-hint">{simulation ? (shot.metrics.backspin_rpm?.status === 'ESTIMATED'
          ? 'Vol simulé à partir de la vue de côté et d’une rotation estimée selon le club.' : 'Vol simulé avec la rotation du mode expert.') : 'La simulation demande une vitesse et un angle fiables ainsi qu’une hypothèse de rotation.'}
          {shot.metrics.lateral_m?.value == null && ' La vue de côté ne permet pas de mesurer la déviation.'}</p>
      </section>}
    </div>
    <footer className="result-links">
      <Link to="/historique"><Check size={16} /> Enregistrée dans l’historique</Link>
      <Link to="/expert"><SlidersHorizontal size={16} /> Détails en mode expert</Link>
    </footer>
  </article>;
}

export function PracticePage({ workspace }: { workspace: Workspace }) {
  const { id } = useParams();
  const { shot, error } = useShot(id ?? '', workspace.refresh);
  const selectShot = useWorkspaceState((state) => state.selectShot);
  const [cancelError, setCancelError] = useState('');
  useEffect(() => {
    if (shot) selectShot(shot.id, shot.session_id);
  }, [shot?.id, shot?.session_id, selectShot]);
  if (!id) return <Start workspace={workspace} />;
  if (error) return <section className="stack"><Feedback text={error} error /><Link to="/practice" className="button primary fit">Nouvelle frappe</Link></section>;
  if (!shot || shotPending(shot)) return <>
    <Progress value={shot?.progress ?? 0} onCancel={shot ? () => {
      void api.cancel(id).catch((failure) => setCancelError(errorMessage(failure)));
    } : undefined} />
    {cancelError && <Feedback text={cancelError} error />}
  </>;
  return <Results key={shot.id} shot={shot} workspace={workspace} />;
}
