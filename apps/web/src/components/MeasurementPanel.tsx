import { ArrowRight, Crosshair, Ruler } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import type { Calibration, Measurement, Shot, TimingMode } from '@golf/contracts';
import { PlanarCalibration } from './PlanarCalibration';
import { Feedback } from './ui';
import { useWorkspaceState } from '../state';
import type { Workspace } from '../workspace';

export function MeasurementPanel({ shot, workspace, busy, error, onMeasure }: {
  shot: Shot;
  workspace: Workspace;
  busy: boolean;
  error?: string;
  onMeasure: (data: Measurement) => void;
}) {
  const vision = shot.vision!;
  const metadata = vision.metadata;
  const preferred = useWorkspaceState((state) => state.calibrationId);
  const selectCalibration = useWorkspaceState((state) => state.selectCalibration);
  const profiles = workspace.calibrations.filter((item) => item.origin === shot.origin
    && item.width === metadata.width && item.height === metadata.height
    && (item.camera.rotation_deg === undefined || item.camera.rotation_deg === metadata.rotation_deg));
  const profileMatches = (id: string | null) => profiles.some((item) => item.id === id);
  const availableTiming = metadata.timing_state === 'available' || typeof metadata.physical_fps === 'number';
  const [selection, setSelection] = useState<string | null>(null);
  const [mode, setMode] = useState<TimingMode>(availableTiming ? shot.timing_mode : 'auto');
  const [attested, setAttested] = useState(availableTiming);
  const [fps, setFps] = useState<number | null>(availableTiming ? shot.capture_fps : metadata.capture_rate_hint ?? null);
  const [wizard, setWizard] = useState(false);
  const [notice, setNotice] = useState('');
  const selected = selection ?? (profileMatches(shot.calibration_id) ? shot.calibration_id
    : profileMatches(preferred) ? preferred : '') ?? '';
  const choiceReady = mode === 'auto' || (attested && (mode !== 'capture_fps' || (fps != null && fps >= 29 && fps <= 1000)));
  const canMeasure = Boolean((selected || vision.automatic?.scale_m_per_px) && mode !== 'auto' && choiceReady);
  const needsTimingChoice = metadata.timing_state === 'needs_input';
  const requiresAction = !choiceReady ? 'Complétez la source temporelle sélectionnée.'
    : !selected && mode === 'auto' ? vision.launch ? 'Sélectionnez un profil ou précisez la cadence pour affiner cette estimation.'
      : 'Choisissez une calibration ou renseignez le temps de capture pour continuer.'
    : selected && mode === 'auto' && vision.launch ? 'Précisez le temps de capture pour appliquer ce profil à la place de l’estimation actuelle.'
    : !canMeasure && selected === (shot.calibration_id ?? '') && mode === shot.timing_mode ? 'Ce réglage est déjà enregistré.' : '';

  async function saveProfile(calibration: Calibration) {
    selectCalibration(calibration.id);
    setSelection(calibration.id);
    await workspace.refresh();
    setNotice(`Profil « ${calibration.name} » enregistré. Il est sélectionné pour cette vidéo.`);
    setWizard(false);
  }

  return <section className="panel stack" id="mesures-physiques" aria-label="Mesures physiques" tabIndex={-1}>
    <div className="section-title">
      <h2>Compléter les mesures</h2>
      <p>{vision.automatic?.scale_m_per_px ? 'Vous pouvez préciser le temps de capture ou remplacer l’échelle estimée par une calibration du plan de frappe.' : 'Le calcul en mètres utilise le plan de frappe et une chronologie d’acquisition établie.'}</p>
    </div>
    {vision.measurement_issues && vision.measurement_issues.length > 0 &&
      <ul className="capture-notes">{vision.measurement_issues.map(({ code, message }) => <li key={code}>{message}</li>)}</ul>}
    {notice && <Feedback text={notice} />}
    <form className="stack" onSubmit={(event) => {
      event.preventDefault();
      if (busy || requiresAction) return;
      onMeasure({
        revision: shot.revision, calibration_id: selected || null,
        timing_mode: mode, timing_attested: mode !== 'auto' && attested,
        capture_fps: mode === 'capture_fps' ? fps : null,
      });
    }}>
      <label>Profil de calibration<select value={selected} onChange={(event) => setSelection(event.target.value)}>
        <option value="">{vision.automatic?.scale_m_per_px ? 'Échelle estimée par la balle' : 'Choisir un profil'}</option>
        {profiles.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <p className="hint">Réutilisez un profil si le téléphone, sa position, son objectif et le cadrage sont identiques.</p>
      <div className="actions">
        <button type="button" className="button secondary" aria-expanded={wizard} aria-controls="planar-wizard" onClick={() => setWizard(!wizard)}>
          <Crosshair size={16} /> {wizard ? 'Fermer les repères' : 'Calibrer avec des repères'}
        </button>
        <Link to={`/calibration?origin=${shot.origin}`} className="text-link">Damier complet <ArrowRight size={15} /></Link>
      </div>
      {needsTimingChoice && <>
        <label>Source du temps de capture<select value={mode} onChange={(event) => {
          setMode(event.target.value as TimingMode);
          setAttested(false);
        }}>
          <option value="auto">{vision.automatic?.estimated_fps ? 'Cadence estimée automatiquement' : 'À renseigner pour calculer les vitesses'}</option>
          {metadata.timing_options?.includes('native') && <option value="native">Original enregistré en temps réel</option>}
          {metadata.timing_options?.includes('capture_fps') && <option value="capture_fps">Export ralenti uniformément</option>}
        </select></label>
        {mode === 'capture_fps' && <label>Cadence d’acquisition d’origine (i/s)<input type="number" min={29} max={1000} step="any"
          value={fps ?? ''} required onChange={(event) => setFps(event.target.value === '' ? null : event.target.valueAsNumber)} /></label>}
        {mode !== 'auto' && <label className="checkbox-field">
          <input type="checkbox" checked={attested} required onChange={(event) => setAttested(event.target.checked)} />
          {mode === 'native' ? 'Les horodatages du fichier suivent le temps réel de capture.'
            : 'La capture est uniforme et l’export contient chaque image d’origine exactement une fois.'}
        </label>}
      </>}
      {metadata.timing_state === 'unusable' && <p className="hint">Pour calculer la vitesse, importez le fichier original avec des horodatages cohérents.</p>}
      {error && <Feedback text={error} error />}
      <div className="actions">
        <button type="submit" className="button primary" disabled={busy || Boolean(requiresAction)} aria-describedby="measurement-ready">
          <Ruler size={16} /> {busy ? 'Calcul en cours…' : canMeasure ? 'Calculer les mesures' : 'Enregistrer pour cette vidéo'}
        </button>
        <span className="hint" id="measurement-ready" aria-live="polite">
          {busy ? 'Analyse de la vidéo enregistrée.' : requiresAction}
        </span>
      </div>
    </form>
    {wizard && <PlanarCalibration shot={shot} onSave={saveProfile} />}
  </section>;
}
