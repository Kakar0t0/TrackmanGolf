import { BufferAttribute, BufferGeometry, Color, Float32BufferAttribute, IcosahedronGeometry, MeshStandardMaterial, PlaneGeometry } from 'three';

export const greens = [
  { x: 46, z: -6, across: 5.8, depth: 8.7, angle: -0.22, flag: '#e7ede1' },
  { x: 87, z: 8, across: 9.6, depth: 13.4, angle: 0.27, flag: '#d8ae68' },
  { x: 123, z: -12, across: 10.1, depth: 13.6, angle: -0.33, flag: '#e9e9de' },
  { x: 164, z: 11, across: 11.6, depth: 15.6, angle: 0.42, flag: '#dbb965' },
  { x: 212, z: -5, across: 13.1, depth: 17.7, angle: -0.23, flag: '#e8ede7' },
  { x: 266, z: 12, across: 12.7, depth: 17.2, angle: 0.43, flag: '#d3b16b' },
];

const bunkers = [
  { x: 40, z: 5, across: 4.3, depth: 6.7, angle: 0.62 },
  { x: 72, z: 15, across: 5.8, depth: 8.2, angle: -0.62 },
  { x: 109, z: -19, across: 5.5, depth: 9.5, angle: 0.15 },
  { x: 151, z: 22, across: 5.1, depth: 8.6, angle: -0.78 },
  { x: 202, z: -19, across: 5.7, depth: 10.2, angle: 0.53 },
  { x: 248, z: 22, across: 6.7, depth: 10.5, angle: -0.33 },
];

export function sceneryRandom(seed: number) {
  let state = seed;
  return () => {
    state = Math.imul(1664525, state) + 1013904223;
    return (state >>> 0) / 4294967296;
  };
}

function smoothstep(start: number, end: number, value: number) {
  const t = Math.max(0, Math.min(1, (value - start) / (end - start)));
  return t * t * (3 - 2 * t);
}

export type FlightCorridor = { halfWidth: number; end: number };

export function elevation(x: number, z: number, corridor: FlightCorridor) {
  const side = smoothstep(corridor.halfWidth, corridor.halfWidth + 76, Math.abs(z));
  const edgeRidges = 7
    + 5.5 * Math.sin(x * 0.023 + z * 0.018)
    + 3.2 * Math.sin(x * 0.049 - z * 0.049)
    + 8.5 * Math.sin(z * 0.014 + x * 0.003) ** 2;
  const backHills = smoothstep(corridor.end, corridor.end + 177, x) * (
    21 + 9 * Math.sin(z * 0.014 + x * 0.011) + 8 * Math.sin(z * 0.025 - x * 0.016)
  );
  return side * edgeRidges + backHills;
}

export function createGround(corridor: FlightCorridor, low: boolean) {
  const length = Math.max(1090, corridor.end + 565);
  const width = Math.max(590, corridor.halfWidth * 2 + 365);
  const geometry = new PlaneGeometry(length, width, low ? 108 : 164, low ? 62 : 92);
  geometry.rotateX(-Math.PI / 2);
  geometry.translate(length / 2 - 135, 0, 0);
  const positions = geometry.getAttribute('position') as BufferAttribute;
  for (let i = 0; i < positions.count; i += 1) {
    positions.setY(i, elevation(positions.getX(i), positions.getZ(i), corridor));
  }
  geometry.computeVertexNormals();
  return geometry;
}

export function createConiferCrown(low: boolean) {
  const sections = [
    [-0.5, 0.63], [-0.46, 1], [-0.38, 0.72], [-0.29, 0.64],
    [-0.27, 0.87], [-0.19, 0.6], [-0.09, 0.54], [-0.07, 0.68],
    [0.01, 0.47], [0.10, 0.39], [0.12, 0.51], [0.20, 0.31],
    [0.29, 0.28], [0.36, 0.15], [0.50, 0.012],
  ];
  const slices = low ? 8 : 13;
  const coordinates: number[] = [];
  const colors: number[] = [];
  const faces: number[] = [];
  for (let section = 0; section < sections.length; section += 1) {
    const [y, radius] = sections[section];
    for (let slice = 0; slice < slices; slice += 1) {
      const angle = slice * Math.PI * 2 / slices;
      const branch = Math.sin(angle * 5 + section * 0.8);
      const density = 1 + 0.16 * branch + 0.08 * Math.cos(angle * 3 + section * 0.6);
      coordinates.push(Math.cos(angle) * radius * density, y + 0.03 * branch * radius, Math.sin(angle) * radius * density);
      const shade = 0.68 + 0.26 * (y + 0.5) + 0.12 * Math.sin(section * 1.33) + 0.06 * branch;
      colors.push(shade, shade + 0.032, shade);
      if (section + 1 < sections.length) {
        const a = section * slices + slice;
        const b = section * slices + (slice + 1) % slices;
        faces.push(a, a + slices, b, b, a + slices, b + slices);
      }
    }
  }
  const geometry = new BufferGeometry()
    .setAttribute('position', new Float32BufferAttribute(coordinates, 3))
    .setAttribute('color', new Float32BufferAttribute(colors, 3))
    .setIndex(faces);
  geometry.computeVertexNormals();
  return geometry;
}

export function createLeafCrown(low: boolean) {
  const geometry = new IcosahedronGeometry(1, low ? 0 : 1);
  const positions = geometry.getAttribute('position') as BufferAttribute;
  const colors: number[] = [];
  for (let i = 0; i < positions.count; i += 1) {
    const x = positions.getX(i);
    const y = positions.getY(i);
    const z = positions.getZ(i);
    const texture = Math.sin(8.7 * x + 5.3 * z) * Math.sin(6.7 * y - 4.1 * z) + 0.29 * Math.sin(19.2 * (x - z));
    const lobe = 1 + 0.145 * texture;
    positions.setXYZ(i, x * lobe, y * lobe, z * lobe);
    const shade = 0.82 + 0.12 * y + 0.13 * texture;
    colors.push(shade, shade + 0.026, shade - 0.02);
  }
  geometry.setAttribute('color', new Float32BufferAttribute(colors, 3));
  return geometry;
}

const ellipse = ({ x, z, across, depth, angle }: (typeof bunkers)[number]) =>
  `ellipseDist(p-vec2(${x.toFixed(2)},${z.toFixed(2)}), vec2(${depth.toFixed(2)},${across.toFixed(2)}), ${angle.toFixed(2)})`;

function surfaceShapes(shapes: readonly (typeof bunkers)[number][], name: string) {
  return shapes.map((shape) => `if (abs(p.x-${shape.x.toFixed(2)}) < ${(Math.max(shape.depth, shape.across) * 1.5).toFixed(2)}) {
    ${name} = min(${name}, ${ellipse(shape)});
  }`).join('\n');
}

const grassShader = `
  varying vec2 vCourse;
  uniform vec3 roughColor;
  uniform vec3 fairColor;
  uniform vec3 greenColor;
  uniform vec3 sandColor;

  float turfHash(vec2 q) {
    vec3 f = fract(vec3(q, q.x+q.y) * vec3(0.103, 0.097, 0.107));
    f += dot(f, f.yzx + 31.32);
    return fract((f.x+f.y)*f.z);
  }

  float turfNoise(vec2 q) {
    vec2 i = floor(q), f = fract(q);
    vec2 u = f*f*(3.0-2.0*f);
    return mix(mix(turfHash(i), turfHash(i+vec2(1.0,0.0)), u.x),
               mix(turfHash(i+vec2(0.0,1.0)), turfHash(i+vec2(1.0,1.0)), u.x), u.y);
  }

  float ellipseDist(vec2 q, vec2 dims, float rotation) {
    float c = cos(rotation), s = sin(rotation);
    return length(mat2(c, -s, s, c)*q/dims);
  }

  vec3 turf(vec2 p) {
    float broad = turfNoise(p*0.09);
    float fine = turfNoise(p*1.6);
    float grassDetail = 1.0-smoothstep(0.018,0.12,length(fwidth(p)));
    float blades = grassDetail > 0.01 ? turfNoise(p*vec2(34.0,22.0)) : 0.5;
    float fairCenter = 5.5*sin(p.x*0.014) - 2.2*sin(p.x*0.035);
    float fairWidth = 19.5 + 6.2*sin(p.x*0.014 + 0.75) + 2.9*sin(p.x*0.061);
    float fair = (1.0 - smoothstep(fairWidth - 0.7, fairWidth + 1.15,
        abs(p.y-fairCenter) + 3.0*(broad - 0.5))) * smoothstep(-30.0, 0.0, p.x)
        * (1.0 - smoothstep(278.0, 333.0, p.x));
    float fairShade = 0.86 + 0.19*smoothstep(-0.20, 0.20, sin((p.x+p.y*0.62)*0.43 + 0.46));

    float green = 5.0;
    ${surfaceShapes(greens, 'green')}
    float fringe = 1.0 - smoothstep(0.92,1.12,green + (broad-0.5)*0.12);
    float collar = 1.0 - smoothstep(0.86,0.99,green + (broad-0.5)*0.10);
    float greenShade = 0.94 + 0.105*smoothstep(-0.12,0.12,sin((p.y-p.x*0.37)*1.13));

    float sand = 5.0;
    ${surfaceShapes(bunkers, 'sand')}
    sand += (broad - 0.5)*0.62 + (fine - 0.5)*0.055;
    float sandMask = 1.0 - smoothstep(0.97,1.035,sand);
    float sandEdge = smoothstep(0.84,1.015,sand);
    vec3 surfaceColor = mix(roughColor, fairColor*fairShade, fair);
    surfaceColor = mix(surfaceColor, greenColor*0.78, fringe);
    surfaceColor = mix(surfaceColor, greenColor*greenShade, collar);
    float teeDistance = max(abs(p.x+2.25)/4.73,abs(p.y)/2.9);
    float teeCollar = 1.0-smoothstep(0.93,1.035,teeDistance);
    float teeCenter = 1.0-smoothstep(0.80,0.87,teeDistance);
    surfaceColor = mix(surfaceColor,greenColor*0.74,teeCollar);
    surfaceColor = mix(surfaceColor,greenColor*0.87,teeCenter);
    surfaceColor *= 0.89 + 0.15*broad + 0.12*fine + (blades-0.5)*grassDetail*0.37;
    if (sandMask > 0.0) {
      float ripples = sin((p.x-p.y*0.42)*23.0 + broad*3.0) * 0.032;
      surfaceColor = mix(surfaceColor, sandColor*(1.0+fine*0.12+ripples-sandEdge*0.28), sandMask);
    }
    return surfaceColor;
  }
`;

export function createGroundMaterial() {
  const material = new MeshStandardMaterial({ roughness: 0.96, metalness: 0 });
  material.onBeforeCompile = (shader) => {
    shader.uniforms.roughColor = { value: new Color('#486239') };
    shader.uniforms.fairColor = { value: new Color('#688b44') };
    shader.uniforms.greenColor = { value: new Color('#7f9d55') };
    shader.uniforms.sandColor = { value: new Color('#c3af87') };
    shader.vertexShader = 'varying vec2 vCourse;\n' + shader.vertexShader;
    shader.vertexShader = shader.vertexShader.replace(
      '#include <begin_vertex>',
      '#include <begin_vertex>\n vCourse = position.xz;',
    );
    shader.fragmentShader = grassShader + shader.fragmentShader;
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <color_fragment>',
      '#include <color_fragment>\n diffuseColor.rgb *= turf(vCourse);',
    );
  };
  return material;
}
