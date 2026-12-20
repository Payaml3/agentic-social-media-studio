// How a zip file stores repeats: a long row of identical bytes collapses into one byte plus a "copy" note.
// step 1 (default): the row of zeros squeezes into "0 × 1,000,000,000".
// step 2: the stored zero and its note loop, "copy that, again and again".
import React from "react";
import { interpolate, spring } from "remotion";
import type { Colours } from "../MascotAR";

type P = { C: Colours; local: number; step?: number };
const clamp = { extrapolateLeft: "clamp" as const, extrapolateRight: "clamp" as const };
const font = "Inter, sans-serif";

export const Repeats: React.FC<P> = ({ C, local, step = 1 }) => {
  const squeeze = step >= 2 ? 1 : spring({ frame: local - 24, fps: 30, config: { damping: 14 } });
  const rows = 5, cols = 9, cell = 92, x0 = 540 - (cols * cell) / 2, y0 = 120;
  const loop = step >= 2 ? (local % 30) / 30 : 0;
  return (
    <svg width={1080} height={900} style={{ position: "absolute", left: 0, top: 150 + Math.sin(local / 13) * 8 }}>
      <text x={540} y={70} textAnchor="middle" fontSize={50} fontWeight={900} fill={C.paper} fontFamily={font}>
        {squeeze < 0.5 ? "A BILLION ZEROS" : "WHAT THE ZIP STORES"}
      </text>
      {Array.from({ length: rows * cols }, (_, i) => {
        const r = Math.floor(i / cols), c = i % cols;
        const appear = interpolate(local, [i * 0.35, i * 0.35 + 6], [0, 1], clamp);
        const x = x0 + c * cell + cell / 2, y = y0 + r * cell + cell / 2;
        const tx = x + (250 - x) * squeeze, ty = y + (330 - y) * squeeze;
        const keep = i === 0;
        return <text key={i} x={tx} y={ty} textAnchor="middle" dominantBaseline="middle" fontSize={keep ? 70 + 90 * squeeze : 70}
          fontWeight={900} fill={keep ? C.cyan : C.paper} fontFamily="monospace"
          opacity={keep ? appear : appear * (1 - squeeze)}>0</text>;
      })}
      <g opacity={squeeze}>
        <text x={330} y={355} fontSize={66} fontWeight={900} fill={C.accent} fontFamily={font}>× 1,000,000,000</text>
        <rect x={250} y={430} width={580} height={100} rx={20} fill={C.panel} opacity={0.9} />
        <text x={540} y={497} textAnchor="middle" fontSize={50} fontWeight={900} fill={C.paper} fontFamily={font}>NOTE: COPY THAT</text>
      </g>
      {step >= 2 ? <g>
        <path d="M 250 250 C 250 130, 830 130, 830 270" fill="none" stroke={C.accent} strokeWidth={10}
          strokeDasharray="26 18" strokeDashoffset={-local * 6} />
        {[0, 1, 2].map((k) => {
          const t = (loop + k / 3) % 1;
          return <text key={k} x={250 + 580 * t} y={190 - 50 * Math.sin(Math.PI * t)} textAnchor="middle" fontSize={56}
            fontWeight={900} fill={C.cyan} fontFamily="monospace" opacity={Math.sin(Math.PI * t)}>0</text>;
        })}
        <text x={540} y={610} textAnchor="middle" fontSize={54} fontWeight={900} fill={C.accent} fontFamily={font}>AGAIN AND AGAIN</text>
      </g> : null}
    </svg>
  );
};
