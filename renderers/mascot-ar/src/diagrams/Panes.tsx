// Cross-section of a three-pane plane window. Example of a per-topic diagram: the scriptwriter picks it by name
// in a beat's scene ({"kind": "diagram", "diagram": {"name": "panes", "props": {...}}}).
import React from "react";
import { interpolate, spring } from "remotion";
import type { Colours } from "../MascotAR";

type P = { C: Colours; local: number; split?: number | "open"; hi?: number; hole?: number | "drill"; flow?: boolean; crack?: boolean };
const clamp = { extrapolateLeft: "clamp" as const, extrapolateRight: "clamp" as const };

export const Panes: React.FC<P> = ({ C, local, split = 1, hi = -1, hole = 0, flow = false, crack = false }) => {
  const sp = split === "open" ? spring({ frame: local, fps: 30, config: { damping: 12 } }) : split;
  const ho = hole === "drill" ? interpolate(local, [6, 26], [0, 1], clamp) : hole;
  const fl = flow ? interpolate(local, [0, 12], [0, 1], clamp) : 0;
  const cr = crack ? interpolate(local, [6, 14], [0, 1], clamp) : 0;
  const xs = [330, 540, 760].map((x) => 540 + (x - 540) * sp), ws = [22, 36, 58];
  const top = 150, bot = 680, holeY = 580, gap = 34 * ho, dash = -local * 9;
  const names = ["INNER", "MIDDLE", "OUTER"], subs = ["SCRATCH SHIELD", "BACKUP", "TAKES THE PRESSURE"];
  const fill = (i: number) => (i === 2 && cr > 0 ? C.red : i === 1 && cr > 0 ? C.green : hi === i ? C.cyan : "#BFE7F5");
  return (
    <svg width={1080} height={900} style={{ position: "absolute", left: 0, top: 150 + Math.sin(local / 13) * 8 }}>
      <defs><marker id="ah" markerWidth="6" markerHeight="6" refX="3" refY="3" orient="auto"><path d="M0,0 L6,3 L0,6 z" fill={C.accent} /></marker></defs>
      <text x={90} y={750} fontSize={46} fontWeight={900} fill={C.paper} fontFamily="Inter, sans-serif" opacity={sp}>CABIN</text>
      <text x={990} y={750} textAnchor="end" fontSize={46} fontWeight={900} fill={C.sky} fontFamily="Inter, sans-serif" opacity={sp}>OUTSIDE</text>
      <rect x={900} y={top} width={180} height={bot - top} fill={C.sky} opacity={0.18 * sp} />
      {xs.map((x, i) => {
        const w = ws[i] * (0.6 + 0.4 * sp), f = fill(i);
        const style = { filter: hi === i || (cr > 0 && i > 0) ? `drop-shadow(0 0 ${16 + 12 * Math.sin(local / 4)}px ${f})` : undefined };
        if (i === 1 && gap > 0) return <g key={i} style={style}>
          <rect x={x - w / 2} y={top} width={w} height={holeY - gap / 2 - top} rx={8} fill={f} opacity={0.92} />
          <rect x={x - w / 2} y={holeY + gap / 2} width={w} height={bot - holeY - gap / 2} rx={8} fill={f} opacity={0.92} /></g>;
        return <rect key={i} x={x - w / 2} y={top} width={w} height={bot - top} rx={8} fill={f} opacity={0.92} style={style} />;
      })}
      {sp > 0.95 ? xs.map((x, i) => <g key={"l" + i} opacity={hi < 0 || hi === i ? 1 : 0.35}>
        <text x={x} y={top - 62} textAnchor="middle" fontSize={44} fontWeight={900} fill={hi === i ? C.accent : C.paper} fontFamily="Inter, sans-serif">{names[i]}</text>
        {hi === i ? <text x={x} y={top - 18} textAnchor="middle" fontSize={34} fontWeight={800} fill={C.paper} fontFamily="Inter, sans-serif">{subs[i]}</text> : null}</g>) : null}
      {ho > 0 && fl === 0 ? <circle cx={xs[1]} cy={holeY} r={60 + 10 * Math.sin(local / 4)} fill="none" stroke={C.accent} strokeWidth={8} strokeDasharray="18 12" /> : null}
      {fl > 0 ? <g opacity={fl}>
        {[260, 380, 500].map((y, k) => <path key={k} d={`M 120 ${y} L ${xs[1] - 70} ${y} L ${xs[1] - 70} ${holeY} L ${xs[2] - 70} ${holeY} L ${xs[2] - 70} ${y}`} fill="none" stroke={C.accent}
          strokeWidth={10} strokeDasharray="26 22" strokeDashoffset={dash + k * 16} strokeLinejoin="round" opacity={0.85} />)}
        {[220, 330, 440, 550, 660].map((y, k) => { const g = interpolate(local, [20 + k * 4, 50 + k * 4], [0, 1], clamp);
          return <line key={"p" + k} x1={xs[2] - 140} y1={y} x2={xs[2] - 140 + 90 * g} y2={y} stroke={C.accent} strokeWidth={16} markerEnd="url(#ah)" opacity={g} />; })}
      </g> : null}
      {cr > 0 ? <g stroke="white" strokeWidth={6} fill="none" opacity={cr}>
        <path d={`M ${xs[2]} 260 l -18 40 l 24 30 l -20 50 l 16 40`} /><path d={`M ${xs[2]} 420 l 20 34 l -22 36 l 18 52`} /></g> : null}
    </svg>
  );
};
