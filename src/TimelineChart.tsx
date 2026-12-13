import { useEffect, useState } from "react";

export type TimelinePoint = [number, number, number, number | null];

const SERIES_INPUT = 0;
const SERIES_OUTPUT = 1;
const SERIES_MEASURED = 2;
const WINDOW_S = 10;
const HOLD_MAX_S = 1;
const WIDTH = 400;
const HEIGHT = 150;
const COMMAND_DB = { top: 10, bottom: -40 };
const MEASURED_DB = { top: -10, bottom: -70 };
const COLORS = { [SERIES_INPUT]: "#4c8dff", [SERIES_OUTPUT]: "#ff8a3d", [SERIES_MEASURED]: "#3ddc84" };

let buffer: TimelinePoint[] = [];
let lastNow = 0;

function y(db: number, scale: { top: number; bottom: number }) {
  const clamped = Math.min(scale.top, Math.max(scale.bottom, db));
  return ((scale.top - clamped) / (scale.top - scale.bottom)) * HEIGHT;
}

function steps(points: TimelinePoint[], now: number, x: (t: number) => number) {
  const segments: string[] = [];
  points.forEach(([t, , , value], i) => {
    if (value === null) {
      return;
    }
    const next = i + 1 < points.length ? points[i + 1][0] : now;
    const end = Math.min(next, t + HOLD_MAX_S);
    const py = y(value, COMMAND_DB).toFixed(1);
    segments.push(`M${x(t).toFixed(1)},${py}H${x(end).toFixed(1)}`);
  });
  return segments.join("");
}

export function TimelineChart({ fetch }: { fetch: (since: number) => Promise<{ now: number; points: TimelinePoint[] }> }) {
  const [, setRevision] = useState(0);

  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try {
        const result = await fetch(lastNow || 0);
        lastNow = result.now;
        buffer = buffer.concat(result.points).filter(([t]) => t > result.now - WINDOW_S - HOLD_MAX_S);
        if (alive) {
          setRevision((r) => r + 1);
        }
      } catch (error) {
        console.error("Timeline poll failed:", error);
      }
    };
    poll();
    const timer = window.setInterval(poll, 250);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const now = lastNow;
  const x = (t: number) => ((t - (now - WINDOW_S)) / WINDOW_S) * WIDTH;
  const bySeriesSide = (series: number, side: number) => buffer.filter((p) => p[1] === series && p[2] === side);
  const measured = buffer.filter((p) => p[1] === SERIES_MEASURED && p[3] !== null);
  const measuredPath = measured
    .map(([t, , , v], i) => `${i ? "L" : "M"}${x(t).toFixed(1)},${y(v as number, MEASURED_DB).toFixed(1)}`)
    .join("");

  return (
    <div style={{ width: "100%" }}>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} width="100%" style={{ background: "rgba(255,255,255,0.04)" }}>
        {[0, -20].map((db) => (
          <line key={db} x1={0} x2={WIDTH} y1={y(db, COMMAND_DB)} y2={y(db, COMMAND_DB)} stroke="rgba(255,255,255,0.12)" />
        ))}
        <path d={measuredPath} fill="none" stroke={COLORS[SERIES_MEASURED]} strokeWidth={1.5} />
        {[SERIES_INPUT, SERIES_OUTPUT].map((series) =>
          [1, 0].map((side) => (
            <path
              key={`${series}-${side}`}
              d={steps(bySeriesSide(series, side), now, x)}
              fill="none"
              stroke={COLORS[series as 0 | 1]}
              strokeWidth={3}
              strokeDasharray={side === 0 ? "6 3" : undefined}
            />
          )),
        )}
      </svg>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75em", opacity: 0.85 }}>
        <span style={{ color: COLORS[SERIES_INPUT] }}>Game</span>
        <span style={{ color: COLORS[SERIES_OUTPUT] }}>Plugin</span>
        <span style={{ color: COLORS[SERIES_MEASURED] }}>Measured</span>
        <span>last {WINDOW_S} s, dashed = right</span>
      </div>
    </div>
  );
}
