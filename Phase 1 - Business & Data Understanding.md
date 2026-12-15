Phạm vi tài liệu: Chỉ bao gồm mục CRISP-ML(Q) §3.1 (Hiểu nghiệp vụ + Hiểu dữ liệu), được gộp và thực thi thành một giai đoạn thống nhất. Các phần về tiêu chí thành công (success criteria), phê duyệt tính khả thi (feasibility sign-off), mô hình hóa (modeling), triển khai (deployment) và giám sát (monitoring) được lược bỏ có chủ đích — chúng sẽ chỉ được lập kế hoạch khi dự án chạm tới đúng cột mốc tương ứng, dựa trên các sản phẩm đầu ra (outputs) mà giai đoạn này tạo ra. Tài liệu này không ghi trực tiếp số liệu kết quả thực nghiệm.

Bối cảnh áp dụng: Nghiên cứu trên bộ dữ liệu LaDe (Cainiao AI), sử dụng 14 file nguồn chính thức (gồm các thư mục delivery/, pickup/, data_with_trajectory_20s/ và road-network/roads.csv, loại bỏ 3 file bản cắt trích mẫu ở thư mục gốc). Dữ liệu không mô tả một quy trình logistics chặng cuối khép kín từ đầu đến cuối, mà là các lát cắt sự kiện và viễn trắc được trích xuất có chủ đích theo từng luồng độc lập nên các thuộc tính mô tả khó liên kết trực tiếp với nhau; do đó Giai đoạn 1 tập trung kiểm toán độ phủ, xác lập hợp đồng dữ liệu (Data Contract) và khóa ranh giới liên kết trước khi sang bước mô hình hóa.

Quy trình thực thi (Process): Quy định rõ cần làm gì, theo trình tự nào, mỗi bước tiêu thụ đầu vào gì, xuất ra sản phẩm gì và khi nào một bước được tính là hoàn thành (Done)

Khung tham chiếu chuẩn: Bài báo Towards CRISP-ML(Q) (documents/CRISP-MLQ.pdf). Toàn bộ số hiệu mục (§3.1.x) dưới đây đều tham chiếu theo tài liệu này.

---

## 0. Ràng buộc Vận hành (Operating Constraints)

| Ràng buộc | Thông số / Trạng thái | Tác động trực tiếp đến Giai đoạn 1 |
| :--- | :--- | :--- |
| **Bộ nhớ RAM (Local)** | ~8 GB – 15.33 GB *(tùy cấu hình máy thành viên)* | Mọi thao tác đọc bảng lớn (`traj_20s` 51.12 triệu dòng, `*_all` >10 triệu dòng) bắt buộc dùng `usecols=` + `chunksize=`, lọc ngay theo `city_std` và ép kiểu dữ liệu (`downcast`); **cấm** nối bảng toàn cục (`full-frame joins`) trên RAM. |
| **GPU / VRAM** | Từ CPU-only đến 4 GB VRAM (RTX 3050 Ti) | Không bắt buộc trong Giai đoạn 1 (toàn bộ kiểm toán chạy thuần CPU); chỉ sử dụng GPU cục bộ hoặc môi trường cloud miễn phí (Colab/Kaggle) ở giai đoạn huấn luyện mô hình sau này. |
| **Lưu trữ & Dữ liệu nguồn** | ~2.88 GB nén (~3.3 GB giải nén) | Dữ liệu thô (`data/raw/`) là bất biến và không đưa lên Git; các tệp trung gian đã lọc xuất ra `data/processed/` (Parquet) và bản ghi lỗi tách riêng vào `data/processed/quarantine/`. |
| **Môi trường thử nghiệm & AI Agent** | Môi trường hỗ trợ sinh mã bị giới hạn tài nguyên (CPU-only, chạy mẫu) | AI Agent / môi trường thử nghiệm chỉ viết script và chạy thăm dò trên lát cắt mẫu (`sample-first`); thành viên lưu trữ dữ liệu cục bộ chịu trách nhiệm chạy toàn quy mô (`full-scale`) và xuất báo cáo. |
| **Trạng thái đội ngũ** | Sau chuyển dịch miền (*Post-domain-shift*), đang khám phá | Toàn bộ luồng công việc phía sau (dựng đồ thị đường, trích xuất đặc trưng ETA, huấn luyện Attention) đều đang bị chặn bởi đầu ra của giai đoạn này; **Hợp đồng dữ liệu (`Data Contract`)** là sản phẩm bàn giao ưu tiên số 1. |

*(Lưu ý: Thông số phần cứng trên phản ánh cấu hình thực tế của các máy trong nhóm; mọi script phải chạy ổn định ở mức cấu hình thấp nhất trong bảng).*

Vì môi trường sinh mã và thử nghiệm không thể chạy trực tiếp các tác vụ toàn quy mô trên hàng chục triệu dòng, mọi script trong Giai đoạn 1 bắt buộc tuân thủ **4 quy tắc thực thi**:
1. **Chạy qua một lệnh duy nhất (One-command CLI):** Nhận tham số qua `--config` (kèm cờ `--sample` / `--full`), cố định `random seed` để bất kỳ thành viên nào cũng tái lập được kết quả.
2. **Giới hạn bộ nhớ nghiêm ngặt (Memory-bounded):** Đọc theo lô (`chunksize`), chỉ nạp các cột cần thiết (`usecols`) và giải phóng biến tạm ngay sau khi tổng hợp.
3. **Thử nghiệm trên mẫu trước (Sample-first):** Kiểm tra logic trên lát cắt 1 ngày hoặc 1 thành phố (`Chongqing`) trước khi chạy toàn bộ tập dữ liệu.
4. **Xuất kết quả ra tệp (File-backed output):** Mọi số liệu kiểm toán phải được ghi thẳng ra tệp báo cáo (`.md`, `.csv`, `.json`, `.sha256`) trong thư mục `documents/planning/` hoặc `data/manifest/`, tuyệt đối không chỉ in ra màn hình (`stdout`).

## 1. Ý nghĩa của việc "Hiểu" trong giai đoạn này (What "Understanding" Means Here)

Vì LaDe là tập nhật ký sự kiện (event log) ghi lại *ai đã làm gì, ở đâu và vào lúc nào* chứ không phải cơ sở dữ liệu nghiệp vụ logistics khép kín với nhiều thuật ngữ chuyên ngành phức tạp, việc "hiểu" trong giai đoạn này được xác định theo đúng mức độ tiếp cận thực tế của các thành viên trong nhóm:

* **Hiểu nghiệp vụ (Domain understanding)** = Khái quát hóa được đầy đủ các trường của một dòng nhật ký thô thành câu mô tả vận hành tự nhiên, mạch lạc, đồng thời chỉ rõ mỗi thực thể (`order_id`, `courier_id`, `aoi_id`, `roads`) đại diện cho đối tượng nào và phục vụ quyết định gì (dự báo thời gian nhận hàng cho khách hay gợi ý thứ tự phục vụ cho shipper).
  * **Khuôn mẫu chuẩn (đủ 17 biến của `delivery`):** *"Trong ngày `ds`, tại thành phố `city` và vùng `region_id`, shipper `courier_id` tiếp nhận gói hàng `order_id` có đích đến yêu cầu tại tọa độ (`lng`, `lat`), thuộc cụm `aoi_id` và loại khu vực `aoi_type`. Lúc `accept_time`, shipper bấm nhận đơn khi thiết bị ở tọa độ (`accept_gps_lng`, `accept_gps_lat`) vào giây `accept_gps_time`; lúc `delivery_time`, shipper bấm hoàn tất giao khi thiết bị ở tọa độ (`delivery_gps_lng`, `delivery_gps_lat`) vào giây `delivery_gps_time`."*
  * **Ví dụ thực tế (bản ghi đầu tiên của `delivery_cq.csv`):** *"Trong ngày `1022` (22/10), tại thành phố `Chongqing` và vùng `10`, shipper `73` tiếp nhận gói hàng `2031782` có đích đến yêu cầu tại tọa độ (`108.71571`, `30.90228`), thuộc cụm `50` và loại khu vực `14`. Lúc `10-22 10:26:00`, shipper bấm nhận đơn khi thiết bị ở tọa độ (`108.71826`, `30.95587`) vào giây `10-22 10:26:00`; lúc `10-22 17:04:00`, shipper bấm hoàn tất giao khi thiết bị ở tọa độ (`108.66361`, `30.96702`) vào giây `10-22 17:04:00`."*
  * **Tiêu chí kiểm chứng (Test):** Một thành viên chưa từng mở tệp dữ liệu gốc chỉ cần đọc phần khái quát này là nắm được ngay câu chuyện vận hành (ai đang làm gì, trong ngữ cảnh không gian – thời gian nào) cũng như hình dung được định dạng giá trị thực tế của từng trường mà không cần tra cứu từng cột kỹ thuật chi tiết.

* **Hiểu dữ liệu (Data understanding)** = Nắm chắc mỗi bảng dữ liệu đang mô tả cho *đối tượng nào*, ranh giới liên kết giữa các nguồn ra sao (bảng nào nối được với nhau, bảng nào độc lập hoàn toàn, hệ quy chiếu không gian nào khớp với nhau) và đâu là giới hạn suy luận hợp lệ từ dữ liệu.
  * **Ví dụ về giới hạn suy luận:** Khi nhật ký đơn hàng ghi nhận *"Shipper A nhận đơn B giao tới điểm C"*, còn nhật ký quỹ đạo ghi nhận *"Shipper A đang ở vị trí E tại thời điểm D"*, cả nhóm phải hiểu rằng hai nguồn này không có khóa ánh xạ trực tiếp; kể cả khi vị trí E trùng với C tại thời điểm D, dữ liệu vẫn không đủ căn cứ trực tiếp để kết luận A đang giao đơn B vào lúc đó (A có thể đi ngang hoặc quay lại khu vực cũ vì một tác vụ khác).
  * **Tiêu chí kiểm chứng (Test):** Mọi khẳng định về độ phủ dữ liệu, ranh giới không thể nối chéo giữa hai nhánh độc lập, sai khác hệ quy chiếu không gian hay các bẫy khuyết thiếu đều phải được chứng minh bằng một truy vấn mẫu (sampled query) và lưu thành tệp kết quả kiểm toán.

Giai đoạn này sẽ thất bại theo hai kịch bản phổ biến: chỉ liệt kê danh sách cột khô khan mà không khái quát được bức tranh vận hành cho người đọc, hoặc suy diễn vượt quá giới hạn dữ liệu (tự ý nối chéo các luồng độc lập hay mặc định quan hệ nhân quả chỉ vì thấy trùng tọa độ mà không có bằng chứng kiểm chứng). Các cổng kiểm duyệt (`Gate A – D`) bên dưới được tách riêng nhằm ngăn chặn cả hai lỗi này.

---

## 2. Luồng công việc tổng thể (Workflow)

```text
Giai đoạn A - Hiểu nghiệp vụ (Gate A)
  ↪ A1. Từ điển thuật ngữ (glossary)
  ↪ A2. Hành trình sự kiện của một gói hàng (journey)
  ↪ A3. Vai trò & danh mục quyết định (roles/decisions)
  ↪ A4. Danh sách bài toán ML ứng viên (task register)
  ↪ A5. Nhật ký ràng buộc nghiệp vụ (constraint log)

Giai đoạn B - Kiểm kê & đối soát nguồn dữ liệu (Gate B)
  ↪ B1. Bảng kê tệp & mã kiểm tra toàn vẹn (manifest + checksums)
  ↪ B2. Chốt nguồn dữ liệu chuẩn (source-of-truth)
  ↪ B3. Kiểm chứng khóa liên kết (key validation)
  ↪ B4. Ma trận độ phủ dữ liệu (coverage matrix)

Giai đoạn C - Hợp đồng dữ liệu & yêu cầu chất lượng (Gate C)
  ↪ C1. Hợp đồng lược đồ dữ liệu (schema contract)
  ↪ C2. Ngưỡng giá trị hợp lý (plausibility bounds)
  ↪ C3. Chạy kiểm thử xác minh (verification run)

Giai đoạn D - Mô tả dữ liệu trong phạm vi xác định (Gate D)
  ↪ D1. Phân phối biên từng cột (marginals)
  ↪ D2. Ghi chú quy trình sinh dữ liệu (generation process)
  ↪ D3. Kiểm tra trực quan & hệ quy chiếu không gian (visual/CRS check)

Rà soát tổng thể (Review): Xếp hạng rủi ro, quyết định đi tiếp hay lặp lại
```

Trình tự này là bất di bất dịch:). Việc chạy khám phá dữ liệu (EDA) tự phát trên các nguồn nhiều cột sẽ chỉ tạo ra những biểu đồ không phục vụ được quyết định nào và vô tình đóng khung lược đồ dữ liệu theo bất cứ thứ gì biểu đồ đầu tiên tình cờ hiển thị.

---

## 3. Giai đoạn A - Hiểu nghiệp vụ (Stage A - Domain Understanding)

**Mục tiêu:** Chuyển hóa cấu trúc nhật ký sự kiện rời rạc của LaDe thành hệ thống khái niệm rõ ràng, xác định đúng đối tượng mô tả của từng luồng dữ liệu và phạm vi quyết định có thể hỗ trợ.

### A1. Từ điển thuật ngữ (Glossary) - `documents/planning/domain/glossary.md`
* **Đầu vào:** `data/documents/LaDe.md`, bài báo gốc mục §3–4, và tài liệu tham khảo nghiệp vụ bên ngoài.
* **Quy trình thực hiện:** Lập một mục giải thích cho từng thuật ngữ xuất hiện trong tài liệu và dữ liệu — bưu cục/trạm (`depot` / `网点`), nhân viên giao nhận (`courier`/`postman` / `快递员`), vận đơn (`waybill` / `运单`), gói hàng (`package` — thuật ngữ miền tham chiếu), vùng quan tâm (`AOI - Area of Interest`), vùng quản lý / ô lưới (`region` / `dipan` / `地盘`), khung giờ hẹn (`time window`), nhận đơn (`accept` / `接单`), lấy hàng (`pickup` / `揽收`), giao hàng (`delivery` / `签收`), thời gian dự kiến hoàn thành (`ETA`), tuyến đường (`route`), cùng các độ đo đánh giá trong bài báo gốc (`HR@3`, `KRC`, `LSD`, `ACC@30`).
* Mỗi mục từ phải đi kèm **nguồn trích dẫn (source)** và cờ xác nhận **`verified: yes/no`**. Cho phép ghi nhận các định nghĩa chưa kiểm chứng hoặc chỉ mang tính tham chiếu miền nhưng bắt buộc phải đánh dấu rõ — một định nghĩa chưa kiểm chứng nhưng có gắn cờ cảnh báo vẫn kiểm soát được, còn một định nghĩa mặc định sai lệch thì không.

**Tiêu chí hoàn thành (`Done when`):** Mọi lớp mã định danh (`ID`) và phân loại xuất hiện trong 6 bảng dữ liệu (`order_id`, `aoi_id`, `region_id`, `courier_id`, `delivery_user_id`, `postman_id`, `from_dipan_id`, `osm_id`, `aoi_type`, `typecode`) đều có một mục giải thích rõ đối tượng mà nó đại diện (hoặc ghi rõ nếu chỉ là khóa ẩn danh).

### A2. Cấu trúc sự kiện theo từng luồng nhật ký (Event-Log Structure per Stream) - `documents/planning/domain/package-journey.md`
* **Lưu ý phạm vi dữ liệu:** LaDe không lưu trữ vòng đời vận chuyển khép kín của một gói hàng từ lúc thu gom (`pickup`) đến lúc giao (`delivery`), cũng không ghi lại thứ tự di chuyển vật lý từng bước của gói hàng. Thay vào đó, mỗi dòng dữ liệu là một bản ghi sự kiện độc lập phản ánh trạng thái tác nghiệp của shipper trên từng luồng riêng biệt.
* **Quy trình thực hiện:** Phân rã và gắn từng cột dữ liệu vào đúng vai trò trong **4 luồng cấu trúc** của bộ dữ liệu:
  1. **Luồng sự kiện giao hàng (`delivery_all`, `delivery_traj_pkl`):** Thông tin đơn & đích đến (`order_id`, tọa độ đích, `aoi_id`) $\rightarrow$ mốc nhận đơn (`accept_time` / `receipt_time` kèm GPS thiết bị) $\rightarrow$ mốc bấm hoàn tất giao (`delivery_time` / `sign_time` kèm GPS thiết bị).
  2. **Luồng sự kiện lấy hàng (`pickup_all`, `pickup_traj_pkl`):** Thông tin điểm lấy & khung giờ hẹn (`time_window_start/end` hoặc `book_start_time/expect_got_time`) $\rightarrow$ mốc nhận lệnh (`accept_time` kèm GPS) $\rightarrow$ mốc bấm hoàn tất lấy (`pickup_time` / `got_time` kèm GPS).
  3. **Luồng viễn trắc quỹ đạo (`traj_20s`):** Chuỗi ping vị trí của thiết bị shipper (`postman_id`, `gps_time`, `lat`, `lng`) theo nhịp ~20 giây trong ngày `ds` (độc lập khóa với 2 luồng trên).
  4. **Dữ liệu tĩnh hạ tầng đường bộ (`roads.csv`):** Thuộc tính hình học và phân cấp đoạn đường (`osm_id`, `fclass`, `oneway`, `bridge`, `tunnel`, `geometry`).
* **Cấu trúc mô tả mỗi luồng trong tài liệu:** Đối tượng trung tâm (`Actor`), các mốc thời gian (`timestamp columns`), các cột không gian (`location columns`), và nhóm thuộc tính ngữ cảnh / siêu dữ liệu (`context / metadata`).

**Tiêu chí hoàn thành (`Done when`):** Toàn bộ các cột của cả 6 bảng cốt lõi đều được phân loại rõ ràng vào một luồng sự kiện hoặc nhóm `context / metadata`. Không để sót bất kỳ cột nào chưa gắn nhãn, và không suy diễn nối chuỗi `pickup -> delivery` thành một vòng đời gói hàng duy nhất.

### A3. Tác nhân & bài toán ra quyết định được hỗ trợ (Actors & Supported Decisions) - `documents/planning/domain/roles-decisions.md`
Nhóm dự án không vận hành một doanh nghiệp logistics thực tế nên không giả định các phòng ban ngoài phạm vi dữ liệu; mục này chỉ xác định các **tác nhân có điểm chạm trực tiếp với dữ liệu LaDe** để làm căn cứ định hình bài toán ở bước `A4`:
* **Quy trình thực hiện:** Xác định các nhóm tác nhân / chức năng hệ thống có thể khai thác trực tiếp dữ liệu quan sát được:
  1. **Khách hàng / Hệ thống thông báo đơn hàng:** Cần ước lượng thời gian nhận hàng dự kiến (`ETA`) và cảnh báo nguy cơ đơn bị dời sang ngày hôm sau (`rollover`) ngay tại thời điểm đơn được tiếp nhận (`accept_time`).
  2. **Shipper / Hệ thống gợi ý lộ trình ca làm việc:** Cần gợi ý thứ tự ghé điểm tối ưu cho tập đơn đã nhận trong ca `(courier_id, ds)` để giảm tổng thời gian di chuyển trên mạng lưới đường thực tế và hạn chế trễ khung giờ hẹn lấy hàng (`time_window_end`).
  3. **Chuyên viên phân tích vận hành vùng (mức quan sát vĩ mô):** Đánh giá mật độ tải công việc theo ca (`workload`), độ lệch tiếp cận điểm đích (`AOI offset`) và tác động của hạ tầng đường bộ theo từng thành phố.
* Với mỗi tác nhân, ghi rõ: quyết định cần hỗ trợ, tần suất ra quyết định (`cadence`: tại thời điểm nhận đơn / theo ca làm việc / phân tích ngoại tuyến), trường dữ liệu đầu vào thực có, và **hệ quả khi dự đoán sai** (sai lệch thời gian cam kết với khách, tăng quãng đường chạy rỗng hoặc vi phạm khung giờ hẹn lấy hàng).

**Tiêu chí hoàn thành (`Done when`):** Mỗi tác nhân có ít nhất 1 quyết định gắn với dữ liệu thực tế của LaDe và tần suất thực hiện cụ thể (`per order`, `per shift`, hoặc `offline`), không dựa trên dữ liệu giả định ngoài bộ nguồn.

### A4. Danh sách bài toán ML ứng viên (Candidate ML task register) - `documents/planning/domain/task-register.md`
* **Kế thừa từ `A3` và bài báo LaDe (§4):** Mỗi quyết định có thể hỗ trợ bằng mô hình học máy trở thành một dòng trong bảng đăng ký — bao gồm: tên bài toán, quyết định được phục vụ, nguồn dữ liệu yêu cầu, trạng thái mức độ đầy đủ của dữ liệu (đã có bằng chứng kiểm chứng hoặc ghi `unknown`), độ khó dự kiến, và các câu hỏi mở cần kiểm tra ở Giai đoạn B–C.
* **Các nhóm bài toán trọng tâm đưa vào danh sách theo dõi:**
  * Các bài toán chuẩn trong bài báo LaDe (§4): dự đoán thứ tự ghé điểm tiếp theo (`Next-Stop Prediction`) và dự đoán thời gian hoàn thành (`ETA Prediction`).
  * Các hướng mô hình hóa phù hợp với cấu trúc dữ liệu của nhóm: (1) Dự báo ETA động & rủi ro dời đơn sang ngày hôm sau cho khách hàng trên `delivery_all` + `pickup_all` + `roads.csv`, và (2) Tối ưu thứ tự phục vụ điểm dừng bằng mạng Attention dựa trên chi phí mạng lưới đường thực tế (`roads.csv`).
* **Không phân tầng ưu tiên, không cam kết sớm, không ấn định thời hạn:** Danh sách này được giữ ở trạng thái mở trong suốt Phase 1. Việc chốt kiến trúc và cam kết mô hình chỉ thực hiện sau khi qua cổng kiểm duyệt chất lượng dữ liệu (`Gate C/D`).

**Tiêu chí hoàn thành (`Done when`):** Danh sách bao gồm đầy đủ các bài toán trong bài báo LaDe (§4) cùng các bài toán xuất phát từ `A3`, có ghi rõ nguồn dữ liệu cần dùng và các giả định cần kiểm chứng.

### A5. Nhật ký ràng buộc nghiệp vụ & giới hạn dữ liệu (Domain & Data Constraint Log) - `documents/planning/domain/constraints.md`
Tập hợp các sự thật giới hạn phạm vi suy luận và mô hình hóa, mỗi mục đều gắn nguồn kiểm chứng (`script`, `paper §`, hoặc báo cáo kiểm toán):

* **Khung giờ hẹn chỉ tồn tại ở chiều lấy hàng:** Hai cột `time_window_start` và `time_window_end` chỉ có trong `pickup`, vắng mặt hoàn toàn ở `delivery`. Do đó, bài toán tuân thủ khung giờ hẹn (`SLA adherence`) chỉ áp dụng cho chiều lấy hàng; chiều giao hàng phải định nghĩa mục tiêu riêng (tổng thời gian hoàn tất `delivery_time - accept_time` và phân loại hoàn tất trong ngày vs. dời sang ngày hôm sau).
* **Tách biệt sự kiện đơn hàng nhưng gộp được theo ca làm việc:** Hai bảng `delivery_all` và `pickup_all` trùng tới `4,488,810` giá trị `order_id` do cơ chế đánh số thứ tự tự tăng độc lập ở từng bảng, không phải chuỗi `lấy -> giao` của cùng một kiện hàng (cấm join hai bảng trên `order_id`). Tuy nhiên, hai bảng dùng chung không gian định danh `courier_id` (trùng `4,874 / 4,877` shipper giao, đạt `99.9%`) và ngày `ds`, nên gộp được theo ca `(courier_id, ds)` để tính tổng tải công việc (`active_workload`) và rổ điểm dừng của shipper.
* **Hai nhánh dữ liệu cô lập hoàn toàn về định danh, hệ tọa độ và cửa sổ thời gian:**
  1. **Nhánh nhật ký toàn cảnh (`delivery_all`, `pickup_all`):** Phủ `184` ngày (tháng 5–10) trên cả `5` thành phố, dùng mã định danh số nguyên và tọa độ địa lý thật WGS84. Khi quy đổi sang `EPSG:3857` tại Trùng Khánh (`X=[11.41M, 12.96M] m`, `Y=[3.31M, 4.85M] m`), dữ liệu khớp trực tiếp lên mạng lưới đường bộ `roads.csv` (`X=[11.73M, 12.21M] m`, `Y=[3.33M, 3.73M] m`).
  2. **Nhánh quỹ đạo trích mẫu (`delivery_traj_pkl`, `pickup_traj_pkl`, `traj_20s`):** Chỉ phủ `31` ngày (`ds` từ `321` đến `420`, riêng `delivery_traj_pkl` chỉ có `3` thành phố là Hàng Châu, Thượng Hải, Trùng Khánh), toàn bộ khóa ID đều băm MD5 32 ký tự và không có bất kỳ bản ghi nào trùng `order_id` hay `aoi_id` với nhánh toàn cảnh (`0.00%`). Ngoài ra, chỉ `41.4%` shipper giao và `10.8%` shipper lấy trong `*_traj_pkl` xuất hiện trong `traj_20s`.
  3. **Ranh giới không gian:** Tọa độ nhánh quỹ đạo đã bị dời/xoay trục ẩn danh (thậm chí khác gốc ngay giữa `delivery_traj_pkl` với `Y < 0` và `traj_20s` với `lat > 0`), nên **tuyệt đối không** chồng trực tiếp tọa độ nhánh quỹ đạo lên `roads.csv` hay tính khoảng cách chéo sang nhánh `*_all`.
* **Phân hóa tỷ lệ khuyết GPS & thiếu dữ liệu tốc độ đường bộ:**
  * `delivery_all` có độ phủ GPS gần như trọn vẹn (`accept_gps` chỉ thiếu `0.08%`, `delivery_gps` thiếu `0.00%`).
  * `pickup_all` khuyết `45.34%` GPS lúc nhận đơn và `29.22%` GPS lúc lấy hàng (trạng thái khuyết thiếu cần giữ làm đặc trưng hoặc xử lý riêng, không xóa dòng).
  * Nhánh `*_traj_pkl` khuyết `100.00%` tọa độ ký nhận (`sign_lat/lng`) ở chiều giao và `100.00%` tọa độ nhận lệnh (`accept_gps`) ở chiều lấy.
  * Cột `roads["maxspeed"]` khuyết `98.7%` (`NaN`), nên thời gian di chuyển trên cạnh đường phải ước lượng từ chiều dài hình học `length_m` chia cho vận tốc giả định/hiệu chỉnh theo cấp đường `fclass`.
* **Độ lệch giữa nhật ký bấm app và hành vi vật lý:** Các mốc thời gian/tọa độ hoàn tất phản ánh thời điểm shipper thao tác xác nhận trên thiết bị (dễ nhiễu do xác nhận hàng loạt, độ trễ đồng bộ `gps_lag`, hoặc hoàn tất tại điểm tập kết dưới chân dốc thay vì tọa độ đích `Gate/Post offset` như ghi nhận trên `11.77%` đơn tại Trùng Khánh).
* **Chênh lệch quy mô giữa các thành phố:** Sản lượng đơn giữa các đô thị chênh lệch tới cả bậc độ lớn (Cát Lâm chỉ có `31,415` dòng giao hàng so với Hàng Châu `1,861,600` và Thượng Hải `1,483,864`), nên đánh giá mô hình cần tách theo thành phố hoặc lấy Trùng Khánh (`931,351` đơn giao) làm địa bàn chuẩn thay vì chỉ báo cáo trung bình gộp.

---

**Điều kiện mở cổng Giai đoạn A (`Gate A`):** Đủ 5 tệp tài liệu (`glossary.md`, `package-journey.md`, `roles-decisions.md`, `task-register.md`, `constraints.md`); 100% cột của 6 bảng dữ liệu đã được gắn nhãn luồng; và toàn bộ định nghĩa/ràng buộc chưa chạy script kiểm chứng đều được đánh dấu rõ trạng thái chờ xác minh ở Giai đoạn B–C[cite: 4].

---

## 4. Giai đoạn B - Kiểm kê & đối soát nguồn dữ liệu (Stage B - Inventory & Reconciliation)

**Mục tiêu:** Nắm chắc danh mục toàn bộ tệp dữ liệu hiện có, xác minh tính toàn vẹn vật lý và chốt rõ bản sao nào được dùng làm nguồn chuẩn cho từng mục đích.

### B1. Bảng kê tệp & mã kiểm tra toàn vẹn (File manifest + checksums) - `data/manifest/raw.sha256`
* **Quy trình thực hiện:** Duyệt toàn bộ cây thư mục `data/raw/` (gồm 14 tệp thuộc 4 thư mục chính `delivery/`, `pickup/`, `data_with_trajectory_20s/`, `road-network/` và 3 tệp bản cắt trích mẫu ở thư mục gốc / `others/`), ghi nhận cho từng tệp: đường dẫn, dung lượng (`bytes`), mã băm `sha256`, số dòng, số cột, định dạng/ký tự phân tách và kiểu nén. Script phải đọc theo luồng (`streaming` / `chunksize`) để không tràn RAM và xuất kết quả thành `manifest.csv` kèm tệp kiểm tra `raw.sha256`.
* **Mục đích theo CRISP-ML(Q) §3.1.4 (*Kiểm soát phiên bản dữ liệu*):** Đảm bảo khả năng tái lập kết quả giữa các máy trong nhóm và phát hiện ngay nếu tệp bị tải thiếu hoặc lỗi giải nén.

**Tiêu chí hoàn thành (`Done when`):** Mọi tệp dưới `data/raw/` đều có một dòng trong bảng kê và lệnh kiểm tra `sha256sum -c` chạy thông qua không báo lỗi.

### B2. Chốt nguồn dữ liệu chuẩn (Source-of-truth decision) - `documents/planning/data/source-of-truth.md`
Kho dữ liệu gốc hiện tổ chức thành **hai nhánh độc lập**, một **bảng hạ tầng tĩnh** và **nhóm tệp trích mẫu dư thừa ở thư mục gốc**:

| Nhóm nguồn dữ liệu | Tệp nguồn | Số dòng gốc | Cửa sổ thời gian (`ds`) & Đặc điểm |
| :--- | :--- | ---: | :--- |
| **Nhánh nhật ký toàn cảnh** | `delivery/*.csv` (5 tệp) | 4,514,661 | `ds` dạng `MMDD` (`501`–`1031`), `184` ngày; ID số nguyên, tọa độ WGS84 |
| **Nhánh nhật ký toàn cảnh** | `pickup/*.csv` (5 tệp) | 6,136,147 | `ds` dạng `MMDD` (`501`–`1031`), `184` ngày; ID số nguyên, tọa độ WGS84 |
| **Nhánh quỹ đạo trích mẫu** | `data_with_trajectory_20s/delivery_five_cities.pkl.xz` | 934,299 | `ds` số nguyên (`321`–`331` & `401`–`420`), `31` ngày; ID băm MD5 (chỉ phủ 3 thành phố) |
| **Nhánh quỹ đạo trích mẫu** | `data_with_trajectory_20s/pickup_five_cities.pkl.xz` | 1,123,309 | `ds` số nguyên (`321`–`331` & `401`–`420`), `31` ngày; ID băm MD5 |
| **Nhánh quỹ đạo trích mẫu** | `data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl.xz` | 51,122,257 | `ds` số nguyên (`321`–`420`), `31` ngày (`51,122,253` ping sạch sau lọc tọa độ nhiễu) |
| **Hạ tầng đường bộ tĩnh** | `road-network/roads.csv` | 531,280 | Mạng lưới đường OSM (`12` cột gốc / `11` cột sạch), hệ mét phẳng `EPSG:3857` |
| **Bản cắt trích mẫu (loại bỏ)** | 3 tệp ở thư mục gốc / `others/` (`delivery_five_cities.csv`, `pickup_five_cities.csv`, `courier_detailed_trajectory.zip`) | 472,419 / 531,115 / 8,888,199 | `ds` số nguyên (`318`–`331` & `401`), lát cắt `15` ngày ở thư mục gốc Hugging Face |

**Hai kết luận bắt buộc phải ghi nhận và tuân thủ:**
1. **Nhóm 3 tệp bản cắt ở thư mục gốc (`others/`) không phải tập con thuần túy của các tệp `.pkl.xz`:** Hai nhóm chỉ giao nhau `12` ngày (`321`–`331`, `401`); nhóm trích mẫu gốc có riêng ngày `318`–`320` còn `.pkl.xz` có riêng ngày `402`–`420`. Đây là hai lần trích xuất độc lập; nhóm thống nhất loại bỏ hoàn toàn 3 tệp ở thư mục gốc để tránh trùng lặp và nhiễu phiên bản.
2. **Nhánh nhật ký toàn cảnh (`184` ngày) và nhánh quỹ đạo (`31` ngày) nằm ở hai cửa sổ thời gian và không gian định danh tách biệt:** Mọi bài toán theo chuỗi thời gian, chia tập huấn luyện/kiểm thử (`train/val/test split`) hoặc huấn luyện mô hình đều phải đặt trên nhánh CSV toàn cảnh (`delivery_all`, `pickup_all`) kết hợp `roads.csv`. Nhánh `.pkl.xz` chỉ là lát cắt ngắn hạn phục vụ kiểm toán hành vi viễn trắc và đặc trưng mất sóng GPS.

**Xác minh trục thời gian `ds`:** Cột `ds` trong CSV (`501`–`1031`, tháng 5–10) và `ds` số nguyên trong Pickle (`318`–`420`, tháng 3–4) thuộc hai giai đoạn khác nhau và không có khóa giao nhau (`0.00%` trùng `order_id`), do đó hai trục thời gian này được xác nhận là **độc lập, không ánh xạ chéo**.

**Tiêu chí hoàn thành (`Done when`):** Có bảng tổng hợp nêu rõ từng nguồn được cấp quyền làm *nguồn chuẩn (authoritative)* cho mục đích gì và chốt văn bản kết luận về sự tách biệt của trục thời gian `ds`.

### B3. Kiểm chứng khóa liên kết (Key validation) - `documents/planning/data/key-validation.md`
Mỗi phép kiểm tra phải được thực thi bằng một script đọc-chỉ (chạy theo lô hoặc trên lát cắt mẫu qua `--config`) và lưu kết quả bằng chứng ra tệp; tuyệt đối không suy đoán bằng lập luận thuần túy.

| Mã kiểm tra | Giả thuyết cần kiểm chứng | Hệ quả nếu thất bại / bẫy kỹ thuật |
| :--- | :--- | :--- |
| **K1** | Tính duy nhất của `order_id` trong từng bảng và mức độ giao nhau giữa `delivery_all` với `pickup_all` | Mặc dù hai bảng trùng tới `4,488,810` số `order_id`, đây là hiệu ứng đánh số thứ tự tự tăng độc lập từ đầu ở mỗi bảng, không phải chuỗi `lấy -> giao` của cùng một kiện hàng (**cấm join** hai bảng trên `order_id`) |
| **K2** | Liên kết định danh shipper: `courier_id` (CSV) $\leftrightarrow$ `postman_id` (quỹ đạo), và `delivery_user_id` (`*_traj_pkl`) $\leftrightarrow$ `postman_id` (`traj_20s`) | Không thể nối giữa nhánh CSV (ID số nguyên) và quỹ đạo (ID băm MD5); chỉ nối hợp lệ nội bộ trong nhánh quỹ đạo qua khóa MD5 (`delivery_user_id == postman_id`), đồng thời dùng chung `(courier_id, ds)` nội bộ nhánh CSV (`99.9%` trùng shipper giao) |
| **K3** | Liên kết vùng quản lý: `region_id` (CSV) $\leftrightarrow$ `from_dipan_id` (Pickle) | Hai hệ mã hóa khác nhau (số nguyên vs. băm MD5); không thể ghép trực tiếp thuộc tính vùng giữa hai nhánh |
| **K4** | Liên kết cụm điểm đến & phân loại: `aoi_id` và `aoi_type` (số nguyên, ví dụ `14`) $\leftrightarrow$ `aoi_id` và `typecode` (chuỗi băm MD5) | Tách biệt hoàn toàn không gian `aoi_id` giữa hai nhánh (`0.00%` trùng); nội bộ nhánh CSV có `24,536` `aoi_id` xuất hiện ở cả hai chiều giao và lấy |
| **K5** | Ánh xạ tên thành phố: tiếng Anh (`Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`) $\leftrightarrow$ tiếng Trung (`重庆市`, `杭州市`, `上海市`, `烟台市`, `吉林市`) | Bắt buộc chuẩn hóa qua cột ánh xạ tĩnh `city_std` để lọc và đối chiếu đúng dữ liệu theo từng thành phố giữa các bảng sự kiện và `roads.csv` |
| **K6** | Kiểm tra dòng trùng lặp hoàn toàn hoặc trùng cặp `(order_id, ds)` trong cùng một nguồn | Phát hiện lỗi nhân bản bản ghi khi gộp tệp, tránh tính sai sản lượng đơn theo ca |

**Tiêu chí hoàn thành (`Done when`):** Mọi dòng `K1`–`K6` đều có kết luận rõ ràng (`joins` / `does not join` / `false collision - do not join`) kèm đường dẫn tới script và tệp kết quả kiểm chứng.

### B4. Ma trận độ phủ dữ liệu (Coverage matrix) - `documents/planning/data/coverage.md`
* **Quy trình thực hiện:** Thống kê chéo `Nguồn dữ liệu × Thành phố (city_std) × Số ngày (ds) × Số dòng`, kèm tỷ lệ khuyết thiếu (`Null / NaN %`) trên các cột tọa độ GPS, mốc thời gian trọng yếu và các thuộc tính trên `roads.csv` (`maxspeed`, `name`, `ref`).
* **Các điểm đặc thù cần khóa bằng số liệu:** Sự chênh lệch quy mô giữa các thành phố (`Jilin` chỉ có `31,415` dòng giao hàng so với `Hangzhou` `1,861,600`), việc `delivery_traj_pkl` chỉ phủ `3` thành phố (`Hangzhou`, `Shanghai`, `Chongqing`) dù tên tệp ghi `five_cities`, và sự phân hóa tỷ lệ khuyết GPS giữa `delivery_all` (`0.08%` / `0.00%`) với `pickup_all` (`45.34%` / `29.22%`).

**Tiêu chí hoàn thành (`Done when`):** Ma trận chỉ rõ với từng bài toán ứng viên trong danh sách `A4`, nguồn dữ liệu tương ứng có đủ độ phủ về thành phố, số ngày và tọa độ hay không — làm cơ sở bằng chứng để chốt phạm vi triển khai và loại bỏ các mục tiêu bất khả thi ở cuối Giai đoạn 1.

---

**Điều kiện mở cổng Giai đoạn B (`Gate B`):** Đủ bộ 4 sản phẩm kiểm kê (`data/manifest/raw.sha256`, `source-of-truth.md`, `key-validation.md`, `coverage.md`); toàn bộ quy tắc nối bảng (`K1`–`K6`) và giới hạn trục thời gian `ds` đã có bằng chứng script lưu tệp, sẵn sàng làm đầu vào đóng băng lược đồ tại Giai đoạn C.

---

## 5. Giai đoạn C - Hợp đồng dữ liệu & yêu cầu chất lượng (Stage C - Contract & Requirements)

**Mục tiêu:** Đóng băng một lược đồ dữ liệu (`schema`) đủ chặt chẽ và tường minh để các thành phần phía sau (tiền xử lý, dựng đồ thị đường, trích xuất đặc trưng mô hình) có thể lập trình bám sát theo, đồng thời làm chuẩn kiểm định chất lượng dữ liệu đầu vào.

### C1. Hợp đồng dữ liệu (Data contract) - `documents/planning/data/contract.md`
* **Quy trình thực hiện:** Đặc tả chi tiết **theo từng nguồn trong 6 bảng cốt lõi và theo từng cột**: tên cột chuẩn hóa, kiểu dữ liệu (`dtype`), đơn vị đo, ngữ nghĩa vận hành (kế thừa từ `A1`/`A2`), khả năng khuyết giá trị (`nullability`), vai trò khóa (`key role` — ghi rõ cột nào được phép nối, cột nào cấm nối), và nguồn gốc xuất xứ (`provenance`). Đây là hiện thực hóa mục **CRISP-ML(Q) §3.1.5 (*Yêu cầu dữ liệu dưới dạng lược đồ*)**.
* Tài liệu này cần được ổn định sớm và chỉ được thay đổi thông qua phiên bản sửa đổi có ghi nhận rõ lý do.
* **Các quy ước kỹ thuật bắt buộc phải ghi rõ trong hợp đồng:**
  * **Ba không gian tọa độ và quy tắc đọc riêng biệt:**
    1. *Nhánh nhật ký toàn cảnh (`delivery_all`, `pickup_all`):* Tọa độ địa lý WGS84 độ thập phân (lọc thô trong dải `[15.0, 140.0]` để loại giá trị `0.0`), quy đổi sang hệ mét phẳng **Web Mercator (`EPSG:3857`)** khi tính khoảng cách hoặc chiếu lên mạng đường.
    2. *Hạ tầng đường bộ tĩnh (`roads.csv`):* Hệ mét phẳng `EPSG:3857`, hình học `geometry` lưu dạng chuỗi WKT `LINESTRING`. Khi đọc tệp gốc (`12` cột) bắt buộc tách tối đa `11` dấu phẩy để không làm gãy chuỗi tọa độ; sau chuẩn hóa còn `11` cột (loại bỏ `maxspeed` do khuyết gần như toàn bộ, chuyển `name` và `ref` thành cờ nhị phân `has_name`, `has_ref`, ánh xạ `city` sang `city_std`).
    3. *Nhánh quỹ đạo trích mẫu (`*_traj_pkl`, `traj_20s`):* Hệ mét phẳng cục bộ đã xoay/dời trục ẩn danh (hai nhóm bảng lệch gốc tọa độ với nhau, trong đó `*_traj_pkl` có tung độ `Y` âm nên chỉ lọc nhiễu `!= 0.0`, còn `traj_20s` nằm ở miền dương nên lọc `lat > 1000.0 & lng > 1000.0`).
  * **Định dạng trục ngày `ds` và chuỗi thời gian khuyết năm:** Cột `ds` mang hai định dạng khác nhau (`MMDD` từ `501`–`1031` ở nhánh CSV vs. số nguyên `321`–`420` ở nhánh Pickle). Toàn bộ cột thời gian gốc có dạng `MM-DD HH:MM:SS` không kèm năm; bộ phân tích (`parser`) thống nhất gắn tiền tố năm tham chiếu `2022-` để chuyển về kiểu `datetime64`.
  * **Chuẩn hóa địa danh:** Toàn bộ cột tên thành phố gốc (`city`, `from_city_name`) được ánh xạ về một cột phân loại thống nhất `city_std` gồm 5 giá trị (`Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`).

**Tiêu chí hoàn thành (`Done when`):** Một thành viên bất kỳ có thể viết bộ đọc và chuẩn hóa dữ liệu (`parser`) hoàn chỉnh chỉ dựa vào tài liệu này mà không cần mở tệp dữ liệu gốc để dò đoán.

### C2. Ngưỡng giá trị hợp lý (Plausibility bounds) - `documents/planning/data/requirements.md`
* **Theo chuẩn CRISP-ML(Q):** Các ngưỡng kiểm tra phải bao quát được toàn bộ biến động thực tế của vận hành giao nhận đồng thời loại bỏ được các giá trị phi vật lý hoặc lỗi ghi nhận. Các nhóm quy tắc bắt buộc phải định nghĩa:
  * **Thời lượng & độ trễ sự kiện (`Duration`):** `delivery_time > accept_time` (chiều giao) và `pickup_time > accept_time` (chiều lấy), thời lượng phải dương (`> 0`). **Ngoại lệ bắt buộc:** Cho phép đơn vắt qua đêm hoặc hoàn tất sang ngày hôm sau (`overnight/multi-day rollover`) — không dùng ngưỡng cắt cứng theo ngày dương lịch `ds`, chỉ chặn giá trị âm hoặc vượt ngưỡng treo đơn bất thường (ví dụ `> 7 ngày`). Trên `traj_20s`, loại bước nhảy vận tốc phi lý `> 100 m/s`.
  * **Khung giờ hẹn (`Time windows`):** `time_window_start < time_window_end` (chỉ áp dụng cho `pickup_all` và `pickup_traj_pkl`; lưu ý `accept_time` có thể xảy ra trước `time_window_start` với các đơn đặt hẹn trước).
  * **Tọa độ không gian (`Coordinates`):** Tách luật theo từng nhánh — nhánh CSV kiểm tra tọa độ nằm trong hộp bao địa lý chi tiết (`city bounding box`) của từng thành phố `city_std`; nhánh quỹ đạo áp dụng đúng ngưỡng từng bảng như quy định tại `C1`. **Lưu ý nghiệp vụ:** Khoảng lệch giữa tọa độ điểm đích và tọa độ bấm hoàn tất (`Gate/Post offset` vượt bán kính chuẩn `R_prior` của AOI) là đặc trưng địa hình thực tế, **không** xếp vào dữ liệu lỗi.
  * **Tính hợp lệ thời gian (`Temporal`):** Giá trị `ds` nằm trong cửa sổ hợp lệ của từng nguồn (`501`–`1031` hoặc `321`–`420`); chuỗi thời gian sau khi ghép năm `2022-` không phát sinh giá trị lỗi `NaT` ở các cột mốc sự kiện chính.
  * **Lực lượng & mức khuyết cho phép (`Cardinality & Expected Nullability`):** `courier_id` / `postman_id` ổn định theo thành phố; `aoi_id` ổn định qua các ngày; phân định rõ các cột khuyết theo thiết kế dữ liệu (`accept_gps` trong `pickup_all`, `sign_lat/lng` trong `delivery_traj_pkl`, `accept_gps` trong `pickup_traj_pkl`) để không đánh dấu nhầm thành dòng hỏng.

**Tiêu chí hoàn thành (`Done when`):** Mọi cột được liệt kê trong `C1` đều có một quy tắc kiểm tra rõ ràng hoặc một ghi chú giải thích tường minh (`unbounded - lý do` / `nullable by design - lý do`).

### C3. Chạy kiểm thử xác minh (Verification run) - `documents/planning/data/quality-report.md`
* **Quy trình thực hiện:** Áp dụng bộ quy tắc ở `C2` lên một lát cắt mẫu (ví dụ 1 ngày hoặc lát cắt theo thành phố `Chongqing` thông qua cờ `--config --sample` để đảm bảo giới hạn RAM). Xuất thống kê số dòng đạt/vi phạm (`pass/fail counts`) theo từng quy tắc, đồng thời tách và lưu toàn bộ bản ghi vi phạm vào `data/processed/quarantine/` để kiểm tra thủ công.
* **Nguyên tắc cách ly dữ liệu (`Quarantine — cấm xóa ngầm`):** Mục CRISP-ML(Q) §3.1.5 yêu cầu các bản ghi không đạt chuẩn phải được lưu giữ riêng thay vì âm thầm `dropna()`, nhằm giúp nhóm theo dõi được hiện tượng dịch chuyển phân phối, mất sóng GPS cục bộ hoặc lỗi đồng bộ thiết bị.

**Tiêu chí hoàn thành (`Done when`):** Báo cáo nêu rõ trên từng nguồn dữ liệu có bao nhiêu phần trăm bản ghi vi phạm từng quy tắc, phân tách rõ đâu là khuyết thiếu cấu trúc đã biết và đâu là nhiễu bất thường thực sự, kèm kết luận tỷ lệ lỗi đó có làm mất tính khả dụng của nguồn dữ liệu đối với các bài toán ở `A4` hay không.

---

**Điều kiện mở cổng Giai đoạn C (`Gate C`):** Bộ 3 tài liệu (`contract.md`, `requirements.md`, `quality-report.md`) đã được khóa phiên bản; dữ liệu vi phạm đã được phân luồng vào `data/processed/quarantine/` và lược đồ sạch sẵn sàng cho bước mô tả thống kê phạm vi hẹp ở Giai đoạn D.

---

## 6. Giai đoạn D - Mô tả dữ liệu trong phạm vi xác định (Stage D - Scoped Description)

**Điều kiện tiên quyết:** Chỉ bắt đầu sau khi hoàn tất kiểm thử `C3` và mở cổng `Gate C`. Phạm vi mô tả trong giai đoạn này được thu hẹp có chủ đích nhằm phục vụ trực tiếp các bài toán đã đăng ký ở `A4`, tránh sa đà vào phân tích thăm dò tự phát.

### D1. Thống kê phân phối biên từng cột (Marginals only) - `documents/planning/data/marginals.md`
* **Quy trình thực hiện:** Chạy thống kê đơn biến (đọc-chỉ theo lô hoặc trên lát cắt mẫu `--sample` / địa bàn chuẩn `Chongqing`) cho từng cột trong 6 bảng cốt lõi sau khi đã áp dụng bộ quy tắc làm sạch của `C1`–`C2`. Ghi nhận: số lượng bản ghi hợp lệ (`count`), tỷ lệ khuyết thiếu (`null %`), giá trị nhỏ nhất/lớn nhất (`min/max`), các mốc phân vị (`P25`, `P50`, `P75`, `P90`) đối với biến số/thời lượng, và lực lượng giá trị duy nhất (`cardinality`) đối với biến định danh/phân loại.
* **Kỷ luật phạm vi:** Tuyệt đối **chưa** chạy phân tích tương quan chéo nhiều biến (`cross-feature exploration`) ở bước này — tập đặc trưng đầu vào phải được lựa chọn dựa trên bài toán ra quyết định trong danh sách `A4`, không chọn theo những gì tình cờ thấy tương quan trên biểu đồ.

**Tiêu chí hoàn thành (`Done when`):** Mọi cột thuộc 6 bảng trong `contract.md` đều có bảng thống kê phân phối biên lưu thành tệp (`marginals.md` / `.csv`), phân tách rõ thống kê giữa các thành phố (`city_std`) để tránh bị chi phối bởi các đô thị có sản lượng lớn.

### D2. Ghi chú quy trình sinh dữ liệu & cơ chế nhiễu (Generation-process notes) - `documents/planning/data/generation-process.md`
* **Quy trình thực hiện:** Với từng nhóm trường dữ liệu trọng yếu, mô tả ngắn gọn cơ chế vận hành/kỹ thuật đã tạo ra dữ liệu đó và các tác nhân thực tế có thể làm sai lệch giá trị ghi nhận. Các cơ chế đặc trưng của LaDe cần ghi nhận rõ gồm:
  * **Mất sóng GPS & khuyết dữ liệu thiết kế:** Tín hiệu định vị bị ngắt quãng trong khu vực đô thị mật độ cao hoặc bị ẩn đi theo cấu trúc trích xuất của từng bảng (`accept_gps`, `pickup_gps`, `sign_lat/lng`).
  * **Độ trễ đồng bộ & thao tác xác nhận hàng loạt (`gps_lag` & `batching`):** Thời điểm shipper bấm xác nhận trên thiết bị (`PDA/App`) có thể lệch so với thời điểm chốt tọa độ GPS, hoặc shipper gom nhiều đơn tại cùng tòa nhà/cổng khu dân cư rồi bấm hoàn tất hàng loạt cùng một giây.
  * **Sai lệch điểm tập kết do địa hình (`Gate/Post offset`):** Tại các đô thị địa hình dốc và phân tầng phức tạp như Trùng Khánh, shipper thường dừng giao tại cổng khu dân cư, chốt bảo vệ hoặc tủ nhận hàng dưới chân dốc thay vì di chuyển tới đúng tọa độ tâm tòa nhà đích (`lat`, `lng`).
  * **Trễ nhận đơn & đơn vắt qua ngày (`Late accept` & `Overnight rollover`):** Đơn hàng được phân bổ từ cuối ngày trước nhưng hoàn tất vào ngày hôm sau, tạo đuôi phân phối thời gian dài.
  * **Rớt gói tin viễn trắc & khuyết thuộc tính đường bộ:** Chuỗi ping `traj_20s` bị gián đoạn khoảng cách thời gian (`> 25s`), trong khi `roads.csv` khuyết gần như toàn bộ cột tốc độ giới hạn `maxspeed`.

**Tiêu chí hoàn thành (`Done when`):** Mỗi trường hoặc nhóm trường trong `contract.md` đều có ghi chú ngắn gọn về nguồn gốc sinh dữ liệu và các kịch bản nhiễu tiềm ẩn, làm cơ sở thiết kế đặc trưng chống nhiễu ở giai đoạn tiền xử lý.

### D3. Kiểm tra trực quan & hệ quy chiếu không gian (CRS / visual check) - `documents/planning/data/crs-check.md`
* **Quy trình thực hiện:** Vẽ bản đồ đối chiếu tọa độ các điểm dừng giao/nhận của **một thành phố chuẩn (`Chongqing`)** chồng lên mạng lưới các đoạn đường `LINESTRING` của `roads.csv` (lưu ảnh kiểm chứng vào `documents/planning/data/crs-overlay-chongqing.png`).
* **Quy tắc hệ quy chiếu bắt buộc:**
  * Chỉ thực hiện phép chồng lớp trực tiếp giữa **nhánh nhật ký toàn cảnh (`delivery_all`, `pickup_all`)** — sau khi quy đổi từ WGS84 sang hệ mét phẳng `EPSG:3857` — với mạng lưới `roads.csv` (`EPSG:3857`).
  * **Không** chồng tọa độ của nhánh quỹ đạo (`*_traj_pkl`, `traj_20s`) lên `roads.csv` do nhánh này sử dụng hệ tọa độ mét phẳng cục bộ đã xoay/dời trục ẩn danh (chỉ kiểm tra tính liên tục nội bộ quỹ đạo trên mặt phẳng riêng của nó).
* **Giá trị tái sử dụng:** Phép kiểm tra này vừa là bằng chứng quyết định xác nhận tính khớp nối không gian giữa đơn hàng và đồ thị đường bộ, vừa tạo ra sản phẩm trực quan đầu tiên để nhóm hiển thị lên giao diện (`frontend` / dashboard) ở các giai đoạn sau.

**Tiêu chí hoàn thành (`Done when`):** Có tệp ảnh bản đồ chồng lớp `Chongqing` xác nhận các điểm giao/nhận nằm khớp trên cấu trúc mạng lưới đường bộ thực tế (không bị lệch trục hay sai tỷ lệ) kèm văn bản chốt kết luận hệ quy chiếu trong `crs-check.md`.

---

**Điều kiện mở cổng Giai đoạn D (`Gate D`):** Báo cáo chất lượng (`quality-report.md`), kết luận kiểm chứng hệ quy chiếu không gian (`crs-check.md` kèm ảnh trực quan) và ghi chú phân phối/quy trình sinh dữ liệu (`marginals.md`, `generation-process.md`) đã được hoàn thiện đầy đủ; tuyệt đối không mở rộng khám phá thêm ngoài các câu hỏi gắn trực tiếp với danh sách bài toán ở `A4`.

---

## 7. Sản phẩm đầu ra & Cổng rà soát tổng thể (Output Documents & Review Gate — §3.1.6)

Giai đoạn 1 chỉ được tính là hoàn thành khi toàn bộ các tệp tài liệu bên dưới đã được tạo lập đầy đủ và nhất quán chéo với nhau (không mâu thuẫn về tên cột, hệ quy chiếu hay quy tắc nối bảng):

* **Nhóm tài liệu Hiểu nghiệp vụ (`documents/planning/domain/`):**
  * `glossary.md` (`A1`), `package-journey.md` (`A2`), `roles-decisions.md` (`A3`), `task-register.md` (`A4`), `constraints.md` (`A5`).
* **Nhóm tài liệu Kiểm kê, Hợp đồng & Mô tả dữ liệu (`documents/planning/data/`):**
  * *Từ Giai đoạn B & C:* `source-of-truth.md` (`B2`), `key-validation.md` (`B3`), `coverage.md` (`B4`), `contract.md` (`C1`), `requirements.md` (`C2`), `quality-report.md` (`C3`).
  * *Từ Giai đoạn D:* `marginals.md` (`D1`), `generation-process.md` (`D2`), `crs-check.md` kèm ảnh kiểm chứng `crs-overlay-chongqing.png` (`D3`).
* **Nhóm tệp kiểm soát phiên bản & cách ly dữ liệu (`data/`):**
  * Bảng kê và mã kiểm tra toàn vẹn `data/manifest/manifest.csv` và `data/manifest/raw.sha256` (`B1`).
  * Thư mục lưu giữ các bản ghi vi phạm ngưỡng hợp lý `data/processed/quarantine/` (`C3`).

**Quy tắc thực thi Cổng rà soát (§3.1.6):** Bước rà soát cuối giai đoạn phải được lập thành văn bản (`documents/planning/phase1-review.md`), tuyệt đối không làm qua loa cho có hình thức. Nhóm phải xếp hạng các rủi ro theo mức độ tác động và gắn rõ trạng thái cho từng rủi ro: **`accepted`** (chấp nhận rủi ro trong giới hạn kiểm soát), **`mitigated`** (đã có biện pháp giảm thiểu bằng quy tắc/dữ liệu), hoặc **`blocking`** (đang chặn tiến độ, chưa thể sang giai đoạn sau). Nếu bất kỳ cổng kiểm duyệt nào (`Gate A`–`Gate D`) chưa đạt, nhóm phải quay lại lặp lại (`re-iterate`) đúng giai đoạn đó thay vì đi tiếp — theo chuẩn CRISP-ML(Q) §3.1.6, vòng lặp điều chỉnh này là quy trình kỹ thuật bình thường, không phải thất bại.

**Danh mục rủi ro tối thiểu bắt buộc phải đánh giá trong sổ rủi ro (`Risk Register`):**

1. **Nguồn dữ liệu trùng lặp nhưng khác cửa sổ trích xuất (`others/` ở thư mục gốc vs. `.pkl.xz`)** $\rightarrow$ Giảm thiểu (`mitigated`) bằng quyết định chốt nguồn chuẩn tại `B2` (`source-of-truth.md`), loại bỏ hoàn toàn 3 tệp bản cắt trích mẫu ở thư mục gốc, và khóa mã băm kiểm tra toàn vẹn trong `data/manifest/raw.sha256` (`B1`).
2. **Ba không gian tọa độ tách biệt và lệch gốc ẩn danh (`WGS84 / EPSG:3857` trên `*_all` vs. `EPSG:3857` trên `roads.csv` vs. hệ mét phẳng dời/xoay trục trên `*_traj_pkl` và `traj_20s`)** $\rightarrow$ Giảm thiểu (`mitigated`) bằng quy định phân tách hệ quy chiếu và quy tắc đọc tệp trong hợp đồng dữ liệu `C1` (`contract.md`), kết hợp kiểm tra trực quan chồng lớp tại `Chongqing` ở `D3` (`crs-check.md`).
3. **Giả định nối chéo giữa hai nhánh độc lập & bẫy trùng số `order_id` giả (`K1`, `K2`, `K3`, `K4`)** $\rightarrow$ Giảm thiểu (`mitigated`) bằng kiểm chứng tập hợp mẫu lưu tệp ở `B3` (`key-validation.md`), khóa chặt quy tắc **cấm join** giữa `*_all` với `*_traj_pkl` (`0.00%` trùng khóa) và **cấm join** `delivery_all` với `pickup_all` trên `order_id` (chỉ gộp theo ca `(courier_id, ds)`).
4. **Khuyết GPS phân hóa theo từng nguồn & khuyết thuộc tính tốc độ đường bộ (`pickup_all` khuyết ~45.3% / ~29.2% GPS, `*_traj_pkl` khuyết 100% một số cột GPS sự kiện, `roads.csv` khuyết ~98.7% `maxspeed`)** $\rightarrow$ Giảm thiểu (`mitigated`) bằng việc giữ trạng thái khuyết thiếu làm đặc trưng tường minh và tách riêng quy tắc cho các cột `nullable by design` ở `C1`–`C2` (`contract.md`, `requirements.md`), thay vì xóa bỏ dòng dữ liệu.
5. **Nhiễu thao tác thực tế & chênh lệch quy mô giữa các thành phố (`Gate/Post offset`, xác nhận hàng loạt `batching`, đơn vắt qua đêm `overnight rollover`, và sản lượng `Jilin` nhỏ hơn `Hangzhou` gần 60 lần)** $\rightarrow$ Giảm thiểu (`mitigated`) bằng ngoại lệ ngưỡng hợp lý ở `C2`, ghi chú cơ chế sinh nhiễu ở `D2`, và đánh giá mô hình tách riêng theo từng thành phố (lấy `Chongqing` làm địa bàn chuẩn) thay vì chỉ dùng trung bình gộp.
6. **Phạm vi bài toán mở rộng không kiểm soát (`Unbounded scope`)** $\rightarrow$ Giảm thiểu (`mitigated`) bằng việc duy trì `A4` (`task-register.md`) ở trạng thái danh sách ứng viên mở và chỉ chốt cam kết kiến trúc mô hình tại các cột mốc sau khi thông qua toàn bộ cổng kiểm duyệt `Gate A`–`Gate D`.

---
## 8. Các hạng mục trì hoãn — lập kế hoạch khi chạm cột mốc (Deferred — Planned When Reached)

Mục này được ghi nhận ngay từ đầu để xác định rõ những nội dung **chưa thiết kế** trong Giai đoạn 1, tránh sa đà vào cam kết kỹ thuật khi chưa có đủ bằng chứng dữ liệu:

* **Tiêu chí thành công về nghiệp vụ / ML / kinh tế và các ngưỡng sàn đo lường (§3.1.2):** Chỉ được biên soạn tại bước rà soát cuối giai đoạn (`phase1-review.md`) dựa trên danh mục quyết định `A3` và ma trận độ phủ `B4`, không ấn định trước khi kiểm toán dữ liệu.
* **Phê duyệt tính khả thi và định nghĩa sản phẩm khả dụng tối thiểu — MVP (§3.1.3):** Được rút ra từ tổ hợp kết quả độ phủ dữ liệu (`B4`), báo cáo chất lượng (`C3`) và kiểm chứng hệ quy chiếu không gian (`D3`).
* **Chốt cam kết bài toán, thiết kế đặc trưng, phân chia tập dữ liệu (`train/val/test`), huấn luyện mô hình, giám sát (`monitoring`), triển khai (`deployment`) và hệ thống tái lập mô phỏng (`replay harness`):** Thuộc phạm vi của các giai đoạn tiếp theo sau khi thông qua toàn bộ 4 cổng kiểm duyệt `Gate A`–`Gate D`.

---

## 9. Quy ước làm việc (Working Conventions)

* **Dữ liệu gốc là bất biến (`Raw is immutable`):** Toàn bộ tệp trong `data/raw/` chỉ được phép đọc (`read-only`), không ghi đè hay chỉnh sửa trực tiếp. Mọi dữ liệu đã chuẩn hóa lược đồ được xuất dưới định dạng Parquet vào `data/processed/`, bảng kê toàn vẹn lưu tại `data/manifest/`, và toàn bộ bản ghi vi phạm ngưỡng hợp lý được tách riêng vào `data/processed/quarantine/`.
* **Thứ tự thực thi & chạy song song có kiểm soát:** Nhóm có thể triển khai `Giai đoạn A` (khái quát cấu trúc sự kiện & ràng buộc) song song với `B1`–`B2` (kiểm kê tệp & chốt nguồn chuẩn) để tối ưu tiến độ, nhưng **tuyệt đối cấm** nhảy cóc sang `Giai đoạn D` (thống kê mô tả/trực quan hóa) hay thử nghiệm mô hình trước khi đóng băng lược đồ tại `Gate C`.
* **Quy chuẩn viết script (`documents/planning/scripts/`):** Mỗi bước xử lý hoặc kiểm chứng trong giai đoạn này được đóng gói thành một tệp script độc lập; bắt buộc nhận tham số qua `--config` (hỗ trợ cờ `--sample` / `--full`), cố định `random seed`, giới hạn bộ nhớ (`usecols=` + `chunksize=`), và ghi kết quả ra tệp báo cáo thay vì chỉ in ra `stdout`. Mặc định các script chạy ở chế độ mẫu (`sample-first`); việc chạy toàn quy mô (`full-scale`) do thành viên lưu trữ dữ liệu cục bộ hoặc chạy trên môi trường Kaggle/Colab thực hiện.
* **Truy xuất nguồn gốc mọi con số:** Bất kỳ khẳng định định lượng nào trong các tài liệu quy hoạch (`domain/*.md`, `data/*.md`, `phase1-review.md`) đều phải trích dẫn rõ tên script, notebook kiểm toán hoặc tệp manifest đã sinh ra số liệu đó.
* **Kỷ luật Git & lưu trữ dữ liệu lớn:** Thư mục `data/` có dung lượng ~2.88 GB nén (~3.3 GB giải nén) và phải được loại trừ khỏi Git qua `.gitignore`; **tuyệt đối không** sử dụng lệnh `git add -A` hoặc đẩy dữ liệu thô/Parquet lên repository chung.