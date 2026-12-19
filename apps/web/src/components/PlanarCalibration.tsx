import { ChevronLeft, ChevronRight, Crosshair, RotateCcw } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import type { Calibration, PixelPoint, Shot } from '@golf/contracts';
import { api, errorMessage } from '../api';
import { frameUrl, imagePixel } from './FrameViewer';
import { Feedback } from './ui';

const targets = ['Coin haut gauche', 'Coin haut droit', 'Coin bas droit', 'Coin bas gauche', 'Centre de la balle au départ'];
type Mark = [number | null, number | null];
const complete = (mark: Mark): mark is PixelPoint => mark.every((coordinate) => coordinate != null && Number.isFinite(coordinate));

export function PlanarCalibration({ shot, onSave }: {
  shot: Shot;
  onSave: (calibration: Calibration) => Promise<void>;
}) {
  const vision = shot.vision!;
  const { width, height } = vision.metadata;
  const initialOffset = Math.max(0, (vision.observed?.departure_frame ?? 1) - 1);
  const initialMarks = (): Mark[] => [[null, null], [null, null], [null, null], [null, null],
    vision.observed?.start_px ?? [null, null]];
  const [offset, setOffset] = useState(initialOffset);
  const [marks, setMarks] = useState(initialMarks);
  const [target, setTarget] = useState(0);
  const [loaded, setLoaded] = useState<number | null>(null);
  const [imageError, setImageError] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const frame = vision.frames[offset];
  if (!frame) return null;
  const last = vision.frames.filter((item) => item.accepted).at(-1);
  const targetRight = (last?.displacement_px?.[0] ?? 0) >= 0;
  const polygon = marks.slice(0, 4);

  function navigate(index: number) {
    setOffset(index);
    setMarks(initialMarks());
    setTarget(0);
    setImageError(false);
  }

  function updateMark(index: number, mark: Mark) {
    setMarks((current) => current.map((item, place) => place === index ? mark : item));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    if (!marks.every(complete)) {
      setError('Placez les quatre coins mesurés et le centre de la balle au départ.');
      return;
    }
    if (loaded !== frame.index) {
      setError('Choisissez une image originale exploitable.');
      return;
    }
    setPending(true);
    setError('');
    try {
      const saved = await api.calibratePlane(shot.id, {
        name: String(data.get('name')).trim(),
        frame_index: frame.index,
        reference_px: marks.slice(0, 4),
        tee_px: marks[4],
        width_mm: Number(data.get('width_mm')),
        height_mm: Number(data.get('height_mm')),
        target_right: data.get('direction') === 'right',
        attests_plane: data.has('attests_plane'),
        ball_diameter_mm: Number(data.get('ball_diameter_mm')),
        tee_height_mm: Number(data.get('tee_height_mm')),
      });
      await onSave(saved);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally { setPending(false); }
  }

  return <form className="stack plane-wizard" id="planar-wizard" onSubmit={submit} aria-label="Assistant de calibration par repères">
    <div className="section-title">
      <h3>Calibrer avec des repères</h3>
      <p>Choisissez une image où les coins d’un rectangle mesuré sont visibles. Il doit se trouver dans le plan vertical du vol, près du départ.</p>
    </div>
    <div className="transport">
      <button type="button" className="button secondary icon-button" aria-label="Référence précédente" disabled={offset === 0 || pending}
        onClick={() => navigate(offset - 1)}><ChevronLeft size={18} /></button>
      <input type="range" min={0} max={vision.frames.length - 1} value={offset} className="slider"
        aria-label="Image de référence" aria-valuetext={`Image ${offset + 1} sur ${vision.frames.length}`}
        onChange={(event) => navigate(Number(event.target.value))} disabled={pending} />
      <button type="button" className="button secondary icon-button" aria-label="Référence suivante"
        disabled={offset === vision.frames.length - 1 || pending} onClick={() => navigate(offset + 1)}><ChevronRight size={18} /></button>
      <span className="hint">{offset + 1} / {vision.frames.length}</span>
    </div>
    <div className="row-wrap" role="group" aria-label="Point à placer">
      {targets.map((label, index) => <button key={label} type="button" className="button secondary compact"
        aria-pressed={index === target} onClick={() => setTarget(index)}>
        {index + 1} · {label}{complete(marks[index]) ? ' ✓' : ''}
      </button>)}
    </div>
    <p className="hint">Cliquez sur le point sélectionné dans l’image. Vous pouvez ajuster les coordonnées au clavier.</p>
    <div className="frame-stage">
      <div className="inspection-image">
        <img key={frame.index} src={frameUrl(shot.id, frame.index)} alt="Image de calibration" width={width} height={height}
          className="click-image" onLoad={() => setLoaded(frame.index)} onError={() => { setLoaded(null); setImageError(true); }}
          onClick={(event) => {
            if (loaded !== frame.index || pending) return;
            updateMark(target, imagePixel(event, width, height));
            setTarget(Math.min(4, target + 1));
          }} />
        {loaded === frame.index && <svg viewBox={`0 0 ${width} ${height}`} className="image-overlay calibration-overlay" aria-hidden="true">
          {polygon.every(complete) && <polygon points={polygon.map((mark) => mark.join(',')).join(' ')} />}
          {marks.map((mark, index) => complete(mark) && <g key={targets[index]} className={index === target ? 'active' : undefined}>
            <circle cx={mark[0]} cy={mark[1]} r={width * 0.008} />
            <text x={mark[0] + width * 0.013} y={mark[1] - width * 0.008} fontSize={width * 0.023}>{index + 1}</text>
          </g>)}
        </svg>}
      </div>
    </div>
    {imageError && <Feedback text="L’image de référence est illisible. Sélectionnez une autre image." error />}
    <div className="actions">
      <button className="button secondary compact" type="button" onClick={() => { setMarks(initialMarks()); setTarget(0); }}>
        <RotateCcw size={15} /> Replacer les points
      </button>
      <span className="hint">{marks.filter(complete).length} / 5 points placés</span>
    </div>
    <details className="form-details">
      <summary>Coordonnées des points</summary>
      <div className="field-grid">
        {targets.map((label, index) => [0, 1].map((axis) => <label key={`${label}-${axis}`}>{label} {axis === 0 ? 'X' : 'Y'} (px)
          <input type="number" step="any" min={0} max={axis === 0 ? width - 1 : height - 1}
            value={marks[index][axis] ?? ''}
            onChange={(event) => {
              const next: Mark = [...marks[index]];
              next[axis] = event.target.value === '' ? null : event.target.valueAsNumber;
              updateMark(index, next);
            }} />
        </label>))}
      </div>
    </details>
    <div className="field-grid">
      <label>Largeur du rectangle (mm)<input type="number" name="width_mm" min={50} max={6000} step="any" required /></label>
      <label>Hauteur du rectangle (mm)<input type="number" name="height_mm" min={50} max={6000} step="any" required /></label>
      <label>Nom du profil<input name="name" defaultValue="Repères latéraux" required maxLength={80} /></label>
      <label>Direction de la cible<select name="direction" defaultValue={targetRight ? 'right' : 'left'}>
        <option value="right">Vers la droite</option><option value="left">Vers la gauche</option>
      </select></label>
    </div>
    <details className="form-details">
      <summary>Balle et hauteur de départ</summary>
      <div className="field-grid">
        <label>Diamètre de balle (mm)<input type="number" name="ball_diameter_mm" min={35} max={55} step="any" defaultValue={42.67} required /></label>
        <label>Bas de balle au-dessus du sol (mm)<input type="number" name="tee_height_mm" min={0} max={120} step="any" defaultValue={0} required /></label>
      </div>
    </details>
    <label className="checkbox-field">
      <input type="checkbox" name="attests_plane" required />
      Les dimensions sont mesurées et le rectangle est dans le même plan vertical que le centre de la balle et la ligne de frappe.
    </label>
    <p className="hint">La méthode corrige la perspective du plan. La distorsion de l’objectif et l’erreur d’échelle restent à évaluer.</p>
    {error && <Feedback text={error} error />}
    <button type="submit" className="button primary fit" disabled={pending}>
      <Crosshair size={16} /> {pending ? 'Enregistrement…' : 'Enregistrer la calibration'}
    </button>
  </form>;
}
