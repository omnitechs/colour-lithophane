import { useEffect, useState } from "react";

export type CalibrationProfile = {
  schema: "color-bauble.calibration/v1";
  status: "measured" | "uncalibrated";
  printer: string;
  nozzle_mm: number;
  layer_height_mm: number;
  led: string;
  filaments: Record<"C" | "M" | "Y" | "W", string>;
  capture?: { warnings?: string[] };
};

function profileFrom(value: unknown): CalibrationProfile {
  const profile = value as Partial<CalibrationProfile> | null;
  if (!profile || profile.schema !== "color-bauble.calibration/v1" ||
      !["measured", "uncalibrated"].includes(profile.status ?? "") ||
      typeof profile.printer !== "string" || typeof profile.led !== "string" ||
      ![0.2, 0.4].includes(profile.nozzle_mm ?? 0) ||
      !Number.isFinite(profile.layer_height_mm) || !(Number(profile.layer_height_mm) > 0) ||
      !profile.filaments || !["C", "M", "Y", "W"].every(key => typeof profile.filaments?.[key as "C"] === "string") ||
      !Array.isArray((value as { patches?: unknown }).patches)) {
    throw new Error("Choose a color-bauble calibration profile with printer, nozzle, layer height, LED and filament details.");
  }
  return value as CalibrationProfile;
}

async function readJson(file: File): Promise<unknown> {
  if (file.size > 2_000_000) throw new Error("Calibration JSON must be smaller than 2 MB.");
  return JSON.parse(await file.text());
}

function saveProfile(profile: CalibrationProfile) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(profile, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "measured-calibration.json";
  link.click();
  URL.revokeObjectURL(url);
}

const names = ["Top left", "Top right", "Bottom right", "Bottom left"];

export function CalibrationCapture({ disabled, onProfile }: {
  disabled: boolean;
  onProfile: (profile: CalibrationProfile | null) => void;
}) {
  const [profile, setProfile] = useState<CalibrationProfile | null>(null);
  const [layout, setLayout] = useState<unknown>(null);
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoUrl, setPhotoUrl] = useState<string | null>(null);
  const [size, setSize] = useState<[number, number] | null>(null);
  const [corners, setCorners] = useState<[number, number][]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("No measured profile loaded.");

  useEffect(() => () => {
    if (photoUrl) URL.revokeObjectURL(photoUrl);
  }, [photoUrl]);

  function invalidate() {
    onProfile(null);
    setProfile(previous => previous ? { ...previous, status: "uncalibrated" } : previous);
    setMessage("Calibration inputs changed. Measure again before using this profile.");
  }

  async function load(kind: "profile" | "layout", file?: File) {
    if (!file) return;
    setError(null);
    try {
      const value = await readJson(file);
      if (kind === "profile") {
        const next = profileFrom(value);
        setProfile(next);
        if (next.status === "measured") {
          onProfile(next);
          setMessage("Measured profile loaded. Generate a new preview to see its result.");
        } else invalidate();
      } else {
        const next = value as { corners_mm?: unknown; patches?: unknown } | null;
        if (!next || !Array.isArray(next.corners_mm) || next.corners_mm.length !== 4 || !Array.isArray(next.patches)) {
          throw new Error("Choose plate-layout.json from the same calibration target download.");
        }
        setLayout(value);
        invalidate();
      }
    } catch {
      setError(kind === "profile" ? "Could not load a valid calibration profile. The previous profile was kept." : "Could not load plate-layout.json. The previous layout was kept.");
    }
  }

  async function measure() {
    if (!profile || !layout || !photo || !size || corners.length !== 4) return;
    setBusy(true);
    setError(null);
    try {
      if (!profile.led.trim() || /not recorded/i.test(profile.led) || !profile.printer.trim() || !Object.values(profile.filaments).every(value => value.trim() && !/unspecified/i.test(value))) {
        throw new Error("Record the printer, LED and all four filaments used for this photograph.");
      }
      if (corners.some(([x, y]) => !Number.isFinite(x) || !Number.isFinite(y) || x < 0 || y < 0 || x >= size[0] || y >= size[1])) {
        throw new Error("All four corners must lie inside the photograph.");
      }
      const body = new FormData();
      body.set("image", photo);
      body.set("profile_json", JSON.stringify(profile));
      body.set("plate_json", JSON.stringify(layout));
      body.set("corners_json", JSON.stringify(corners));
      const response = await fetch("/api/calibration/measure", { method: "POST", body, signal: AbortSignal.timeout(60_000) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Measurement failed. Try again with the same inputs.");
      const measured = profileFrom(result.profile);
      if (measured.status !== "measured") throw new Error("Too few patches were measured. Check the photograph and corners.");
      setProfile(measured);
      onProfile(measured);
      setMessage(`Measured profile ready. Reference ${result.trace_id}. Generate a new preview to see its result.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Measurement failed. Your inputs are kept.");
    } finally { setBusy(false); }
  }

  return <fieldset className="calibration" disabled={disabled || busy}>
    <legend>Measured colour profile</legend>
    <p className="note">Print the target, photograph it with the same LED, and load the two JSON files from that target download. Select the field corners clockwise, starting at the top left. This measures the photograph; it does not prove the finished ornament&apos;s colour accuracy.</p>
    <label>Calibration profile JSON<input type="file" accept=".json,application/json" onChange={e => void load("profile", e.target.files?.[0])} /></label>
    <label>Plate layout JSON<input type="file" accept=".json,application/json" onChange={e => void load("layout", e.target.files?.[0])} /></label>
    <label>Backlit calibration photograph<input type="file" accept="image/png,image/jpeg,image/webp" onChange={e => { const next = e.target.files?.[0] ?? null; setPhoto(next); setPhotoUrl(next ? URL.createObjectURL(next) : null); setCorners([]); setSize(null); invalidate(); }} /></label>
    {profile && <>
      <p className="note">{profile.printer} · {profile.nozzle_mm} mm nozzle · {profile.layer_height_mm} mm layers</p>
      <label>LED used for this photograph<input type="text" maxLength={160} value={profile.led} onChange={e => { setProfile({ ...profile, led: e.target.value }); invalidate(); }} /></label>
      {(["C", "M", "Y", "W"] as const).map(channel => <label key={channel}>{channel} filament brand and colour<input type="text" maxLength={160} value={profile.filaments[channel]} onChange={e => { setProfile({ ...profile, filaments: { ...profile.filaments, [channel]: e.target.value } }); invalidate(); }} /></label>)}
    </>}
    {photoUrl && <>
      <p className="note">{corners.length < 4 ? `Select ${names[corners.length].toLowerCase()} next, or enter pixel coordinates below.` : "Four corners selected. Check their order before measuring."}</p>
      <div className="calibration-photo">
        <img src={photoUrl} alt="Uploaded backlit calibration target; use the corner coordinate controls below as a keyboard alternative" onLoad={e => setSize([e.currentTarget.naturalWidth, e.currentTarget.naturalHeight])} onClick={e => {
          if (disabled || busy || !size || corners.length === 4) return;
          const bounds = e.currentTarget.getBoundingClientRect();
          setCorners([...corners, [Math.min(size[0] - 1, Math.max(0, (e.clientX - bounds.left) * size[0] / bounds.width)), Math.min(size[1] - 1, Math.max(0, (e.clientY - bounds.top) * size[1] / bounds.height))]]);
          invalidate();
        }} />
        {size && corners.map(([x, y], index) => <span aria-hidden="true" key={index} style={{ left: `${100 * x / size[0]}%`, top: `${100 * y / size[1]}%` }}>{index + 1}</span>)}
      </div>
      <button className="ghost" type="button" onClick={() => { setCorners([]); invalidate(); }}>Reset corners</button>
      {names.map((name, index) => <div className="calibration-coordinates" key={name}>
        {["X", "Y"].map((axis, axisIndex) => <label key={axis}>{name} {axis} (pixels)<input type="number" min={0} max={size ? size[axisIndex] - 1 : undefined} step="any" value={Number.isFinite(corners[index]?.[axisIndex]) ? corners[index][axisIndex] : ""} onChange={e => {
          const next = Array.from({ length: 4 }, (_, i) => [...(corners[i] ?? [NaN, NaN])] as [number, number]);
          next[index][axisIndex] = e.target.value === "" ? NaN : Number(e.target.value);
          setCorners(next); invalidate();
        }} /></label>)}
      </div>)}
    </>}
    <button className="ghost" type="button" disabled={!profile || !layout || !photo || !size || corners.length !== 4} onClick={() => void measure()}>{busy ? "Measuring photograph…" : "Measure and use profile"}</button>
    <p className="note" role="status">{message}</p>
    {profile?.capture?.warnings?.map((warning, index) => <p className="note" key={index}>{warning}</p>)}
    {profile?.status === "measured" && <button className="ghost" type="button" onClick={() => saveProfile(profile)}>Download measured profile JSON</button>}
    <button className="ghost" type="button" onClick={() => { onProfile(null); setProfile(null); setMessage("Profile cleared. Preview and export use simulated colours."); }}>Use simulated colours</button>
    {error && <p className="error" role="alert">{error}</p>}
  </fieldset>;
}
