import type { Settings } from '@golf/contracts';
import { ArrowDownToLine, ArrowRight, RotateCcw, Save } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Feedback, PageHeading } from '../components/ui';
import { defaultSettings, useWorkspaceState, type Graphics, type Units } from '../state';
import type { Workspace } from '../workspace';

type NumberFieldProps = { name: string; label: string; value: number | null; min: number; max: number; optional?: boolean; hint?: string };

function NumberField({ name, label, value, min, max, optional, hint }: NumberFieldProps) {
  return <label>{label}
    <input type="number" name={name} defaultValue={value ?? ''} min={min} max={max} step="any"
      required={!optional} placeholder={optional ? 'Calculée selon l’altitude' : undefined} />
    {hint && <small className="hint">{hint}</small>}
  </label>;
}

export function SettingsPage({ workspace }: { workspace: Workspace }) {
  const { units, graphics, cloudy, settings, setUnits, setGraphics, setCloudy, setSettings } = useWorkspaceState();
  const [formKey, setFormKey] = useState(0);
  const [notice, setNotice] = useState<{ text: string; error: boolean } | null>(null);
  const [reset, setReset] = useState(false);
  const values = reset ? defaultSettings : settings;
  const realCalibrations = workspace.calibrations.filter((calibration) => calibration.origin === 'REAL');

  function saveSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const read = (key: string) => Number(data.get(key));
    const pressure = data.get('pressure_hpa');
    const spin: Settings['spin_rpms'] = [read('spin_low'), read('spin_medium'), read('spin_high')];
    if (!(spin[0] <= spin[1] && spin[1] <= spin[2])) {
      setNotice({ text: 'Saisissez les trois hypothèses de rotation en ordre croissant.', error: true });
      return;
    }
    const next: Settings = {
      drag_coefficient: read('drag_coefficient'),
      lift_scale: read('lift_scale'),
      spin_source: 'manual',
      temperature_c: read('temperature_c'),
      altitude_m: read('altitude_m'),
      pressure_pa: pressure === '' ? null : Number(pressure) * 100,
      relative_humidity: read('humidity_percent') / 100,
      wind_x_m_s: read('wind_x_m_s'),
      wind_y_m_s: read('wind_y_m_s'),
      wind_z_m_s: read('wind_z_m_s'),
      surface: data.get('surface') as Settings['surface'],
      spin_rpms: spin,
    };
    setSettings(next);
    setReset(false);
    setNotice({ text: 'Paramètres enregistrés. Appliquez-les dans Analyses, sur la frappe de votre choix.', error: false });
  }

  return <>
    <PageHeading title="Paramètres" />
    <div className="detail-grid settings-grid">
      <form className="panel stack" onSubmit={saveSettings} onChange={() => setNotice(null)} key={formKey}>
        <div className="section-title"><h2>Conditions de simulation</h2><p>Ces réglages servent à rejouer une frappe dans le mode expert. Leur application remplace les hypothèses de rotation du club pour cette révision.</p></div>
        <fieldset className="settings-group">
          <legend>Aérodynamique</legend>
          <div className="field-grid">
            <NumberField name="drag_coefficient" label="Coefficient de traînée" value={values.drag_coefficient ?? 0.25} min={0.1} max={0.6} hint="Freinage de la balle dans l’air" />
            <NumberField name="lift_scale" label="Pente de portance" value={values.lift_scale ?? 1.5} min={0} max={3} hint="Effet de la rotation sur la portance" />
          </div>
        </fieldset>
        <fieldset className="settings-group">
          <legend>Atmosphère</legend>
          <div className="field-grid">
            <NumberField name="temperature_c" label="Température (°C)" value={values.temperature_c} min={-40} max={60} />
            <NumberField name="altitude_m" label="Altitude (m)" value={values.altitude_m} min={-500} max={6000} />
            <NumberField name="pressure_hpa" label="Pression au lieu de frappe (hPa)" value={values.pressure_pa == null ? null : values.pressure_pa / 100} min={400} max={1150} optional />
            <NumberField name="humidity_percent" label="Humidité relative (%)" value={values.relative_humidity * 100} min={0} max={100} />
          </div>
        </fieldset>
        <fieldset className="settings-group">
          <legend>Vent</legend>
          <div className="field-grid field-grid-three">
            <NumberField name="wind_x_m_s" label="Longitudinal (m/s)" value={values.wind_x_m_s} min={-40} max={40} hint="Positif vers la cible" />
            <NumberField name="wind_z_m_s" label="Latéral (m/s)" value={values.wind_z_m_s} min={-40} max={40} hint="Positif vers la droite" />
            <NumberField name="wind_y_m_s" label="Vertical (m/s)" value={values.wind_y_m_s} min={-20} max={20} hint="Positif vers le haut" />
          </div>
        </fieldset>
        <fieldset className="settings-group">
          <legend>Terrain</legend>
          <label>Surface<select name="surface" defaultValue={values.surface}>
            <option value="fairway">Fairway</option><option value="green">Green</option><option value="soft">Terrain souple</option>
          </select></label>
        </fieldset>
        <fieldset className="settings-group">
          <legend>Hypothèses de rotation</legend>
          <div className="field-grid field-grid-three">
            <NumberField name="spin_low" label="Faible (tr/min)" value={values.spin_rpms[0]} min={0} max={14000} />
            <NumberField name="spin_medium" label="Intermédiaire (tr/min)" value={values.spin_rpms[1]} min={0} max={14000} />
            <NumberField name="spin_high" label="Élevée (tr/min)" value={values.spin_rpms[2]} min={0} max={14000} />
          </div>
        </fieldset>
        {notice && <Feedback text={notice.text} error={notice.error} />}
        <div className="actions">
          <button type="submit" className="button primary"><Save size={16} aria-hidden="true" /> Enregistrer les conditions</button>
          <button type="button" className="button secondary" onClick={() => { setReset(true); setFormKey(formKey + 1); setNotice(null); }}>
            <RotateCcw size={16} aria-hidden="true" /> Rétablir les valeurs par défaut
          </button>
        </div>
      </form>
      <aside className="stack">
        <section className="panel stack">
          <h2>Affichage</h2>
          <label>Unités<select value={units} onChange={(event) => setUnits(event.target.value as Units)}>
            <option value="metric">Métriques · m, km/h</option><option value="imperial">Impériales · yd, mph</option>
          </select></label>
          <label>Qualité graphique<select value={graphics} onChange={(event) => setGraphics(event.target.value as Graphics)}>
            <option value="balanced">Équilibrée</option><option value="low">Légère</option>
          </select></label>
          <label>Ciel du practice<select value={cloudy ? 'cloudy' : 'clear'} onChange={(event) => setCloudy(event.target.value === 'cloudy')}>
            <option value="clear">Dégagé</option><option value="cloudy">Couvert</option>
          </select></label>
        </section>
        <section className="panel stack">
          <h2>Configurations caméra</h2>
          <p className="hint">{realCalibrations.length} {realCalibrations.length === 1 ? 'configuration de capture enregistrée' : 'configurations de capture enregistrées'}.</p>
          <Link className="text-link" to="/calibration">Ouvrir la calibration <ArrowRight size={15} /></Link>
        </section>
        <section className="panel stack">
          <h2>Données locales</h2>
          <p className="hint">Les sessions, vidéos importées et analyses restent sur cet ordinateur. Les exports contiennent les résultats.</p>
          <a className="text-link" href="/api/export?format=json"><ArrowDownToLine size={15} aria-hidden="true" /> Exporter les résultats JSON</a>
        </section>
      </aside>
    </div>
  </>;
}
