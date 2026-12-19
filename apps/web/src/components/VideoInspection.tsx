import type { MediaMetadata, Vision } from '@golf/contracts';
import { number } from '../format';

export function VideoInspection({ metadata, vision }: { metadata: MediaMetadata; vision?: Vision | null }) {
  const rate = metadata.presentation_fps;
  const declaredRate = metadata.nominal_fps;
  const format = metadata.format ?? 'MP4 / MOV';
  const notes = [...new Set([...(metadata.timing_notes ?? []), ...(vision?.quality.capture_notes ?? [])])];
  return <section className="panel stack" aria-label="Caractéristiques de la vidéo">
    <h2>Caractéristiques de la vidéo</h2>
    <dl className="inspection-facts">
      <div><dt>Format et codec</dt><dd>{format} · {metadata.codec.toUpperCase()}</dd></div>
      <div><dt>Résolution</dt><dd>{metadata.width} × {metadata.height} px</dd></div>
      <div><dt>Durée de présentation</dt><dd>{metadata.duration_s == null ? 'Indisponible' : `${number.format(metadata.duration_s)} s`}</dd></div>
      <div><dt>Cadence de présentation</dt><dd>{rate != null ? `${number.format(rate)} i/s${metadata.variable_frame_rate ? ' · variable' : ''}`
        : declaredRate != null ? `${number.format(declaredRate)} i/s · indiquée par le fichier` : 'Indisponible'}</dd></div>
      <div><dt>Cadence d’acquisition</dt><dd>{typeof metadata.physical_fps === 'number'
        ? `${number.format(metadata.physical_fps)} i/s${metadata.timing_source?.startsWith('declared_') ? ' · déclarée' : ''}`
        : vision?.automatic?.estimated_fps ? `${number.format(vision.automatic.estimated_fps)} i/s · estimée` : 'À établir'}</dd></div>
      {vision?.automatic?.scale_m_per_px && <div><dt>Échelle estimée au départ</dt><dd>{number.format(vision.automatic.scale_m_per_px * 1000)} mm/px</dd></div>}
      {vision && <div><dt>Suivi exploitable</dt><dd>{vision.quality.usable_frames} / {vision.frames.length} images</dd></div>}
    </dl>
    {notes.length > 0 && <ul className="capture-notes">{notes.map((note) => <li key={note}>{note}</li>)}</ul>}
    {vision?.automatic && <p className="hint">{vision.automatic.assumptions.join(' ')}</p>}
    {vision?.club_reference && <p className="hint">{vision.club_reference.assumption}</p>}
  </section>;
}
