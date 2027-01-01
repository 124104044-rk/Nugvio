import { useSyncExternalStore } from "react";
import { amountsHidden, AMOUNTS_EVENT } from "@/lib/currency";

const subscribe = (redraw) => {
  window.addEventListener(AMOUNTS_EVENT, redraw);
  return () => window.removeEventListener(AMOUNTS_EVENT, redraw);
};
/** true while "Hide amounts" is on; the component redraws whenever it changes. */
export const useAmountsHidden = () => useSyncExternalStore(subscribe, amountsHidden);
