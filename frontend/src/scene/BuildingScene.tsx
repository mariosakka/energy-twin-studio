import { useEffect, useMemo, useRef } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'
import type { Group } from 'three'
import type { Scenario, Snapshot, OccupantSnapshot } from '../generated/contracts'
import { overlayColor, pmvColor, GREY, type OverlayKind } from './colors'
import { buildLayout, wallBoxes, interpolateOccupant } from './geometry'

export type Selection = { kind: 'zone'; id: string } | { kind: 'occupant'; id: string } | null
export type CameraMode = 'orbit' | 'top'
export interface BuildingSceneProps {
  scenario: Scenario
  snapshot: Snapshot | null
  previous?: Snapshot | null
  overlay: OverlayKind
  selection: Selection
  onSelect: (s: Selection) => void
  cameraMode: CameraMode
  resetViewToken?: number
}

export function webglAvailable(): boolean {
  try {
    if (typeof document === 'undefined') return false
    const c = document.createElement('canvas')
    return !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch {
    return false
  }
}

const INTERP_MS = 400

function Occupant({ next, prev, selected, onSelect }: { next: OccupantSnapshot; prev?: OccupantSnapshot; selected: boolean; onSelect: () => void }) {
  const ref = useRef<Group>(null)
  const t0 = useRef(0)
  useEffect(() => { t0.current = performance.now() }, [next])
  useFrame(() => {
    if (!ref.current) return
    const o = interpolateOccupant(prev, next, (performance.now() - t0.current) / INTERP_MS)
    ref.current.position.set(o.x_m, 0, o.z_m)
  })
  const color = next.valid && next.pmv != null ? pmvColor(next.pmv) : GREY
  return (
    <group ref={ref} position={[next.x_m, 0, next.z_m]}>
      <mesh position={[0, 0.9, 0]} data-testid={`occupant-${next.id}`}
        onClick={(e) => { e.stopPropagation(); onSelect() }}>
        <capsuleGeometry args={[0.22, 1.0, 4, 12]} />
        <meshStandardMaterial color={color} emissive={selected ? '#ffffff' : '#000000'} emissiveIntensity={selected ? 0.5 : 0} />
      </mesh>
    </group>
  )
}

function CameraRig({ mode, center, token }: { mode: CameraMode; center: [number, number]; token: number }) {
  const camera = useThree((s) => s.camera)
  const controls = useRef<React.ComponentRef<typeof OrbitControls>>(null)
  useEffect(() => {
    const [cx, cz] = center
    if (mode === 'top') camera.position.set(cx, 25, cz + 0.01)
    else camera.position.set(cx + 10, 12, cz + 14)
    controls.current?.target.set(cx, 0, cz)
    controls.current?.update()
  }, [mode, token, center, camera])
  return <OrbitControls ref={controls} makeDefault enableRotate={mode === 'orbit'} maxPolarAngle={Math.PI / 2 - 0.02} />
}

export function BuildingScene({ scenario, snapshot, previous, overlay, selection, onSelect, cameraMode, resetViewToken = 0 }: BuildingSceneProps) {
  const layout = useMemo(() => buildLayout(scenario), [scenario])
  const walls = useMemo(() => layout.walls.flatMap((w) => wallBoxes(w).map((b, i) => ({ ...b, key: `${w.id}#${i}` }))), [layout])
  const center = useMemo<[number, number]>(() => {
    const xs = layout.floors.flatMap((f) => [f.x, f.x + f.w]), zs = layout.floors.flatMap((f) => [f.z, f.z + f.d])
    return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...zs) + Math.max(...zs)) / 2]
  }, [layout])
  const prevOcc = useMemo(() => new Map((previous?.occupants ?? []).map((o) => [o.id, o])), [previous])
  const maxCap = Math.max(1, ...scenario.zones.map((z) => Math.max(z.heating_capacity_w, z.cooling_capacity_w)))

  return (
    <Canvas data-testid="building-canvas" camera={{ fov: 45, position: [center[0] + 10, 12, center[1] + 14] }} onPointerMissed={() => onSelect(null)}>
      <ambientLight intensity={0.7} />
      <directionalLight position={[10, 20, 8]} intensity={1.2} />
      <CameraRig mode={cameraMode} center={center} token={resetViewToken} />
      {layout.floors.map((f) => {
        const zs = snapshot?.zones[f.zoneId]
        const sel = selection?.kind === 'zone' && selection.id === f.zoneId
        const hv = zs?.hvac_thermal_w ?? 0
        return (
          <group key={f.zoneId}>
            <mesh position={[f.cx, -0.025, f.cz]} data-testid={`floor-${f.zoneId}`} onClick={(e) => { e.stopPropagation(); onSelect({ kind: 'zone', id: f.zoneId }) }}>
              <boxGeometry args={[f.w, 0.05, f.d]} />
              <meshStandardMaterial color={overlayColor(overlay, zs)} emissive={sel ? '#ffffff' : '#000000'} emissiveIntensity={sel ? 0.35 : 0} />
            </mesh>
            {sel && (
              <mesh position={[f.cx, 0.01, f.cz]} rotation={[-Math.PI / 2, 0, 0]}>
                <ringGeometry args={[Math.min(f.w, f.d) / 2 - 0.15, Math.min(f.w, f.d) / 2, 48]} />
                <meshBasicMaterial color="#111111" />
              </mesh>
            )}
            <mesh position={[f.x + 0.4, f.h - 0.3, f.z + 0.4]} data-testid={`hvac-${f.zoneId}`} scale={0.15 + (0.35 * Math.min(1, Math.abs(hv) / maxCap))}>
              <sphereGeometry args={[1, 16, 12]} />
              <meshStandardMaterial color={hv > 0 ? '#d7301f' : hv < 0 ? '#2b83ba' : GREY} emissive={hv > 0 ? '#d7301f' : hv < 0 ? '#2b83ba' : '#000000'} emissiveIntensity={hv === 0 ? 0 : 0.8} />
            </mesh>
            <Html position={[f.cx, f.h + 0.2, f.cz]} center>
              <div data-testid={`zone-label-${f.zoneId}`} style={{ pointerEvents: 'none', background: 'rgba(255,255,255,0.85)', padding: '1px 6px', borderRadius: 3, fontSize: 12, whiteSpace: 'nowrap' }}>{f.zoneId}</div>
            </Html>
          </group>
        )
      })}
      {walls.map((b) => (
        <mesh key={b.key} position={[b.cx, b.cy, b.cz]}>
          <boxGeometry args={[b.sx, b.sy, b.sz]} />
          <meshStandardMaterial color={b.kind === 'glass' ? '#7fb8e6' : '#e8e4dc'} transparent opacity={b.kind === 'glass' ? 0.35 : 0.45} depthWrite={false} />
        </mesh>
      ))}
      {layout.furniture.map((m, i) => (
        <mesh key={i} position={[m.cx, m.cy, m.cz]}>
          <boxGeometry args={[m.sx, m.sy, m.sz]} />
          <meshStandardMaterial color="#8b6b4a" />
        </mesh>
      ))}
      {(snapshot?.occupants ?? []).map((o) => (
        <Occupant key={o.id} next={o} prev={prevOcc.get(o.id)} selected={selection?.kind === 'occupant' && selection.id === o.id}
          onSelect={() => onSelect({ kind: 'occupant', id: o.id })} />
      ))}
    </Canvas>
  )
}
