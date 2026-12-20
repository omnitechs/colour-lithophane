import { useEffect, useRef, useState } from "react";
import { BaubleStage } from "./Bauble";
import { CalibrationCapture, type CalibrationProfile } from "./CalibrationCapture";

type Estimate = {
  filament_changes: number;
  mean_oklab_error: number;
  gamut_fraction: number;
  time_proxy_minutes: number;
  material: { grams: Record<string, number> };
};

const DIAMETERS = [60, 70, 80, 90, 100, 120];

type CapChoice = { id: string; label: string; detail: string };

function paintPhoto(source: CanvasImageSource) {
  const width = "width" in source ? Number(source.width) : 512;
  const height = "height" in source ? Number(source.height) : 512;
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, width);
  canvas.height = Math.max(1, height);
  const ctx = canvas.getContext("2d");
  ctx?.drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas;
}

async function fileToPngBlob(file: Blob): Promise<Blob> {
  return file;
}

export function App() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [diameter, setDiameter] = useState(90);
  const [customDiameter, setCustomDiameter] = useState("");
  const [nozzle, setNozzle] = useState(0.2);
  const [clearance, setClearance] = useState(0.25);
  const [projection, setProjection] = useState("wrap");
  const [cap, setCap] = useState("mini-8.2");
  const [caps, setCaps] = useState<CapChoice[]>([
    { id: "mini-8.2", label: "Mini light, 8.2 mm socket", detail: "The bulb goes into the ball and the socket stops in the neck." },
  ]);
  const [zoom, setZoom] = useState(1);
  const [panX, setPanX] = useState(0);
  const [panY, setPanY] = useState(0);
  const [rotation, setRotation] = useState(0);
  const [exposure, setExposure] = useState(0);
  const [contrast, setContrast] = useState(0);
  const [saturation, setSaturation] = useState(0);
  const [busy, setBusy] = useState<"preview" | "generate" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [label, setLabel] = useState("SIMULATED / UNCALIBRATED");
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [printableUrl, setPrintableUrl] = useState<string | null>(null);
  const [showGamut, setShowGamut] = useState(false);
  const [calibration, setCalibration] = useState<CalibrationProfile | null>(null);
  const [gamutUrl, setGamutUrl] = useState<string | null>(null);
  const [textureCanvas, setTextureCanvas] = useState<HTMLCanvasElement | null>(null);
  const imageRef = useRef<HTMLImageElement | null>(null);
  const printableRef = useRef<HTMLImageElement | null>(null);

  useEffect(() => {
    fetch("/api/defaults")
      .then((response) => response.json())
      .then((payload) => {
        if (Array.isArray(payload.caps) && payload.caps.length > 0) setCaps(payload.caps);
        if (typeof payload.default_cap === "string") setCap(payload.default_cap);
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const source = (showGamut ? null : printableRef.current) ?? imageRef.current;
    if (!source) {
      setTextureCanvas(null);
      return;
    }
    setTextureCanvas(paintPhoto(source));
  }, [previewUrl, printableUrl, showGamut, gamutUrl]);

  const diameterValue = customDiameter ? Number(customDiameter) : diameter;

  function formData() {
    const data = new FormData();
    if (file) data.set("image", file);
    data.set("diameter_mm", String(diameterValue));
    data.set("nozzle_mm", String(nozzle));
    data.set("clearance_mm", String(clearance));
    data.set("projection", projection);
    data.set("cap", cap);
    data.set("zoom", String(zoom));
    data.set("pan_x", String(panX));
    data.set("pan_y", String(panY));
    data.set("rotation_deg", String(rotation));
    data.set("exposure", String(exposure));
    data.set("contrast", String(contrast));
    data.set("saturation", String(saturation));
    data.set("match_mode", "balanced");
    if (calibration) {
      data.set("calibration_json", JSON.stringify(calibration));
      data.set("layer_height_mm", String(calibration.layer_height_mm));
    }
    return data;
  }

  function onFile(next: File | null) {
    setFile(next);
    setPrintableUrl(null);
    setEstimate(null);
    printableRef.current = null;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    if (!next) {
      setPreviewUrl(null);
      imageRef.current = null;
      return;
    }
    const url = URL.createObjectURL(next);
    setPreviewUrl(url);
    const image = new Image();
    image.onload = () => {
      imageRef.current = image;
      setTextureCanvas(paintPhoto(image));
    };
    image.src = url;
  }

  async function previewColors() {
    if (!file) return;
    setBusy("preview");
    setError(null);
    try {
      const body = formData();
      body.set("grid_n", "72");
      const response = await fetch("/api/preview", { method: "POST", body });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Preview failed");
      setLabel(payload.label);
      setEstimate(payload.estimate);
      const printable = new Image();
      printable.onload = () => {
        printableRef.current = printable;
        setPrintableUrl(printable.src);
        setTextureCanvas(paintPhoto(printable));
      };
      printable.src = `data:image/png;base64,${payload.preview_png}`;
      setGamutUrl(`data:image/png;base64,${payload.gamut_png}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed");
    } finally {
      setBusy(null);
    }
  }

  async function download() {
    if (!file) return;
    setBusy("generate");
    setError(null);
    try {
      const response = await fetch("/api/generate", { method: "POST", body: formData() });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "Could not generate the ornament");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "color-bauble.zip";
      link.click();
      URL.revokeObjectURL(url);
      const status = response.headers.get("X-Color-Status");
      if (status) setLabel(status);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generate failed");
    } finally {
      setBusy(null);
    }
  }

  async function downloadCalibration() {
    setError(null);
    const response = await fetch(`/api/calibration/target?nozzle_mm=${nozzle}`, { method: "POST" });
    if (!response.ok) {
      setError("Could not build the calibration plate.");
      return;
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "calibration-target.zip";
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="studio">
      <section className="panel">
        <header>
          <p className="eyebrow">OmniTechs workshop</p>
          <h1>Color bauble</h1>
          <p className="lede">
            One photograph wraps the whole Christmas ball. A light inside shows it in color, and the hanger is part of the top half.
          </p>
        </header>
        <p className="status" role="status">
          <i />
          {label}
        </p>

        <div className="step">
          <h2><span>1</span>Photograph</h2>
          <label>
            Upload JPEG, PNG, or WebP
            <input
              ref={fileRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(event) => onFile(event.target.files?.[0] ?? null)}
            />
          </label>
          {file && <p className="note">Using {file.name}. The original file is kept; sliders only change the copy sent to the solver.</p>}
          <div className="choices">
            {(["red", "green", "blue", "wheel", "macbeth"] as const).map((name) => (
              <button
                key={name}
                type="button"
                onClick={async () => {
                  const response = await fetch(`/api/patterns/${name}`);
                  const blob = await fileToPngBlob(await response.blob());
                  onFile(new File([blob], `${name}.png`, { type: "image/png" }));
                }}
              >
                {name}
              </button>
            ))}
          </div>
        </div>

        <div className="step">
          <h2><span>2</span>Position</h2>
          <label className="row">Zoom <input type="range" min={0.6} max={2.4} step={0.02} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} /></label>
          <label className="row">Move the picture sideways <input type="range" min={-1} max={1} step={0.01} value={panX} onChange={(e) => setPanX(Number(e.target.value))} /></label>
          <label className="row">Move the picture vertically <input type="range" min={-1} max={1} step={0.01} value={panY} onChange={(e) => setPanY(Number(e.target.value))} /></label>
          <label className="row">Rotate <input type="range" min={-180} max={180} step={1} value={rotation} onChange={(e) => setRotation(Number(e.target.value))} /></label>
          <label>
            Projection
            <select value={projection} onChange={(e) => setProjection(e.target.value)}>
              <option value="wrap">Wraps the whole ball</option>
              <option value="centered-front">Front only, faces stay proportional</option>
              <option value="hemisphere">Front hemisphere</option>
            </select>
          </label>
        </div>

        <div className="step">
          <h2><span>3</span>Size</h2>
          <div className="choices" role="group" aria-label="Ornament diameter">
            {DIAMETERS.map((value) => (
              <button key={value} type="button" aria-pressed={!customDiameter && diameter === value} onClick={() => { setCustomDiameter(""); setDiameter(value); }}>
                {value} mm
              </button>
            ))}
          </div>
          <label>
            Custom diameter, millimeters
            <input type="number" min={50} max={160} placeholder="90" value={customDiameter} onChange={(e) => setCustomDiameter(e.target.value)} />
          </label>
          <label>
            Tree light
            <select value={cap} onChange={(event) => setCap(event.target.value)}>
              {caps.map((choice) => (
                <option key={choice.id} value={choice.id}>{choice.label}</option>
              ))}
            </select>
          </label>
          <p className="note">{caps.find((choice) => choice.id === cap)?.detail}</p>
        </div>

        <div className="step">
          <h2><span>4</span>Printable color</h2>
          <button className="ghost" type="button" disabled={!file || busy !== null} onClick={previewColors}>
            {busy === "preview" ? "Solving colors…" : "Preview printable colors"}
          </button>
          <label className="row">
            <span>Show gamut warning</span>
            <input type="checkbox" checked={showGamut} onChange={(e) => {
              setShowGamut(e.target.checked);
              if (e.target.checked && gamutUrl) {
                const image = new Image();
                image.onload = () => setTextureCanvas(paintPhoto(image));
                image.src = gamutUrl;
              }
            }} />
          </label>
          {estimate && (
            <div className="stats">
              <div><strong>{estimate.filament_changes}</strong><span>filament changes</span></div>
              <div><strong>{estimate.time_proxy_minutes} min</strong><span>time proxy</span></div>
              <div><strong>{Math.round(estimate.gamut_fraction * 100)}%</strong><span>outside a close match</span></div>
              <div><strong>{estimate.mean_oklab_error.toFixed(3)}</strong><span>mean OKLab error</span></div>
            </div>
          )}
        </div>

        <div className="step">
          <h2><span>5</span>Download</h2>
          <button className="primary" type="button" disabled={!file || busy !== null} onClick={download}>
            {busy === "generate" ? "Generating meshes…" : "Download print files"}
          </button>
          {error && <p className="error" role="alert">{error}</p>}
        </div>

        <details className="advanced">
          <summary>Advanced settings</summary>
          <div className="step">
            <div className="choices" role="group" aria-label="Nozzle">
              {[0.2, 0.4].map((value) => (
                <button key={value} type="button" aria-pressed={nozzle === value} onClick={() => { setNozzle(value); setCalibration(null); setLabel("SIMULATED / UNCALIBRATED"); setEstimate(null); setPrintableUrl(null); printableRef.current = null; }}>
                  {value} mm nozzle
                </button>
              ))}
            </div>
            <label className="row">Assembly clearance {clearance.toFixed(2)} mm
              <input type="range" min={0.15} max={0.5} step={0.01} value={clearance} onChange={(e) => setClearance(Number(e.target.value))} />
            </label>
            <label className="row">Exposure
              <input type="range" min={-1.5} max={1.5} step={0.05} value={exposure} onChange={(e) => setExposure(Number(e.target.value))} />
            </label>
            <label className="row">Contrast
              <input type="range" min={-0.6} max={0.8} step={0.02} value={contrast} onChange={(e) => setContrast(Number(e.target.value))} />
            </label>
            <label className="row">Saturation
              <input type="range" min={-1} max={1} step={0.02} value={saturation} onChange={(e) => setSaturation(Number(e.target.value))} />
            </label>
            <button className="ghost" type="button" onClick={downloadCalibration}>Download calibration plate</button>
            <p className="note">
              Keep calibration-profile.json and plate-layout.json from the download. Use them with a photograph of the printed target below.
            </p>
            <CalibrationCapture disabled={busy !== null} onProfile={profile => {
              setCalibration(profile);
              if (profile) setNozzle(profile.nozzle_mm);
              setLabel(profile ? `Measured profile loaded: ${profile.printer}, ${profile.nozzle_mm} mm nozzle, ${profile.layer_height_mm} mm layers, ${profile.led}. Generate a new preview.` : "SIMULATED / UNCALIBRATED");
              setEstimate(null);
              setPrintableUrl(null);
              setGamutUrl(null);
              setShowGamut(false);
              printableRef.current = null;
            }} />
          </div>
        </details>
      </section>
      <section className="stage-wrap">
        <BaubleStage
          textureCanvas={textureCanvas}
          diameterMm={diameterValue || 90}
          zoom={zoom}
          panX={panX}
          panY={panY}
          rotationDeg={rotation}
          projection={projection}
          cap={cap}
        />
        <p className="stage-caption">
          Drag turns the ornament. Right-drag slides it. Scroll comes closer. The opening in the top is the tree-light seat, and the lamp goes inside the ball. Color here is the photograph, still simulated.
        </p>
      </section>
    </main>
  );
}
