import type { TrajectoryPoint } from '@golf/contracts';
import { useFrame } from '@react-three/fiber';
import { memo, useEffect, useMemo, useRef, type RefObject } from 'react';
import { PerspectiveCamera, Vector3, type Group } from 'three';
import { Line2 } from 'three/addons/lines/Line2.js';
import { LineGeometry } from 'three/addons/lines/LineGeometry.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';
import { groundContact, interpolatePoint, sampleIndex, type Bounds, type ReplayClock } from './replay';

export const initialCameraPosition: [number, number, number] = [-12.4, 5.1, 5.9];
const initialLook = new Vector3(68, 0.3, -2.0);
const traceColor = '#e2ff84';
const comparisonColor = '#f2b66f';

function FlightLine({ points, compared, clock }: {
  points: readonly TrajectoryPoint[];
  compared: boolean;
  clock?: RefObject<ReplayClock>;
}) {
  const line = useMemo(() => {
    if (points.length < 2) return null;
    const geometry = new LineGeometry();
    geometry.setPositions(points.flatMap((point) => [point.x_m, point.y_m, point.z_m]));
    const material = new LineMaterial({
      color: compared ? comparisonColor : traceColor,
      linewidth: compared ? 2 : 3.2,
      depthWrite: false,
      depthTest: false,
      transparent: true,
      opacity: compared ? 0.76 : 0.96,
      toneMapped: false,
    });
    const display = new Line2(geometry, material);
    display.renderOrder = compared ? 10 : 11;
    return display;
  }, [points, compared]);
  useEffect(() => () => {
    line?.geometry.dispose();
    line?.material.dispose();
  }, [line]);
  useFrame(() => {
    if (line && clock) line.geometry.instanceCount = sampleIndex(points, clock.current.time);
  });
  return line ? <primitive object={line} /> : null;
}

export const ShotView = memo(function ShotView({ points, comparison, clock, bounds, radius }: {
  points: readonly TrajectoryPoint[];
  comparison: readonly TrajectoryPoint[];
  clock: RefObject<ReplayClock>;
  bounds: Bounds;
  radius: number;
}) {
  const ball = useRef<Group>(null);
  const smoothLook = useRef(initialLook.clone());
  const nextLook = useRef(new Vector3());
  const nextCamera = useRef(new Vector3());
  const contact = useMemo(() => groundContact(points), [points]);
  const reduceMotion = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches, []);
  const initialized = useRef(false);
  useFrame(({ camera, size, invalidate }, delta) => {
    const sample = interpolatePoint(points, clock.current.time);
    if (ball.current && sample) ball.current.position.set(sample.x_m, sample.y_m + radius, sample.z_m);

    nextCamera.current.set(...initialCameraPosition);
    const aspect = size.width / size.height;
    nextCamera.current.z *= Math.min(1, Math.max(0.18, (aspect - 0.8) * 0.55 + 0.18));
    nextLook.current.copy(initialLook);
    const cameraMode = clock.current.mode;
    const furthest = Math.max(92, bounds.maxX);
    const spanX = furthest - bounds.minX;
    const spanZ = bounds.maxZ - bounds.minZ;
    const middleX = (bounds.minX + furthest) / 2;
    const middleZ = (bounds.minZ + bounds.maxZ) / 2;

    if (cameraMode === 'follow' && sample) {
      const previous = interpolatePoint(points, clock.current.time - 0.08) ?? sample;
      const next = interpolatePoint(points, clock.current.time + 0.08) ?? sample;
      const heading = Math.atan2(next.z_m - previous.z_m, next.x_m - previous.x_m);
      nextCamera.current.set(sample.x_m - 12 * Math.cos(heading), sample.y_m + 6.8,
        sample.z_m + 6 - 12 * Math.sin(heading));
      nextLook.current.set(sample.x_m + 3.6 * Math.cos(heading), sample.y_m + 0.6,
        sample.z_m + 3.6 * Math.sin(heading));
    }
    if (cameraMode === 'side') {
      const fov = camera instanceof PerspectiveCamera ? camera.fov : 46;
      const tangent = Math.tan(fov * Math.PI / 360);
      const dia = Math.max(spanX / (tangent * (size.width / size.height)), bounds.maxHeight / tangent);
      nextCamera.current.set(middleX, Math.max(8, bounds.maxHeight * 0.64), middleZ + 0.63 * dia + spanZ / 2 + 5);
      nextLook.current.set(middleX, Math.max(3, bounds.maxHeight * 0.45), middleZ);
    }
    if (cameraMode === 'overhead') {
      const spread = Math.max(spanX, spanZ * 1.65);
      nextCamera.current.set(middleX - spread * 0.19, Math.max(bounds.maxHeight + 20, spread * 1.03), middleZ + spread * 0.19);
      nextLook.current.set(middleX, 0, middleZ);
    }
    if (cameraMode === 'landing' && contact) {
      nextCamera.current.set(contact.x_m + 10, 5.3, contact.z_m + 14);
      nextLook.current.set(contact.x_m, 1.1, contact.z_m);
    }
    const remaining = Math.max(camera.position.distanceToSquared(nextCamera.current), smoothLook.current.distanceToSquared(nextLook.current));
    const smoothing = initialized.current && !reduceMotion && remaining > 0.0004;
    const blend = smoothing ? 1 - Math.exp(-Math.min(delta, 0.12) * 7.8) : 1;
    camera.position.lerp(nextCamera.current, blend);
    smoothLook.current.lerp(nextLook.current, blend);
    camera.lookAt(smoothLook.current);
    initialized.current = true;
    if (smoothing) invalidate();
  });
  return <>
    <FlightLine points={comparison} compared />
    <FlightLine points={points} compared={false} clock={clock} />
    {points.length > 0 && <group ref={ball}>
      <mesh>
        <sphereGeometry args={[radius, 10, 7]} /><meshStandardMaterial color="#fff4dd" roughness={0.45} />
      </mesh>
      <points renderOrder={12}>
        <bufferGeometry>
          <float32BufferAttribute attach="attributes-position" args={[[0, 0, 0], 3]} />
        </bufferGeometry>
        <pointsMaterial color="#fbffda" size={5.5} sizeAttenuation={false} depthWrite={false}
          depthTest={false} toneMapped={false} />
      </points>
    </group>}
  </>;
});
