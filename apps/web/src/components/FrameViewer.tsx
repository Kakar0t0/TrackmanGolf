import { ChevronLeft, ChevronRight, Eye, EyeOff, Video } from 'lucide-react';
import { useMemo, useState, type MouseEvent } from 'react';
import type { Frame, PixelPoint, Vision } from '@golf/contracts';
import { number } from '../format';
import { Feedback } from './ui';

export function imagePixel(event: MouseEvent<HTMLImageElement>, width: number, height: number): PixelPoint {
  const box = event.currentTarget.getBoundingClientRect();
  return [
    Math.max(0, Math.min(width - 1, (event.clientX - box.left) * width / box.width)),
    Math.max(0, Math.min(height - 1, (event.clientY - box.top) * height / box.height)),
  ];
}

export function frameUrl(id: string, index: number) {
  return `/api/shots/${id}/frames/${index}`;
}

export function initialFrame(vision: Vision) {
  return vision.quality.departure_candidate?.interval_frames[0] ?? Math.max(0, vision.frames.findIndex((frame) => frame.accepted));
}

export function FrameViewer({ id, vision, offset, onNavigate, disabled, point, onPick }: {
  id: string;
  vision: Vision;
  offset: number;
  onNavigate: (index: number) => void;
  disabled?: boolean;
  point?: PixelPoint | null;
  onPick?: (pixel: PixelPoint) => void;
}) {
  const [overlay, setOverlay] = useState(true);
  const [preview, setPreview] = useState(false);
  const [previewError, setPreviewError] = useState(false);
  const [loaded, setLoaded] = useState<number | null>(null);
  const [failed, setFailed] = useState<number | null>(null);
  const trace = useMemo(() => vision.frames.flatMap((item) => item.accepted && item.point_px
    ? [{ index: item.index, pixel: item.point_px }] : []), [vision.frames]);
  const frame = vision.frames[offset];
  if (!frame) return <Feedback text="Aucune image disponible pour cette séquence." />;
  const { width, height } = vision.metadata;
  const hasTrack = trace.length > 0;
  const allowPick = onPick !== undefined && !disabled && loaded === frame.index;

  return <>
    <div className="row-between">
      <h3>Image {frame.index + 1} / {vision.frames.length}</h3>
      <div className="actions">
        <button className="button secondary compact" type="button" aria-pressed={overlay} onClick={() => setOverlay(!overlay)}>
          {overlay ? <Eye size={16} /> : <EyeOff size={16} />} Superpositions
        </button>
        <button className="button secondary compact" type="button" aria-expanded={preview}
          onClick={() => { setPreview(!preview); setPreviewError(false); }}>
          <Video size={16} /> Lecture du fichier
        </button>
      </div>
    </div>
    {preview && <div className="stack">
      <video className="original-video" src={`/api/shots/${id}/media`} aria-label="Vidéo originale" controls preload="metadata"
        playsInline onError={() => setPreviewError(true)} />
      <p className="hint">La lecture suit le temps de présentation. Le suivi se vérifie image par image ci-dessous.</p>
      {previewError && <Feedback text="Le navigateur ne peut pas lire ce codec. Les images décodées restent disponibles ci-dessous." />}
    </div>}
    <div className="frame-stage">
      <div className="inspection-image">
        <img key={frame.index} src={frameUrl(id, frame.index)}
          className={allowPick ? 'click-image' : undefined}
          onClick={allowPick ? (event) => onPick(imagePixel(event, width, height)) : undefined}
          onError={() => { setFailed(frame.index); setLoaded(null); }}
          onLoad={() => { setLoaded(frame.index); setFailed(null); }}
          alt={`Image vidéo originale ${frame.index + 1}`} width={width} height={height} />
        {loaded === frame.index && (overlay || point) &&
          <FrameOverlay frame={frame} point={point} show={overlay} width={width} height={height}
            trace={trace} start={vision.observed?.start_px} />}
      </div>
      {loaded !== frame.index && failed !== frame.index &&
        <p className="frame-loading" role="status">Décodage de l’image…</p>}
    </div>
    {failed === frame.index && <Feedback text="Cette image n’a pas pu être décodée." error />}
    <div className="transport">
      <button className="button secondary icon-button" type="button" aria-label="Image précédente" disabled={offset === 0 || disabled}
        onClick={() => onNavigate(offset - 1)}><ChevronLeft size={20} /></button>
      <input aria-label="Image vidéo" aria-valuetext={`Image ${offset + 1} sur ${vision.frames.length}`}
        className="slider" type="range" min={0} max={vision.frames.length - 1} value={offset}
        disabled={disabled || vision.frames.length < 2} onChange={(event) => onNavigate(Number(event.target.value))} />
      <button className="button secondary icon-button" type="button" aria-label="Image suivante" disabled={offset === vision.frames.length - 1 || disabled}
        onClick={() => onNavigate(offset + 1)}><ChevronRight size={20} /></button>
    </div>
    <div className="row-wrap hint">
      {hasTrack && <span className="legend-key"><i className="dot accepted" /> Trajectoire observée</span>}
      {frame.stationary_point_px && <span className="legend-key"><i className="dot accepted" /> Balle probable avant le départ</span>}
      <span className="legend-key"><i className="dot rejected" /> Candidat écarté</span>
      <span className="legend-key"><i className="dot roi" /> Zone de recherche</span>
      {frame.displacement_px && <span>Déplacement depuis le départ · {number.format(frame.displacement_px[0])}, {number.format(frame.displacement_px[1])} px</span>}
    </div>
  </>;
}

function FrameOverlay({ frame, point, show, width, height, trace, start }: {
  frame: Frame;
  point?: PixelPoint | null;
  show: boolean;
  width: number;
  height: number;
  trace: { index: number; pixel: PixelPoint }[];
  start?: PixelPoint;
}) {
  const roi = frame.search_roi_px;
  const radius = Math.max(width, height) * 0.006;
  const mark = frame.point_px;
  const positions = [...(start ? [start] : []), ...trace.map(({ pixel }) => pixel)];
  return <svg className="image-overlay" viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
    {show && roi && <rect x={roi[0]} y={roi[1]} width={roi[2]} height={roi[3]} className="roi-box" />}
    {show && frame.stationary_point_px && <circle className="accepted-point" cx={frame.stationary_point_px[0]}
      cy={frame.stationary_point_px[1]} r={radius * 3} />}
    {show && positions.length > 1 &&
      <polyline className="observed-path" points={positions.map((pixel) => pixel.join(',')).join(' ')} />}
    {show && trace.map(({ index, pixel }) =>
      <circle key={index} cx={pixel[0]} cy={pixel[1]} r={radius * 0.47} className="observed-sample" />)}
    {show && frame.candidates_px.map((candidate, index) => {
      const [x, y] = Array.isArray(candidate) ? candidate : [candidate.x, candidate.y];
      if (frame.accepted && mark && Math.hypot(mark[0] - x, mark[1] - y) < 0.5) return null;
      return <circle key={index} cx={x} cy={y} r={radius} className="rejected-point" />;
    })}
    {show && mark && <g className={frame.accepted ? 'accepted-point' : 'rejected-point'}>
      <circle cx={mark[0]} cy={mark[1]} r={radius * 1.65} />
      <path d={`M${mark[0] - radius} ${mark[1]}h${radius * 2}M${mark[0]} ${mark[1] - radius}v${radius * 2}`} />
    </g>}
    {point && <circle cx={point[0]} cy={point[1]} r={radius * 2.2} className="manual-point" />}
  </svg>;
}
