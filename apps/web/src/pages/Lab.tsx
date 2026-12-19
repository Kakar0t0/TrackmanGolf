import { ArrowDownToLine, Crosshair } from 'lucide-react';
import { useState, type CSSProperties, type FormEvent } from 'react';
import type { Frame, Shot } from '@golf/contracts';
import { Link } from 'react-router-dom';
import { api, errorMessage } from '../api';
import { Feedback, OriginTag, PageHeading } from '../components/ui';
import { FrameViewer, initialFrame } from '../components/FrameViewer';
import { VideoInspection } from '../components/VideoInspection';
import { number, shotStateLabel } from '../format';
import { useWorkspaceState } from '../state';
import { useShot, type Workspace } from '../workspace';

export function LabPage({ workspace }: { workspace: Workspace }) {
  const selected = useWorkspaceState((state) => state.shotId);
  const selectShot = useWorkspaceState((state) => state.selectShot);
  const id = selected || workspace.shots[0]?.id || '';
  const { shot, error, setShot } = useShot(id);
  const metadata = shot?.vision?.metadata ?? shot?.media_metadata;
  return <>
    <PageHeading title="Laboratoire vidéo">
      {shot?.vision && <a className="button secondary" href={`/api/shots/${shot.id}/export?format=json`}><ArrowDownToLine size={16} /> Données brutes</a>}
    </PageHeading>
    {!id ? <section className="panel stack">
      <h2>Examiner une frappe</h2><p className="hint">Les images et les détections apparaissent après une analyse vidéo.</p>
      <Link to="/practice" className="button primary fit">Ouvrir le practice</Link>
    </section> : <>
      <div className="toolbar">
        <label>Frappe<select value={id} onChange={(event) => {
          const next = workspace.shots.find((item) => item.id === event.target.value);
          if (next) selectShot(next.id, next.session_id);
        }}>
          {selected && !workspace.shots.some((item) => item.id === selected) && <option value={selected}>{shot?.filename ?? 'Frappe sélectionnée'}</option>}
          {workspace.shots.map((item) => <option value={item.id} key={item.id}>
            {item.origin === 'SYNTHETIC' ? 'Synthétique · ' : ''}{item.filename} · {shotStateLabel[item.status]}
          </option>)}
        </select></label>
        {shot && <OriginTag origin={shot.origin} />}
      </div>
      {error && <Feedback text={error} error />}
      {shot?.error && <Feedback text={shot.error} error={shot.status === 'failed'} />}
      {shot?.vision?.reason && <Feedback text={shot.vision.reason} />}
      {metadata && <VideoInspection metadata={metadata} vision={shot?.vision} />}
      {shot?.vision
        ? <FrameInspector key={shot.id} shot={shot} onUpdate={(next) => { setShot(next); void workspace.refresh(); }} />
        : !error && <p className="hint" role="status">{shot ? shotStateLabel[shot.status] : 'Chargement de la frappe…'}</p>}
    </>}
  </>;
}

function FrameInspector({ shot, onUpdate }: { shot: Shot; onUpdate: (shot: Shot) => void }) {
  const vision = shot.vision!;
  const [offset, setOffset] = useState(() => initialFrame(vision));
  const [editing, setEditing] = useState(false);
  const [point, setPoint] = useState<[number, number] | null>(null);
  const [reason, setReason] = useState('');
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);
  const frame = vision.frames[offset];
  if (!frame) return <Feedback text="Aucune image disponible pour cette séquence." />;
  const { metadata } = vision;

  function navigate(index: number) {
    setOffset(Math.min(vision.frames.length - 1, Math.max(0, index)));
    setPoint(null);
    setReason('');
    setMessage(null);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const reject = submitter instanceof HTMLButtonElement && submitter.value === 'reject';
    if (!reject && (!point || !point.every(Number.isFinite))) {
      setMessage({ text: 'Indiquez le centre de la balle.', error: true });
      return;
    }
    if (!reason.trim()) {
      setMessage({ text: 'Renseignez le motif de la correction.', error: true });
      return;
    }
    setPending(true);
    setMessage(null);
    try {
      const next = await api.correct(shot.id, shot.revision, {
        frame_index: frame.index, reason: reason.trim(),
        x_px: reject ? null : point?.[0] ?? null, y_px: reject ? null : point?.[1] ?? null,
      });
      onUpdate(next);
      setPoint(null);
      setReason('');
      setEditing(false);
      setMessage({ text: `Correction enregistrée · révision ${next.revision}`, error: false });
    } catch (failure) {
      setMessage({ text: errorMessage(failure), error: true });
    } finally { setPending(false); }
  }

  return <div className="detail-grid lab-grid">
    <section className="panel stack lab-view">
      <FrameViewer id={shot.id} vision={vision} offset={offset} onNavigate={navigate} disabled={pending}
        point={editing ? point : null} onPick={editing ? setPoint : undefined} />
      <Residuals frames={vision.frames} offset={offset} onNavigate={navigate} disabled={pending} />
    </section>
    <aside className="panel stack">
      <h2>Diagnostic</h2>
      <dl className="details-list">
        <div><dt>Temps de présentation</dt><dd>{frame.pts_s == null ? 'Indisponible' : `${number.format(frame.pts_s * 1000)} ms`}</dd></div>
        <div><dt>Temps physique</dt><dd>{frame.t_s == null ? 'À établir' : `${number.format(frame.t_s * 1000)} ms`}</dd></div>
        {frame.estimated_t_s != null && <div><dt>Temps d’acquisition estimé</dt><dd>{number.format(frame.estimated_t_s * 1000)} ms</dd></div>}
        {frame.fit_accepted != null && <div><dt>Ajustement automatique</dt><dd>{frame.fit_accepted ? 'Retenu' : 'Écarté'}</dd></div>}
        <div><dt>Cadence physique</dt><dd>{typeof metadata.physical_fps === 'number' ? `${number.format(metadata.physical_fps)} i/s` : '—'}</dd></div>
        {frame.step_px != null && <div><dt>Déplacement depuis le point précédent</dt><dd>{number.format(frame.step_px)} px</dd></div>}
        <div><dt>Résidu du point</dt><dd>{frame.residual_m === null ? '—' : `${number.format(frame.residual_m * 1000)} mm`}</dd></div>
        <div><dt>Candidats</dt><dd>{frame.candidates_px.length}</dd></div>
        <div><dt>Détection</dt><dd>{vision.method}</dd></div>
        <div><dt>Révision</dt><dd>{shot.revision}</dd></div>
      </dl>
      <div className="actions">
        {vision.quality.projected && <button className="button secondary" type="button" aria-pressed={editing} onClick={() => { setEditing(!editing); setPoint(null); }} disabled={pending}>
          <Crosshair size={16} /> {editing ? 'Quitter la correction' : 'Corriger un point'}
        </button>}
        <a className="text-link" href={`/api/shots/${shot.id}/export?format=csv`}>Exporter les points CSV</a>
      </div>
      {message && <Feedback text={message.text} error={message.error} />}
      {editing && <form className="stack" onSubmit={submit}>
        <p className="hint">Cliquez au centre de la balle ou saisissez ses coordonnées. Le recalcul crée une révision.</p>
        <div className="field-grid">
          <label>X corrigé (px)<input type="number" step="any" min={0} max={metadata.width - 1}
            value={point ? Number(point[0].toFixed(2)) : ''} onChange={(event) => setPoint([event.target.valueAsNumber, point?.[1] ?? 0])} /></label>
          <label>Y corrigé (px)<input type="number" step="any" min={0} max={metadata.height - 1}
            value={point ? Number(point[1].toFixed(2)) : ''} onChange={(event) => setPoint([point?.[0] ?? 0, event.target.valueAsNumber])} /></label>
        </div>
        <label>Motif de correction<input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={300} required /></label>
        <div className="actions">
          <button type="submit" className="button primary" disabled={pending}>Enregistrer le point</button>
          <button type="submit" className="button secondary" value="reject" disabled={pending}>Écarter l’image</button>
        </div>
      </form>}
      {shot.corrections.length > 0 && <div className="stack">
        <h3>Corrections</h3>
        {shot.corrections.map((edit, index) => <div className="correction-row" key={`${edit.revision ?? index}-${edit.frame_index}`}>
          <strong>Image {edit.frame_index + 1}</strong><p>{edit.reason}</p>
        </div>)}
      </div>}
    </aside>
  </div>;
}

function Residuals({ frames, offset, onNavigate, disabled }: { frames: Frame[]; offset: number; onNavigate: (index: number) => void; disabled: boolean }) {
  const data = frames.flatMap((frame, index) => frame.residual_m === null ? [] : [{ value: frame.residual_m, index }]);
  if (!data.length) return null;
  const max = Math.max(...data.map(({ value }) => value), 0.001);
  return <div className="stack residuals">
    <h3>Résidus d’ajustement</h3>
    <div className="residual-chart" aria-label="Résidus par image">
      {data.map(({ value, index }) => <button key={index} className="residual-bar" type="button" disabled={disabled}
        style={{ '--bar-height': `${Math.max(4, value / max * 100)}%` } as CSSProperties}
        title={`Image ${frames[index].index + 1} · ${number.format(value * 1000)} mm`}
        aria-label={`Afficher le résidu de l’image ${frames[index].index + 1}`}
        aria-pressed={index === offset} onClick={() => onNavigate(index)} />)}
    </div>
  </div>;
}
