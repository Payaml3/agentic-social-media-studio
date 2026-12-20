// AR-style Short: the brand mascot over realistic shots, with tracked labels, kinetic text and word captions.
// Everything comes from props.json, written by `python -m channelkit ar <id>` from the video's script.json.
import React from "react";
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig, Easing } from "remotion";
import { DIAGRAMS } from "./diagrams";

export type Word = { word: string; startMs: number; endMs: number; pageBreakAfter?: boolean };
export type Scene = {
  kind: "photo" | "slam" | "diagram" | "end" | "3d"; at: number;
  img?: string; clip?: string; clipAt?: number; dim?: boolean; zoom?: number; focus?: [number, number];
  marker?: { x: number; y: number; label: string };
  counter?: { to: number; suffix?: string; y?: number };
  slam?: { text: string; accent?: string; y?: number; size?: number };
  slam2?: { text: string; accent?: string; y?: number; size?: number; after: number };
  fog?: "on" | "clear";
  diagram?: { name: string; props?: Record<string, any> };
  mascot?: "small" | "big" | "none"; pose?: number; expr?: Expr; caption?: "top" | "bottom" | "none";
};
export type Props = {
  id: string; brandName: string; cta?: string; ctaCue?: { at: number; seconds: number }; palette: Record<string, string>; fps: number; duration: number;
  words: Word[]; amp: number[]; scenes: Scene[]; poses: Record<string, { w: number; h: number; screen: number[] }>;
  mix: string; posePrefix: string;
};
type Expr = "talk" | "shocked" | "curious" | "laugh" | "skeptic";

export const colours = (p: Record<string, string>) => ({
  bg: p.bg ?? "#0B1B2B", panel: p.panel ?? "#0F6B6B", cyan: p.highlight ?? "#3EE6E0", accent: p.accent ?? "#FF7A1A",
  paper: p.text ?? "#F4F1EA", red: "#F0605D", green: "#3FB97F", sky: "#5BB8F0",
});
export type Colours = ReturnType<typeof colours>;

// ---------- mascot puppet: pose PNG + pixel face on its screen ----------
const Face: React.FC<{ C: Colours; expr: Expr; amp: number; frame: number; w: number; h: number }> = ({ C, expr, amp, frame, w, h }) => {
  const px = w / 16, cx = w / 2, ey = h * 0.38, gap = w * 0.2;
  const blink = frame % 95 < 4 && expr !== "shocked";
  const rect = (x: number, y: number, ww: number, hh: number, k: string) => <rect key={k} x={x} y={y} width={ww} height={hh} rx={px * 0.25} fill={C.cyan} />;
  const eyes: JSX.Element[] = [];
  const eye = (ex: number, k: string) => {
    if (blink) return eyes.push(rect(ex - px, ey, px * 2, px * 0.6, k));
    if (expr === "laugh") return eyes.push(rect(ex - px * 1.5, ey + px * 0.5, px, px, k + "a"), rect(ex - px * 0.5, ey - px * 0.3, px, px, k + "b"), rect(ex + px * 0.5, ey + px * 0.5, px, px, k + "c"));
    if (expr === "shocked") return eyes.push(<rect key={k} x={ex - px * 1.3} y={ey - px * 1.3} width={px * 2.6} height={px * 2.6} rx={px * 0.3} fill="none" stroke={C.cyan} strokeWidth={px * 0.7} />);
    if (expr === "skeptic") return eyes.push(rect(ex - px, ey, px * 2, px * 0.9, k));
    eyes.push(rect(ex - px * 0.7, ey - px * 1.2, px * 1.4, px * 2.4, k));
  };
  eye(cx - gap, "l"); eye(cx + gap, "r");
  if (expr === "curious") eyes.push(<text key="q" x={cx + gap + px * 2} y={ey - px * 0.5} fontSize={px * 2.4} fill={C.cyan} fontFamily="monospace" fontWeight={900}>?</text>);
  const open = Math.max(0, Math.min(1, (amp - 0.08) * 1.6)), my = h * 0.68;
  let mouth: JSX.Element;
  if (expr === "shocked") mouth = <rect x={cx - px * (1 + open)} y={my - px} width={px * (2 + 2 * open)} height={px * (2 + 2 * open)} rx={px * 0.4} fill={C.cyan} />;
  else if (expr === "skeptic") mouth = <rect x={cx - px * 1.8} y={my} width={px * 3.6} height={px * (0.7 + open * 1.5)} rx={px * 0.3} fill={C.cyan} transform={`rotate(-6 ${cx} ${my})`} />;
  else { const mw = px * (4 + open * 1.5), mh = px * (0.6 + open * 2.6); mouth = <rect x={cx - mw / 2} y={my - px * 0.3} width={mw} height={mh} rx={px * 0.4} fill={C.cyan} />; }
  return (
    <svg width={w} height={h} style={{ position: "absolute", left: 0, top: 0, filter: `drop-shadow(0 0 ${px * 0.6}px ${C.cyan})` }}>
      {eyes}{mouth}
      {Array.from({ length: 14 }).map((_, i) => <rect key={"s" + i} x={0} y={(i / 14) * h} width={w} height={1.5} fill="rgba(255,255,255,0.05)" />)}
    </svg>
  );
};

const Mascot: React.FC<{ C: Colours; p: Props; sc: Scene; local: number }> = ({ C, p, sc, local }) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig();
  const amp = p.amp[frame] ?? 0;
  const big = sc.mascot === "big", base = sc.pose ?? 0;
  const beat = Math.floor(local / 40);
  const poseN = big ? base : [base, 1, base === 1 ? 0 : base, 1][beat % 4];
  const meta = p.poses[`pose${poseN}`] ?? p.poses.pose0;
  if (!meta) return null;
  const H = big ? 820 : 620, scale = H / meta.h, W = meta.w * scale;
  const pop = spring({ frame: local, fps, config: { damping: 9, stiffness: 180 } });
  const hop = spring({ frame: local - beat * 40, fps, config: { damping: 8, stiffness: 260 } });
  const bob = Math.sin(frame / 7) * 6 - amp * 10 - (1 - hop) * 40;
  const squash = 1 + (1 - pop) * 0.12 + (1 - hop) * 0.08;
  const tilt = Math.sin(frame / 11) * 3 + amp * 5 * Math.sign(Math.sin(frame / 23));
  const left = (big ? (1080 - W) / 2 : 70) + Math.sin(frame / 17) * 14 + interpolate(pop, [0, 1], [big ? 0 : -120, 0]);
  const top = 1920 - H - 170 + bob;
  const [x0, y0, x1, y1] = meta.screen;
  return (
    <>
      <div style={{ position: "absolute", left: left + W * 0.15, top: 1920 - 185, width: W * 0.7, height: 40, borderRadius: "50%", background: "rgba(0,0,0,0.35)", filter: "blur(10px)" }} />
      <div style={{ position: "absolute", left, top, width: W, height: H, transform: `rotate(${tilt}deg) scale(${1 / squash}, ${squash})`, transformOrigin: "50% 100%" }}>
        <Img src={staticFile(`${p.posePrefix}pose${poseN}.png`)} style={{ width: W, height: H }} />
        <div style={{ position: "absolute", left: x0 * scale, top: y0 * scale, width: (x1 - x0) * scale, height: (y1 - y0) * scale }}>
          <Face C={C} expr={sc.expr ?? "talk"} amp={amp} frame={frame} w={(x1 - x0) * scale} h={(y1 - y0) * scale} />
        </div>
      </div>
    </>
  );
};

// ---------- text ----------
export const Slam: React.FC<{ C: Colours; text: string; accent?: string; local: number; y?: number; size?: number }> = ({ C, text, accent, local, y = 260, size }) => {
  const { fps } = useVideoConfig();
  size = size ?? (text.length > 14 ? 120 : 160);
  return (
    <div style={{ position: "absolute", left: 50, right: 50, top: y, textAlign: "center", lineHeight: 1.02 }}>
      {text.split(" ").map((w, i) => {
        const s = spring({ frame: local - i * 3, fps, config: { damping: 11, stiffness: 220 } });
        const isA = accent && w.replace(/[^A-Za-z0-9]/g, "").toUpperCase() === accent.replace(/[^A-Za-z0-9]/g, "").toUpperCase();
        return <span key={i} style={{ display: "inline-block", margin: "0 16px", fontFamily: "Inter, Arial Black, sans-serif", fontWeight: 900, fontSize: size,
          color: isA ? C.accent : C.paper, transform: `scale(${0.3 + 0.7 * s}) rotate(${(1 - s) * (i % 2 ? 8 : -8)}deg)`, opacity: Math.min(1, s * 2),
          textShadow: "0 8px 0 rgba(0,0,0,0.35), 0 0 30px rgba(0,0,0,0.4)" }}>{w}</span>;
      })}
    </div>
  );
};

const Captions: React.FC<{ C: Colours; words: Word[]; ms: number; bottom: number }> = ({ C, words, ms, bottom }) => {
  // pages of up to 3 words, also broken after punctuation
  const pages: Word[][] = []; let cur: Word[] = [];
  words.forEach((w) => { cur.push(w); if (cur.length === 3 || w.pageBreakAfter) { pages.push(cur); cur = []; } });
  if (cur.length) pages.push(cur);
  const page = pages.find((pg) => ms >= pg[0].startMs - 80 && ms <= pg[pg.length - 1].endMs + 150);
  if (!page) return null;
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom, display: "flex", justifyContent: "center" }}>
      <div style={{ background: "rgba(11,27,43,0.78)", borderRadius: 18, padding: "10px 26px", fontFamily: "Inter, Arial, sans-serif", fontWeight: 800, fontSize: 72 }}>
        {page.map((w, i) => <span key={i} style={{ color: ms >= w.startMs && ms < w.endMs + 120 ? C.accent : C.paper, margin: "0 10px" }}>{w.word}</span>)}
      </div>
    </div>
  );
};

const Counter: React.FC<{ C: Colours; local: number; to: number; suffix?: string; y?: number }> = ({ C, local, to, suffix, y = 150 }) => {
  const v = Math.round(interpolate(local, [0, 22], [0, to], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) }) / (to >= 1000 ? 100 : 1)) * (to >= 1000 ? 100 : 1);
  const kick = local >= 22 ? 1 + 0.12 * Math.max(0, 1 - (local - 22) / 8) : 1;
  return <div style={{ position: "absolute", left: 0, right: 0, top: y, textAlign: "center", fontFamily: "Inter, Arial Black, sans-serif", fontWeight: 900, fontSize: 124,
    color: C.paper, textShadow: "0 8px 0 rgba(0,0,0,0.35)", transform: `scale(${kick})` }}>{v.toLocaleString("en-US")} {suffix ? <span style={{ color: C.accent }}>{suffix}</span> : null}</div>;
};

// ---------- AR layer ----------
const Photo: React.FC<{ img: string; local: number; dim?: boolean; zoom?: number; focus?: [number, number] }> = ({ img, local, dim, zoom = 0.0008, focus = [0.5, 0.5] }) => {
  const sx = Math.sin(local / 9) * 4 + Math.sin(local / 3.7) * 1.5, sy = Math.cos(local / 11) * 4 + Math.sin(local / 4.3) * 1.5; // handheld
  return <AbsoluteFill style={{ overflow: "hidden" }}>
    <Img src={staticFile(img)} style={{ width: "100%", height: "100%", objectFit: "cover", transformOrigin: `${focus[0] * 100}% ${focus[1] * 100}%`,
      transform: `translate(${sx}px, ${sy}px) scale(${1.04 + local * zoom})`, filter: dim ? "blur(16px) brightness(0.4) saturate(0.8)" : undefined }} />
    {!dim ? <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(0,0,0,0.35) 0%, rgba(0,0,0,0) 25%, rgba(0,0,0,0) 60%, rgba(0,0,0,0.45) 100%)" }} /> : null}
  </AbsoluteFill>;
};

const Marker: React.FC<{ C: Colours; x: number; y: number; label: string; local: number }> = ({ C, x: fx, y: fy, label, local }) => {
  const x = fx * 1080, y = fy * 1920;
  const lock = spring({ frame: local - 6, fps: 30, config: { damping: 12, stiffness: 160 } });
  const R = 70 + (1 - lock) * 160, ring = (local % 30) / 30;
  const br = (dx: number, dy: number, k: string) => <path key={k} d={`M ${x + dx * R} ${y + dy * R * 0.4} L ${x + dx * R} ${y + dy * R} L ${x + dx * R * 0.4} ${y + dy * R}`} fill="none" stroke={C.cyan} strokeWidth={7} strokeLinecap="round" />;
  const bw = label.length * 30 + 40, left = x > 540, lx = left ? x - 180 - bw : x + 120, ly = y - 230;
  const show = interpolate(local, [14, 24], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const elbow = left ? lx + bw + 120 : lx, end = left ? lx + bw + 60 : lx + 60;
  return <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0, filter: `drop-shadow(0 0 10px ${C.cyan})` }}>
    {[br(-1, -1, "a"), br(1, -1, "b"), br(-1, 1, "c"), br(1, 1, "d")]}
    <circle cx={x} cy={y} r={30 + ring * 50} fill="none" stroke={C.accent} strokeWidth={5} opacity={(1 - ring) * lock} />
    <circle cx={x} cy={y} r={6} fill={C.accent} opacity={lock} />
    <g opacity={show}>
      <polyline points={`${x + (left ? -1 : 1) * R * 0.7},${y - R * 0.7} ${elbow},${ly + 40} ${end},${ly + 40}`} fill="none" stroke={C.cyan} strokeWidth={5} />
      <rect x={left ? lx + 60 : lx + 60} y={ly} width={bw} height={80} rx={14} fill="rgba(11,27,43,0.85)" stroke={C.cyan} strokeWidth={4} />
      <text x={lx + 80} y={ly + 55} fontSize={44} fontWeight={900} fill={C.paper} fontFamily="Inter, sans-serif">{label}</text>
    </g>
  </svg>;
};

// ---------- composition ----------
export const MascotAR: React.FC<Props> = (p) => {
  const frame = useCurrentFrame(); const { fps } = useVideoConfig();
  const C = colours(p.palette);
  const t = frame / fps;
  let i = 0; p.scenes.forEach((s, k) => { if (t >= s.at) i = k; });
  const sc = p.scenes[i];
  const local = frame - Math.round(sc.at * fps);
  const flash = interpolate(local, [0, 5], [0.3, 0], { extrapolateRight: "clamp" });
  const shake = sc.slam && local < 8 ? Math.sin(local * 3) * (8 - local) * 2.5 : 0;
  const fogLevel = sc.fog === "on" ? 0.85 : sc.fog === "clear" ? interpolate(local, [6, 70], [0.85, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 0;
  const slam2On = sc.slam2 && local / fps >= sc.slam2.after;
  const slam = slam2On ? sc.slam2 : sc.slam;
  const slamLocal = slam2On ? local - Math.round(sc.slam2!.after * fps) : local;
  const Diagram = sc.diagram ? DIAGRAMS[sc.diagram.name] : null;
  const capBottom = sc.caption === "top" ? 1420 : 830;
  const camera = sc.kind === "diagram" ? `translate(${Math.sin(local / 40) * 10}px, 0) scale(${1 + local * 0.0007 + (1 - spring({ frame: local, fps, config: { damping: 14 } })) * 0.06})` : "none";
  return (
    <AbsoluteFill style={{ background: C.bg, overflow: "hidden" }}>
      {p.mix ? <Audio src={staticFile(p.mix)} /> : null}
      {sc.clip ? <Sequence from={Math.round((sc.clipAt ?? sc.at) * fps)} layout="none"><OffthreadVideo src={staticFile(sc.clip)} muted style={{ width: "100%", height: "100%", objectFit: "cover" }} /></Sequence> : null}
      {sc.img ? <Photo img={sc.img} local={local} dim={sc.dim} zoom={sc.zoom} focus={sc.focus ?? (sc.marker ? [sc.marker.x, sc.marker.y] : undefined)} /> : null}
      {fogLevel > 0 ? <AbsoluteFill style={{ background: "rgba(230,236,242,1)", opacity: fogLevel, filter: "blur(8px)" }} /> : null}
      <AbsoluteFill style={{ transform: `translate(${shake}px, ${shake * 0.6}px)` }}>
        <AbsoluteFill style={{ transform: camera, transformOrigin: "50% 8%" }}>{Diagram ? <Diagram C={C} local={local} {...(sc.diagram!.props ?? {})} /> : null}</AbsoluteFill>
        {sc.marker ? <Marker C={C} {...sc.marker} local={local} /> : null}
        {sc.counter ? <Counter C={C} local={local} {...sc.counter} /> : null}
        {slam ? <Slam C={C} text={slam.text} accent={slam.accent} local={slamLocal} y={slam.y} size={slam.size} /> : null}
        {sc.kind === "end" ? <><Slam C={C} text={p.brandName.toUpperCase()} accent={p.brandName.toUpperCase().split(" ").slice(-1)[0]} local={local} y={300} size={140} /><Slam C={C} text={p.cta ?? "FOLLOW FOR MORE"} local={local - 8} y={620} size={70} /></> : null}
      </AbsoluteFill>
      {sc.mascot !== "none" ? <Mascot C={C} p={p} sc={sc} local={local} /> : null}
      {sc.caption !== "none" && sc.kind !== "end" && !(sc.kind === "slam") ? <Captions C={C} words={p.words} ms={t * 1000} bottom={capBottom} /> : null}
      {p.ctaCue && t >= p.ctaCue.at && t < p.ctaCue.at + p.ctaCue.seconds ? (() => {
        const lf = frame - Math.round(p.ctaCue!.at * fps);
        const pop = spring({ frame: lf, fps, config: { damping: 12 } });
        const out = interpolate(t, [p.ctaCue!.at + p.ctaCue!.seconds - 0.3, p.ctaCue!.at + p.ctaCue!.seconds], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        return <div style={{ position: "absolute", top: 36, right: 60, transform: `scale(${pop})`, opacity: out, background: C.accent,
          color: "white", fontFamily: "Inter, Arial, sans-serif", fontWeight: 900, fontSize: 46, padding: "14px 30px", borderRadius: 999,
          boxShadow: "0 8px 24px rgba(0,0,0,0.35)", letterSpacing: 2 }}>+ {(p.cta ?? "FOLLOW FOR MORE").split(" ")[0]}</div>;
      })() : null}
      <AbsoluteFill style={{ background: "white", opacity: flash, pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};
