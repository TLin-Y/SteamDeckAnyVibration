import { findModuleChild } from "@decky/ui";
import { useEffect, useState } from "react";
import { setControllers } from "./callables";
import type { ExternalPad, ExternalPads } from "./types";

const POLL_MS = 1000;
// Steam's flags for haptics, rumble and emulated rumble. Some controllers have none in some of their modes.
const RUMBLE_CAPABILITIES = (BigInt(1) << BigInt(13)) | (BigInt(1) << BigInt(14)) | (BigInt(1) << BigInt(21));
const BUILT_IN_IDS = ["28de:1205", "28de:12f0"];

interface SteamController {
  strName: string;
  nXInputIndex: number;
  unVendorID: number;
  unProductID: number;
  unCapabilities?: bigint;
  bBluetooth?: boolean;
}

interface ControllerStore {
  GetControllers(): SteamController[];
}

const findStore = (): ControllerStore | undefined =>
  findModuleChild((module: Record<string, any>) => {
    if (typeof module !== "object") {
      return undefined;
    }
    for (const key in module) {
      try {
        if (typeof module[key]?.GetControllers === "function" && typeof module[key]?.GetController === "function") {
          return module[key];
        }
      } catch {
        // Some Steam modules throw when an export is read.
      }
    }
    return undefined;
  });

const canRumble = ({ unCapabilities }: SteamController) =>
  unCapabilities === undefined || (BigInt(unCapabilities) & RUMBLE_CAPABILITIES) !== BigInt(0);

const hex = (id: number) => id.toString(16).padStart(4, "0");
const typeOf = (c: SteamController) => `${hex(c.unVendorID)}:${hex(c.unProductID)}`;

// Steam renumbers controllers when they reconnect or change order, so the id is built from the type instead.
function externalPads(controllers: SteamController[]): ExternalPad[] {
  const seen: Record<string, number> = {};
  return controllers
    .map((c) => ({ index: c.nXInputIndex, key: typeOf(c), name: c.strName }))
    .filter((pad) => !BUILT_IN_IDS.includes(pad.key))
    .map((pad) => {
      const count = (seen[pad.key] = (seen[pad.key] ?? 0) + 1);
      return count === 1 ? { ...pad, id: pad.key } : { ...pad, id: `${pad.key}#${count}`, name: `${pad.name} ${count}` };
    });
}

let store: ControllerStore | undefined;
let current: ExternalPads = { pads: [], silent: [] };
let sent: string | null = null;
let timer: number | undefined;
const listeners = new Set<(pads: ExternalPads) => void>();

async function refresh() {
  store ??= findStore();
  const connected = (store?.GetControllers() ?? []).filter((c) => c.nXInputIndex >= 0);
  const controllers = connected.filter(canRumble);
  const silent = connected.filter((c) => !canRumble(c) && !BUILT_IN_IDS.includes(typeOf(c))).map((c) => c.strName);
  const list = controllers.map((c) => ({ index: c.nXInputIndex, vendor: c.unVendorID, product: c.unProductID }));
  // Cable or Bluetooth decides which reports a controller gets.
  const state = JSON.stringify([list, silent, controllers.map((c) => c.bBluetooth)]);
  if (state === sent) {
    return;
  }
  await setControllers(list);
  sent = state;
  current = { pads: externalPads(controllers), silent };
  listeners.forEach((listener) => listener(current));
}

const poll = () => void refresh().catch((error) => console.error("[AnyVibration] controller list:", error));

export function watchControllers(): () => void {
  poll();
  timer = window.setInterval(poll, POLL_MS);
  return () => window.clearInterval(timer);
}

export function useExternalPads(): ExternalPads {
  const [shown, setShown] = useState(current);
  useEffect(() => {
    setShown(current);
    listeners.add(setShown);
    poll();
    return () => void listeners.delete(setShown);
  }, []);
  return shown;
}
