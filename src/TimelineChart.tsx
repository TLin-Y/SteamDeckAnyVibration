import { DialogButton, Focusable, SliderField } from "@decky/ui";
import { useEffect, useState } from "react";

export type TimelinePoint = [number, number, number, number | null];

interface Scale {
  top: number;
  bottom: number;
}

const SERIES_INPUT = 0;
const SERIES_OUTPUT = 1;
const SERIES_MEASURED = 2;
const KEEP_S = 60;
const ZOOMS_S = [5, 10, 30, 60];
const HOLD_MAX_S = 1;
const WIDTH = 400;
const HEIGHT = 150;
const FULL_COMMAND: Scale = { top: 10, bottom: -40 };
const FULL_MEASURED: Scale = { top: -10, bottom: -70 };
const FIT_MARGIN_DB = 2;
const FIT_MIN_SPAN_DB = 6;
const COLORS = { [SERIES_INPUT]: "#4c8dff", [SERIES_OUTPUT]: "#ff8a3d", [SERIES_MEASURED]: "#3ddc84" };
const BUTTON = { minWidth: 0, flex: 1, padding: "6px 0" };

let buffer: TimelinePoint[] = [];
let lastNow = 0;
let paused = false;
let pausedAt = 0;
let windowS = 60;
let scrollS = 0;
let fit = true;

type Step = [number, number | null];

function strongestSide(points: TimelinePoint[]): Step[] {
  const sides: Record<number, number | null> = {};
  return points.map(([t, , side, value]) => {
    sides[side] = value;
    const on = Object.values(sides).filter((v): v is number => v !== null);
    return [t, on.length ? Math.max(...on) : null];
  });
}

function fitScale(values: number[], fallback: Scale): Scale {
  if (!fit || !values.length) {
    return fallback;
  }
  let top = Math.max(...values) + FIT_MARGIN_DB;
  let bottom = Math.min(...values) - FIT_MARGIN_DB;
  if (top - bottom < FIT_MIN_SPAN_DB) {
    const middle = (top + bottom) / 2;
    top = middle + FIT_MIN_SPAN_DB / 2;
    bottom = middle - FIT_MIN_SPAN_DB / 2;
  }
  return { top, bottom };
}

function y(db: number, scale: Scale) {
  const clamped = Math.min(scale.top, Math.max(scale.bottom, db));
  return ((scale.top - clamped) / (scale.top - scale.bottom)) * HEIGHT;
}

function stepPath(steps: Step[], end: number, x: (t: number) => number, scale: Scale) {
  return steps
    .map(([t, value], i) => {
      if (value === null) {
        return "";
      }
      const next = i + 1 < steps.length ? steps[i + 1][0] : end;
      const stop = Math.min(next, t + HOLD_MAX_S, end);
      return `M${x(t).toFixed(1)},${y(value, scale).toFixed(1)}H${x(stop).toFixed(1)}`;
    })
    .join("");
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
  const input = strongestSide(visible.filter((p) => p[1] === SERIES_INPUT));
  const output = strongestSide(visible.filter((p) => p[1] === SERIES_OUTPUT));
  const measured = visible.filter((p) => p[1] === SERIES_MEASURED);

  const commandValues = [...input, ...output].map(([, v]) => v).filter((v): v is number => v !== null);
  const commandScale = fitScale(commandValues, FULL_COMMAND);
  const measuredScale = fitScale(
    measured.map((p) => p[3]).filter((v): v is number => v !== null),
    FULL_MEASURED,
  );

  let penDown = false;
  const measuredPath = measured
    .map(([t, , , v]) => {
      if (v === null) {
        penDown = false;
        return "";
      }
      const command = penDown ? "L" : "M";
      penDown = true;
      return `${command}${x(t).toFixed(1)},${y(v, measuredScale).toFixed(1)}`;
    })
    .join("");

  const label = (db: number) => `${db > 0 ? "+" : ""}${Math.round(db)}`;
  const corner = { fontSize: 11, fill: "rgba(255,255,255,0.6)" };

  return (
    <div style={{ width: "100%" }}>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} width="100%" style={{ background: "rgba(255,255,255,0.04)" }}>
        <path d={measuredPath} fill="none" stroke={COLORS[SERIES_MEASURED]} strokeWidth={1.5} />
        <path d={stepPath(input, end, x, commandScale)} fill="none" stroke={COLORS[SERIES_INPUT]} strokeWidth={3} />
        <path d={stepPath(output, end, x, commandScale)} fill="none" stroke={COLORS[SERIES_OUTPUT]} strokeWidth={3} />
        <text x={4} y={12} style={corner}>
          {label(commandScale.top)} dB
        </text>
        <text x={4} y={HEIGHT - 4} style={corner}>
          {label(commandScale.bottom)} dB
        </text>
        {measured.length > 0 && (
          <>
            <text x={WIDTH - 4} y={12} textAnchor="end" style={{ ...corner, fill: COLORS[SERIES_MEASURED] }}>
              {label(measuredScale.top)} dB
            </text>
            <text x={WIDTH - 4} y={HEIGHT - 4} textAnchor="end" style={{ ...corner, fill: COLORS[SERIES_MEASURED] }}>
              {label(measuredScale.bottom)} dB
            </text>
          </>
        )}
      </svg>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75em", opacity: 0.85 }}>
        <span style={{ color: COLORS[SERIES_INPUT] }}>Game</span>
        <span style={{ color: COLORS[SERIES_OUTPUT] }}>Plugin</span>
        <span style={{ color: COLORS[SERIES_MEASURED] }}>Measured</span>
        <span>
          {windowS} s{paused ? (scrollS ? `, ${scrollS} s back` : ", paused") : ""}
        </span>
      </div>
      <Focusable style={{ display: "flex", gap: "6px", marginTop: "8px" }}>
        <DialogButton style={{ ...BUTTON, flex: 2 }} onClick={togglePause}>
          {paused ? "Resume" : "Pause"}
        </DialogButton>
        <DialogButton
          style={{ ...BUTTON, flex: 1.5 }}
          onClick={() => {
            fit = !fit;
            redraw();
          }}
        >
          {fit ? "Fit" : "Full"}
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
