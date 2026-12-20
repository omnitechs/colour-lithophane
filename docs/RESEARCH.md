# Research notes for the color bauble

Recorded before the geometry and color engine were written. Nothing here was copied into the application. Restrictive or commercial projects were used only as descriptions of the problem.

| Project | License | Useful idea | Reuse |
| --- | --- | --- | --- |
| HueForge | Paid proprietary license | Transmission distance (TD) of a filament, and color made by stacking translucent layers. Flat prints change filament by layer height, not by pixel. | No. Commercial program. Concept only. |
| Bambu Lab Make My Lithophane and the CMYK lithophane wiki | Bambu product / documentation, not a reusable code license | Four STL parts (C, M, Y, W) imported as one object with multiple parts. 0.2 mm nozzle recommended. AMS slot order must match the slicer. First layer is often 0.15 mm in their guide; that would shift a stack built for a uniform layer height. | No code. Their filament product names are not assumed to match unmeasured transmission. |
| Lithophane Maker (lithophanemaker.com), described by All3DP and The Maker Sphere | Web service, license not a public code grant | Separate CMYK STLs, printed flat, about four material changes per layer across a short stack. Flat orientation is how people keep AMS changes tolerable. | No. |
| `adamwespiser/image-to-stl` | Not copied. Repository was noted as an independent CMY+white STL splitter. License was not re-checked from source in this pass, so no code was read into this project. | Separate meshes per channel, contiguous columns. | No. |
| MakerWorld multicolor lithophane lamps | Often CC BY-NC-SA | AMS purge on a tall color shell can multiply filament use. Tool changers avoid that. A 90 mm spherical color shell would have the same problem. | No models copied. |
| lib3mf (3MF Consortium) | BSD | A library can write 3MF with materials. | Not linked. This app writes the core 3MF package directly so the export has no binary dependency. Implementing the published format is allowed. |
| trimesh | MIT | Mesh containers, STL, watertight checks. | Yes, as a dependency. |
| NumPy, SciPy | BSD | Arrays and nearest-color search. | Yes. |
| Pillow | HPND | Image decode and the default bitmap font for the nameplate. | Yes. |
| FastAPI, Uvicorn, Starlette | MIT | Local HTTP adapter. | Yes. |
| Three.js, React, React Three Fiber | MIT | Preview. | Yes, in the studio frontend. |
| Open3D | MIT | Mesh processing. | Not used. trimesh covered the mesh checks without another stack. |
| manifold3d | Apache-2.0 | Robust booleans. | Not used. Shells are surfaces of revolution and the medallion is a voxel solid, so booleans were not required. |

## What the research changed

A single-nozzle AMS can print a CMYW lithophane when the part is only a few millimeters tall, because the change count is roughly the layer count times the extra materials on each layer. The same approach on a full hemisphere is a purge tower: every horizontal slice of a radial color shell contains all four filaments.

The shipped geometry is the spherical shell. A flat insert was tried and rejected because it is a different object from a photo bauble. Filament changes on the dome are reported rather than avoided by changing the shape.
