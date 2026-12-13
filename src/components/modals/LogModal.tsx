import { ConfirmModal, showModal } from "@decky/ui";
import { captureStatus, readLog, readSystemLog } from "../../services/callables";
import { showError } from "../../services/toasts";
import type { CaptureStats, LogKind } from "../../services/types";

const TITLES: Record<LogKind, string> = {
  plugin: "Plugin log (latest lines)",
  system: "System log (this boot)",
  capture: "Rumble capture (latest lines)",
};
const PLUGIN_LINES = 300;
const SYSTEM_LINES = 150;

function formatStats(s: CaptureStats) {
  return [
    `Running ${s.wall_s} s | CPU ${s.cpu_s} s (${s.cpu_percent}%) | memory ${s.rss_mb} MB`,
    `Game rumbles ${s.game_rumbles} | lag last ${s.lag_last_ms} ms, avg ${s.lag_avg_ms} ms, max ${s.lag_max_ms} ms`,
  ].join("\n");
}

export async function showLog(kind: LogKind) {
  try {
    const log = kind === "system" ? await readSystemLog(SYSTEM_LINES) : await readLog(PLUGIN_LINES, kind);
    let content = log.content || "The log is empty.";
    if (kind === "capture") {
      const { stats } = await captureStatus();
      if (stats) {
        content = `${formatStats(stats)}\n\n${content}`;
      }
    }
    showModal(
      <ConfirmModal
        bAlertDialog
        strTitle={TITLES[kind]}
        strOKButtonText="Close"
        strDescription={
          <div>
            <div style={{ fontSize: "0.8em", opacity: 0.7, overflowWrap: "anywhere" }}>{log.path}</div>
            <pre style={{ maxHeight: "50vh", overflow: "auto", fontSize: "0.7em", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {content}
            </pre>
          </div>
        }
      />,
    );
  } catch (error) {
    showError(error);
  }
}
