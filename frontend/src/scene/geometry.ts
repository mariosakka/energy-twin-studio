// Pure geometry (no three.js). Units: meters, x/z horizontal plane, y up.
import type { Scenario, OccupantSnapshot } from '../generated/contracts'

export const DOOR_W = 0.9
export const DOOR_H = 2.1
export const WIN_SILL = 0.9
export const WIN_H = 1.5
export const WALL_T = 0.1
const EPS = 1e-6

export interface FloorRect { zoneId: string; x: number; z: number; w: number; d: number; h: number; cx: number; cz: number }
export interface Opening { kind: 'door' | 'window'; start: number; end: number; bottom: number; top: number }
export interface WallSegment {
  id: string
  kind: 'exterior' | 'interior'
  x1: number; z1: number; x2: number; z2: number
  length: number
  height: number
  zones: string[]
  openings: Opening[]
}
export interface Furniture { zoneId: string; kind: 'desk' | 'table'; cx: number; cy: number; cz: number; sx: number; sy: number; sz: number }
export interface Layout { floors: FloorRect[]; walls: WallSegment[]; furniture: Furniture[] }
export interface Pt { x: number; z: number }
export interface Box { cx: number; cy: number; cz: number; sx: number; sy: number; sz: number; kind: 'solid' | 'glass' }

type Side = { axis: 'x' | 'z'; fixed: number; lo: number; hi: number; id: string }

const sidesOf = (f: FloorRect): Side[] => [
  { axis: 'x', fixed: f.z, lo: f.x, hi: f.x + f.w, id: 'n' },
  { axis: 'x', fixed: f.z + f.d, lo: f.x, hi: f.x + f.w, id: 's' },
  { axis: 'z', fixed: f.x, lo: f.z, hi: f.z + f.d, id: 'w' },
  { axis: 'z', fixed: f.x + f.w, lo: f.z, hi: f.z + f.d, id: 'e' },
]

const seg = (axis: 'x' | 'z', fixed: number, lo: number, hi: number) =>
  axis === 'x' ? { x1: lo, z1: fixed, x2: hi, z2: fixed } : { x1: fixed, z1: lo, x2: fixed, z2: hi }

/** Shared (touching) interval between two floors, or null. */
function shared(a: FloorRect, b: FloorRect): Side | null {
  for (const sa of sidesOf(a)) for (const sb of sidesOf(b)) {
    if (sa.axis !== sb.axis || Math.abs(sa.fixed - sb.fixed) > EPS) continue
    const lo = Math.max(sa.lo, sb.lo), hi = Math.min(sa.hi, sb.hi)
    if (hi - lo > EPS) return { axis: sa.axis, fixed: sa.fixed, lo, hi, id: `${a.zoneId}|${b.zoneId}` }
  }
  return null
}

/**
 * Walls: every geometrically touching zone pair gets ONE interior wall (deduplicated by sorted pair);
 * it gets a door (0.9 x 2.1 m, centered on the shared segment) only when scenario.edges lists the pair.
 * Exterior walls are the zone side portions not covered by any neighbour.
 * Window (width = window_area_m2/1.5, clamped to length-0.2; sill 0.9, height 1.5) is placed
 * centered on the LONGEST exterior segment of the zone.
 */
export function buildLayout(scenario: Scenario): Layout {
  const floors: FloorRect[] = scenario.zones.map((z) => ({
    zoneId: z.id, x: z.x_m, z: z.z_m, w: z.width_m, d: z.depth_m, h: z.height_m,
    cx: z.x_m + z.width_m / 2, cz: z.z_m + z.depth_m / 2,
  }))
  const walls: WallSegment[] = []
  const edgeKeys = new Set(scenario.edges.map((e) => [e.a, e.b].sort().join('|')))
  const covered = new Map<string, [number, number][]>() // `${zone}:${side}` -> intervals

  for (let i = 0; i < floors.length; i++) for (let j = i + 1; j < floors.length; j++) {
    const a = floors[i], b = floors[j]
    const s = shared(a, b)
    if (!s) continue
    const [za, zb] = [a.zoneId, b.zoneId].sort()
    const length = s.hi - s.lo
    const openings: Opening[] = []
    if (edgeKeys.has(`${za}|${zb}`)) {
      const mid = length / 2
      const w = Math.min(DOOR_W, length)
      openings.push({ kind: 'door', start: mid - w / 2, end: mid + w / 2, bottom: 0, top: Math.min(DOOR_H, Math.min(a.h, b.h)) })
    }
    walls.push({ id: `int:${za}|${zb}`, kind: 'interior', ...seg(s.axis, s.fixed, s.lo, s.hi), length, height: Math.min(a.h, b.h), zones: [za, zb], openings })
    for (const f of [a, b]) for (const sd of sidesOf(f)) {
      if (sd.axis === s.axis && Math.abs(sd.fixed - s.fixed) < EPS) {
        const k = `${f.zoneId}:${sd.id}`
        covered.set(k, [...(covered.get(k) ?? []), [s.lo, s.hi]])
      }
    }
  }

  const furniture: Furniture[] = []
  for (const f of floors) {
    const ext: WallSegment[] = []
    for (const sd of sidesOf(f)) {
      let free: [number, number][] = [[sd.lo, sd.hi]]
      for (const [clo, chi] of covered.get(`${f.zoneId}:${sd.id}`) ?? []) {
        free = free.flatMap(([lo, hi]) => {
          const out: [number, number][] = []
          if (clo - lo > EPS) out.push([lo, Math.min(hi, clo)])
          if (hi - chi > EPS) out.push([Math.max(lo, chi), hi])
          return out
        })
      }
      for (const [lo, hi] of free) {
        ext.push({ id: `ext:${f.zoneId}:${sd.id}:${lo}`, kind: 'exterior', ...seg(sd.axis, sd.fixed, lo, hi), length: hi - lo, height: f.h, zones: [f.zoneId], openings: [] })
      }
    }
    const zone = scenario.zones.find((z) => z.id === f.zoneId)!
    const longest = ext.reduce<WallSegment | null>((m, w) => (!m || w.length > m.length + EPS ? w : m), null)
    if (longest && zone.window_area_m2 > 0) {
      const width = Math.min(zone.window_area_m2 / WIN_H, Math.max(longest.length - 0.2, 0))
      const top = Math.min(WIN_SILL + WIN_H, f.h - 0.1)
      if (width > 0) longest.openings.push({ kind: 'window', start: (longest.length - width) / 2, end: (longest.length + width) / 2, bottom: WIN_SILL, top })
    }
    walls.push(...ext)
    // Furniture: a desk at 30%/65% of the floor plan; a second table in zones wider than 8 m.
    furniture.push({ zoneId: f.zoneId, kind: 'desk', cx: f.x + f.w * 0.3, cy: 0.375, cz: f.z + f.d * 0.65, sx: 1.2, sy: 0.75, sz: 0.7 })
    if (f.w > 8) furniture.push({ zoneId: f.zoneId, kind: 'table', cx: f.x + f.w * 0.7, cy: 0.2, cz: f.z + f.d * 0.65, sx: 1.6, sy: 0.4, sz: 0.8 })
  }
  return { floors, walls, furniture }
}

/** Solid + glass boxes for a wall, cut around its openings (door lintel, window sill/header). */
export function wallBoxes(w: WallSegment): Box[] {
  const horiz = Math.abs(w.z1 - w.z2) < EPS // runs along x
  const place = (s: number, e: number, y0: number, y1: number, kind: Box['kind']): Box => {
    const mid = (s + e) / 2
    return {
      cx: horiz ? Math.min(w.x1, w.x2) + mid : w.x1, cz: horiz ? w.z1 : Math.min(w.z1, w.z2) + mid, cy: (y0 + y1) / 2,
      sx: horiz ? e - s : WALL_T, sz: horiz ? WALL_T : e - s, sy: y1 - y0, kind,
    }
  }
  const out: Box[] = []
  let cur = 0
  for (const o of [...w.openings].sort((a, b) => a.start - b.start)) {
    if (o.start - cur > EPS) out.push(place(cur, o.start, 0, w.height, 'solid'))
    if (o.bottom > EPS) out.push(place(o.start, o.end, 0, o.bottom, 'solid'))
    if (w.height - o.top > EPS) out.push(place(o.start, o.end, o.top, w.height, 'solid'))
    if (o.kind === 'window') out.push(place(o.start, o.end, o.bottom, o.top, 'glass'))
    cur = o.end
  }
  if (w.length - cur > EPS) out.push(place(cur, w.length, 0, w.height, 'solid'))
  return out
}

const doorPoint = (w: WallSegment): Pt => ({ x: (w.x1 + w.x2) / 2, z: (w.z1 + w.z2) / 2 })

/** Purely visual path: midpoint of each shared wall on the shortest door-connected route (BFS). [] if same/unreachable. */
export function doorwayWaypoints(layout: Layout, fromZone: string, toZone: string): Pt[] {
  if (fromZone === toZone) return []
  const doors = layout.walls.filter((w) => w.kind === 'interior' && w.openings.some((o) => o.kind === 'door'))
  const prev = new Map<string, { zone: string; wall: WallSegment } | null>([[fromZone, null]])
  const queue = [fromZone]
  while (queue.length) {
    const z = queue.shift()!
    if (z === toZone) break
    for (const w of doors) {
      const other = w.zones[0] === z ? w.zones[1] : w.zones[1] === z ? w.zones[0] : null
      if (other && !prev.has(other)) { prev.set(other, { zone: z, wall: w }); queue.push(other) }
    }
  }
  if (!prev.has(toZone)) return []
  const path: Pt[] = []
  for (let z = toZone, p = prev.get(z); p; z = p.zone, p = prev.get(z)) path.unshift(doorPoint(p.wall))
  return path
}

/** Interpolates x/z only; zone_id and all other fields come from `next`. */
export function interpolateOccupant(prev: OccupantSnapshot | null | undefined, next: OccupantSnapshot, alpha: number): OccupantSnapshot {
  if (!prev) return next
  const a = Math.min(1, Math.max(0, alpha))
  return { ...next, x_m: prev.x_m + (next.x_m - prev.x_m) * a, z_m: prev.z_m + (next.z_m - prev.z_m) * a }
}
