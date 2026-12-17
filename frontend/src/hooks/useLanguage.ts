import { useSyncExternalStore } from "react";
function subscribe(change: () => void) {
  window.addEventListener("vasha-language", change);
  return () => window.removeEventListener("vasha-language", change);
}
export function useLanguage() {
  return useSyncExternalStore(subscribe, () => document.documentElement.lang);
}
