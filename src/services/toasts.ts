import { toaster } from "@decky/api";
import { PLUGIN_NAME } from "./callables";

export function showInfo(body: string) {
  toaster.toast({ title: PLUGIN_NAME, body });
}

export function showError(error: unknown) {
  showInfo(error instanceof Error ? error.message : String(error));
}

/** Runs a backend call, turning an exception or an `{ ok: false }` result into a toast and `undefined`. */
export async function attempt<T>(action: () => Promise<T>, fallback = "Failed"): Promise<T | undefined> {
  try {
    const result = await action();
    const failed = result as { ok?: boolean; error?: string } | undefined;
    if (failed?.ok === false) {
      showError(failed.error ?? fallback);
      return undefined;
    }
    return result;
  } catch (error) {
    showError(error);
    return undefined;
  }
}
