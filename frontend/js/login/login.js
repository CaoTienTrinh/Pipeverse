import { setPasswordFocused } from "./eyes.js";
import { controlLabel } from "./icons.js";
import { initPond } from "./pond.js";
import { motion, authState, setAuthMode, subscribeAuth } from "./motion.js";
const get = (id) => document.getElementById(id);
const form = get("auth-form"),
  recovery = get("recovery"),
  status = get("status");
// 1. Hiển thị đúng chế độ và cập nhật nhãn, trường nhập, URL.
let recovering = false;
function renderView() {
  const registering = authState.mode === "register";
  document.documentElement.dataset.authMode = authState.mode;
  const route = new URL(location.href);
  route.searchParams.set("mode", authState.mode);
  history.replaceState(null, "", route);
  document.title = `${registering ? "Create account" : "Sign in"} · Pipeverse`;
  get("welcome-title").textContent = registering
    ? "Hello, friend."
    : "Welcome back.";
  get("welcome-description").textContent = registering
    ? "Your next chapter starts here."
    : "A familiar place. A fresh perspective.";
  get("switch-description").textContent = registering
    ? "Already part of Pipeverse?"
    : "New to Pipeverse?";
  controlLabel(
    get("switch-mode"),
    registering ? "Sign in instead" : "Create an account",
    "arrow-right",
    true,
  );
  get("form-title").textContent = recovering
    ? "Reset password"
    : registering
      ? "Create account"
      : "Sign in";
  get("form-intro").textContent = recovering
    ? "We’ll help you get back to your workspace."
    : registering
      ? "A few details and you’re ready to begin."
      : "Enter your details to continue.";
  get("name-field").hidden = !registering;
  get("full-name").disabled = !registering;
  get("full-name").required = registering;
  get("password").autocomplete = registering
    ? "new-password"
    : "current-password";
  get("password").minLength = registering ? 8 : 1;
  get("login-options").hidden = registering;
  get("register-legal").hidden = !registering;
  controlLabel(
    get("submit-auth"),
    registering ? "Create account" : "Sign in",
    registering ? "user-plus" : "arrow-right",
    true,
  );
  form.hidden = recovering;
  recovery.hidden = !recovering;
  get("social-auth").hidden = recovering;
  status.textContent = "";
  setPasswordFocused(
    !registering && !recovering && document.activeElement === get("password"),
  );
}
// 2. Chuyển chế độ, focus mật khẩu và mắt cá.
get("switch-mode").addEventListener("click", () => {
  if (authState.phase !== "idle") return;
  recovering = false;
  get("password").value = "";
  get("password").type = "password";
  controlLabel(get("reveal"), "Show", "eye");
  get("reveal").setAttribute("aria-label", "Show password");
  get("reveal").setAttribute("aria-pressed", "false");
  setAuthMode(authState.mode === "login" ? "register" : "login");
  renderView();
});
get("password").addEventListener("focus", () =>
  setPasswordFocused(authState.mode === "login"),
);
get("password").addEventListener("input", () =>
  setPasswordFocused(
    authState.mode === "login" && document.activeElement === get("password"),
  ),
);
get("password").addEventListener("blur", () => setPasswordFocused(false));
get("reveal").addEventListener("click", () => {
  const show = get("password").type === "password";
  get("password").type = show ? "text" : "password";
  controlLabel(get("reveal"), show ? "Hide" : "Show", show ? "eye-off" : "eye");
  get("reveal").setAttribute(
    "aria-label",
    show ? "Hide password" : "Show password",
  );
  get("reveal").setAttribute("aria-pressed", String(show));
});
get("forgot").addEventListener("click", () => {
  recovering = true;
  renderView();
  get("reset").value = get("email").value;
  get("reset").focus();
});
get("back").addEventListener("click", () => {
  recovering = false;
  renderView();
  get("email").focus();
});
// 3. Submit hiện là bản thử; nối backend tại các handler này.
form.addEventListener("submit", (event) => {
  event.preventDefault();
  status.textContent =
    authState.mode === "register"
      ? "Account creation is not connected in this preview."
      : "Sign-in is not connected in this preview.";
});
recovery.addEventListener("submit", (event) => {
  event.preventDefault();
  status.textContent =
    "Password reset emails are not connected in this preview.";
});
document.addEventListener("click", (event) => {
  const control = event.target.closest("[data-preview]");
  if (control)
    status.textContent = `${control.dataset.preview} is not connected in this preview.`;
});
// 4. Gắn icon, phản hồi nhấn và đồng bộ tiến độ chuyển.
renderView();
controlLabel(get("reveal"), "Show", "eye");
controlLabel(get("forgot"), "Forgot password?", "key");
controlLabel(get("back"), "Back to sign in", "arrow-left");
controlLabel(
  document.querySelector(".back-home"),
  "Back to home",
  "arrow-left",
);
controlLabel(
  recovery.querySelector("[type=submit]"),
  "Send reset link",
  "mail",
  true,
);
for (const button of document.querySelectorAll("[data-preview]")) {
  const name = button.dataset.preview;
  controlLabel(
    button,
    button.textContent.trim(),
    {
      Google: "google",
      GitHub: "github",
      Help: "help",
      "Terms of Service": "file",
      "Privacy Policy": "shield",
    }[name] || "info",
  );
}
// Nhấn chỉ làm icon co nhẹ; vị trí và vùng bấm của control luôn đứng yên.
document.addEventListener("click", (event) => {
  const control = event.target.closest("button,a");
  if (
    !control ||
    control.getAttribute("aria-disabled") === "true" ||
    !motion.active
  )
    return;
  control.querySelector(".icon")?.animate(
    [
      { transform: "scale(.82)", opacity: 0.6 },
      { transform: "scale(1)", opacity: 1 },
    ],
    { duration: 260, easing: "cubic-bezier(.16,1,.3,1)" },
  );
});
let previousMode = authState.mode;
subscribeAuth(() => {
  const busy = authState.phase !== "idle";
  get("switch-mode").setAttribute("aria-disabled", String(busy));
  get("switch-mode").setAttribute("aria-busy", String(busy));
  if (previousMode !== authState.mode) {
    previousMode = authState.mode;
    renderView();
  }
});
// 5. Nạp cảnh hồ và cá độc lập với biểu mẫu.
initPond();
import("./koi.js")
  .then(({ initKoi }) => initKoi())
  .catch(() => {
    document.documentElement.dataset.koi = "unavailable";
  });
