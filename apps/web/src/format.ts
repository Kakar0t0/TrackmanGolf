import type { Origin, ShotMetric, ShotStatus } from '@golf/contracts';
import type { Units } from './state';

export const number = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 });
export const date = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' });

export const statusLabel = {
  MEASURED: 'Mesuré',
  ESTIMATED: 'Estimé',
  SIMULATED: 'Simulé',
  UNAVAILABLE: 'Indisponible',
} as const;

export const shotStateLabel: Record<ShotStatus, string> = {
  queued: 'En attente',
  running: 'Analyse en cours',
  completed: 'Analyse terminée',
  failed: 'Échec',
  cancelled: 'Annulée',
};

export const originLabel: Record<Origin, string> = { REAL: 'Capture réelle', SYNTHETIC: 'Données synthétiques' };

export const metricLabels: Record<string, string> = {
  estimated_fps: 'Cadence de capture estimée',
  scale_m_per_px: 'Échelle locale',
  observed_distance_px: 'Déplacement dans l’image',
  departure_frame: 'Image de départ',
  speed_m_s: 'Vitesse projetée',
  angle_deg: 'Angle vertical projeté',
  carry_m: 'Carry',
  total_m: 'Distance totale',
  apex_m: 'Hauteur maximale',
  flight_time_s: 'Temps de vol',
  departure_s: 'Départ estimé',
  launch_x_m: 'Position initiale X',
  launch_y_m: 'Position initiale Y',
  point_count: 'Images exploitables',
  landing_angle_deg: 'Angle de descente',
  landing_speed_m_s: 'Vitesse à l’atterrissage',
  roll_m: 'Roulement',
  bounce_m: 'Rebond',
  lateral_m: 'Déviation latérale',
  backspin_rpm: 'Rotation arrière',
  azimuth_deg: 'Direction horizontale',
  club_speed_m_s: 'Vitesse de tête',
  smash_factor: 'Smash factor',
  spin_axis_deg: 'Axe de rotation',
  club_path_deg: 'Chemin de club',
  face_angle_deg: 'Orientation de face',
  attack_angle_deg: 'Angle d’attaque',
  dynamic_loft_deg: 'Loft dynamique',
  face_to_path_deg: 'Face par rapport au chemin',
};

export function metricUnit(unit: string, units: Units): { label: string; factor: number } {
  if (units === 'imperial' && unit === 'm') return { label: 'yd', factor: 1 / 0.9144 };
  if (unit === 'm/s') return units === 'imperial'
    ? { label: 'mph', factor: 1 / 0.44704 }
    : { label: 'km/h', factor: 3.6 };
  if (unit === 'm/px') return { label: 'mm/px', factor: 1000 };
  return { label: unit === 'deg' ? '°' : unit === 'rpm' ? 'tr/min' : unit, factor: 1 };
}

export function displayMetric(metric: ShotMetric | undefined, units: Units) {
  const display = metricUnit(metric?.unit ?? '', units);
  return {
    value: metric?.value == null ? '—' : number.format(metric.value * display.factor),
    unit: display.label,
    uncertainty: metric?.uncertainty == null ? null : number.format(metric.uncertainty * display.factor),
  };
}
