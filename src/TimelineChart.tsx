import { DialogButton, Focusable, SliderField } from "@decky/ui";
import { useEffect, useState } from "react";

export type TimelinePoint = [number, number, number, number | null];

const SERIES_INPUT = 0;
const SERIES_OUTPUT = 1;
const SERIES_MEASURED = 2;
const KEEP_S = 60;
const ZOOMS_S = [5, 10, 30, 60];
const HOLD_MAX_S = 1;
const WIDTH = 400;
const HEIGHT = 150;
const COMMAND_DB = { top: 10, bottom: -40 };
const MEASURED_DB = { top: -10, bottom: -70 };
const COLORS = { [SERIES_INPUT]: "#4c8dff", [SERIES_OUTPUT]: "#ff8a3d", [SERIES_MEASURED]: "#3ddc84" };
const BUTTON = { minWidth: 0, flex: 1, padding: "6px 0" };

let buffer: TimelinePoint[] = [];
let lastNow = 0;
let paused = false;
let pausedAt = 0;
let windowS = 60;
let scrollS = 0;

function y(db: number, scale: { top: number; bottom: number }) {
  const clamped = Math.min(scale.top, Math.max(scale.bottom, db));
  return ((scale.top - clamped) / (scale.top - scale.bottom)) * HEIGHT;
}

function steps(points: TimelinePoint[], end: number, x: (t: number) => number) {
  const segments: string[] = [];
  points.forEach(([t, , , value], i) => {
    if (value === null) {
      return;
    }
    const next = i + 1 < points.length ? points[i + 1][0] : end;
    const stop = Math.min(next, t + HOLD_MAX_S, end);
    const py = y(value, COMMAND_DB).toFixed(1);
    segments.push(`M${x(t).toFixed(1)},${py}H${x(stop).toFixed(1)}`);
  });
  return segments.join("");
}

export function TimelineChart({ fetch }: { fetch: (since: number) => Promise<{ now: number; points: TimelinePoint[] }> }) {
  const [, setRevision] = useState(0);
  const redraw = () => setRevision((r) => r + 1);

  useEffect(() => {
    let alive = true;
    const poll = async () => {
      if (paused) {
        return;
      }
      try {
        const result = await fetch(lastNow || 0);
        lastNow = result.now;
        buffer = buffer.concat(result.points).filter(([t]) => t > result.now - KEEP_S - HOLD_MAX_S);
        if (alive) {
          redraw();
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

  const togglePause = () => {
    paused = !paused;
    pausedAt = lastNow;
    scrollS = 0;
    redraw();
  };

  const setZoom = (seconds: number) => {
    windowS = seconds;
    scrollS = Math.min(scrollS, KEEP_S - windowS);
    redraw();
  };

  const end = (paused ? pausedAt : lastNow) - scrollS;
  const start = end - windowS;
  const x = (t: number) => ((t - start) / windowS) * WIDTH;
  const visible = buffer.filter(([t]) => t >= start - HOLD_MAX_S && t <= end);
  const bySeriesSide = (series: number, side: number) => visible.filter((p) => p[1] === series && p[2] === side);

  let penDown = false;
  const measuredPath = visible
    .filter((p) => p[1] === SERIES_MEASURED)
    .map(([t, , , v]) => {
      if (v === null) {
        penDown = false;
        return "";
      }
      const command = penDown ? "L" : "M";
      penDown = true;
      return `${command}${x(t).toFixed(1)},${y(v, MEASURED_DB).toFixed(1)}`;
    })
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
              d={steps(bySeriesSide(series, side), end, x)}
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
        <span>
          {windowS} s{paused ? (scrollS ? `, ${scrollS} s back` : ", paused") : ""}, dashed = right
        </span>
      </div>
      <Focusable style={{ display: "flex", gap: "6px", marginTop: "8px" }}>
        <DialogButton style={{ ...BUTTON, flex: 2 }} onClick={togglePause}>
          {paused ? "Resume" : "Pause"}
        </DialogButton>
        {ZOOMS_S.map((seconds) => (
          <DialogButton
            key={seconds}
            style={{ ...BUTTON, opacity: windowS === seconds ? 1 : 0.6, fontWeight: windowS === seconds ? 700 : 400 }}
            onClick={() => setZoom(seconds)}
          >
            {seconds}s
          </DialogButton>
        ))}
      </Focusable>
      {paused && windowS < KEEP_S && (
        <SliderField
          label="Scroll"
          value={KEEP_S - windowS - scrollS}
          min={0}
          max={KEEP_S - windowS}
          step={1}
          onChange={(value: number) => {
            scrollS = KEEP_S - windowS - value;
            redraw();
          }}
        />
      )}
    </div>
  );
}
