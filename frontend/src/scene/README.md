# scene (A5a)

Three.js/R3F cutaway. Public API: `src/scene/index.ts`. Pure geometry in `geometry.ts`, colors/legends in `colors.ts`.

## Limitation
Rendering (Canvas, raycast clicks, orbit, camera modes, interpolation) is NOT verified headless: jsdom has no WebGL.
Only the pure modules are unit-tested. A real-GPU (or software-GL browser) manual smoke is needed before the demo.

## Geometry assumptions
- Zones are axis-aligned rectangles (x_m/z_m origin, width along x, depth along z); y up.
- One interior wall per touching zone pair; door (0.9 x 2.1 m) centered on the shared segment only if the pair is in `scenario.edges`.
- Exterior walls = zone sides not covered by a neighbour. One window per zone on its longest exterior segment: width = area/1.5 (clamped to length-0.2), sill 0.9, height 1.5.
- Furniture is a deterministic desk (plus a table in zones wider than 8 m); purely decorative.
- Waypoints (door midpoints, BFS over door-connected zones) are visual only; occupant x/z come from the snapshot and zone_id is never altered.
- Floor colors are zone-averaged backend values (no gradients). PMV overlay shows the valid occupant PMV with largest |PMV| in the zone; grey = no valid value.
