import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { flushSync } from "react-dom";
import { accounts, type Account } from "../services/accounts";
import { attachRider } from "../graphics/loginRider";
import "../styles/login.css";
type Screen = "login" | "forgot" | "change";
function openWorkspace(user: Account) {
  location.assign(
    user.role === "ADMIN" ? "/vasha-admin.html" : "/vasha-user.html",
  );
}
export default function Login() {
  const session = accounts.current();
  const params = new URLSearchParams(location.search);
  const [screen, setScreen] = useState<Screen>(
    session && (session.change || params.get("change") === "1")
      ? "change"
      : params.get("view") === "forgot"
        ? "forgot"
        : "login",
  );
  const first = !!session?.change;
  const [visible, setVisible] = useState(false),
    [busy, setBusy] = useState(false),
    [consent, setConsent] = useState(false);
  const [error, setError] = useState("");
  const [dark, setDark] = useState(
    () =>
      (localStorage.getItem("vasha-theme") ??
        localStorage.getItem("vasha-login-theme")) === "dark",
  );
  const rider = useRef<ReturnType<typeof attachRider> | null>(null);
  useLayoutEffect(() => {
    const api = attachRider();
    rider.current = api;
    return () => api.dispose();
  }, []);
  useLayoutEffect(() => {
    const theme = dark ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("vasha-theme", theme);
    document
      .querySelector("meta[name=theme-color]")
      ?.setAttribute(
        "content",
        getComputedStyle(document.body).getPropertyValue("--paper").trim(),
      );
    rider.current?.positionHeadlight();
  }, [dark]);
  useEffect(() => {
    const reset = () => setConsent(false);
    window.addEventListener("pageshow", reset);
    return () => window.removeEventListener("pageshow", reset);
  }, []);
  function show(next: Screen) {
    rider.current?.move(next, () =>
      flushSync(() => {
        setError("");
        setScreen(next);
      }),
    );
    document
      .querySelector<HTMLElement>(
        next === "forgot"
          ? "#back-to-login"
          : next === "login"
            ? "#username"
            : "#change-form label:not([hidden]) input",
      )
      ?.focus();
  }
  function cancel() {
    if (session && !first) return openWorkspace(session);
    accounts.signOut();
    setConsent(false);
    document.querySelector<HTMLFormElement>("#change-form")?.reset();
    show("login");
  }
  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!consent || busy) return;
    const data = new FormData(event.currentTarget);
    const username = String(data.get("username")).trim().toLowerCase(),
      password = String(data.get("password"));
    setBusy(true);
    try {
      const user = accounts
        .list()
        .find((u) => u.active && u.username.toLowerCase() === username);
      if (!user || !(await accounts.matches(user, password)))
        return setError(
          "Tên đăng nhập hoặc mật khẩu chưa đúng, hoặc tài khoản đã bị khóa.",
        );
      accounts.signIn(user);
      if (user.change) show("change");
      else openWorkspace(user);
    } finally {
      setBusy(false);
    }
  }
  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const users = accounts.list(),
      user = users.find((u) => u.id === accounts.current()?.id);
    if (!user) return location.replace("/login.html");
    const data = new FormData(event.currentTarget),
      password = String(data.get("new_password"));
    if (password !== data.get("confirm_password"))
      return setError("Hai mật khẩu mới chưa khớp.");
    setBusy(true);
    try {
      if (
        !user.change &&
        !(await accounts.matches(user, String(data.get("current_password"))))
      )
        return setError("Mật khẩu hiện tại chưa đúng.");
      if (await accounts.matches(user, password))
        return setError(
          "Hãy chọn mật khẩu khác mật khẩu đã dùng để đăng nhập.",
        );
      await accounts.updatePassword(user, password, false);
      accounts.save(users);
      accounts.signIn(user);
      openWorkspace(user);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <title>Đăng nhập · VASHA Express</title>
      <main
        data-screen={screen}
        className="login-panel"
        aria-labelledby="login-title"
      >
        <button
          className="theme-switch"
          id="theme-switch"
          type="button"
          onClick={() => setDark(!dark)}
          aria-pressed={dark}
          aria-label="Chuyển chế độ sáng hoặc tối"
        >
          <svg
            className="moon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            aria-hidden="true"
          >
            <path d="M20.8 14.2a8.8 8.8 0 0 1-11-11 8.9 8.9 0 1 0 11 11Z" />
          </svg>
          <svg
            className="sun"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4" />
          </svg>
          <span aria-hidden="true">{dark ? "Sáng" : "Tối"}</span>
        </button>
        <div className="illustration">
          <div className="wheel-dust" aria-hidden="true"></div>
          <div className="mascot">
            <img
              className="login-rider"
              src="/vasha-home/assets/homepage/courier-ride.webp"
              width="416"
              height="512"
              alt="Nhân vật VASHA lái xe giao hàng"
              fetchPriority="high"
            />
            <canvas
              className="hero-ride"
              data-rider-only
              aria-hidden="true"
            ></canvas>
          </div>
        </div>
        <div className="headlight" id="headlight" aria-hidden="true">
          <div className="beam-edge">
            <div className="beam"></div>
          </div>
          <div className="lamp-glow"></div>
        </div>
        <div className="login-content">
          <div className="heading">
            <img
              className="brand-mark"
              src="/assets/vasha-logo.svg"
              width="56"
              height="66"
              alt=""
            />
            <h1 id="login-title">
              {screen === "login" ? (
                <>
                  <small>Chào mừng đến</small>VASHA Express
                </>
              ) : (
                <>
                  <small>VASHA Express</small>
                  {screen === "forgot" ? "Quên mật khẩu" : "Đổi mật khẩu"}
                </>
              )}
            </h1>
          </div>

          <form
            id="login-form"
            hidden={screen !== "login"}
            onSubmit={login}
            onInput={() => setError("")}
          >
            <div className="credentials">
              <div className="field">
                <label htmlFor="username">Tên đăng nhập</label>
                <input
                  id="username"
                  name="username"
                  autoComplete="username"
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="password">Mật khẩu</label>
                <div className="password-field">
                  <input
                    id="password"
                    name="password"
                    type={visible ? "text" : "password"}
                    autoComplete="current-password"
                    required
                  />
                  <button
                    id="password-toggle"
                    type="button"
                    onClick={() => setVisible(!visible)}
                    aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                    aria-controls="password"
                    aria-pressed={visible}
                  >
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.65"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6S2 12 2 12Z" />
                      <circle cx="12" cy="12" r="2.65" />
                    </svg>
                  </button>
                </div>
              </div>
            </div>
            <div className="consent">
              <input
                id="login-consent"
                checked={consent}
                disabled={busy}
                onChange={(e) => setConsent(e.target.checked)}
                type="checkbox"
                required
                autoComplete="off"
                aria-labelledby="consent-text"
              />
              <span id="consent-text">
                <label htmlFor="login-consent">Tôi đồng ý với</label>{" "}
                <a href="/dieu-khoan.html" target="_blank" rel="noopener">
                  Điều khoản sử dụng
                </a>{" "}
                và{" "}
                <a href="/quyen-rieng-tu.html" target="_blank" rel="noopener">
                  Chính sách riêng tư
                </a>
                .
              </span>
            </div>
            <div className="login-actions">
              <button
                className="submit"
                type="submit"
                disabled={!consent || busy}
              >
                Đăng nhập
              </button>
              <button
                className="account-help"
                onClick={() => show("forgot")}
                id="account-help"
                type="button"
              >
                Quên mật khẩu?
              </button>
            </div>
            <p className="status" id="login-status" role="alert">
              {error}
            </p>
          </form>
          <section
            id="recovery-screen"
            className="account-screen"
            hidden={screen !== "forgot"}
          >
            <p>
              Liên hệ quản trị viên để được cấp mật khẩu tạm thời. Dùng mật khẩu
              đó để đăng nhập rồi đặt mật khẩu mới.
            </p>
            <button
              onClick={() => show("login")}
              id="back-to-login"
              className="account-help"
              type="button"
            >
              Về đăng nhập
            </button>
          </section>
          <form
            id="change-form"
            onSubmit={change}
            className="account-screen"
            hidden={screen !== "change"}
          >
            <p id="change-note">
              {first
                ? "Đặt mật khẩu riêng để hoàn tất lần đăng nhập đầu tiên. Dùng ít nhất 8 ký tự."
                : "Dùng ít nhất 8 ký tự và chọn mật khẩu khác với mật khẩu hiện tại."}
            </p>
            <label hidden={first}>
              Mật khẩu hiện tại
              <input
                required={!first}
                name="current_password"
                type="password"
                autoComplete="current-password"
              />
            </label>
            <label>
              Mật khẩu mới
              <input
                name="new_password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
              />
            </label>
            <label>
              Nhập lại mật khẩu mới
              <input
                name="confirm_password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
              />
            </label>
            <p className="status" id="change-status" role="alert">
              {error}
            </p>
            <div className="login-actions">
              <button className="submit" type="submit" disabled={busy}>
                Lưu mật khẩu
              </button>
              <button
                className="account-help"
                onClick={cancel}
                id="cancel-change"
                type="button"
              >
                Quay lại
              </button>
            </div>
          </form>
        </div>
      </main>
    </>
  );
}
