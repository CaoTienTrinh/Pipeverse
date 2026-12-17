import { createElement, useLayoutEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { accounts, type Account } from "../services/accounts";
import { Session, useSession } from "../contexts/Session";
import { Icon, initials } from "../components/Common";
import Dashboard, { Map3D } from "./Dashboard";
import Profile from "./Profile";
import Accounts from "./Accounts";
import { enterView } from "../graphics/analysis";
import "../graphics/logistics-scene";
import "../styles/workspace.css";
import "../styles/workspace-theme.css";
import "../styles/analysis.css";
import "../styles/preferences.css";
import "../styles/insights.css";
import "../styles/spatial.css";

function Welcome() {
  const { user } = useSession();
  const admin = user.role === "ADMIN";
  const cards = [
    admin
      ? [
          "accounts",
          "shield-check",
          "Quản lý tài khoản",
          "Cấp tài khoản, cập nhật và quản lý truy cập.",
        ]
      : [
          "profile",
          "circle-user-round",
          "Hồ sơ cá nhân",
          "Xem thông tin nhân viên, công việc và liên hệ của bạn.",
        ],
    [
      "analysis",
      "analysis",
      "Phân tích hoạt động",
      admin
        ? "Tổng quan, thời gian, khu vực và giao nhận."
        : "Xem tổng quan tác vụ, khối lượng theo khu vực và thời gian xử lý.",
    ],
    [
      "map",
      "map",
      "Khám phá không gian 3D",
      "Phân bố tác vụ theo khu vực và thời gian.",
    ],
  ];
  return (
    <>
      <section className="va-welcome">
        <div>
          <h1>
            Chào mừng trở lại,
            <br />
            <span data-no-translation>
              {user.name.trim() || user.username}!
            </span>
          </h1>
          <p className="va-intro">
            {admin
              ? "Không gian làm việc của bạn trên VASHA Express. Kết nối dữ liệu, khám phá hoạt động logistics và quản lý quyền truy cập từ một nơi."
              : "Không gian làm việc của bạn trên VASHA Express. Kết nối dữ liệu, khám phá hoạt động logistics và khai thác thông tin từ một nơi."}
          </p>
          <div className="va-actions">
            <button
              className="va-button va-primary"
              data-nav={admin ? "accounts" : "analysis"}
            >
              {admin ? "Quản lý tài khoản" : "Khám phá phân tích"}{" "}
              <Icon name="arrow-up-right" />
            </button>
            {admin && (
              <button className="va-link" data-nav="profile">
                Xem hồ sơ của tôi <Icon name="arrow-up-right" />
              </button>
            )}
          </div>
        </div>
        <figure style={{ margin: 0 }}>
          {createElement(
            "logistics-scene",
            { class: "va-scene" },
            <img
              src="/assets/logistics-poster.webp"
              width="1536"
              height="808"
              alt="Kiện hàng qua ba bước xử lý đến kho, cửa hàng và nhà ở. Cột màu cho biết số kiện chờ xe đến lấy."
            />,
            <video hidden muted loop playsInline aria-hidden="true" />,
          )}
        </figure>
      </section>
      <section className="va-start">
        <div className="va-start-head">
          <h2>{admin ? "Bạn muốn bắt đầu từ đâu?" : "Các chức năng"}</h2>
          <p />
        </div>
        <div className="va-modules">
          {cards.map(([view, icon, title, description]) => (
            <button key={view} className="va-module" data-nav={view}>
              <Icon name={icon} />
              <span>
                <strong>{title}</strong>
                <small>{description}</small>
              </span>
              <Icon name="arrow-up-right" />
            </button>
          ))}
        </div>
      </section>
    </>
  );
}
export default function Workspace({ user: initial }: { user: Account }) {
  const [user, update] = useState(initial);
  const admin = user.role === "ADMIN";
  const [params] = useSearchParams(),
    navigate = useNavigate();
  const requested = params.get("view") || "home";
  const management = admin && ["accounts", "roles"].includes(requested);
  const view =
    management || ["analysis", "profile", "map"].includes(requested)
      ? requested
      : "home";
  const main = useRef<HTMLElement>(null);
  const previous = useRef(view);
  useLayoutEffect(() => {
    if (!admin) void import("../styles/user.css");
  }, [admin]);
  useLayoutEffect(() => {
    if (previous.current !== view) {
      enterView(main.current);
      previous.current = view;
    }
    window.scrollTo(0, 0);
  }, [view, params.get("section")]);
  function go(next: string) {
    if (next === "logout") {
      accounts.signOut();
      location.replace("/login.html");
      return;
    }
    const query = new URLSearchParams(location.search);
    for (const key of ["section", "hour", "day", "end"]) query.delete(key);
    query.set("view", next);
    navigate(next === "home" ? location.pathname : "?" + query);
  }
  const current = (key: string) => (view === key ? "page" : undefined);
  return (
    <Session.Provider value={{ user, update }}>
      <title>{admin ? "VASHA Express — Admin" : "VASHA Express — User"}</title>
      <link rel="stylesheet" href="/vendor/maplibre/maplibre-gl.css" />
      <div
        id="vasha-admin"
        aria-label={
          admin ? "Quản trị VASHA Express" : "Không gian làm việc VASHA Express"
        }
        onClick={(e) => {
          const next = (e.target as Element).closest<HTMLElement>("[data-nav]")
            ?.dataset.nav;
          if (next) go(next);
        }}
      >
        <div className="va-page-scroll">
          <header className="va-header">
            <div className="va-header-inner">
              <button
                className="va-brand"
                data-nav="home"
                aria-label="VASHA Express — Trang chủ"
              >
                <img
                  src="/vasha-home/assets/homepage/logo.png"
                  width="31"
                  height="37"
                  alt="Logo VASHA Express"
                />
                <span className="va-brand-text">
                  VASHA Express
                  <small>Nhìn toàn cảnh. Hiểu từng chuyển động</small>
                </span>
              </button>
              <nav className="va-nav" aria-label="Chức năng chính">
                {[
                  ["home", "Tổng quan"],
                  ["analysis", "Phân tích"],
                  ["map", "Bản đồ 3D"],
                ].map(([key, label]) => (
                  <button key={key} data-nav={key} aria-current={current(key)}>
                    <Icon name={key} />
                    {label}
                  </button>
                ))}
              </nav>
              <div className="va-session">
                {admin && (
                  <button
                    className="va-button"
                    data-nav="accounts"
                    aria-current={management ? "page" : undefined}
                  >
                    <Icon name="shield-check" />
                    Quản trị
                  </button>
                )}
                <button
                  className="va-account"
                  data-nav="profile"
                  aria-current={current("profile")}
                  aria-label="Hồ sơ cá nhân"
                >
                  <span className="va-avatar">{initials(user.name)}</span>
                  <span>
                    <strong id="va-header-name">{user.name}</strong>
                    <small>
                      {admin ? "Quản trị viên · ADMIN" : "Người dùng · USER"}
                    </small>
                  </span>
                </button>
                <button className="va-button va-logout" data-nav="logout">
                  <Icon name="logout" />
                  Đăng xuất
                </button>
              </div>
            </div>
          </header>
          <div className="va-subnav" id="va-admin-nav" hidden={!management}>
            {admin && (
              <>
                <button data-nav="accounts" aria-current={current("accounts")}>
                  Tài khoản
                </button>
                <button data-nav="roles" aria-current={current("roles")}>
                  Vai trò & phân quyền
                </button>
              </>
            )}
          </div>
          <main id="va-main" ref={main} data-view={view}>
            {view === "home" && <Welcome />}
            {view === "analysis" && <Dashboard />}
            {view === "map" && <Map3D />}
            <Profile active={view === "profile"} />
            {management && <Accounts key={view} roles={view === "roles"} />}
          </main>
          <footer className="va-footer vasha-footer">
            <div className="vasha-footer-row">
              <small>
                © 2026 VASHA Express ·{" "}
                <a
                  href="https://www.openstreetmap.org/copyright"
                  target="_blank"
                  rel="noopener"
                  style={{ color: "inherit" }}
                >
                  © OpenStreetMap
                </a>
              </small>
              <nav aria-label="Điều khoản và quyền riêng tư">
                <a href="/quyen-rieng-tu.html">Chính sách riêng tư</a>
                <a href="/dieu-khoan.html">Điều khoản sử dụng</a>
                <a href="/luu-tru.html">Lưu trữ trình duyệt</a>
              </nav>
            </div>
          </footer>
        </div>
      </div>
    </Session.Provider>
  );
}
