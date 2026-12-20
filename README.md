# Colour lithophane studio

[English](README.md) · [Nederlands](README.nl.md) · [Deutsch](README.de.md) · [Français](README.fr.md)

Map a photo onto a four-colour spherical lithophane and export aligned 3MF parts for multi-material printing.

![Model preview: CYAN / MESH, MAGENTA / MESH, WHITE / MESH](preview.png)

Use [version 0.1.1 or later](https://github.com/omnitechs/colour-lithophane/releases/latest) for updated dependencies.

## First export

Use Python 3.12 in a fresh virtual environment. The built-in colour wheel lets you test without uploading a photo.

```sh
python -m pip install ".[dev]"
python generate.py --image wheel --diameter 80 --nozzle 0.4 --output wheel.zip
```

For the interactive editor follow [the local setup](docs/OPERATIONS.md) with Node.js 24. Read [how the geometry works](docs/GEOMETRY.md) before slicing.

## Colour workflow

A local workshop app that turns a photograph into a backlit, full-color Christmas ornament for a Bambu Lab P1S with AMS.

The ball is a spherical lithophane. One photograph wraps the whole shell, and a light inside shows it in cyan, magenta, yellow, and white. The hanger is printed as part of the top half. See [docs/GEOMETRY.md](docs/GEOMETRY.md). Research notes are in [docs/RESEARCH.md](docs/RESEARCH.md).

In the studio, the view is that outer shell. Drag turns it, right-drag slides it, and the scroll wheel comes closer. Front, back, side, and hanger move the camera. Choose the tree light under Size: the opening in the cap lets that lamp into the ball. The photograph on the shell shows placement. It is not a slicer preview and not a measured filament color.

Colors are **simulated and uncalibrated** until you print the calibration plate, photograph it under the same LED, and load the measured JSON profile. The app does not invent those measurements.

Advanced settings now include the calibration capture. Load `calibration-profile.json` and `plate-layout.json` from the same target download, then your backlit photograph. Record the LED and four filaments, select the field corners clockwise from the top left (or enter the original-image pixel coordinates), and choose **Measure and use profile**. Download the measured JSON for reuse. Changing capture inputs clears the active measurement; loading a profile selects its recorded nozzle and layer height for both preview and export. Changing the nozzle returns to simulated colours. A measured photograph is not proof of the finished ornament's physical colour accuracy.

## What you get

A zip with:

- A print 3MF with two multipart hemispheres and a lock ring, or separate files in `plates/` if the objects need more than one bed. The colour meshes stay aligned inside each hemisphere.
- `assembly/*.stl` — the same parts in one shared frame, so they line up at the origin
- `print/*.stl` — bed poses, if you prefer STL
- `manifest.json` — change count, material estimate, and the color status

Import the 3MF without splitting its objects. In Bambu Studio's color import
dialog, map cyan, magenta, yellow and white to the corresponding filaments.
The file carries the color of each component, including the white lock ring.
For a multi-plate ornament, start one job per named 3MF under `plates/`. If
you import STL instead, use the manifest to keep parts from different plates
separate.

Default hardware: Bambu P1S, AMS, 0.2 mm nozzle, 0.10 mm layers, 90 mm ornament, two hemispheres, 0.25 mm clearance, white LED near the center. Nozzle 0.4 mm, diameters 60–120 mm, and a custom diameter are selectable. The clearance range is 0.15–0.50 mm.

## Run

See [docs/OPERATIONS.md](docs/OPERATIONS.md).

```text
python generate.py --image family.jpg --diameter 90 --mode hemisphere --nozzle 0.2 --output family-ornament.zip
```

## Modules

`color_bauble.color_math`, `mapping`, `meshes`, `ornament`, and `calibration` do not import FastAPI or the studio. `api` and `cli` are adapters. The frontend lives in `frontend/` and talks only to the HTTP API.

## Limits

- No physical print has been sliced in Bambu Studio or lit with an LED as part of this build.
- Placeholder pigment coefficients are for tests and the uncalibrated preview. They are not filament data.
- One photograph is wrapped around the top and bottom halves. The hanger is part of the top half.
- Filament-change count and the time proxy are estimates, not a slicer result. The purge volume per change is an assumption (120 mm³), labeled as such.
- Nice-to-haves that are not in this version: several photos around the ball, face detection, background removal, snowflake caps, NFC, and shop order export.

## Test locally

Run from the repository root after installing the dependencies above.

```sh
python -m pytest
npm ci --prefix frontend
npm run build --prefix frontend
```

## Source and further reading

Built by [OmniTechs](https://omnitechs.nl/) in the Netherlands. [Read the workshop guide on converting photographs into printable objects](https://omnitechs.nl/en/knowledge-base/3d-print-a-photo-relief-lithophane-or-model).

[Download a release](https://github.com/omnitechs/colour-lithophane/releases) · [Contribute](CONTRIBUTING.md) · [Cite this software](CITATION.cff) · [MIT license](LICENSE)
