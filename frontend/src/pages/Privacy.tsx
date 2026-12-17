import "../styles/homepage.css";
import "../styles/preferences.css";
import "../styles/policy.css";
export default function Privacy() {
  return (
    <>
      <title>Chính sách riêng tư</title>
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
          <a href="/quyen-rieng-tu.html" aria-current="page">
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
          <a href="/luu-tru.html">
            <svg aria-hidden="true">
              <use href="/assets/policy.svg#storage" />
            </svg>
            <span>Lưu trữ trình duyệt</span>
          </a>
        </nav>
        <div className="policy-banner">
          <div className="container">
            <div>
              <h1>Chính sách riêng tư</h1>
              <p>Cập nhật ngày 14 tháng 12 năm 2026 · Bản thử nghiệm nội bộ</p>
            </div>
            <div className="policy-art" aria-hidden="true">
              <svg aria-hidden="true">
                <use href="/assets/policy.svg#route" />
              </svg>
              <svg aria-hidden="true">
                <use href="/assets/policy.svg#privacy" />
              </svg>
            </div>
          </div>
        </div>
        <div className="container policy-layout">
          <nav className="policy-index" aria-label="Mục lục">
            <strong>Mục lục</strong>
            <a href="#muc-1">Thông tin tài khoản và mục đích sử dụng</a>
            <a href="#muc-2">Hồ sơ nhân viên và tệp đính kèm</a>
            <a href="#muc-3">Dữ liệu gửi đến dịch vụ phân tích</a>
            <a href="#muc-4">Yêu cầu về dữ liệu cá nhân</a>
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
                  <use href="/assets/policy.svg#account" />
                </svg>
                <span>Thông tin tài khoản và mục đích sử dụng</span>
              </h2>
              <p>
                Quản trị viên cấp tài khoản và có thể xem tên hiển thị, tên đăng
                nhập, email nếu có, vai trò, trạng thái và thông tin tạo tài
                khoản. Ứng dụng dùng các thông tin này để hiển thị hồ sơ, xác
                định quyền truy cập và hỗ trợ cấp lại mật khẩu.
              </p>
              <p>
                Trình duyệt kiểm tra mật khẩu tại chỗ. Khi bạn đổi mật khẩu, ứng
                dụng lưu giá trị băm để đối chiếu lần sau. Người có quyền truy
                cập cùng hồ sơ trình duyệt có thể xem hoặc sửa dữ liệu cục bộ.
                Hãy dùng hồ sơ trình duyệt riêng trên máy dùng chung.
              </p>
            </section>
            <section id="muc-2" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#terms" />
                </svg>
                <span>Hồ sơ nhân viên và tệp đính kèm</span>
              </h2>
              <p>
                Biểu mẫu có các mục liên hệ, công việc, học vấn và gia đình. Các
                mục chi tiết này chỉ phục vụ thử nghiệm trong trang đang mở và
                có thể mất khi tải lại. Khi chọn tệp, biểu mẫu ghi nhận tên tệp
                trong bộ nhớ trang. Bản thử nghiệm không tải nội dung tệp lên
                máy chủ.
              </p>
              <p>
                Không dùng giấy tờ tùy thân, địa chỉ thật, thông tin người thân
                hoặc hồ sơ nhân sự thật để thử biểu mẫu. Tên tệp cũng có thể
                tiết lộ thông tin cá nhân.
              </p>
            </section>
            <section id="muc-3" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#report" />
                </svg>
                <span>Dữ liệu gửi đến dịch vụ phân tích</span>
              </h2>
              <p>
                Khi bạn mở Phân tích hoặc Bản đồ, trình duyệt gửi yêu cầu đọc dữ
                liệu qua máy chủ VASHA Express đến dịch vụ dữ liệu nội bộ. Tùy
                báo cáo, yêu cầu có thể gồm khoảng ngày, thành phố và loại tác
                vụ. Bạn có thể xem mã nhân viên giao nhận và số liệu theo khu
                vực trong kết quả.
              </p>
              <p>
                Đường dẫn và tham số truy vấn có thể xuất hiện trong nhật ký máy
                chủ cùng địa chỉ mạng và thời điểm truy cập. Người vận hành máy
                chủ có thể xem các bản ghi đó. Thời hạn lưu nhật ký phụ thuộc
                vào môi trường triển khai. Xóa dữ liệu trình duyệt không xóa
                nhật ký máy chủ.
              </p>
            </section>
            <section id="muc-4" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#support" />
                </svg>
                <span>Yêu cầu về dữ liệu cá nhân</span>
              </h2>
              <p>
                Để xem, nhận bản sao, sửa, xóa, hạn chế hoặc phản đối việc xử lý
                dữ liệu, hãy liên hệ quản trị viên qua kênh nội bộ đã cấp tài
                khoản. Bạn cũng có thể yêu cầu rút lại sự đồng ý nếu việc xử lý
                dựa trên sự đồng ý của bạn.
              </p>
              <p>
                Nêu tên đăng nhập, mục dữ liệu liên quan và điều bạn muốn thay
                đổi. Không gửi mật khẩu. Nếu yêu cầu liên quan đến nhật ký hoặc
                dữ liệu nguồn, hãy đề nghị quản trị viên chuyển đến nhóm vận
                hành phụ trách. Bạn có thể phản ánh khiếu nại qua cùng kênh hoặc
                với cơ quan có thẩm quyền.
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
