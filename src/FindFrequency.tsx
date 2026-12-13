import { ConfirmModal, DialogButton, Focusable, ModalRoot, ProgressBarWithInfo, showModal } from "@decky/ui";
import { callable } from "@decky/api";
import { useEffect, useState } from "react";

interface FinderStatus {
  state: "idle" | "running" | "done" | "cancelled" | "error";
  done?: number;
  total?: number;
  frequency?: number | null;
  results?: [number, number][];
  best?: number | null;
  error?: string | null;
}

const startFind = callable<[], { ok: boolean; error?: string }>("start_find_frequency");
const findStatus = callable<[], FinderStatus>("find_status");
const cancelFind = callable<[], void>("cancel_find_frequency");

const CURVE_W = 360;
const CURVE_H = 90;

function Curve({ results, best }: { results: [number, number][]; best: number }) {
  const freqs = results.map(([f]) => f);
  const dbs = results.map(([, db]) => db);
  const fMin = Math.min(...freqs);
  const fMax = Math.max(...freqs);
  const dbMin = Math.min(...dbs);
  const dbMax = Math.max(...dbs);
  const x = (f: number) => ((f - fMin) / Math.max(fMax - fMin, 1)) * CURVE_W;
  const y = (db: number) => ((dbMax - db) / Math.max(dbMax - dbMin, 1)) * (CURVE_H - 10) + 5;
  const bestDb = results.find(([f]) => f === best)?.[1];
  return (
    <svg viewBox={`0 0 ${CURVE_W} ${CURVE_H + 14}`} width="100%" style={{ marginTop: "8px" }}>
      <polyline fill="none" stroke="#3ddc84" strokeWidth={2} points={results.map(([f, db]) => `${x(f)},${y(db)}`).join(" ")} />
      {bestDb !== undefined && <circle cx={x(best)} cy={y(bestDb)} r={4} fill="#ff8a3d" />}
      <text x={0} y={CURVE_H + 12} fontSize={10} fill="rgba(255,255,255,0.6)">
        {fMin} Hz
      </text>
      <text x={CURVE_W} y={CURVE_H + 12} fontSize={10} textAnchor="end" fill="rgba(255,255,255,0.6)">
        {fMax} Hz
      </text>
    </svg>
  );
}

function FindProgressModal({ closeModal, onUse }: { closeModal?: () => void; onUse: (hz: number) => void }) {
  const [status, setStatus] = useState<FinderStatus>({ state: "running", done: 0, total: 1 });

  useEffect(() => {
    let alive = true;
    const timer = window.setInterval(async () => {
      try {
        const next = await findStatus();
        if (alive) {
          setStatus(next);
        }
        if (next.state !== "running") {
          window.clearInterval(timer);
        }
      } catch (error) {
        console.error("Find status failed:", error);
      }
    }, 300);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const cancel = () => {
    cancelFind().catch(() => undefined);
    closeModal?.();
  };

  const running = status.state === "running";
  const best = status.best ?? null;
  return (
    <ModalRoot closeModal={running ? cancel : closeModal} onCancel={running ? cancel : closeModal} bDisableBackgroundDismiss>
      <div style={{ fontSize: "1.2em", fontWeight: 600, marginBottom: "10px" }}>Find best frequency</div>
      {running && (
        <ProgressBarWithInfo
          nProgress={(100 * (status.done ?? 0)) / Math.max(status.total ?? 1, 1)}
          sOperationText={status.frequency ? `Playing ${status.frequency} Hz. Keep the Deck still on the desk.` : "Starting..."}
        />
      )}
      {status.state === "done" && best !== null && (
        <div>
          <div style={{ fontSize: "1.1em" }}>
            Strongest: <b>{best} Hz</b>
          </div>
          <div style={{ fontSize: "0.9em", opacity: 0.85, marginTop: "6px" }}>
            Also try {best - 5} Hz and {best + 5} Hz by hand: lower frequencies feel stronger on the low end, higher ones on
            the high end.
          </div>
          {status.results && status.results.length > 1 && <Curve results={status.results} best={best} />}
        </div>
      )}
      {status.state === "error" && <div>Could not finish: {status.error}</div>}
      {status.state === "cancelled" && <div>Cancelled.</div>}
      <Focusable style={{ display: "flex", gap: "8px", marginTop: "14px" }}>
        {running ? (
          <DialogButton onClick={cancel}>Cancel</DialogButton>
        ) : (
          <>
            {status.state === "done" && best !== null && (
              <DialogButton
                onClick={() => {
                  onUse(best);
                  closeModal?.();
                }}
              >
                Use {best} Hz
              </DialogButton>
            )}
            <DialogButton onClick={closeModal}>Close</DialogButton>
          </>
        )}
      </Focusable>
    </ModalRoot>
  );
}

export function startFindFrequency(onUse: (hz: number) => void, onError: (error: unknown) => void) {
  showModal(
    <ConfirmModal
      strTitle="Find best frequency"
      strDescription="Place your Steam Deck flat on a desk and don't touch it. AnyVibration plays tones from 40 to 300 Hz for about 35 seconds and measures how strongly the Deck vibrates with its motion sensor."
      strOKButtonText="Start"
      strCancelButtonText="Cancel"
      onOK={async () => {
        try {
          const result = await startFind();
          if (!result.ok) {
            onError(result.error ?? "Could not start");
            return;
          }
          showModal(<FindProgressModal onUse={onUse} />);
        } catch (error) {
          onError(error);
        }
      }}
    />,
  );
}
