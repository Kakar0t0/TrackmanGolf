import type { Calibration as CalibrationModel, Origin } from '@golf/contracts';
import { ArrowDownToLine, ArrowLeft, ArrowRight, Check, Crosshair } from 'lucide-react';
import { useEffect, useState, type FormEvent, type MouseEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, errorMessage } from '../api';
import { Feedback, OriginTag, PageHeading } from '../components/ui';
import { date, number } from '../format';
import { useWorkspaceState } from '../state';
import type { Workspace } from '../workspace';

const imageTypes = '.jpg,.jpeg,.png,.webp';
const steps = ['Objectif et damier', 'Plan de frappe', 'Vérification'];

function downloadBoard(cols: number, rows: number, square: number) {
  const width = (cols + 3) * square;
  const height = (rows + 3) * square;
  const tiles = Array.from({ length: rows + 1 }, (_, row) =>
    Array.from({ length: cols + 1 }, (_, col) => (row + col) % 2 === 0
      ? `<rect x="${(col + 1) * square}" y="${(row + 1) * square}" width="${square}" height="${square}"/>`
      : '').join('')).join('');
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}mm" height="${height}mm" viewBox="0 0 ${width} ${height}"><rect width="${width}" height="${height}" fill="white"/>${tiles}</svg>`;
  const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `damier-${cols}x${rows}-${square}mm.svg`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function CalibrationPage({ workspace }: { workspace: Workspace }) {
  const [params] = useSearchParams();
  const fromPractice = params.has('origin');
  const selectCalibration = useWorkspaceState((state) => state.selectCalibration);
  const selectedId = useWorkspaceState((state) => state.calibrationId);
  const [step, setStep] = useState(0);
  const [cols, setCols] = useState(9);
  const [rows, setRows] = useState(6);
  const [square, setSquare] = useState(18);
  const [name, setName] = useState('Caméra latérale');
  const [origin, setOrigin] = useState<Origin>(params.get('origin') === 'SYNTHETIC' ? 'SYNTHETIC' : 'REAL');
  const [images, setImages] = useState<File[]>([]);
  const [pose, setPose] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [tee, setTee] = useState<[number, number] | null>(null);
  const [size, setSize] = useState<[number, number] | null>(null);
  const [targetRight, setTargetRight] = useState(true);
  const [diameter, setDiameter] = useState(42.67);
  const [teeHeight, setTeeHeight] = useState(0);
  const [notes, setNotes] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<CalibrationModel | null>(null);
  const selected = result ?? workspace.calibrations.find((calibration) => calibration.id === selectedId);

  useEffect(() => {
    if (!pose) { setPreviewUrl(''); return; }
    const url = URL.createObjectURL(pose);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [pose]);

  function next(event: FormEvent) {
    event.preventDefault();
    if (images.length < 5 || images.length > 18 || rows >= cols) {
      setError('Choisissez entre 5 et 18 photos et donnez plus de colonnes que de rangées.');
      return;
    }
    setError('');
    setStep(1);
  }

  function pickTee(event: MouseEvent<HTMLImageElement>) {
    const image = event.currentTarget;
    const box = image.getBoundingClientRect();
    setTee([
      Math.min(image.naturalWidth - 1, (event.clientX - box.left) * image.naturalWidth / box.width),
      Math.min(image.naturalHeight - 1, (event.clientY - box.top) * image.naturalHeight / box.height),
    ]);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!pose || !tee || !size || tee.some((value, index) => !Number.isFinite(value) || value < 0 || value >= size[index])) {
      setError('Indiquez le centre de départ de la balle sur la photo de pose.');
      return;
    }
    setError('');
    setPending(true);
    const data = new FormData();
    for (const image of images) data.append('intrinsic_images', image);
    data.set('pose_image', pose);
    for (const [key, value] of Object.entries({
      name, origin, cols, rows, square_mm: square, tee_x: tee[0], tee_y: tee[1], target_right: targetRight,
      ball_diameter_mm: diameter, tee_height_mm: teeHeight, camera_notes: notes,
    })) data.set(key, String(value));
    try {
      const calibration = await api.calibrate(data);
      setResult(calibration);
      selectCalibration(calibration.id);
      setStep(2);
      await workspace.refresh();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally { setPending(false); }
  }

  return <>
    <PageHeading title="Calibration">
      {fromPractice && <Link className="button secondary" to="/expert"><ArrowLeft size={16} /> Retour à la vidéo</Link>}
    </PageHeading>
    <div className="detail-grid">
      <section className="panel stack">
        <ol className="wizard-steps" aria-label="Étapes de calibration">
          {steps.map((label, index) => <li key={label} aria-current={step === index ? 'step' : undefined}>
            <span>{index < step ? <Check size={15} /> : index + 1}</span>{label}
          </li>)}
        </ol>
        {error && <Feedback text={error} error />}
        {step === 0 && <form className="stack" onSubmit={next}>
          <div className="section-title"><h2>Photographier le damier</h2><p>Gardez l’objectif, le zoom, la mise au point, la résolution et l’orientation du mode vidéo. Déplacez le damier entre les vues.</p></div>
          <label>Nom de la configuration<input value={name} onChange={(event) => setName(event.target.value)} required maxLength={80} /></label>
          <label>Origine des images<select value={origin} onChange={(event) => setOrigin(event.target.value as Origin)}>
            <option value="REAL">Photos réelles</option><option value="SYNTHETIC">Images synthétiques</option>
          </select></label>
          <div className="field-grid field-grid-three">
            <label>Colonnes intérieures<input type="number" min={5} max={16} required value={cols} onChange={(event) => setCols(Number(event.target.value))} /></label>
            <label>Rangées intérieures<input type="number" min={4} max={15} required value={rows} onChange={(event) => setRows(Number(event.target.value))} /></label>
            <label>Case mesurée (mm)<input type="number" min={8} max={120} step="any" required value={square} onChange={(event) => setSquare(Number(event.target.value))} /></label>
          </div>
          <button type="button" className="button secondary fit" onClick={() => downloadBoard(cols, rows, square)} disabled={rows >= cols || square < 8 || square > 120 || cols < 5 || cols > 16 || rows < 4}>
            <ArrowDownToLine size={16} /> Télécharger le damier
          </button>
          <p className="hint">Imprimez à 100 % et mesurez une case. Prenez au moins cinq vues nettes, inclinées et réparties entre le centre et les bords.</p>
          <label>Vues du damier <span className="hint">JPEG, PNG ou WebP · 5 à 18 images</span>
            <input aria-label="Vues du damier" type="file" accept={imageTypes} multiple required={!images.length}
              onChange={(event) => setImages(Array.from(event.target.files ?? []))} />
          </label>
          {images.length > 0 && <p className="hint">{images.length} photos sélectionnées</p>}
          <button className="button primary fit" type="submit">Continuer <ArrowRight size={16} /></button>
        </form>}
        {step === 1 && <form className="stack" onSubmit={submit}>
          <div className="section-title"><h2>Fixer le plan de frappe</h2><p>Placez le damier vertical dans le plan du vol, son bord long orienté vers le filet. Photographiez-le avec la balle à son point de départ. Immobilisez ensuite le téléphone.</p></div>
          <label>Photo de pose<input type="file" accept={imageTypes} required={!pose} onChange={(event) => {
            setPose(event.target.files?.[0] ?? null); setTee(null); setSize(null);
          }} /></label>
          {previewUrl && <div className="inspection-image">
            <img className="click-image" src={previewUrl} alt="Photo de pose. Cliquez au centre de la balle au départ."
              onLoad={(event) => setSize([event.currentTarget.naturalWidth, event.currentTarget.naturalHeight])}
              onClick={pickTee} />
            {size && tee && <Crosshair className="inspection-marker" style={{ left: `${tee[0] / size[0] * 100}%`, top: `${tee[1] / size[1] * 100}%` }} size={24} />}
          </div>}
          <div className="field-grid">
            <label>Centre balle X (px)<input value={tee ? Number(tee[0].toFixed(2)) : ''} type="number" min={0} step="any" required
              onChange={(event) => setTee([event.target.valueAsNumber, tee?.[1] ?? 0])} /></label>
            <label>Centre balle Y (px)<input value={tee ? Number(tee[1].toFixed(2)) : ''} type="number" min={0} step="any" required
              onChange={(event) => setTee([tee?.[0] ?? 0, event.target.valueAsNumber])} /></label>
            <label>Diamètre de balle (mm)<input type="number" min={35} max={55} step="any" required value={diameter} onChange={(event) => setDiameter(Number(event.target.value))} /></label>
            <label>Bas de balle au-dessus du sol (mm)<input type="number" min={0} max={120} step="any" required value={teeHeight} onChange={(event) => setTeeHeight(Number(event.target.value))} /></label>
          </div>
          <label>Cible dans l’image<select value={targetRight ? 'right' : 'left'} onChange={(event) => setTargetRight(event.target.value === 'right')}>
            <option value="right">Vers la droite</option><option value="left">Vers la gauche</option>
          </select></label>
          <label>Notes de capture<textarea placeholder="Téléphone, objectif, mode vidéo et position du trépied" maxLength={600} value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
          <div className="actions">
            <button type="button" className="button secondary" onClick={() => { setError(''); setStep(0); }} disabled={pending}><ArrowLeft size={16} /> Retour</button>
            <button type="submit" className="button primary" disabled={pending}>{pending ? 'Calcul de la calibration…' : 'Calculer la calibration'}</button>
          </div>
        </form>}
        {step === 2 && result && <div className="stack">
          <Feedback text="Configuration enregistrée et disponible dans le mode expert." />
          <CalibrationDetails calibration={result} />
          <div className="actions">
            <Link to="/expert" className="button primary">Ouvrir le mode expert <ArrowRight size={16} /></Link>
            <button className="button secondary" onClick={() => { setResult(null); setStep(0); }}>Nouvelle configuration</button>
          </div>
        </div>}
      </section>
      <aside className="panel stack">
        <h2>Configurations enregistrées</h2>
        {workspace.calibrations.length === 0 && <p className="hint">Les configurations apparaîtront ici après le calcul.</p>}
        {workspace.calibrations.map((calibration) => <button key={calibration.id}
          className="record-button" type="button" aria-pressed={selected?.id === calibration.id}
          onClick={() => { setResult(null); if (step === 2) setStep(0); selectCalibration(calibration.id); }}>
          <span><strong>{calibration.name}</strong><small>{date.format(new Date(calibration.created_at))}</small></span><OriginTag origin={calibration.origin} />
        </button>)}
        {selected && step !== 2 && <CalibrationDetails calibration={selected} />}
      </aside>
    </div>
  </>;
}

function CalibrationDetails({ calibration }: { calibration: CalibrationModel }) {
  return <div className="stack">
    <dl className="details-list">
      <div><dt>Résolution</dt><dd>{calibration.width} × {calibration.height} px</dd></div>
      <div><dt>Méthode</dt><dd>{calibration.method === 'reference_plane' ? 'Repères dans la vidéo' : 'Damier complet'}</dd></div>
      {calibration.reprojection_rmse_px != null && <div><dt>Reprojection objectif</dt><dd>{number.format(calibration.reprojection_rmse_px)} px</dd></div>}
      {calibration.pose_rmse_px != null && <div><dt>Reprojection pose</dt><dd>{number.format(calibration.pose_rmse_px)} px</dd></div>}
      {calibration.quality.accepted_views && <div><dt>Vues utilisées</dt><dd>{calibration.quality.accepted_views.length}</dd></div>}
    </dl>
    <p className="hint">{calibration.method === 'reference_plane'
      ? 'Repères coplanaires pointés sur une image. L’erreur d’échelle et la distorsion optique restent à évaluer.'
      : 'Vérifiez que la vidéo conserve la configuration indiquée et que le départ est aligné dans le plan du damier.'}</p>
    {calibration.camera_notes && <p className="hint">{calibration.camera_notes}</p>}
    <a className="text-link" href={`/api/calibrations/${calibration.id}/pose`}>Ouvrir l’image de référence</a>
  </div>;
}
