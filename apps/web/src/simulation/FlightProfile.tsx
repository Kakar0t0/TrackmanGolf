import type { TrajectoryPoint } from '@golf/contracts';
import { useId } from 'react';
import { interpolatePoint, type Bounds } from './replay';

export function FlightProfile({ points, comparison, time, bounds, units }: {
  points: readonly TrajectoryPoint[];
  comparison: readonly TrajectoryPoint[];
  time: number;
  bounds: Bounds;
  units: 'metric' | 'imperial';
}) {
  const gradient = useId();
  if (!points.length && !comparison.length) {
    return <div className="course-profile course-profile-empty">
      <strong>Profil de vol</strong>
      <span>Le parcours 3D nécessite WebGL2. Le profil de vol sera disponible après une analyse.</span>
    </div>;
  }
  const length = Math.max(5, bounds.maxX - bounds.minX);
  const height = Math.max(2, bounds.maxHeight);
  const scale = Math.min(621 / length, 210 / height);
  const ground = 258;
  const left = 44;
  const x = (distance: number) => left + (distance - bounds.minX) * scale;
  const y = (altitude: number) => ground - altitude * scale;
  const line = (samples: readonly TrajectoryPoint[]) =>
    samples.map((point) => `${x(point.x_m).toFixed(2)},${y(point.y_m).toFixed(2)}`).join(' ');
  const sample = interpolatePoint(points, time);
  const unitFactor = units === 'imperial' ? 1 / 0.9144 : 1;
  const unit = units === 'imperial' ? 'yd' : 'm';
  const label = (value: number) => Math.round(value * unitFactor).toLocaleString('fr-FR');
  return <div className="course-profile">
    <span className="course-profile-caption">Profil de vol · WebGL2 indisponible</span>
    <svg viewBox="0 0 700 300" role="img" aria-label="Profil de vol et point de replay">
      <defs><linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
        <stop offset="0" stopColor="#92bb6d" stopOpacity="0.28" />
        <stop offset="1" stopColor="#92bb6d" stopOpacity="0" />
      </linearGradient></defs>
      {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
        const distance = bounds.minX + length * fraction;
        const pos = x(distance);
        return <g key={fraction}>
          <line x1={pos} x2={pos} y1={33} y2={ground} stroke="#344b3f" />
          <text x={pos} y={ground + 24} textAnchor="middle">{label(distance)} {unit}</text>
        </g>;
      })}
      {[0, 0.5, 1].map((fraction) => <g key={fraction}>
        <line x1={left} x2={left + length * scale} y1={y(height * fraction)} y2={y(height * fraction)} stroke="#344b3f" />
        {fraction > 0 && <text x={left - 7} y={y(height * fraction) - 5} textAnchor="end">{label(height * fraction)}</text>}
      </g>)}
      {points.length > 1 && <polygon points={`${x(points[0].x_m)},${ground} ${line(points)} ${x(points[points.length - 1].x_m)},${ground}`}
        fill={`url(#${gradient})`} />}
      {comparison.length > 1 && <polyline points={line(comparison)} fill="none" stroke="#f2b66f" strokeWidth="2" />}
      {points.length > 1 && <polyline points={line(points)} fill="none" stroke="#d7f377" strokeWidth="2.8" />}
      {sample && <circle cx={x(sample.x_m)} cy={y(sample.y_m)} r={4.5} fill="#fcffdc" />}
    </svg>
  </div>;
}
