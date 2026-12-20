# Geometry

The ornament is a spherical photo lithophane, the same kind of object as a white 3D-printed photo bauble. The photograph is the curved wall. A light at the center shines through that wall. Cyan, magenta, yellow, and white occupy radial layers in the wall, so the transmitted picture is in color.

One photograph is wrapped over both hemispheres. The top half carries the cap, and the cap is chosen for the tree light so the lamp enters the ball. A flange on each rim and a split ring lock the halves.

The photo solver includes the white exterior skin in each CMYW recipe and
the shell thickness budget. Colored cells print this skin on the outside and
the rest of the recipe's white behind the colored layers. White-only cells
keep their full thickness in the outer white mesh. The preview calculates
transmission from the same recipe counts. A spherical shell always reserves
at least one white exterior layer, including when `skin_layers` is set to zero.

The two hemispheres print dome-up, flange on the bed. Put the tree light through the cap before the halves snap together. Use an LED string. A hot incandescent bulb can soften PLA.

Each colour volume closes at every boundary with an empty surface cell,
including partial rows near the neck or rim. Cells that meet only diagonally
have separate mesh edges. The split ring has closed, consistently oriented
end faces.

Print placement leaves a 1 mm bed margin and keeps the front-left 18 × 28 mm
exclusion of the installed P1S machine profile clear. An ornament whose
combined layout exceeds the bed is delivered on separate named plates.

## Tree-light caps

The sizes below are published lamp dimensions plus a slide clearance this app adds (0.6 mm on the bulb passage, 0.4 mm on a socket seat). They are not measurements of one string in the workshop. The neck depth of 8 mm on the socket caps is a print allowance, not a measured socket length.

| Choice | What enters the ball | What stops in the neck |
| --- | --- | --- |
| Mini light, 8.2 mm socket | 6.2 mm passage, for 5.6 mm T1¾ glass and 5 mm pinched minis | 8.6 mm seat for an 8.2 mm socket |
| Metric wedge, 7 mm base | 6.2 mm bulb passage | 7.4 mm seat for the 7 mm wedge base |
| E10 candle lamp | 13.3 mm opening for the published 12.7 mm glass, 45 mm long | The screw base is narrower and follows the glass in |
| LED string lamp, 10 mm | 10.6 mm opening for a published 10 × 33 mm body | A wider socket stops on the rim |
| LED string lamp, 13.4 mm | 14.0 mm opening for a published 13.4 × 35 mm body | A wider socket stops on the rim |
| Ribbon hanger | Nothing. A 6 mm ribbon hole | — |

Sources for the lamp sizes: a lithophane ornament measured an incandescent mini socket at 8.2 mm; T1¾ glass is 5.6 mm by the eighth-inch glass designation and pinched mini bulbs are sold at 5 mm; metric mini bases are described at 7 mm; Konstsmide-style E10 candle lamps are listed at 12.7 mm by 45 mm on a 10 mm screw; series LED string bodies are published at 10 × 33 mm and 13.4 × 35 mm. If your lamp does not match a row, do not force it.

This uses more filament changes than a flat lithophane. A one-nozzle printer meets several colors on the same layer of the dome. The estimate on the download screen is that count. It is not hidden by flattening the photograph.

## Slicer

- Layer height and first layer height both equal the profile (0.10 mm on a 0.2 mm nozzle, 0.20 mm on a 0.4 mm nozzle).
- 100% rectilinear infill.
- Do not scale.
- Map the imported cyan, magenta, yellow, and white to the matching filaments.
  The 3MF references the [Materials and Properties color group](https://github.com/3MFConsortium/spec_materials/blob/master/3MF%20Materials%20Extension.md#chapter-2-color-groups)
  from each component. Bambu Studio reads that group in its
  [standard 3MF import](https://github.com/bambulab/BambuStudio/blob/v02.08.02.61/src/slic3r/GUI/Plater.cpp).
