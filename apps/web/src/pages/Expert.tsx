import { ArrowDownToLine, ArrowRight, ChevronRight, Film, FlaskConical, Plus, SlidersHorizontal, UploadCloud, X } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import type { Origin, ScenarioKey, Settings, Shot, ShotMetric, ShotSummary } from '@golf/contracts';
import { api, errorMessage } from '../api';
import { Feedback, OriginTag, PageHeading } from '../components/ui';
import { FrameViewer, initialFrame } from '../components/FrameViewer';
import { MeasurementPanel } from '../components/MeasurementPanel';
import { VideoInspection } from '../components/VideoInspection';
import { date, displayMetric, metricLabels, number, shotStateLabel, statusLabel } from '../format';
import { PracticeScene } from '../simulation/PracticeScene';
import { defaultSettings, useWorkspaceState, type Units } from '../state';
import { shotPending, useShot, type Workspace } from '../workspace';

const scenarioLabels: Record<ScenarioKey, string> = { low: 'Faible', medium: 'Intermédiaire', high: 'Élevée' };
const primaryMetrics = ['speed_m_s', 'angle_deg', 'carry_m', 'total_m', 'apex_m'];

export function ExpertPage({ workspace }: { workspace: Workspace }) {
  const state = useWorkspaceState();
  const [creating, setCreating] = useState(false);
  const [sessionName, setSessionName] = useState('');
  const [sessionOrigin, setSessionOrigin] = useState<Origin>('REAL');
  const [busy, setBusy] = useState('');
  const [failure, setFailure] = useState<{ operation: string; text: string } | null>(null);
  const [scenario, setScenario] = useState<ScenarioKey>('medium');
  const [compareId, setCompareId] = useState('');
  const session = workspace.sessions.find((item) => item.id === state.sessionId);
  const sessionShots = workspace.shots.filter((item) => item.session_id === session?.id);
  const activeSummary = sessionShots.find((item) => item.id === state.shotId) ?? sessionShots[0];
  const activeId = state.shotId || activeSummary?.id || '';
  const { shot, error: detailError, setShot } = useShot(activeId, workspace.refresh);
  const validCompareId = compareId !== activeId && sessionShots.some((item) => item.id === compareId) ? compareId : '';
  const { shot: comparison } = useShot(validCompareId);
  const simulation = shot?.simulations[scenario] ?? shot?.simulations.medium;
  const previous = comparison?.simulations[scenario] ?? comparison?.simulations.medium;
  const ballDiameterMm = workspace.calibrations.find((item) => item.id === shot?.calibration_id)?.camera.ball_diameter_mm;
  const running = shotPending(shot ?? activeSummary ?? null);
  const metadata = shot?.vision?.metadata ?? shot?.media_metadata;

  async function run<T>(label: string, operation: () => Promise<T>, onSuccess: (value: T) => void | Promise<void>) {
    setBusy(label);
    setFailure(null);
    try { await onSuccess(await operation()); }
    catch (error) { setFailure({ operation: label, text: errorMessage(error) }); }
    finally { setBusy(''); }
  }

  async function openShot(ticket: ShotSummary) {
    await workspace.refresh();
    state.selectShot(ticket.id, ticket.session_id);
    setCompareId('');
  }

  function createSession(event: FormEvent) {
    event.preventDefault();
    if (!sessionName.trim()) return;
    void run('session', () => api.session(sessionName.trim(), sessionOrigin), async (created) => {
      await workspace.refresh();
      state.selectSession(created.id);
      setSessionName('');
      setCreating(false);
      setCompareId('');
    });
  }

  return <>
    <PageHeading title="Mode expert">
      {shot && <Link className="button primary" to={`/practice/${shot.id}`}>Voir les résultats <ArrowRight size={16} /></Link>}
      <button className="button secondary" onClick={() => { setCreating(!creating); setFailure(null); }}>
        {creating ? <X size={16} /> : <Plus size={16} />} Nouvelle session
      </button>
      <button className="button secondary" disabled={Boolean(busy) || running} onClick={() => void run('demo', api.demo, openShot)}>
        <FlaskConical size={16} /> {busy === 'demo' ? 'Préparation…' : 'Essai synthétique'}
      </button>
    </PageHeading>
    {creating && <form className="panel inline-form" onSubmit={createSession}>
      <label>Nom de la session<input value={sessionName} onChange={(event) => setSessionName(event.target.value)} maxLength={80}
        placeholder="Practice du soir" required autoFocus /></label>
      <label>Type de session<select value={sessionOrigin} onChange={(event) => setSessionOrigin(event.target.value as Origin)}>
        <option value="REAL">Capture réelle</option><option value="SYNTHETIC">Validation synthétique</option>
      </select></label>
      <button className="button primary" disabled={Boolean(busy)} type="submit">Créer la session</button>
    </form>}
    {detailError && <Feedback text={detailError} error />}
    {failure && failure.operation !== 'measure' && failure.operation !== 'import' && <Feedback text={failure.text} error />}
    <div className={`practice-grid${!shot?.vision && !running ? ' pending-import' : ''}`}>
      <div className="practice-main stack">
        {shot?.vision && !simulation ? <ObservationPanel key={shot.id} shot={shot} /> : simulation && <section className="scene-panel" aria-label="Practice virtuel">
          <PracticeScene points={simulation?.points ?? []} comparisonPoints={previous?.points}
            units={state.units} graphics={state.graphics} darkSky={state.cloudy} ballDiameterMm={ballDiameterMm}
            wind={Math.hypot(shot?.simulation_settings?.wind_x_m_s ?? 0, shot?.simulation_settings?.wind_z_m_s ?? 0)}
            resetKey={`${shot?.id ?? ''}-${shot?.revision ?? ''}-${scenario}`} />
        </section>}
        {metadata && <VideoInspection metadata={metadata} vision={shot?.vision} />}
        <section className="panel metrics-panel" aria-label="Résultats de la frappe">
          <div className="row-between">
            <h2>Résultats de la frappe</h2>
            {shot && <OriginTag origin={shot.origin} />}
          </div>
          {running && shot && <div className="analysis-progress">
            <label htmlFor="analysis-progress">{shot.status === 'queued' ? 'Analyse en attente'
              : shot.media_metadata ? 'Détection et suivi de la balle' : 'Inspection du fichier vidéo'}</label>
            <progress id="analysis-progress" value={shot.progress} max={1} />
            <button type="button" className="button secondary compact" disabled={Boolean(busy)}
              onClick={() => void run('cancel', () => api.cancel(shot.id), () => workspace.refresh())}>Annuler</button>
          </div>}
          {shot?.error && <Feedback text={shot.error} error={shot.status === 'failed'} />}
          {shot?.vision?.reason && <Feedback text={shot.vision.reason} />}
          {!shot && <p className="hint">Importez une vidéo pour afficher le suivi de la balle.</p>}
          <div className="metrics-strip">
            {primaryMetrics.map((key) => {
              const metric = shot?.metrics[key];
              const value = simulation && metric && key in simulation ? { ...metric, value: simulation[key as 'carry_m' | 'total_m' | 'apex_m'] } : metric;
              return <MetricTile key={key} name={metricLabels[key]} metric={value} units={state.units} />;
            })}
          </div>
          {shot?.vision && <div className="result-footer">
            <div className="row-wrap hint">
              <span>{shot.vision.quality.usable_frames} images retenues</span>
              {shot.vision.quality.fit_rmse_m != null && <span>Résidu RMS {number.format(shot.vision.quality.fit_rmse_m * 1000)} mm</span>}
              <span>Qualité {({ usable: 'exploitable', limited: 'limitée', insufficient: 'insuffisante' })[shot.vision.quality.indicator]}</span>
            </div>
            <Link to="/laboratoire" className="text-link">Examiner les images <ArrowRight size={15} /></Link>
          </div>}
        </section>
        {shot?.status === 'completed' && shot.vision && (!shot.vision.launch || shot.vision.automatic) &&
          <MeasurementPanel key={`${shot.id}-${shot.revision}`} shot={shot} workspace={workspace} busy={Boolean(busy)}
            error={failure?.operation === 'measure' ? failure.text : undefined}
            onMeasure={(data) => void run('measure', () => api.measure(shot.id, data), async (next) => {
              setShot(next);
              await workspace.refresh();
            })} />}
        {shot && Object.keys(shot.metrics).length > 0 && <MetricDetails shot={shot} units={state.units} />}
      </div>
      <aside className="practice-side stack">
        <section className="panel stack">
          <h2>Préparer une frappe</h2>
          <label>Session<select value={session?.id ?? ''} onChange={(event) => { state.selectSession(event.target.value); setCompareId(''); }}>
            {!session && <option value="">Choisir une session</option>}
            {workspace.sessions.map((item) => <option key={item.id} value={item.id}>{item.name}{item.origin === 'SYNTHETIC' ? ' · synthétique' : ''}</option>)}
          </select></label>
          {session?.origin === 'SYNTHETIC' && <OriginTag origin="SYNTHETIC" />}
          <ImportShot workspace={workspace} sessionId={session?.id ?? ''}
            error={failure?.operation === 'import' ? failure.text : undefined}
            busy={Boolean(busy) || running} onImport={(data) => void run('import', () => api.analyze(data), openShot)} importing={busy === 'import'} />
        </section>
        {shot && shot.vision?.launch && <section className="panel stack">
          <div className="row-between"><h2>Rotation simulée</h2><SlidersHorizontal size={17} aria-hidden="true" /></div>
          {simulation ? <div className="scenario-list" aria-label="Hypothèse de rotation">
            {(Object.keys(scenarioLabels) as ScenarioKey[]).map((key) => {
              const item = shot.simulations[key];
              const metric = shot.metrics.carry_m;
              const distance = item && metric && displayMetric({ ...metric, value: item.carry_m }, state.units);
              return <button className="scenario-button" type="button" key={key} aria-pressed={key === scenario} disabled={!item} onClick={() => setScenario(key)}>
                <span>{scenarioLabels[key]}<small>{item ? `${number.format(item.spin_rpm)} tr/min` : '—'}</small></span>
                <strong>{distance ? `${distance.value} ${distance.unit}` : '—'}</strong>
              </button>;
            })}
          </div> : <p className="hint">{shot.metrics.carry_m?.quality[0]} Choisissez des hypothèses dans les paramètres pour simuler.</p>}
          <SimulationSettings shot={shot} settings={state.settings} busy={Boolean(busy)} onApply={(settings) =>
            void run('simulate', () => api.simulate(shot.id, shot.revision, settings), async (next) => {
              setShot(next);
              await workspace.refresh();
            })} />
        </section>}
        {session && <section className="panel stack">
          <div className="row-between"><h2>Frappes de la session</h2><span className="hint">{sessionShots.length}</span></div>
          {sessionShots.length === 0 && <p className="hint">Aucune frappe enregistrée.</p>}
          {sessionShots.slice(0, 7).map((item) => <button key={item.id} className="record-button" type="button"
            aria-pressed={item.id === activeId} onClick={() => state.selectShot(item.id, item.session_id)}>
            <span><strong>{workspace.clubs.find((club) => club.id === item.club_id)?.name ?? item.filename}</strong>
              <small>{date.format(new Date(item.created_at))} · {shotStateLabel[item.status]}</small></span><ChevronRight size={16} />
          </button>)}
          {sessionShots.filter((item) => item.id !== activeId && item.metrics.carry_m?.value != null).length > 0 &&
            <label>Comparer à<select value={validCompareId} onChange={(event) => setCompareId(event.target.value)}>
              <option value="">Aucune comparaison</option>
              {sessionShots.filter((item) => item.id !== activeId && item.metrics.carry_m?.value != null).map((item) =>
                <option key={item.id} value={item.id}>{date.format(new Date(item.created_at))} · {item.filename}</option>)}
            </select></label>}
          <Link className="text-link" to="/historique">Historique <ArrowRight size={15} /></Link>
        </section>}
      </aside>
    </div>
  </>;
}

function ObservationPanel({ shot }: { shot: Shot }) {
  const vision = shot.vision!;
  const [offset, setOffset] = useState(() => initialFrame(vision));
  const departure = vision.observed?.departure_frame;
  return <section className="panel stack" aria-label="Suivi de la balle">
    <div className="row-between">
      <h2>Suivi de la balle</h2>
      {departure != null && <span className="hint">Départ repéré · image {departure + 1}</span>}
    </div>
    <FrameViewer id={shot.id} vision={vision} offset={offset} onNavigate={setOffset} />
    <div className="row-between">
      {vision.observed && <p className="hint">Déplacement observé · {number.format(vision.observed.distance_px)} px du départ au dernier point</p>}
      {!vision.launch && <a className="text-link" href="#mesures-physiques">Compléter les mesures <ArrowRight size={15} /></a>}
    </div>
  </section>;
}

function ImportShot({ workspace, sessionId, busy, error, onImport, importing }: {
  workspace: Workspace; sessionId: string; busy: boolean; error?: string;
  importing: boolean; onImport: (data: FormData) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [clubId, setClubId] = useState('');
  const resolvedClub = workspace.clubs.find((club) => club.id === clubId)?.id ?? workspace.clubs[0]?.id ?? '';
  const fileError = file && (!/\.(mp4|mov)$/i.test(file.name) ? 'Choisissez un fichier MP4 ou MOV.'
    : file.size === 0 ? 'Le fichier est vide. Sélectionnez une autre vidéo.'
      : file.size > 400 * 1024 ** 2 ? 'Le fichier dépasse 400 Mio. Raccourcissez la vidéo et réessayez.' : '');
  const blocked = importing ? 'Import de la vidéo en cours.'
    : busy ? 'Une opération est en cours. Attendez la fin ou annulez l’analyse.'
      : !sessionId ? 'Créez ou choisissez une session d’abord.'
        : !resolvedClub ? 'Ajoutez un club dans Mon sac.'
          : !file ? 'Choisissez une vidéo pour lancer le suivi.' : '';
  return <form className="stack" onSubmit={(event) => {
    event.preventDefault();
    if (blocked || !file || fileError) return;
    const data = new FormData(event.currentTarget);
    data.set('session_id', sessionId);
    data.set('file', file);
    onImport(data);
  }}>
    <label>Club<select name="club_id" value={resolvedClub} onChange={(event) => setClubId(event.target.value)} required>
      {workspace.clubs.length === 0 && <option value="">Sélectionnez un club</option>}
      {workspace.clubs.map((club) => <option key={club.id} value={club.id}>{club.name}</option>)}
    </select></label>
    <label className="upload-field">
      <UploadCloud size={23} aria-hidden="true" />
      <strong>{file?.name ?? 'Choisir une vidéo'}</strong>
      <small>MP4 ou MOV · H.264 / H.265</small>
      <input type="file" name="file" aria-label="Vidéo de frappe" accept=".mp4,.mov,video/mp4,video/quicktime" required
        onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
    </label>
    <details className="form-details">
      <summary>Méthode de détection</summary>
      <label>Détection<select name="detection_mode"><option value="hybrid">Hybride</option><option value="background">Fond fixe</option><option value="interframe">Entre images</option></select></label>
    </details>
    {error && <Feedback text={error} error />}
    <button className="button primary wide" type="submit" disabled={Boolean(blocked || fileError)} aria-describedby="video-import-ready">
      <Film size={17} /> {importing ? 'Import en cours…' : 'Analyser la vidéo'}
    </button>
    <p className={fileError ? 'hint input-error' : 'hint'} id="video-import-ready" role={fileError ? 'alert' : undefined} aria-live="polite">
      {fileError || blocked || 'Le suivi et les estimations disponibles démarrent dès l’import.'}
    </p>
    {!resolvedClub && <Link to="/sac" className="text-link">Ouvrir mon sac <ArrowRight size={15} /></Link>}
  </form>;
}

function MetricTile({ name, metric, units }: { name: string; metric?: ShotMetric; units: Units }) {
  const display = displayMetric(metric, units);
  return <div className="metric-tile">
    <span className="metric-name">{name}</span>
    <span className="metric-number">{display.value} <small>{display.unit}</small></span>
    <span className={`metric-status ${metric?.status.toLowerCase() ?? 'unavailable'}`}>{statusLabel[metric?.status ?? 'UNAVAILABLE']}</span>
    {display.uncertainty && <small className="hint">± {display.uncertainty} {display.unit}</small>}
  </div>;
}

function SimulationSettings({ shot, settings, busy, onApply }: {
  shot: Shot; settings: Settings; busy: boolean; onApply: (settings: Settings) => void;
}) {
  const active = shot.simulation_settings ?? defaultSettings;
  return <div className="stack">
    <p className="hint">{number.format(active.temperature_c)} °C · {number.format(active.altitude_m)} m · {({ fairway: 'Fairway', green: 'Green', soft: 'Terrain souple' })[active.surface]}</p>
    <div className="actions">
      <button className="button secondary compact" type="button" disabled={busy} onClick={() => onApply(settings)}>Appliquer mes paramètres</button>
      <Link to="/parametres" className="text-link">Modifier</Link>
    </div>
  </div>;
}

function MetricDetails({ shot, units }: { shot: Shot; units: Units }) {
  return <details className="panel stack metric-details">
    <summary>Détail des métriques</summary>
    {shot.simulations.medium && <p className="hint">Les métriques de vol du tableau correspondent au scénario intermédiaire enregistré.</p>}
    <div className="table-scroll"><table>
      <thead><tr><th>Mesure</th><th>Valeur</th><th>Statut</th><th>Méthode</th></tr></thead>
      <tbody>{Object.entries(shot.metrics).map(([name, metric]) => {
        const display = displayMetric(metric, units);
        return <tr key={name}>
          <th scope="row">{metricLabels[name] ?? name}</th>
          <td>{display.value}{display.value !== '—' && ` ${display.unit}`}{display.uncertainty && ` ± ${display.uncertainty}`}</td>
          <td><span className={`metric-status ${metric.status.toLowerCase()}`}>{statusLabel[metric.status]}</span></td>
          <td><strong>{metric.method}</strong><br /><small>{metric.algorithm_version}</small>
            {metric.assumptions.length > 0 && <p className="hint">{metric.assumptions.join(' · ')}</p>}
            {metric.quality.length > 0 && <small>{metric.quality.join(' · ')}</small>}</td>
        </tr>;
      })}</tbody>
    </table></div>
    <a className="text-link" href={`/api/shots/${shot.id}/export?format=json`}><ArrowDownToLine size={15} /> Export JSON</a>
  </details>;
}
