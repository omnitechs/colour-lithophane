# Running the color bauble locally

This application is not part of the public website and is not published by the production deploy script.

## Setup

From `the project root`:

```text
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
.venv\Scripts\python -m uvicorn color_bauble.api:app --host 127.0.0.1 --port 8765
```

In another terminal, from `frontend`:

```text
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. The studio proxies `/api` to port 8765.

## Command line

```text
.venv\Scripts\python generate.py --image wheel --diameter 90 --mode hemisphere --nozzle 0.2 --output family-ornament.zip
```

`--image` accepts a photograph path or one of `red`, `green`, `blue`, `gradient`, `grayscale`, `wheel`, `macbeth`.

A measured profile is optional:

```text
--calibration bambu_cmyw_v1.json
```

Without it, the analytical model runs and every label says `SIMULATED / UNCALIBRATED`.

## Measuring a profile in the studio

Open Advanced settings and download the calibration target. In Bambu Studio,
open `calibration-target.3mf` as one multipart object and assign its four
parts to the matching cyan, magenta, yellow and white filaments. Select the
printer, nozzle and layer height recorded in `calibration-profile.json`.
Use that height for the first layer as well, with 100% rectilinear infill.

The white frame holds the patches in their recorded positions. To photograph
the target, face the side that touched the print bed. Place the notched edge
at the top, with the notch over the clear opening on the left. Light the
target from behind with the ornament LED. Include the entire patch field.
In Measured colour profile, load the profile, `plate-layout.json` from the
same download, and the photograph. Record the LED and all four filaments.
Select the four corners of the patch field just inside the outer rails,
clockwise from top left. The controls also accept pixel coordinates.
Choose **Measure and use profile** and download the measured JSON for reuse.

Loading or measuring a profile clears the previous preview and estimates. Changing nozzle clears the active profile; editing capture inputs requires measuring again. The API rejects non-finite, out-of-frame, repeated, crossed, or incorrectly ordered corners before sampling. Errors retain the capture inputs and provide a trace reference for API failures.

The software workflow has passed with a synthetic fixture. That fixture is explicitly labeled synthetic and is not evidence of printed calibration or physical colour accuracy.

## Logs

The API writes one JSON line per completed or failed preview, generate, shape, and calibration call to stderr. Fields are allowlisted. Photographs, filenames, and patch pixels are not logged. A log write that fails does not fail the download. There is no metric pipeline and no dashboard: this process is a local tool, and inventing an uptime SLO for it would be fiction.

Reference a failed download by the `trace_id` in the error text and the matching stderr line. `error.type` is `validation` or `internal`.

## What is not proven

Bambu Studio has not sliced these files on this machine. A watertight mesh in trimesh is evidence the triangles close. It is not a sliced toolpath and not a printed ornament. Color accuracy starts only after a profile with status `measured`, and even then only for the recorded printer, nozzle, layer height, filaments, and LED.
