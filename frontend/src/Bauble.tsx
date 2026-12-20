import { OrbitControls } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useState } from "react";
import { BufferAttribute, BufferGeometry, DoubleSide, ShaderMaterial } from "three";

type BaubleProps = {
  textureCanvas: HTMLCanvasElement | null;
  diameterMm: number;
  zoom: number;
  panX: number;
  panY: number;
  rotationDeg: number;
  projection: string;
  cap: string;
};

type ShotName = "front" | "back" | "side" | "hanger";

type ShapePart = {
  name: string;
  positions: string;
  indices: string;
  photo: string;
};

type ShapePayload = {
  radius_mm: number;
  parts: ShapePart[];
};

const vertexShader = `
attribute vec3 color;
varying vec3 vColor;
varying vec3 vNormal;
void main() {
  vColor = color;
  vNormal = normalize(normalMatrix * normal);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`;

const fragmentShader = `
varying vec3 vColor;
varying vec3 vNormal;
void main() {
  vec3 n = normalize(vNormal);
  float form = 0.78 + 0.22 * max(dot(n, normalize(vec3(0.25, 0.55, 0.75))), 0.0);
  gl_FragColor = vec4(vColor * form, 1.0);
}
`;

const PLASTIC = [0.94, 0.89, 0.82];

function bytesFromBase64(value: string) {
  const binary = atob(value);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}

function rotate(x: number, y: number, degrees: number) {
  const radians = (degrees * Math.PI) / 180;
  const cosine = Math.cos(radians);
  const sine = Math.sin(radians);
  return [x * cosine - y * sine, x * sine + y * cosine] as const;
}

function directionToUv(
  dx: number,
  dy: number,
  dz: number,
  projection: string,
  zoom: number,
  panX: number,
  panY: number,
  rotationDeg: number,
) {
  const length = Math.hypot(dx, dy, dz) || 1;
  dx /= length;
  dy /= length;
  dz /= length;
  const safeZoom = Math.max(zoom, 0.05);
  if (projection === "centered-front") {
    const covered = dz > 0.08;
    const x = dx / (covered ? dz : 1);
    const y = dy / (covered ? dz : 1);
    const [xr, yr] = rotate(x, y, rotationDeg);
    return { u: 0.5 + panX + xr / (2 * safeZoom), v: 0.5 + panY - yr / (2 * safeZoom), covered };
  }
  if (projection === "hemisphere") {
    const alpha = Math.acos(Math.max(-1, Math.min(1, dz)));
    const covered = alpha <= Math.PI / 2 + 1e-6;
    const hyp = Math.hypot(dx, dy);
    const scale = hyp > 1e-8 ? alpha / (Math.PI / 2) / hyp : 0;
    const [xr, yr] = rotate(dx * scale, dy * scale, rotationDeg);
    return { u: 0.5 + panX + xr / (2 * safeZoom), v: 0.5 + panY - yr / (2 * safeZoom), covered };
  }
  const longitude = Math.atan2(dx, dz);
  const latitude = Math.asin(Math.max(-1, Math.min(1, dy)));
  let u = longitude / (2 * Math.PI) + 0.5;
  let v = 0.5 - latitude / Math.PI;
  u = 0.5 + panX + (u - 0.5) / safeZoom;
  v = 0.5 + panY + (v - 0.5) / safeZoom;
  const [xr, yr] = rotate(u - 0.5, v - 0.5, rotationDeg);
  return { u: xr + 0.5, v: yr + 0.5, covered: true };
}

function sample(image: ImageData, u: number, v: number) {
  const { width, height, data } = image;
  const x = u * (width - 1);
  const y = v * (height - 1);
  const x0 = Math.floor(x);
  const y0 = Math.floor(y);
  const x1 = x0 + 1;
  const y1 = y0 + 1;
  if (x0 < 0 || y0 < 0 || x1 >= width || y1 >= height) return null;
  const wx = x - x0;
  const wy = y - y0;
  const at = (px: number, py: number) => {
    const index = (py * width + px) * 4;
    return [data[index] / 255, data[index + 1] / 255, data[index + 2] / 255] as const;
  };
  const a = at(x0, y0);
  const b = at(x1, y0);
  const c = at(x0, y1);
  const d = at(x1, y1);
  return [
    a[0] * (1 - wx) * (1 - wy) + b[0] * wx * (1 - wy) + c[0] * (1 - wx) * wy + d[0] * wx * wy,
    a[1] * (1 - wx) * (1 - wy) + b[1] * wx * (1 - wy) + c[1] * (1 - wx) * wy + d[1] * wx * wy,
    a[2] * (1 - wx) * (1 - wy) + b[2] * wx * (1 - wy) + c[2] * (1 - wx) * wy + d[2] * wx * wy,
  ];
}

function paintGeometry(
  geometry: BufferGeometry,
  image: ImageData | null,
  projection: string,
  zoom: number,
  panX: number,
  panY: number,
  rotationDeg: number,
) {
  const position = geometry.getAttribute("position");
  const color = geometry.getAttribute("color");
  const photo = geometry.userData.photo as Uint8Array;
  for (let i = 0; i < position.count; i += 1) {
    let red = PLASTIC[0];
    let green = PLASTIC[1];
    let blue = PLASTIC[2];
    if (image && photo[i]) {
      const mapped = directionToUv(
        position.getX(i),
        position.getY(i),
        position.getZ(i),
        projection,
        zoom,
        panX,
        panY,
        rotationDeg,
      );
      const pixel = mapped.covered ? sample(image, mapped.u,  mapped.v) : null;
      if (pixel) [red, green, blue] = pixel;
    }
    color.setXYZ(i, red, green, blue);
  }
  color.needsUpdate = true;
}

function geometryFromPart(part: ShapePart) {
  const positions = new Float32Array(bytesFromBase64(part.positions).buffer);
  const indices = new Uint32Array(bytesFromBase64(part.indices).buffer);
  const photo = bytesFromBase64(part.photo);
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(positions, 3));
  geometry.setIndex(new BufferAttribute(indices, 1));
  geometry.setAttribute("color", new BufferAttribute(new Float32Array(positions.length), 3));
  geometry.userData.photo = photo;
  geometry.computeVertexNormals();
  return geometry;
}

function CameraShot({ shot }: { shot: { name: ShotName; token: number } }) {
  const camera = useThree((state) => state.camera);
  const controls = useThree((state) => state.controls);
  useEffect(() => {
    const hanger = shot.name === "hanger";
    const look: [number, number, number] = hanger ? [0, 1.02, 0] : [0, 0.16, 0];
    const from = {
      front: [0, 0.42, 5.9],
      back: [0, 0.42, -5.9],
      side: [5.9, 0.42, 0.25],
      hanger: [0.55, 2.55, 1.15],
    }[shot.name];
    camera.position.set(from[0], from[1], from[2]);
    camera.lookAt(look[0], look[1], look[2]);
    const orbit = controls as { target: { set: (x: number, y: number, z: number) => void }; update: () => void } | null;
    orbit?.target.set(look[0], look[1], look[2]);
    orbit?.update();
  }, [shot, camera, controls]);
  return null;
}

function Shells(props: BaubleProps & { payload: ShapePayload }) {
  const geometries = useMemo(
    () => props.payload.parts.map((part) => geometryFromPart(part)),
    [props.payload],
  );
  const material = useMemo(
    () => new ShaderMaterial({ vertexShader, fragmentShader, side: DoubleSide }),
    [],
  );
  const image = useMemo(() => {
    const canvas = props.textureCanvas;
    if (!canvas) return null;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    return context?.getImageData(0, 0, canvas.width, canvas.height) ?? null;
  }, [props.textureCanvas]);

  useEffect(() => {
    for (const geometry of geometries) {
      paintGeometry(geometry, image, props.projection, props.zoom, props.panX, props.panY, props.rotationDeg);
    }
  }, [geometries, image, props.projection, props.zoom, props.panX, props.panY, props.rotationDeg]);

  useEffect(() => {
    return () => {
      for (const geometry of geometries) geometry.dispose();
      material.dispose();
    };
  }, [geometries, material]);

  const scale = 1 / props.payload.radius_mm;
  return (
    <group scale={scale}>
      {geometries.map((geometry) => (
        <mesh key={geometry.uuid} geometry={geometry} material={material} />
      ))}
    </group>
  );
}

export function BaubleStage(props: BaubleProps) {
  const [payload, setPayload] = useState<ShapePayload | null>(null);
  const [shapeFailure, setShapeFailure] = useState<{ key: string; message: string } | null>(null);
  const [shotName, setShotName] = useState<ShotName | "free">("front");
  const [shot, setShot] = useState<{ name: ShotName; token: number }>({ name: "front", token: 0 });
  const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const diameter = Number.isFinite(props.diameterMm) ? props.diameterMm : 90;
  const shapeKey = `${diameter}:${props.cap}`;
  const shapeError = shapeFailure?.key === shapeKey ? shapeFailure.message : null;

  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/shape?diameter_mm=${encodeURIComponent(diameter)}&cap=${encodeURIComponent(props.cap)}`, { signal: controller.signal })
      .then(async (response) => {
        const body = await response.json();
        if (controller.signal.aborted) return;
        if (!response.ok) throw new Error(body.detail || "The ornament shape did not load.");
        setShapeFailure(null);
        setPayload(body);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setShapeFailure({ key: shapeKey, message: error instanceof Error ? error.message : "The ornament shape did not load." });
      });
    return () => controller.abort();
  }, [diameter, props.cap, shapeKey]);

  function choose(name: ShotName) {
    setShotName(name);
    setShot((current) => ({ name, token: current.token + 1 }));
  }

  return (
    <div
      className="stage"
      role="application"
      aria-label={`Ornament, ${diameter} millimeters. Drag to turn it, right-drag to pan, scroll to come closer.`}
    >
      <Canvas camera={{ position: [0, 0.42, 5.9], fov: 28 }} dpr={[1, 1.75]}>
        <color attach="background" args={["#10140f"]} />
        <ambientLight intensity={0.7} />
        {payload && <Shells {...props} payload={payload} />}
        <OrbitControls
          makeDefault
          enableDamping={!reduced}
          enablePan
          enableRotate
          enableZoom
          minDistance={1.45}
          maxDistance={8}
          target={[0, 0.16, 0]}
          onStart={() => setShotName("free")}
        />
        <CameraShot shot={shot} />
      </Canvas>
      <div className="view-tools" role="group" aria-label="Look at the ornament">
        {(["front", "back", "side", "hanger"] as const).map((name) => (
          <button key={name} type="button" aria-pressed={shotName === name} onClick={() => choose(name)}>
            {name}
          </button>
        ))}
      </div>
      {shapeError && <p className="stage-error" role="alert">{shapeError}</p>}
    </div>
  );
}
