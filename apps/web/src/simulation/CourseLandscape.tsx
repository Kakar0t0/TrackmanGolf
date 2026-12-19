import { useFrame, useThree } from '@react-three/fiber';
import { memo, useEffect, useLayoutEffect, useMemo, useRef } from 'react';
import {
  BackSide, CanvasTexture, Color, DoubleSide, Object3D, SRGBColorSpace, Vector3,
  type DirectionalLight, type InstancedMesh, type PlaneGeometry,
} from 'three';
import { createConiferCrown, createGround, createGroundMaterial, createLeafCrown, elevation, greens, sceneryRandom, type FlightCorridor } from './landscape';

type Props = {
  units: 'metric' | 'imperial';
  graphics: 'balanced' | 'low';
  wind: number;
  darkSky: boolean;
  corridor: FlightCorridor;
};

const sunDirection = new Vector3(0.58, 0.62, -0.5).normalize();
const clearHorizon = '#b7c8c0';
const cloudyHorizon = '#a0adae';

const skyVertex = `
  varying vec3 vSurface;
  void main() {
    vSurface = (modelMatrix * vec4(position, 1.0)).xyz;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const skyFragment = `
  varying vec3 vSurface;
  uniform vec3 zenith;
  uniform vec3 horizon;
  uniform vec3 sunlight;
  uniform vec3 sunDirection;
  uniform float cloudy;

  float cloudHash(vec2 q) {
    vec3 f = fract(vec3(q, q.x+q.y) * vec3(0.083, 0.129, 0.107));
    f += dot(f, f.yzx + 19.93);
    return fract((f.x+f.z)*f.y);
  }

  float cloudNoise(vec2 q) {
    vec2 i = floor(q), f = fract(q);
    vec2 u = f*f*(3.0-2.0*f);
    return mix(mix(cloudHash(i),cloudHash(i+vec2(1,0)),u.x),
      mix(cloudHash(i+vec2(0,1)),cloudHash(i+vec2(1,1)),u.x),u.y);
  }

  float cloudField(vec2 p) {
    return 0.56*cloudNoise(p) + 0.25*cloudNoise(p*2.08)
        + 0.12*cloudNoise(p*4.27) + 0.07*cloudNoise(p*8.15);
  }

  void main() {
    vec3 ray = normalize(vSurface-cameraPosition);
    float altitude = clamp(ray.y, 0.0, 1.0);
    vec3 color = mix(horizon, zenith, pow(altitude, 0.53));
    float sun = max(dot(ray, sunDirection), 0.0);
    color += sunlight * (0.25*pow(sun, 14.0) + 0.65*pow(sun, 720.0)) * (1.0-cloudy*0.85);
    vec2 cloudUv = ray.xz / (0.21 + altitude) * 2.9 + vec2(11.9,5.4);
    float field = altitude > 0.01 ? cloudField(cloudUv) : 0.0;
    float cover = smoothstep(0.56-cloudy*0.16, 0.79-cloudy*0.15, field);
    cover *= smoothstep(0.01,0.14,altitude);
    float highlight = smoothstep(0.52,0.81,field + 0.07*sun);
    vec3 cloudColor = mix(horizon*0.92, sunlight*0.93, highlight);
    color = mix(color, cloudColor, cover*0.95);
    gl_FragColor = vec4(color,1.0);
    #include <colorspace_fragment>
  }
`;

function Sky({ dark }: { dark: boolean }) {
  const uniforms = useMemo(() => ({
    zenith: { value: new Color(dark ? '#7a8a99' : '#7196b4') },
    horizon: { value: new Color(dark ? cloudyHorizon : clearHorizon) },
    sunlight: { value: new Color(dark ? '#d3d8d6' : '#f3e7d2') },
    sunDirection: { value: sunDirection },
    cloudy: { value: dark ? 1 : 0 },
  }), [dark]);
  return <mesh position={[220, 0, 0]} frustumCulled={false} renderOrder={-100}>
    <sphereGeometry args={[1350, 28, 16]} />
    <shaderMaterial uniforms={uniforms} vertexShader={skyVertex} fragmentShader={skyFragment}
      side={BackSide} depthWrite={false} toneMapped={false} />
  </mesh>;
}

type TreePiece = {
  xyz: [number, number, number];
  scale: [number, number, number];
  yaw: number;
  shade: Color;
};

const foliageColors = ['#264735', '#304e37', '#42633a', '#4b6840', '#526e42', '#587246', '#3e5a36'];

function generateForest(corridor: FlightCorridor, low: boolean) {
  const random = sceneryRandom(484);
  const pine: TreePiece[] = [];
  const canopy: TreePiece[] = [];
  const trunk: TreePiece[] = [];
  const count = low ? 171 : 310;
  const nearEdge = Math.max(27, corridor.halfWidth - 15);
  const colorAt = () => new Color(foliageColors[Math.floor(random() * foliageColors.length)]);
  for (let i = 0; i < count; i += 1) {
    const side = i % 2 ? -1 : 1;
    const near = i < count * 0.72;
    const x = near
      ? -12 + random() ** 1.3 * 375
      : corridor.end + 30 + random() * 420;
    const z = near
      ? side * (nearEdge + 5 * Math.sin(x * 0.038 + side) + random() ** 1.7 * 110)
      : (random() - 0.5) * 358;
    const base = elevation(x, z, corridor);
    const height = 4.1 + random() * 8.6 + (near && x < 42 ? 2 : 0);
    const width = height * (0.15 + random() * 0.13);
    const shade = colorAt();
    const yaw = random() * Math.PI * 2;
    const evergreen = random() < 0.43;
    trunk.push({
      xyz: [x, base + height * 0.31, z],
      scale: [height * 0.017, height * 0.63, height * 0.017],
      yaw, shade: new Color('#655445').multiplyScalar(0.82 + random() * 0.33),
    });
    if (evergreen) {
      pine.push({ xyz: [x, base + height * 0.59, z], scale: [width, height * 0.83, width * 0.9], yaw, shade });
      continue;
    }
    canopy.push({
      xyz: [x, base + height * 0.77, z],
      scale: [width * 1.13, height * 0.25, width * 1.04], shade, yaw,
    });
    const lobes = low ? 3 : 5;
    for (let lobe = 0; lobe < lobes; lobe += 1) {
      const bearing = yaw + lobe * 2 * Math.PI / lobes;
      const radius = width * (0.42 + random() * 0.52);
      canopy.push({
        xyz: [x + radius * Math.cos(bearing), base + height * (0.61 + random() * 0.2), z + radius * Math.sin(bearing)],
        scale: [width * (0.56 + random() * 0.38), height * 0.17, width * (0.56 + random() * 0.42)],
        yaw: bearing, shade: shade.clone().multiplyScalar(0.77 + random() * 0.52),
      });
    }
  }
  const shrubCount = low ? 60 : 115;
  for (let i = 0; i < shrubCount; i += 1) {
    const x = 9 + random() * 320;
    const z = (i % 2 ? -1 : 1) * (nearEdge + 17 + 10 * Math.sin(x * 0.057) + 30 * random());
    const height = 0.5 + 1.02 * random();
    const base = elevation(x, z, corridor);
    canopy.push({ xyz: [x, base + height * 0.64, z], scale: [height * 1.65, height, height * 1.06], yaw: x, shade: colorAt() });
  }
  return { pine, canopy, trunk };
}

function Forest({ corridor, low }: { corridor: FlightCorridor; low: boolean }) {
  const trees = useMemo(() => generateForest(corridor, low), [corridor, low]);
  const pines = useRef<InstancedMesh>(null);
  const canopies = useRef<InstancedMesh>(null);
  const trunks = useRef<InstancedMesh>(null);
  const pineCrown = useMemo(() => createConiferCrown(low), [low]);
  const leafCrown = useMemo(() => createLeafCrown(low), [low]);
  useEffect(() => () => { pineCrown.dispose(); leafCrown.dispose(); }, [pineCrown, leafCrown]);
  useLayoutEffect(() => {
    const transform = new Object3D();
    const apply = (mesh: InstancedMesh | null, pieces: TreePiece[]) => {
      if (!mesh) return;
      pieces.forEach(({ xyz, scale, yaw, shade }, index) => {
        transform.position.set(...xyz);
        transform.scale.set(...scale);
        transform.rotation.y = yaw;
        transform.updateMatrix();
        mesh.setMatrixAt(index, transform.matrix);
        mesh.setColorAt(index, shade);
      });
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      mesh.computeBoundingSphere();
    };
    apply(pines.current, trees.pine);
    apply(canopies.current, trees.canopy);
    apply(trunks.current, trees.trunk);
  }, [trees]);
  return <>
    <instancedMesh ref={trunks} args={[undefined, undefined, trees.trunk.length]} count={trees.trunk.length}
      castShadow={!low}>
      <cylinderGeometry args={[0.53, 1, 1, 7]} /><meshStandardMaterial roughness={1} />
    </instancedMesh>
    <instancedMesh ref={canopies} args={[leafCrown, undefined, trees.canopy.length]} count={trees.canopy.length}
      castShadow={!low}>
      <meshStandardMaterial roughness={0.96} vertexColors />
    </instancedMesh>
    <instancedMesh ref={pines} args={[pineCrown, undefined, trees.pine.length]} count={trees.pine.length}
      castShadow={!low}>
      <meshStandardMaterial roughness={0.94} vertexColors />
    </instancedMesh>
  </>;
}

function Flag({ color, wind, x, z }: { color: string; wind: number; x: number; z: number }) {
  const geometry = useRef<PlaneGeometry>(null);
  useFrame(({ clock }) => {
    const positions = geometry.current?.getAttribute('position');
    if (!positions) return;
    const time = clock.elapsedTime * (2.9 + Math.min(Math.abs(wind), 15) * 0.18);
    for (let i = 0; i < positions.count; i += 1) {
      const distance = positions.getX(i) + 0.66;
      positions.setZ(i, distance * (0.05 + Math.min(Math.abs(wind), 15) * 0.007)
        * Math.sin(distance * 5.9 - time + x * 0.3));
    }
    positions.needsUpdate = true;
    geometry.current?.computeVertexNormals();
  });
  return <group position={[x, 0, z]} rotation={[0, -Math.PI / 2 + 0.17, 0]}>
    <mesh position={[0, 1.55, 0]} castShadow>
      <cylinderGeometry args={[0.025, 0.033, 3.1, 7]} />
      <meshStandardMaterial color="#eeebe2" roughness={0.64} />
    </mesh>
    <mesh position={[0.66, 2.77, 0]}>
      <planeGeometry ref={geometry} args={[1.32, 0.61, 8, 3]} />
      <meshStandardMaterial color={color} roughness={0.86} side={DoubleSide} />
    </mesh>
    <mesh position={[0, 0.006, 0]} rotation={[-Math.PI / 2, 0, 0]}>
      <circleGeometry args={[0.135, 14]} />
      <meshBasicMaterial color="#273a2c" />
    </mesh>
  </group>;
}

function signTexture(label: string, units: string) {
  const canvas = document.createElement('canvas');
  canvas.width = 384;
  canvas.height = 192;
  const ctx = canvas.getContext('2d');
  if (!ctx) return undefined;
  ctx.fillStyle = '#283b32'; ctx.fillRect(0, 0, 384, 192);
  ctx.strokeStyle = '#c9ba8d'; ctx.lineWidth = 6; ctx.strokeRect(9, 9, 366, 174);
  ctx.fillStyle = '#f1ead6';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.font = 'bold 104px Arial'; ctx.fillText(label, 192, 88);
  ctx.font = 'bold 29px Arial'; ctx.fillText(units, 192, 150);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

function DistanceSign({ label, units, x, z }: { label: string; units: string; x: number; z: number }) {
  const texture = useMemo(() => signTexture(label, units), [label, units]);
  useEffect(() => () => texture?.dispose(), [texture]);
  return <group position={[x, 0, z]} rotation={[0, -Math.PI / 2 + (z > 0 ? 0.07 : -0.07), 0]}>
    <mesh position={[0, 0.47, 0]} castShadow><boxGeometry args={[0.14, 0.94, 0.14]} />
      <meshStandardMaterial color="#6e6252" roughness={0.91} />
    </mesh>
    <mesh position={[0, 1.16, 0.018]}>
      <planeGeometry args={[2.85, 1.425]} /><meshBasicMaterial map={texture} color={texture ? '#ffffff' : '#50644e'} />
    </mesh>
    <mesh position={[0, 1.16, -0.018]}><boxGeometry args={[2.85, 1.425, 0.05]} />
      <meshStandardMaterial color="#283b32" roughness={0.92} />
    </mesh>
  </group>;
}

function TeeBox() {
  return <group>
    {[-2.1, 2.1].map((z) => <mesh key={z} position={[-0.72, 0.115, z]} castShadow>
      <sphereGeometry args={[0.115, 10, 7]} /><meshStandardMaterial color="#dad8ca" roughness={0.72} />
    </mesh>)}
  </group>;
}

export const CourseLandscape = memo(function CourseLandscape({ units, graphics, wind, darkSky, corridor }: Props) {
  const low = graphics === 'low';
  const invalidate = useThree((state) => state.invalidate);
  const sun = useRef<DirectionalLight>(null);
  const ground = useMemo(() => createGround(corridor, low), [corridor, low]);
  const turf = useMemo(createGroundMaterial, []);
  const lightTarget = useMemo(() => new Object3D(), []);
  lightTarget.position.set(71, 0, 0);
  useEffect(() => () => ground.dispose(), [ground]);
  useEffect(() => () => turf.dispose(), [turf]);
  useEffect(() => {
    if (sun.current && !low) sun.current.shadow.needsUpdate = true;
    invalidate();
  }, [corridor, units, low, invalidate]);
  const yard = units === 'imperial';
  return <>
    <Sky dark={darkSky} />
    <fogExp2 attach="fog" args={[darkSky ? cloudyHorizon : clearHorizon, darkSky ? 0.0031 : 0.0025]} />
    <hemisphereLight args={[darkSky ? '#d4dfe3' : '#e5eef5', '#798162', darkSky ? 1.39 : 1.72]} />
    <primitive object={lightTarget} />
    <directionalLight ref={sun} target={lightTarget} position={[137, 71, -58]} color={darkSky ? '#e5e9e9' : '#fff1d2'}
      intensity={darkSky ? 0.73 : 2.32} castShadow={!low}
      shadow-autoUpdate={false} shadow-mapSize={[1024, 1024]} shadow-camera-left={-108} shadow-camera-right={108}
      shadow-camera-top={112} shadow-camera-bottom={-112} shadow-camera-far={288}
      shadow-normalBias={0.14} shadow-bias={-0.00015} />
    <mesh geometry={ground} material={turf} receiveShadow dispose={null} />
    <Forest corridor={corridor} low={low} />
    <TeeBox />
    {greens.map((green) => <Flag key={green.x} color={green.flag} x={green.x} z={green.z} wind={wind} />)}
    {[25, 50, 100, 150, 200, 250, 300].map((label, index) =>
      <DistanceSign key={label} label={String(label)} units={yard ? 'YD' : 'M'} x={label * (yard ? 0.9144 : 1)}
        z={index % 2 === 0 ? -12 - index * 0.9 : 13 + index * 0.68} />)}
  </>;
});
