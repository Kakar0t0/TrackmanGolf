import type { TrajectoryPoint } from '@golf/contracts';
import type { FlightCorridor } from './landscape';

export type CameraMode = 'tee' | 'follow' | 'side' | 'overhead' | 'landing';

export type ReplayClock = {
  time: number;
  mode: CameraMode;
};

export function sampleIndex(points: readonly TrajectoryPoint[], time: number) {
  let lower = 0;
  let upper = points.length;
  while (lower < upper) {
    const middle = Math.floor((lower + upper) / 2);
    if (points[middle].t_s <= time) lower = middle + 1;
    else upper = middle;
  }
  return Math.max(0, lower - 1);
}

export function interpolatePoint(points: readonly TrajectoryPoint[], time: number) {
  if (!points.length) return undefined;
  const index = sampleIndex(points, time);
  const a = points[index];
  const b = points[index + 1];
  if (!b || time <= a.t_s) return a;
  const fraction = (time - a.t_s) / (b.t_s - a.t_s);
  return {
    t_s: time,
    x_m: a.x_m + fraction * (b.x_m - a.x_m),
    y_m: a.y_m + fraction * (b.y_m - a.y_m),
    z_m: a.z_m + fraction * (b.z_m - a.z_m),
    phase: a.phase,
  };
}

export function getTrajectoryBounds(points: readonly TrajectoryPoint[], comparison: readonly TrajectoryPoint[]) {
  let minX = 0;
  let maxX = 0;
  let maxHeight = 0;
  let minZ = 0;
  let maxZ = 0;
  for (const shot of [points, comparison]) {
    for (const point of shot) {
      minX = Math.min(minX, point.x_m);
      maxX = Math.max(maxX, point.x_m);
      maxHeight = Math.max(maxHeight, point.y_m);
      minZ = Math.min(minZ, point.z_m);
      maxZ = Math.max(maxZ, point.z_m);
    }
  }
  return { minX, maxX, maxHeight, minZ, maxZ };
}

export type Bounds = ReturnType<typeof getTrajectoryBounds>;

export function flightCorridor({ maxX, minZ, maxZ }: Bounds): FlightCorridor {
  return {
    halfWidth: Math.max(46, Math.ceil(Math.max(-minZ, maxZ) / 10) * 10 + 7),
    end: Math.max(328, Math.ceil(maxX / 25) * 25 + 18),
  };
}

export function groundContact(points: readonly TrajectoryPoint[]) {
  for (let cursor = points.length - 1; cursor > 0; cursor -= 1) {
    if (points[cursor].phase === 'flight') return points[cursor];
  }
  return undefined;
}
