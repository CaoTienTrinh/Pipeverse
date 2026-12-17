import "../styles/homepage.css";
import "../styles/preferences.css";
import { useLayoutEffect } from "react";
function useAnimation() {
  useLayoutEffect(() => {
    void import("../graphics/scene");
    void import("../graphics/courier");
    void import("../graphics/ride");
  }, []);
}
export default function Home() {
  useAnimation();
  return (
    <>
      <title>VASHA Express — Logistics 3D</title>
      <a className="skip-link" href="#gioi-thieu">
        Bỏ qua điều hướng
      </a>
      <header className="site-header">
        <div className="container header-inner">
          <a className="brand" href="/" aria-label="VASHA Express — Trang chủ">
            <img src="/assets/vasha-logo.svg" width="38" height="45" alt="" />
            <span className="va-brand-text">VASHA Express</span>
          </a>
          <nav className="primary-nav" aria-label="Điều hướng chính">
            <a href="#gioi-thieu">Giới thiệu</a>
            <a href="#tinh-nang">Tính năng</a>
            <a href="/login">Dashboard</a>
            <a href="#cach-hoat-dong">Cách hoạt động</a>
          </nav>
          <div className="header-actions">
            <a className="button header-login" href="/login">
              Đăng nhập
            </a>
          </div>
        </div>
      </header>

      <main>
        <section
          className="hero"
          id="gioi-thieu"
          tabIndex={-1}
          aria-labelledby="intro-title"
        >
          <div className="container hero-inner">
            <div className="hero-copy">
              <h1 id="intro-title">
                Nhìn <em>toàn cảnh</em>. <span>Hiểu từng chuyển động</span>
              </h1>
              <p className="hero-description">
                Theo dõi hành trình hàng hóa từ kho đến điểm giao trên bản đồ 3D
                của VASHA Express.
              </p>
              <div className="hero-actions">
                <a className="button" href="#he-thong">
                  Khám phá hệ thống <span aria-hidden="true">↗</span>
                </a>
                <a className="text-action" href="#cach-hoat-dong">
                  <span aria-hidden="true">▷</span> Cách hoạt động
                </a>
              </div>
              <p className="hero-scope">
                <span>Kho hàng</span>
                <span aria-hidden="true">—</span>
                <span>Vận tải</span>
                <span aria-hidden="true">—</span>
                <span>Giao nhận</span>
              </p>
            </div>
            <div className="hero-visual">
              <img
                className="orbit"
                src="/vasha-home/assets/homepage/orbit.svg"
                alt=""
              />
              <img
                className="mascot"
                fetchPriority="high"
                src="/vasha-home/assets/homepage/courier-ride.webp"
                width="416"
                height="512"
                alt="Mascot VASHA Express"
              />
              <canvas className="hero-ride" aria-hidden="true"></canvas>
              <p className="visual-note visual-note-bottom">
                <span className="dot" aria-hidden="true"></span>Từ kho hàng đến
                điểm giao
              </p>
              <p className="visual-note visual-note-top">
                <span className="dot" aria-hidden="true"></span>Mạng lưới
                logistics 3D
              </p>
            </div>
          </div>
        </section>

        <section
          className="features"
          id="tinh-nang"
          aria-labelledby="features-title"
        >
          <div className="container">
            <p className="section-label">Tính năng</p>
            <div className="section-heading">
              <h2 id="features-title">Trực quan hóa mọi hành trình</h2>
              <p>
                Xem toàn mạng lưới hoặc tập trung vào từng tuyến vận chuyển.
              </p>
            </div>
            <div className="feature-grid">
              <article className="feature-card">
                <div className="feature-top" aria-hidden="true">
                  <span className="card-number">01</span>
                  <div className="feature-demo demo-think">
                    <img
                      className="guide"
                      src="/vasha-home/assets/homepage/courier-think.webp"
                      width="416"
                      height="512"
                      alt=""
                      loading="lazy"
                    />
                    <span className="thought">?</span>
                    <span className="parcel-cube">
                      <i></i>
                      <i></i>
                      <i></i>
                      <i></i>
                      <i></i>
                      <i></i>
                    </span>
                  </div>
                </div>
                <h3>Không gian 3D trực quan</h3>
                <p>Xác định vị trí các kho và điểm giao trên bản đồ 3D.</p>
              </article>
              <article className="feature-card">
                <div className="feature-top" aria-hidden="true">
                  <span className="card-number">02</span>
                  <div className="feature-demo demo-carry">
                    <img
                      className="guide"
                      src="/vasha-home/assets/homepage/courier-carry.webp"
                      width="416"
                      height="512"
                      alt=""
                      loading="lazy"
                    />
                    <svg className="parcel-route" viewBox="0 0 100 90">
                      <path d="M2 76 C55 85 66 64 33 60 S22 38 71 41" />
                      <circle cx="71" cy="41" r="5" />
                    </svg>
                    <span className="parcel-pin"></span>
                  </div>
                </div>
                <h3>Kết nối toàn hành trình</h3>
                <p>Theo dõi đường đi của kiện hàng qua từng chặng.</p>
              </article>
              <article className="feature-card">
                <div className="feature-top" aria-hidden="true">
                  <span className="card-number">03</span>
                  <div className="feature-demo demo-scan">
                    <img
                      className="guide"
                      src="/vasha-home/assets/homepage/courier-scan.webp"
                      width="416"
                      height="512"
                      alt=""
                      loading="lazy"
                    />
                    <span className="parcel-layers">
                      <i></i>
                      <i></i>
                      <i></i>
                    </span>
                  </div>
                </div>
                <h3>Khám phá từng lớp vận hành</h3>
                <p>Xem hoạt động lấy hàng và giao hàng theo khu vực.</p>
              </article>
            </div>
          </div>
        </section>

        <section
          className="system"
          id="he-thong"
          aria-labelledby="system-title"
        >
          <div className="container">
            <div className="section-heading">
              <h2 id="system-title">Mạng lưới logistics trong không gian 3D</h2>
              <p>
                Chọn một chặng bên dưới để xem xe lấy hàng, di chuyển hoặc giao
                hàng.
              </p>
            </div>
            <figure className="system-figure">
              <figcaption>Mô hình minh họa 3D</figcaption>
              <div
                id="delivery-scene"
                className="system-scene"
                role="img"
                aria-label="Xe tải lấy hàng tại kho trung tâm, chạy qua thành phố và giao hàng tại điểm nhận"
              >
                <img
                  className="scene-ground"
                  src="/vasha-home/assets/homepage/ground.svg?v=2"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-routes"
                  src="/vasha-home/assets/homepage/routes.svg"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-city"
                  src="/vasha-home/assets/homepage/city.svg"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-warehouse"
                  src="/vasha-home/assets/homepage/warehouse.svg"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-containers"
                  src="/vasha-home/assets/homepage/containers.svg"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-depot"
                  src="/vasha-home/assets/homepage/depot.svg"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-truck-one"
                  src="/vasha-home/assets/homepage/truck-one.svg"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-truck-two"
                  src="/vasha-home/assets/homepage/truck-two.svg"
                  loading="lazy"
                  alt=""
                />
                <img
                  className="scene-landscape"
                  src="/vasha-home/assets/homepage/landscape.svg"
                  loading="lazy"
                  alt=""
                />
                <canvas className="scene-traffic" aria-hidden="true"></canvas>
              </div>
            </figure>
            <div className="system-legend">
              <ol>
                <li>
                  <button type="button" aria-controls="delivery-scene" disabled>
                    <span aria-hidden="true">01</span> Kho trung tâm
                  </button>
                </li>
                <li>
                  <button type="button" aria-controls="delivery-scene" disabled>
                    <span aria-hidden="true">02</span> Tuyến vận chuyển
                  </button>
                </li>
                <li>
                  <button type="button" aria-controls="delivery-scene" disabled>
                    <span aria-hidden="true">03</span> Điểm giao nhận
                  </button>
                </li>
              </ol>
            </div>
          </div>
        </section>

        <section
          className="how"
          id="cach-hoat-dong"
          aria-labelledby="how-title"
        >
          <div className="container">
            <p className="section-label">Cách hoạt động</p>
            <h2 id="how-title">Hệ thống vận hành như thế nào?</h2>
            <ol className="steps">
              <li>
                <div className="step-track" aria-hidden="true">
                  <span>01</span>
                  <i></i>
                  <b>→</b>
                </div>
                <h3>Tập hợp dữ liệu</h3>
                <p>
                  Hệ thống tổng hợp dữ liệu lấy hàng và giao hàng theo thời
                  gian, địa điểm.
                </p>
              </li>
              <li>
                <div className="step-track" aria-hidden="true">
                  <span>02</span>
                  <i></i>
                  <b>→</b>
                </div>
                <h3>Tái hiện trong không gian 3D</h3>
                <p>Bản đồ hiển thị vị trí và số lượng tác vụ ở từng khu vực.</p>
              </li>
              <li>
                <div className="step-track" aria-hidden="true">
                  <span>03</span>
                  <i></i>
                </div>
                <h3>So sánh hoạt động</h3>
                <p>
                  Chọn khu vực và khoảng thời gian để so sánh lượng hàng giao và
                  nhận.
                </p>
              </li>
            </ol>
            <div className="callout">
              <div>
                <h3>Sẵn sàng khám phá VASHA?</h3>
                <p>
                  Đăng nhập để xem bản đồ 3D và phân tích hoạt động giao nhận.
                </p>
              </div>
              <a
                className="button"
                href="/login"
                aria-label="Khám phá hệ thống sau khi đăng nhập"
              >
                Khám phá hệ thống <span aria-hidden="true">↗</span>
              </a>
            </div>
          </div>
        </section>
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
