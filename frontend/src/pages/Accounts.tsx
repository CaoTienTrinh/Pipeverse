import { useState, type FormEvent, type ReactNode } from "react";
import { accounts, type Account } from "../services/accounts";
import { useSession } from "../contexts/Session";
import { Icon, initials, heading } from "../components/Common";
const roleDescriptions: Record<string, string> = {
  ADMIN: "Quản lý tài khoản, vai trò và phân quyền hệ thống.",
  USER: "Tài khoản người dùng được quản trị viên cấp.",
};
const icon = (name: string) => <Icon name={name} />;
function badge(u: Account) {
  return (
    <span className={"va-badge " + (u.active ? "" : "va-inactive")}>
      {u.active ? "Đang hoạt động" : "Đã vô hiệu hóa"}
    </span>
  );
}
export default function Accounts({ roles }: { roles: boolean }) {
  const { user, update } = useSession();
  const [users, setUsers] = useState(accounts.list);
  const [selected, select] = useState<Account>();
  const [screen, setScreen] = useState("list"),
    [message, notice] = useState(""),
    [busy, setBusy] = useState(false);
  const [role, setRole] = useState(""),
    [status, setStatus] = useState(""),
    [q, setQ] = useState("");
  function detail(u: Account, msg = "") {
    select(u);
    setScreen("detail");
    notice(msg);
  }
  function persist(u: Account, msg: string) {
    const latest = accounts.list();
    const next = latest.some((item) => item.id === u.id)
      ? latest.map((item) => (item.id === u.id ? u : item))
      : [u, ...latest];
    accounts.save(next);
    setUsers(next);
    if (u.id === user.id) update(u);
    detail(u, msg);
  }
  function act(action: string) {
    notice("");
    switch (action) {
      case "reset":
        setQ("");
        setRole("");
        setStatus("");
        return;
      case "cancel":
        if (selected) return detail(selected);
      case "back":
        select(undefined);
        setScreen("list");
        return;
      case "confirmDeactivate":
        if (selected && selected.role === "USER" && selected.id !== user.id)
          persist({ ...selected, active: false }, "Đã vô hiệu hóa tài khoản.");
        return;
      default:
        setScreen(action);
    }
  }
  function button(text: ReactNode, action: string, cls = "") {
    return (
      <button
        type={action === "saveRoles" ? "submit" : "button"}
        className={"va-button " + cls}
        data-action={action}
        onClick={action === "saveRoles" ? undefined : () => act(action)}
      >
        {action === "edit" && icon("pencil")}
        {text}
      </button>
    );
  }
  const back = (
    <div className="va-back">
      {button(<>{icon("arrow-left")} Danh sách tài khoản</>, "back")}
    </div>
  );
  function saveRoles(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    for (const role of Object.keys(roleDescriptions))
      roleDescriptions[role] = String(data.get(role));
    notice(
      "Đã lưu mô tả vai trò trong phiên xem thử. Ma trận quyền giữ theo tài liệu.",
    );
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || accounts.current()?.role !== "ADMIN") return;
    const data = new FormData(e.currentTarget);
    const value = (key: string) => String(data.get(key) ?? "").trim();
    setBusy(true);
    try {
      if (
        screen === "resetPassword" &&
        selected?.role === "USER" &&
        selected.active
      ) {
        const u = { ...selected };
        await accounts.updatePassword(u, String(data.get("password")), true);
        return persist(u, "Đã cấp mật khẩu tạm thời.");
      }
      const username = value("username"),
        name = value("name"),
        email = value("email");
      if (selected?.id === "u1" && username !== "admin")
        return notice("Tên đăng nhập quản trị là admin.");
      if (!username || !name)
        return notice("Họ tên và tên đăng nhập không được để trống.");
      if (
        accounts
          .list()
          .some(
            (u) =>
              u.id !== selected?.id &&
              u.username.toLowerCase() === username.toLowerCase(),
          )
      )
        return notice("Tên đăng nhập đã tồn tại. Vui lòng chọn tên khác.");
      if (selected)
        return persist(
          { ...selected, username, name, email },
          "Đã cập nhật tài khoản.",
        );
      persist(
        {
          username,
          name,
          email,
          id: crypto.randomUUID(),
          role: "USER",
          active: true,
          change: true,
          passwordHash: await accounts.hashPassword(
            String(data.get("password")),
          ),
          created: new Date().toLocaleDateString("vi-VN"),
          last: "Chưa đăng nhập",
          by: user.name,
        },
        "Đã cấp tài khoản người dùng.",
      );
    } finally {
      setBusy(false);
    }
  }
  if (roles)
    return (
      <>
        {heading(
          "Vai trò & phân quyền",
          "Hai vai trò theo phạm vi đã thống nhất: ADMIN và USER.",
        )}
        <section className="va-role-block">
          <form id="va-role-form" onSubmit={saveRoles} className="va-form">
            <div className="va-fields">
              {Object.keys(roleDescriptions).map((r) => (
                <label key={r}>
                  {r}
                  <textarea
                    name={r}
                    rows={2}
                    required
                    defaultValue={roleDescriptions[r]}
                  />
                </label>
              ))}
            </div>
            <div>{button("Lưu mô tả vai trò", "saveRoles", "va-primary")}</div>
          </form>
        </section>
        <h2>Ma trận quyền truy cập</h2>
        <p className="va-notice">
          Quyền quản trị chỉ được cấp cho ADMIN theo tài liệu. Bố cục này là đề
          xuất để duyệt.
        </p>
        <div className="va-content va-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Chức năng</th>
                <th>ADMIN</th>
                <th>USER</th>
              </tr>
            </thead>
            <tbody>
              {[
                "Đăng nhập / Đăng xuất",
                "Xem thông tin cá nhân",
                "Đổi mật khẩu",
                "Tạo tài khoản",
                "Xem danh sách và chi tiết tài khoản",
                "Cập nhật tài khoản người khác",
                "Vô hiệu hóa tài khoản",
                "Quản lý vai trò và phân quyền",
              ].map((t, i) => (
                <tr key={t}>
                  <td>{t}</td>
                  <td>
                    <span className="va-badge">Được phép</span>
                  </td>
                  <td>
                    {i < 3 ? (
                      <span className="va-badge">Được phép</span>
                    ) : (
                      <span className="va-small">Không được phép</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="va-footnote">
          {icon("shield-check")}Gán vai trò cho từng người tại Cập nhật tài
          khoản. Quyền chi tiết ngoài ma trận này sẽ được xác định khi tích hợp
          Backend.
        </p>
        <div id="va-status" className="va-status" role="status">
          {message}
        </div>
      </>
    );
  if (screen === "edit" || screen === "create") {
    const edit = !!selected,
      u = selected ?? { id: "", name: "", username: "", email: "" };
    return (
      <>
        {back}
        {heading(
          edit ? "Cập nhật tài khoản" : "Tạo tài khoản",
          edit
            ? "Điều chỉnh thông tin và vai trò truy cập."
            : "Tạo thông tin truy cập để cấp cho người dùng.",
        )}
        <form
          id="va-account-form"
          onSubmit={save}
          className="va-form"
          data-edit={edit}
        >
          <div className="va-fields">
            <label>
              Họ và tên
              <input
                name="name"
                required
                maxLength={255}
                defaultValue={u.name}
                autoComplete="off"
              />
            </label>
            <label>
              Tên đăng nhập
              <input
                name="username"
                required
                maxLength={100}
                defaultValue={u.username}
                autoComplete="off"
              />
            </label>
            <label>
              Email <span className="va-small">Không bắt buộc</span>
              <input
                name="email"
                type="email"
                maxLength={255}
                defaultValue={u.email}
              />
            </label>
            <label>
              Vai trò
              <input
                readOnly
                defaultValue={u.id === "u1" ? "Quản trị viên" : "Người dùng"}
              />
            </label>
            {!edit && (
              <label className="va-wide">
                Mật khẩu tạm thời
                <input
                  name="password"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                />
                <span className="va-small">
                  Người dùng bắt buộc đổi mật khẩu này khi đăng nhập lần đầu.
                </span>
              </label>
            )}
          </div>
          <p id="va-form-error" className="va-error" role="alert">
            {message}
          </p>
          <div className="va-actions">
            <button
              className="va-button va-primary"
              type="submit"
              disabled={busy}
              data-action="submitForm"
            >
              {edit ? "Lưu thay đổi" : "Tạo tài khoản"}
            </button>
            {button("Hủy", "cancel")}
          </div>
        </form>
      </>
    );
  }
  if (selected) {
    const u = selected;
    if (screen === "resetPassword")
      return (
        <>
          {back}
          {heading("Cấp lại mật khẩu", "Đặt mật khẩu tạm thời cho " + u.name)}
          <form onSubmit={save} id="va-reset-password" className="va-form">
            <div className="va-fields">
              <label>
                Mật khẩu tạm thời
                <input
                  name="password"
                  type="password"
                  minLength={8}
                  required
                  autoComplete="new-password"
                />
              </label>
            </div>
            <p className="va-small">
              Người dùng phải đổi mật khẩu khi đăng nhập lại.
            </p>
            <div className="va-actions">
              <button
                type="submit"
                disabled={busy}
                className="va-button va-primary"
              >
                Cấp mật khẩu
              </button>
              {button("Hủy", "cancel")}
            </div>
          </form>
        </>
      );
    if (screen === "deactivate")
      return (
        <>
          {back}
          <div className="va-confirm">
            <h1>Vô hiệu hóa tài khoản?</h1>
            <p>
              <strong>{u.name}</strong> sẽ không thể đăng nhập. Thông tin tài
              khoản vẫn được giữ trong hệ thống.
            </p>
            <div className="va-actions">
              {button("Xác nhận vô hiệu hóa", "confirmDeactivate", "va-danger")}
              {button("Giữ tài khoản", "cancel")}
            </div>
          </div>
        </>
      );
    return (
      <>
        {back}
        {heading(
          u.name,
          "Thông tin và quyền truy cập của tài khoản.",
          u.id === "u1" ? (
            <span className="va-badge">Tài khoản của bạn</span>
          ) : null,
        )}
        <div className="va-name">
          <span className="va-avatar">{initials(u.name)}</span>
          <span className="va-role">{u.role}</span>
          {badge(u)}
        </div>
        <dl className="va-detail">
          {[
            ["Tên đăng nhập", u.username],
            ["Email", u.email || "Chưa cung cấp"],
            ["Ngày tạo", u.created],
            ["Người tạo", u.by],
            ["Đăng nhập gần nhất", u.last],
          ].map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <hr className="va-rule" />
        <div className="va-actions">
          {button(" Cập nhật thông tin", "edit")}
          {u.active && u.role === "USER"
            ? button("Cấp lại mật khẩu", "resetPassword")
            : ""}
          {u.active && u.id !== "u1" && u.id !== user.id
            ? button("Vô hiệu hóa tài khoản", "deactivate", "va-danger")
            : ""}
        </div>
        {!u.active ? (
          <p className="va-notice">
            Tài khoản đã bị vô hiệu hóa. Bản ghi vẫn được giữ lại.
          </p>
        ) : null}
        {u.id === "u1" ? (
          <p className="va-notice">
            Tài khoản quản trị khởi tạo luôn được bảo vệ.
          </p>
        ) : null}
        <div id="va-status" className="va-status" role="status">
          {message}
        </div>
      </>
    );
  }
  const list = users.filter(
    (u) =>
      [u.name, u.username, u.email]
        .join(" ")
        .toLocaleLowerCase("vi")
        .includes(q.toLocaleLowerCase("vi")) &&
      (!role || u.role === role) &&
      (!status || String(u.active) === status),
  );
  return (
    <>
      {heading(
        "Quản lý tài khoản",
        "Cấp quyền truy cập đúng người, đúng vai trò.",
        button(<>{icon("plus")} Tạo tài khoản</>, "create", "va-primary"),
      )}
      <div className="va-stats">
        <div className="va-stat">
          <strong>{users.length}</strong>Tài khoản
        </div>
        <div className="va-stat">
          <strong>{users.filter((u) => u.active).length}</strong>Đang hoạt động
        </div>
        <div className="va-stat">
          <strong>{users.filter((u) => !u.active).length}</strong>Đã vô hiệu hóa
        </div>
      </div>
      <section className="va-content" aria-label="Danh sách tài khoản">
        <div className="va-toolbar">
          <label className="va-search">
            <span className="va-small">Tìm tài khoản</span>
            <input
              id="va-search"
              onChange={(e) => setQ(e.target.value)}
              placeholder="Họ tên, tên đăng nhập, email…"
              value={q}
              type="search"
            />
          </label>
          <label className="va-filter">
            <span className="va-small">Vai trò</span>
            <select
              id="va-role"
              value={role}
              onChange={(e) => setRole(e.target.value)}
            >
              <option value="">Tất cả vai trò</option>
              <option>ADMIN</option>
              <option>USER</option>
            </select>
          </label>
          <label className="va-filter">
            <span className="va-small">Trạng thái</span>
            <select
              id="va-active"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              <option value="">Tất cả trạng thái</option>
              <option value="true">Đang hoạt động</option>
              <option value="false">Đã vô hiệu hóa</option>
            </select>
          </label>
        </div>
        <div id="va-results">
          {list.length ? (
            <>
              <div className="va-table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Họ tên / Tên đăng nhập</th>
                      <th scope="col">Vai trò</th>
                      <th scope="col">Trạng thái</th>
                      <th scope="col">Lần đăng nhập gần nhất</th>
                      <th scope="col">
                        <span className="va-small">Thao tác</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {list.map((u) => (
                      <tr key={u.id}>
                        <td>
                          <div className="va-name">
                            <span className="va-avatar">
                              {initials(u.name)}
                            </span>
                            <div>
                              <strong>{u.name}</strong>
                              <span className="va-small">
                                {u.username}
                                {u.id === "u1" ? " · Bạn" : ""}
                              </span>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span className="va-role">{u.role}</span>
                        </td>
                        <td>{badge(u)}</td>
                        <td className="va-small">{u.last}</td>
                        <td>
                          <button
                            className="va-link"
                            data-detail={u.id}
                            onClick={() => detail(u)}
                            aria-label={"Chi tiết " + u.name}
                          >
                            Chi tiết
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="va-table-foot">
                Hiển thị {list.length} / {users.length} tài khoản
              </div>
            </>
          ) : (
            <div className="va-empty">
              <h3>Không tìm thấy tài khoản</h3>
              <p>Thử tên khác hoặc bỏ bộ lọc hiện tại.</p>
              {button("Xoá bộ lọc", "reset")}
            </div>
          )}
        </div>
      </section>
      <p className="va-footnote">
        {icon("lock-keyhole")}Tài khoản do quản trị viên cấp. Không có đăng ký
        công khai.
      </p>
      <div id="va-status" className="va-status" role="status"></div>
    </>
  );
}
