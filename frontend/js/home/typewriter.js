import { $ } from "./dom.js";
import { reduced } from "./state.js";

/** Gõ đoạn bid request minh hoạ khi người dùng cuộn đến khối mã. */
export function initTypewriter() {
  const code = `"id": "7f3a9c1e00b24d6e8a51c0ffee42d0e1",
"at": 2,
"tmax": 120,
"imp": [{
  "id": "1",
  "pmp": {
    "private_auction": 1,
    "deals": [{
      "id": "nl.pond.0428",
      "bidfloor": 4.8,
      "at": 1,
      "ext": { "priority": 1 }`;
  const output = $("#typed");
  if (reduced) {
    output.textContent = code;
    return;
  }
  let index = 0,
    timer = 0,
    visible = false;
  function schedule(delay) {
    clearTimeout(timer);
    if (visible && !document.hidden) timer = setTimeout(type, delay);
  }
  function type() {
    if (!visible || document.hidden) return;
    if (index >= code.length) {
      index = 0;
      schedule(3200);
      return;
    }
    output.textContent = code.slice(0, ++index);
    schedule(code[index - 1] === "\n" ? 120 : 22);
  }
  const observer = new IntersectionObserver(
    (entries) => {
      visible = entries[0].isIntersecting;
      if (visible) schedule(0);
      else clearTimeout(timer);
    },
    { threshold: 0.3 },
  );
  observer.observe($(".code-block"));
  document.addEventListener("visibilitychange", () => {
    clearTimeout(timer);
    if (!document.hidden) schedule(0);
  });
}
