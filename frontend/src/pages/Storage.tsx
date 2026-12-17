import "../styles/homepage.css";
import "../styles/preferences.css";
import "../styles/policy.css";
export default function Storage() {
  return (
    <>
      <title>Lưu trữ trình duyệt</title>
      <header className="container policy-header">
        <a className="brand" href="/">
          <img src="/assets/vasha-logo.svg" width="32" height="38" alt="" />
          <span className="va-brand-text">
            VASHA Express<small>Nhìn toàn cảnh. Hiểu từng chuyển động</small>
          </span>
        </a>
        <div className="header-actions">
          <a href="/login.html">Đăng nhập</a>
        </div>
      </header>
      <main>
        <nav
          className="container policy-pages"
          aria-label="Điều khoản và quyền riêng tư"
        >
          <a href="/quyen-rieng-tu.html">
            <svg aria-hidden="true">
              <use href="/assets/policy.svg#privacy" />
            </svg>
            <span>Chính sách riêng tư</span>
          </a>
          <a href="/dieu-khoan.html">
            <svg aria-hidden="true">
              <use href="/assets/policy.svg#terms" />
            </svg>
            <span>Điều khoản sử dụng</span>
          </a>
          <a href="/luu-tru.html" aria-current="page">
            <svg aria-hidden="true">
              <use href="/assets/policy.svg#storage" />
            </svg>
            <span>Lưu trữ trình duyệt</span>
          </a>
        </nav>
        <div className="policy-banner">
          <div className="container">
            <div>
              <h1>Lưu trữ trình duyệt</h1>
              <p>Cập nhật ngày 14 tháng 12 năm 2026 · Bản thử nghiệm nội bộ</p>
            </div>
            <div className="policy-art" aria-hidden="true">
              <svg aria-hidden="true">
                <use href="/assets/policy.svg#route" />
              </svg>
              <svg aria-hidden="true">
                <use href="/assets/policy.svg#storage" />
              </svg>
            </div>
          </div>
        </div>
        <div className="container policy-layout">
          <nav className="policy-index" aria-label="Mục lục">
            <strong>Mục lục</strong>
            <a href="#muc-1">Dữ liệu nào còn lại sau khi đăng xuất?</a>
            <a href="#muc-2">Cách xóa dữ liệu an toàn</a>
          </nav>
          <article>
            <p>
              VASHA Express giúp nhóm dự án tìm hiểu hoạt động giao nhận qua dữ
              liệu lịch sử. Chỉ dùng tài khoản và dữ liệu thử. Không nhập thông
              tin cá nhân thật hoặc mật khẩu bạn đang dùng ở nơi khác.
            </p>
            <section id="muc-1" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#storage" />
                </svg>
                <span>Dữ liệu nào còn lại sau khi đăng xuất?</span>
              </h2>
              <p>
                Phiên đăng nhập (sessionStorage) gồm mã tài khoản và mã phiên
                bản thông tin đăng nhập của từng tab. Đăng xuất xóa hai mục này
                trong tab hiện tại. Nếu bạn mở nhiều tab, hãy đăng xuất ở từng
                tab.
              </p>
              <p>
                Bộ nhớ cục bộ (localStorage) giữ danh sách tài khoản, dữ liệu
                kiểm tra mật khẩu, chế độ sáng hoặc tối và ngôn ngữ. Các mục này
                không có thời hạn tự xóa do ứng dụng đặt và có thể còn sau khi
                đóng trình duyệt. Tài khoản thử không tự đồng bộ sang thiết bị
                khác.
              </p>
              <p>
                Tệp CSV, PNG và ảnh chụp nằm ở nơi bạn lưu trên thiết bị. Đăng
                xuất hoặc xóa dữ liệu trang web không xóa những tệp này. Hãy xóa
                riêng các bản sao khi không còn cần thiết.
              </p>
            </section>
            <section id="muc-2" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#delete" />
                </svg>
                <span>Cách xóa dữ liệu an toàn</span>
              </h2>
              <p>
                Nếu chỉ muốn ngừng dùng một tài khoản, hãy liên hệ quản trị
                viên. Vô hiệu hóa tài khoản sẽ chặn đăng nhập nhưng vẫn giữ bản
                ghi tài khoản.
              </p>
              <p>
                Xóa dữ liệu trang web sẽ đặt lại toàn bộ tài khoản thử và tùy
                chọn của trang trong hồ sơ trình duyệt này, kể cả tài khoản của
                người khác. Hãy thống nhất với nhóm trước khi thực hiện trên máy
                dùng chung.
              </p>
              <p>
                Để đặt lại bản thử nghiệm, hãy đăng xuất, đóng các tab VASHA
                Express, mở phần quản lý dữ liệu trang web trong cài đặt trình
                duyệt và chọn đúng địa chỉ đang sử dụng. Kiểm tra các ứng dụng
                khác dùng chung địa chỉ trước khi xác nhận xóa.
              </p>
            </section>
            <a href="#dau-trang">
              <svg aria-hidden="true">
                <use href="/assets/policy.svg#up" />
              </svg>
              <span>Về đầu trang</span>
            </a>
          </article>
        </div>
      </main>
      <footer className="vasha-footer">
        <div className="vasha-footer-row">
          <small>© 2026 VASHA Express</small>
          <nav aria-label="Điều khoản và quyền riêng tư">
            <a href="/quyen-rieng-tu.html">Chính sách riêng tư</a>
            <a href="/dieu-khoan.html">Điều khoản sử dụng</a>
            <a href="/luu-tru.html">Lưu trữ trình duyệt</a>
          </nav>
        </div>
      </footer>
    </>
  );
}
