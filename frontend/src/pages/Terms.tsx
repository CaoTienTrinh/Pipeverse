import "../styles/homepage.css";
import "../styles/preferences.css";
import "../styles/policy.css";
export default function Terms() {
  return (
    <>
      <title>Điều khoản sử dụng</title>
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
          <a href="/dieu-khoan.html" aria-current="page">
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
              <h1>Điều khoản sử dụng</h1>
              <p>Cập nhật ngày 14 tháng 12 năm 2026 · Bản thử nghiệm nội bộ</p>
            </div>
            <div className="policy-art" aria-hidden="true">
              <svg aria-hidden="true">
                <use href="/assets/policy.svg#route" />
              </svg>
              <svg aria-hidden="true">
                <use href="/assets/policy.svg#terms" />
              </svg>
            </div>
          </div>
        </div>
        <div className="container policy-layout">
          <nav className="policy-index" aria-label="Mục lục">
            <strong>Mục lục</strong>
            <a href="#muc-1">Phạm vi sử dụng</a>
            <a href="#muc-2">Tài khoản và phân quyền</a>
            <a href="#muc-3">Bảo vệ hệ thống và báo cáo sự cố</a>
            <a href="#muc-4">Giới hạn của báo cáo và bản đồ</a>
            <a href="#muc-5">Quyền sử dụng và chia sẻ</a>
            <a href="#muc-6">Thay đổi và hỗ trợ</a>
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
                  <use href="/assets/policy.svg#terms" />
                </svg>
                <span>Phạm vi sử dụng</span>
              </h2>
              <p>
                Bản nội bộ dành cho thành viên được cấp quyền học tập, kiểm thử
                và phân tích dữ liệu mẫu. Chỉ sử dụng tính năng và dữ liệu được
                giao. Không dùng hệ thống để đặt đơn, điều phối giao hàng thật
                hoặc theo dõi vị trí cá nhân.
              </p>
            </section>
            <section id="muc-2" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#account" />
                </svg>
                <span>Tài khoản và phân quyền</span>
              </h2>
              <p>
                Đổi mật khẩu tạm thời khi đăng nhập lần đầu hoặc sau khi được
                cấp lại. Không chia sẻ tài khoản hoặc dùng phiên của người khác.
                Khi quên mật khẩu, liên hệ quản trị viên để được cấp lại. Đăng
                xuất sau khi làm việc trên từng tab.
              </p>
              <p>
                Người dùng có thể xem hồ sơ, phân tích và bản đồ theo quyền được
                cấp. Quản trị viên có thể tạo, cập nhật, cấp lại mật khẩu và vô
                hiệu hóa tài khoản người dùng. Khi bạn rời nhóm hoặc nghi ngờ có
                truy cập trái phép, hãy đề nghị quản trị viên kiểm tra và thu
                hồi quyền khi cần.
              </p>
            </section>
            <section id="muc-3" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#privacy" />
                </svg>
                <span>Bảo vệ hệ thống và báo cáo sự cố</span>
              </h2>
              <p>
                Không vượt quyền, sửa trái phép dữ liệu, gây gián đoạn dịch vụ
                hoặc tìm cách xác định danh tính người giao nhận từ mã và tọa
                độ. Nếu thấy dữ liệu ngoài phạm vi được cấp, hãy dừng thao tác,
                không sao chép và báo ngay cho quản trị viên, kèm thời điểm và
                tên màn hình.
              </p>
            </section>
            <section id="muc-4" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#report" />
                </svg>
                <span>Giới hạn của báo cáo và bản đồ</span>
              </h2>
              <p>Bản đồ nền và mô hình trên trang chủ chỉ để minh họa.</p>
              <p>
                Kiểm tra nguồn, phạm vi và bộ lọc trước khi trích dẫn. Không
                dùng riêng các kết quả này để dự báo nhu cầu thực tế, đánh giá
                nhân viên hoặc ra quyết định vận hành. Khi dịch vụ dữ liệu gián
                đoạn, báo cáo có thể không đầy đủ.
              </p>
            </section>
            <section id="muc-5" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#share" />
                </svg>
                <span>Quyền sử dụng và chia sẻ</span>
              </h2>
              <p>
                Quyền truy cập không chuyển giao quyền sở hữu phần mềm, hình ảnh
                hoặc dữ liệu nguồn. Khi sử dụng lại, hãy ghi nguồn và tuân thủ
                giấy phép tương ứng. Chỉ chia sẻ báo cáo, ảnh chụp và tệp xuất
                với người được phép. Loại bỏ mã định danh và thông tin riêng tư
                trước khi chia sẻ.
              </p>
            </section>
            <section id="muc-6" tabIndex={-1}>
              <h2>
                <svg aria-hidden="true">
                  <use href="/assets/policy.svg#support" />
                </svg>
                <span>Thay đổi và hỗ trợ</span>
              </h2>
              <p>
                Tính năng và dữ liệu mẫu có thể thay đổi trong quá trình thử
                nghiệm. Xem ngày cập nhật ở đầu trang để nhận biết phiên bản tài
                liệu. Nếu chưa rõ quyền sử dụng hoặc cần báo lỗi, hãy liên hệ
                người đã cấp tài khoản trước khi tiếp tục.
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
