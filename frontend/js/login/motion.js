// 1. Sở thích chuyển động và trạng thái ban đầu từ URL.
const preference = matchMedia("(prefers-reduced-motion: reduce)");
const listeners = new Set();

// Đường dẫn từ CTA quyết định biểu mẫu mở đầu, không chạy hiệu ứng chuyển khi mới tải.
const initialMode =
  new URLSearchParams(location.search).get("mode") === "register"
    ? "register"
    : "login";
document.documentElement.dataset.authMode = initialMode;
document.documentElement.style.setProperty(
  "--auth-slide",
  initialMode === "register" ? 1 : 0,
);

// Chỉ chuyển giao diện; nền hồ và cá không tham gia cú trượt.
export const authState = {
  mode: initialMode,
  target: initialMode,
  from: initialMode,
  phase: "idle",
  progress: 0,
  slide: initialMode === "register" ? 1 : 0,
};
const authListeners = new Set();
export const subscribeAuth = (listener) => authListeners.add(listener);
let authFrame = 0,
  authPrevious = 0;
const ease = (t) => t * t * (3 - 2 * t);
function publishAuth() {
  const root = document.documentElement;
  root.dataset.authPhase = authState.phase;
  root.style.setProperty("--auth-slide", authState.slide);
  const t = authState.progress;
  const opacity =
    authState.phase === "idle"
      ? 1
      : t < 0.35
        ? 1 - ease(t / 0.35)
        : t > 0.65
          ? ease((t - 0.65) / 0.35)
          : 0;
  root.style.setProperty("--auth-content-opacity", opacity);
  for (const listener of authListeners) listener();
}
function finishAuth() {
  authState.mode = authState.target;
  authState.phase = "idle";
  authState.progress = 0;
  authState.slide = authState.mode === "register" ? 1 : 0;
  publishAuth();
}
// 2. Đồng hồ chuyển panel; nội dung thay đổi khi đã mờ.
function authTick(now) {
  authFrame = 0;
  if (motion.reduced) {
    finishAuth();
    return;
  }
  if (!motion.active) {
    authPrevious = 0;
    return;
  }
  const dt = authPrevious ? Math.max((now - authPrevious) / 1000, 0) : 0;
  authPrevious = now;
  authState.progress = Math.min(1, authState.progress + dt / 0.95);
  const from = authState.from === "register" ? 1 : 0;
  const to = authState.target === "register" ? 1 : 0;
  authState.slide = from + (to - from) * ease(authState.progress);
  // Đổi chữ và trường nhập tại giữa cú trượt, khi nội dung đã mờ hết.
  if (authState.progress >= 0.5) authState.mode = authState.target;
  if (authState.progress >= 1) {
    finishAuth();
    return;
  }
  publishAuth();
  authFrame = requestAnimationFrame(authTick);
}
export function setAuthMode(mode) {
  if (authState.phase !== "idle" || mode === authState.mode) return false;
  authState.from = authState.mode;
  authState.target = mode;
  if (motion.reduced || motion.paused) finishAuth();
  else {
    authState.phase = "switching";
    authState.progress = 0;
    authPrevious = 0;
    publishAuth();
    authFrame = requestAnimationFrame(authTick);
  }
  notify();
  return true;
}
let paused = false;

function notify() {
  for (const listener of listeners) listener();
}

// 3. Quyền chạy animation theo trạng thái tab và Reduce Motion.
export const motion = {
  get reduced() {
    return preference.matches;
  },
  get paused() {
    return paused;
  },
  get active() {
    return !paused && !preference.matches && !document.hidden;
  },
  subscribe(listener) {
    listeners.add(listener);
  },
  toggle() {
    paused = !paused;
    notify();
  },
};

motion.subscribe(() => {
  if (authFrame) cancelAnimationFrame(authFrame);
  authFrame = 0;
  authPrevious = 0;
  if (authState.phase !== "idle" && (motion.active || motion.reduced))
    authFrame = requestAnimationFrame(authTick);
});
preference.addEventListener("change", notify);
document.addEventListener("visibilitychange", notify);

// 4. Con trỏ dùng cho mặt hồ.
export const pointer = { u: 0.5, v: 0.5, tx: 0, ty: 0, inside: false };
window.addEventListener(
  "pointermove",
  ({ clientX, clientY, pointerType }) => {
    if (pointerType === "touch") return;
    pointer.u = clientX / innerWidth;
    pointer.v = 1 - clientY / innerHeight;
    pointer.tx = pointer.u * 2 - 1;
    pointer.ty = pointer.v * 2 - 1;
    pointer.inside = true;
  },
  { passive: true },
);
document.documentElement.addEventListener("pointerleave", () => {
  pointer.inside = false;
  pointer.tx = pointer.ty = 0;
});

// 5. Lịch render dùng chung, có giới hạn FPS và dừng khi tab ẩn.
export function sceneFrames(draw, { fps = 60 } = {}) {
  let last = 0;
  let painted = 0;
  let frame = 0;
  function tick(now) {
    frame = 0;
    if (document.hidden) return;
    if (motion.active && painted && now - painted < 1000 / fps - 1) {
      request();
      return;
    }
    painted = now;
    const dt = motion.active && last ? Math.min((now - last) / 1000, 0.05) : 0;
    last = motion.active ? now : 0;
    draw(dt);
    if (motion.active) request();
  }
  function request() {
    if (!frame && !document.hidden) frame = requestAnimationFrame(tick);
  }
  motion.subscribe(() => {
    if (frame) cancelAnimationFrame(frame);
    frame = last = painted = 0;
    request();
  });
  request();
  return request;
}
