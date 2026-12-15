# Cổng Kiểm duyệt Cuối Phase 1 (Phase 1 Review Gate — CRISP-ML(Q) §3.1.6)

* **Phiên bản:** v2.4 (Content-Audited, Deduplicated & Honest Handover Status)
* **Trạng thái cổng:** Phần thiết kế cấu trúc, quy tắc, ràng buộc và hợp đồng đã hoàn tất (`Spec Ready`); các bước chạy kiểm toán thực nghiệm (`quality-report.md`, `marginals.md`, `crs-check.md` + `crs-overlay-chongqing.png`), đối chiếu log/dung lượng nguồn, và chốt quyết định hạ nguồn (§3.1.2, §3.1.3) đang ở trạng thái chờ thực thi (`Pending Execution`) với **0 rủi ro `blocking`**.

## 1. Quy chuẩn Thực thi & Kỷ luật Dữ liệu Lớn

1. **One-command CLI (`documents/planning/scripts/`):** Nhận `--config`, hỗ trợ `--sample` (1 ngày / `Chongqing`) và `--full` (toàn quy mô trên máy cục bộ / Colab / Kaggle), cố định `random seed`.
2. **Giới hạn bộ nhớ (CPU-only / RAM `8–15.33 GB`):** Dùng `usecols=`, `chunksize=`, lọc sớm theo `city_std`, ép kiểu `downcast`, giải phóng biến tạm kịp thời; cấm *full-frame joins* trên RAM.
3. **Truy xuất qua tệp:** Mọi số liệu kiểm toán xuất ra tệp (`.md`, `.csv`, `.json`, `.sha256`) kèm tên script/manifest sinh ra; không chỉ in `stdout`.
4. **Dữ liệu bất biến & kỷ luật Git:** `data/raw/` chỉ đọc; dữ liệu sạch xuất Parquet vào `data/processed/`; bản ghi lỗi tách vào `data/processed/quarantine/` (cấm `dropna()` ngầm); loại trừ `data/` khỏi Git qua `.gitignore` (cấm `git add -A`).

## 2. Tóm tắt Nội dung Đã Chốt (`Spec Ready`)

* **Stage A (`glossary.md`, `package-journey.md`, `roles-decisions.md`, `task-register.md`, `constraints.md`):**
  * Khái niệm hình thức Process Mining ($L = (E, \#, \prec)$, Case Notion, Unpivot XES `start`/`complete`, Immutable vs. Mutable Timestamps, Event Abstraction trên `traj_20s`, `EKG` với `:Event`/`:Entity`/`:corr`/`:df`, chống Convergence/Divergence, Tie-Breaking 3 bậc) kết hợp thực thể, mốc ghi nhận trung tính, 3 hệ tọa độ, hiện tượng phân tích và độ đo tham chiếu `A4`.
  * Kiến trúc 2 luồng độc lập (Luồng A vĩ mô CSV + `roads.csv` trong `EPSG:3857`; Luồng B viễn trắc Pickle thí điểm `Chongqing` gắn $O_{\text{active}}(t)$), 4 nhóm cấu trúc bảng, và kiến trúc lưu trữ `Event Table` / `Case / Order Table` / `Spatial Contextual Table` + thành phần `EKG` (`u1_*` / `u2_*` chỉ là quy ước đặt tên tệp vật lý dự kiến nếu dùng).
  * 3 góc nhìn quyết định (`Customer / Order ETA`, `Courier Shift Sequencing`, `Offline Operational Analytics`) và 6 bài toán ứng viên mở `T1A–T4` (trạng thái `OPEN`).
  * 9 ràng buộc `C1–C9` (trong đó `C2` đồng bộ `99.94%` trùng shipper nội bộ CSV, `C7` xử lý đồng nhất `'0'` và `NaN` trên `roads["maxspeed"]` với `98.68%` / `~98.7%` khuyết, `C8` ghi rõ `(lat > 1000.0) & (lng > 1000.0)`) cùng 7 Invariants trước Process Discovery.
* **Stage B (`source-of-truth.md`, `key-validation.md`, `coverage.md`):**
  * Danh mục 14 tệp nguồn chuẩn / 6 bảng (`87` cột gốc) và loại trừ 3 tệp bản cắt (`428.78 MB`); ghi nhận rõ hai mốc đối chiếu dung lượng (`2,746.92 MB` tổng bảng vs. `2,946.92 MB` ghi chú cũ) và số ping `traj_20s` (`51,122,253` vs. `50,874,443` từ `51,122,257` dòng gốc).
  * Quy tắc khóa `K1–K6`, tách trục `ds` (`501–1031` trên CSV vs. `321–420` trên Pickle), ma trận độ phủ theo `city_std` và bảng đối chiếu sẵn sàng `A4`.
* **Stage C & D (`contract.md`, `requirements.md`, `quality-report.md`, `marginals.md`, `generation-process.md`, `crs-check.md`):**
  * Hợp đồng lược đồ 6 bảng; phân loại 3 nhóm lỗi chất lượng Event Log (**Missingness**, **Timestamp Granularity / Batching**, **Spatial Separation**); cách ly vi phạm vào `data/processed/quarantine/`, giữ `nullable by design`, cấm `dropna()` ngầm, và gắn cờ `configurable & unverified — pending Gate C/D` cho mọi ngưỡng/tham số chưa kiểm toán thực nghiệm.
  * Khung phân phối biên theo `city_std`, cơ chế sinh dữ liệu & nhiễu (ngôn ngữ trung tính, cờ rõ ràng), và kiểm chứng không gian `EPSG:3857` tại `Chongqing` (`crs-overlay-chongqing.png`).

## 3. Hạng mục Bàn giao Kiểm chứng Thực nghiệm & Trì hoãn Hạ nguồn

* **Đã chốt & có bằng chứng (`Verified`):** Danh mục 14 tệp chuẩn / 6 bảng (`87` cột gốc) và 3 tệp loại trừ (`428.78 MB`), tách trục `ds` (`501–1031` trên CSV vs. `321–420` trên Pickle), tỷ lệ khóa (`K1` `99.43%`, `K2a` `99.94%`, `K2c` `26.93%` dòng / `41.37%` shipper, `K2d` `18.73%` dòng / `10.84%` shipper, `K4` `100%`), ma trận độ phủ theo thành phố (`coverage.md`), `Gate/Post offset` tại `Chongqing` (`11.77%` vượt `R_prior`, trung vị lệch `815–1,011 m`), chênh lệch quy mô `Hangzhou / Jilin` (`59.26x` ~ gần 60 lần), 7 Invariants và hợp đồng lược đồ 6 bảng (`contract.md`).
* **Cần đối chiếu & chạy kiểm chứng thực nghiệm (`Pending Execution` — bàn giao cho Hậu):**
  1. Đối chiếu trực tiếp trên `data/manifest/manifest.csv` tổng dung lượng 17 tệp (`2,746.92 MB` theo tổng bảng trong `source-of-truth.md` vs. `2,946.92 MB` ghi chú cũ) và xác nhận điều kiện lọc thực tế tạo ra hai mốc `51,122,253` vs. `50,874,443` ping của `traj_20s` (từ `51,122,257` dòng gốc).
  2. Thống nhất một giá trị/khoảng cấu hình mặc định cho bán kính dừng `Dwell_Wait` (đối chiếu `15–20 m` ở `architecture-spec.md` và `15–25 m` ở `contract.md`) trước khi đưa vào `--config` chạy Gate C/D.
  3. Chạy kiểm thử Stage C (`--config --sample` trên 1 ngày / `Chongqing` trước `--full`) để điền `quality-report.md` và tách bản ghi vi phạm vào `data/processed/quarantine/`.
  4. Chạy `marginals.md`, `crs-check.md` + `crs-overlay-chongqing.png`, và kiểm chứng độ nhạy các tham số gắn cờ `configurable & unverified — pending Gate C/D` (`<= 300s` tie-break GPS lag, `v <= 1.0 m/s`, `>= 120s`, `[receipt_time - 60s, sign_time + 60s]`, `> 7 ngày` rollover, `> 100 m/s` bước nhảy `traj_20s`, `Δt <= 5s` batching, `Δt > 25s` gián đoạn nhịp lấy mẫu).
* **Hạng mục trì hoãn (§3.1.2 & §3.1.3):** Biên soạn tiêu chí thành công/ngưỡng định lượng (§3.1.2) và phê duyệt tính khả thi/MVP (§3.1.3) chỉ thực hiện sau khi có bằng chứng thực nghiệm từ Gate C và Gate D; giữ `T1A–T4` ở trạng thái `OPEN` và sổ rủi ro 6 mục ở trạng thái `mitigated` (`0 blocking`).