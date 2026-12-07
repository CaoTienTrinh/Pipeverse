**MULTI-SOURCE DATA INGESTION** 

# **1\. Mục tiêu tổng thể**

Xây dựng hệ thống Data Ingestion tiếp nhận dữ liệu từ nhiều nguồn, lưu giữ dữ liệu gốc, xử lý và lưu trữ tập trung trong Data Warehouse để phục vụ Data Mining.

Hệ thống gồm hai luồng tiếp nhận:

* **Pipeline 1 – Existing Dataset Ingestion:** tiếp nhận bộ dữ liệu LaDe có sẵn.  
* **Pipeline 2 – External Data Ingestion:** tiếp nhận dữ liệu từ website, API công khai và dataset bên ngoài, với nhiều định dạng (HTML, JSON, CSV, Parquet).

Hai pipeline hoạt động độc lập, có thể chạy riêng hoặc đồng thời. Dữ liệu sau xử lý được đưa vào cùng một Data Warehouse nhưng vẫn phân biệt theo nguồn. Khi khai thác, nhóm có thể chọn dữ liệu từ một pipeline hoặc kết hợp cả hai khi có tiêu chí liên kết phù hợp.

**Nguyên tắc thiết kế:** LaDe là nguồn dữ liệu đầu tiên, không phải giới hạn của hệ thống. Có thể bổ sung nguồn mới mà không phải viết lại toàn bộ pipeline.

# **2\. Kiến trúc tổng thể** 

**Multi-source Data Ingestion Architecture** (Khái quát ngắn gọn)

![][image1]

**Tiếp nhận:** hai pipeline là hai cửa vào độc lập.

**Raw Data Storage:** lưu dữ liệu gốc, phân biệt theo nguồn và batch.

**Data Processing:** dùng chung code nền tảng, nhưng schema và quy tắc riêng cho từng nguồn.

**Data Warehouse:** lưu dữ liệu hợp lệ. Bản ghi không hợp lệ được tách sang Quarantine.

**Data Selection:** chọn dữ liệu từ một pipeline hoặc kết hợp để phục vụ Data Mining.

**Multi-source Data Ingestion Architecture** (Khái quát chi tiết)

![][image2]

# **3\. Pipeline 1 – Existing Dataset Ingestion**

**Mục tiêu:** tiếp nhận bộ dữ liệu LaDe có sẵn, kiểm tra file và cấu trúc, rồi lưu vào Raw Storage. Pipeline này không cần crawler.

| Task | Công việc | Kết quả |
| :---: | :---: | :---: |
| 1.1 Dataset Identification | Xác định file cần dùng và vị trí lưu | Danh sách file |
| 1.2 File Inspection | Kiểm tra file tồn tại, đọc được, định dạng (CSV, Pickle nén...) | File hợp lệ |
| 1.3 Data Extraction | Đọc dữ liệu bằng Python/Pandas, chia nhỏ nếu file CSV lớn | Dữ liệu đã đọc |
| 1.4 Schema Inspection | Kiểm tra tên trường, kiểu dữ liệu, số bản ghi | Báo cáo schema |
| 1.5 Metadata Collection | Ghi nguồn, tên file, checksum, số bản ghi, thời điểm, batch ID | Metadata |
| 1.6 Prepare Raw Data | Sao chép nguyên file gốc và metadata vào Raw Storage | Raw batch |

**Xử lý lỗi:** nếu file thiếu, hỏng hoặc không đọc được, đánh dấu batch **`failed`**, ghi log và không chuyển sang bước xử lý.

| Nhóm dữ liệu | Nội dung |
| :---: | :---: |
| LaDe-D | Giao hàng |
| LaDe-P | Lấy hàng |
| Courier Trajectory | Hành trình shipper |
| Road Network | Mạng lưới đường sá |

Giai đoạn đầu chỉ chọn những file phục vụ bài toán demo.

**Output:** Raw batch (file gốc \+ metadata) và báo cáo schema.

# **4\. Pipeline 2 – External Data Ingestion**

**Mục tiêu:** tiếp nhận dữ liệu từ nhiều loại nguồn bên ngoài. Web crawling chỉ là một trong các phương thức thu thập.

| Phương thức | Mô tả | Công cụ |
| :---: | :---: | :---: |
| Web Crawling | Thu thập từ website công khai | Requests, BeautifulSoup, Scrapy |
| Public API | Lấy dữ liệu thời tiết, địa lý... | Requests, JSON parser |
| Dataset Import | Nhập file CSV, JSON, Parquet | Pandas, PyArrow |

| Task | Công việc | Kết quả |
| :---: | :---: | :---: |
| 2.1 Source Identification | Chọn nguồn, kiểm tra điều khoản sử dụng | Danh sách nguồn |
| 2.2 Source Configuration | Cấu hình URL, tham số, file | File cấu hình |
| 2.3 Data Collection | Thu thập và **lưu ngay bản gốc** | Raw files |
| 2.4 Data Parsing | Đọc HTML, JSON, CSV, Parquet từ bản gốc | Parsed data |
| 2.5 Data Extraction | Trích các trường cần thiết | Extracted records |
| 2.6 Error Handling | Xử lý lỗi ở mọi bước 2.3–2.5 | Error report |
| 2.7 Metadata Collection | Ghi nguồn, thời điểm, số bản ghi, trạng thái | Metadata |
| 2.8 Prepare Raw Batch | Hoàn tất batch gồm bản gốc, dữ liệu đã trích và metadata | External raw batch |

**Quy tắc thu thập**

* Timeout hoặc lỗi máy chủ thì thử lại tối đa 3 lần, sau đó đánh dấu **`failed`**.  
* Tuân thủ **`robots.txt`** và giới hạn tần suất gọi.  
* API key đặt trong biến môi trường, không ghi vào code, notebook hay file cấu hình được commit.

**Schema theo nguồn:** mỗi nguồn có cách đọc và quy tắc riêng. Ví dụ thời tiết có **`temperature`**, **`humidity`**, **`timestamp`**, còn địa lý có **`latitude`**, **`longitude`**, **`place_name`.** Thêm nguồn mới không phải viết lại toàn bộ pipeline.

# **5\. Task 3 – Raw Data Storage** 

**Mục tiêu**

Lưu trữ dữ liệu gốc từ cả hai pipeline nhằm:

* Bảo toàn dữ liệu ban đầu.  
* Không làm mất dữ liệu gốc khi xử lý.  
* Phân biệt dữ liệu đến từ nguồn nào.  
* Theo dõi từng lần tiếp nhận dữ liệu.

**Cấu trúc đề xuất** 

```
dataengineer/data/raw_storage/
├── pipeline_1/
│   └── lade/
│       └── lade_20261207_090000/
│           ├── original/          delivery_yt.csv
│           └── metadata.json
└── pipeline_2/
    └── openstreetmap/
        └── openstreetmap_20261207_100000/
            ├── original/          response.json
            ├── extracted/         places.parquet
            ├── request.overpassql
            └── metadata.json
```

Cấu trúc trên chỉ là ví dụ. MVP dùng local storage, có thể chuyển sang MinIO nếu cần mô phỏng object storage. 

**Các file liên quan**

| Việc | Vị trí trong `dataengineer/` |
| :---: | :---: |
| Cấu hình nguồn | **`configs/sources/openstreetmap.yaml`** |
| Gọi API, thử lại khi lỗi | **`src/de/pipeline_2_external/collectors/api_client.py`** |
| Đọc và trích trường OSM | **`src/de/pipeline_2_external/sources/openstreetmap.py`** |
| Ghi batch | **`src/de/raw_storage/writer.py`** |
| Chạy | **`notebooks/02_pipeline2_external_ingestion.ipynb`** |

**Cấu hình ví dụ** (một vùng nhỏ ở Yantai, một thành phố có trong LaDe)

yaml

```
source_name: openstreetmap
source_type: public_api
url: https://overpass-api.de/api/interpreter
query: |
  [out:json][timeout:60];
  node["amenity"](37.45,121.38,37.55,121.48);
  out body;
```

**Metadata ví dụ** (số liệu chỉ để minh họa)

```json
{
  "batch_id": "openstreetmap_20261207_100000",
  "pipeline_id": "pipeline_2",
  "source_name": "openstreetmap",
  "source_type": "public_api",
  "ingestion_time": "2026-12-07T10:00:00Z",
  "files": [
    {"path": "original/response.json", "format": "json", "checksum_sha256": "<tính khi lưu>"}
  ],
  "record_count": 1200,
  "status": "stored",
  "error_message": null
}
```

Nhờ vậy, hệ thống biết dữ liệu đến từ đâu, thuộc pipeline nào và được tiếp nhận vào thời điểm nào. Checksum giúp kiểm tra file gốc có bị thay đổi hay không. 

**Quy tắc**

* Không sửa hoặc ghi đè file trong **`original/`**.  
* Các trường trích ra gồm **`osm_type`, `osm_id`, `latitude`, `longitude`, `place_name`** (có thể trống), **`category`**.  
* Chống trùng trong warehouse bằng khóa `(osm_type,osm_id)`. Checksum của cả response có thể đổi giữa các lần gọi do có dấu thời gian, nên không đủ để phát hiện dữ liệu trùng.

# **6\. Task 4 – Data Cleaning**

**Mục tiêu**

Loại bỏ hoặc xử lý những vấn đề chất lượng dữ liệu trước khi đưa vào bước tiếp theo.

**Đầu vào:** dữ liệu của một batch trong Raw Storage. File gốc không bị sửa.

| Công việc | Nội dung |
| :---: | :---: |
| Missing Value Detection | Phát hiện dữ liệu bị thiếu |
| Duplicate Detection | Phát hiện bản ghi trùng |
| Data Type Checking | Kiểm tra kiểu dữ liệu |
| Text Cleaning | Chuẩn hóa văn bản, loại bỏ khoảng trắng thừa |
| Invalid Data Handling | Xử lý dữ liệu không hợp lệ |
| Cleaning Report | Báo cáo kết quả làm sạch |

**Ví dụ**

| Dữ liệu gốc | Vấn đề | Xử lý |
| :---: | :---: | :---: |
| **`NULL`** | Thiếu dữ liệu | Giữ null hoặc loại bỏ theo rule |
| **`" Hanoi "`** | Thừa khoảng trắng | **`"Hanoi"`** |
| **`twenty`** | Sai kiểu số | Đưa vào rejected records |
| Bản ghi trùng | Duplicate | Xử lý theo khóa nghiệp vụ |

Không nên tự động xóa tất cả dòng có null hoặc tất cả dòng giống nhau. Quy tắc phải phụ thuộc vào ý nghĩa của từng trường.

**Phạm vi:** Cleaning sửa được gì thì sửa, bản ghi không đọc hoặc không sửa được thì loại ra kèm lý do. Quy tắc nghiệp vụ được kiểm tra ở Task 6\.

**Đối soát:** số bản ghi đầu vào \= số đã làm sạch \+ số bị từ chối \+ số bản trùng bị loại.

**Output:** Cleaned Dataset \+ Rejected Records \+ Cleaning Report.

| Thành phần | Vị trí trong `dataengineer/` |
| :---: | :---: |
| Quy tắc theo nguồn | **`configs/rules/`** |
| Code | **`src/de/processing/cleaning/`** |
| Notebook | **`notebooks/03_data_cleaning.ipynb`** |
| Dữ liệu đã làm sạch | **`data/processed/cleaned/`** |
| Bản ghi bị từ chối | **`data/quarantine/`** |
| Báo cáo | **`data/reports/`** |

# **7\. Task 5 – Data Transformation**

**Mục tiêu**

Chuyển đổi dữ liệu đã làm sạch sang cấu trúc phù hợp để lưu trữ và khai thác.

**Đầu vào:** Cleaned Dataset từ Task 4\.

**Các công việc chính**

1. **Column Mapping:** ánh xạ tên trường.  
2. **Data Type Conversion:** chuyển đổi kiểu dữ liệu.  
3. **Format Standardization:** chuẩn hóa định dạng.  
4. **Schema Mapping:** ánh xạ cấu trúc.  
5. **Identifier Generation:** tạo định danh nếu cần.  
6. **Prepare Target Dataset:** chuẩn bị dữ liệu đích.

**Ví dụ**

| Source Field | Target Field | Ghi chú |
| :---: | :---: | :---: |
| **`user_name`** | **`name`** | Ví dụ chung |
| **`created_date`** | **`created_at`** | Ví dụ chung |
| **`latitude`** | **`lat`** | OpenStreetMap |
| **`longitude`** | **`lng`** | OpenStreetMap |
| **`postman_id`** | **`courier_id`** | LaDe Trajectory |
| **`amenity` (trong `tags`)** | **`category`** | OpenStreetMap |

**Điểm cần lưu ý:** Không bắt buộc phải chuyển toàn bộ dữ liệu Pipeline 2 về schema LaDe. Chỉ thực hiện mapping khi có nhu cầu phân tích hoặc kết hợp dữ liệu.

**Quy tắc bổ sung**

* Đổi tên **`postman_id`** chưa đảm bảo ghép được với **`courier_id`**. Cần kiểm tra giá trị hai bên có khớp nhau không.  
* Nếu thời gian trong LaDe không có năm thì không tự gán năm.  
* Định danh được tạo phải ổn định, chạy lại cho cùng kết quả.  
* Bản ghi chuyển đổi thất bại được đưa vào rejected records kèm lý do.

**Output:** Transformed Dataset \+ Rejected Records (nếu có).

| Thành phần | Vị trí trong `dataengineer/` |
| :---: | :---: |
| Schema đích | **`configs/schemas/`** |
| Code | **`src/de/processing/transformation/`** |
| Notebook | **`notebooks/04_data_transformation.ipynb`** |
| Dữ liệu đầu ra | **`data/processed/transformed/`** |

# **8\. Task 6 – Data Validation**

**Mục tiêu**

Đảm bảo dữ liệu sau transformation đáp ứng các quy tắc chất lượng.

**Đầu vào:** Transformed Dataset từ Task 5\. Bước này chỉ chấp nhận hoặc từ chối, không sửa dữ liệu.

| Kiểm tra | Ví dụ |
| :---: | :---: |
| Schema Validation | Đủ các trường cần thiết |
| Required Fields | **`order_id`** không được null nếu là khóa bắt buộc |
| Type Validation | **`delivery_time`** đúng kiểu thời gian |
| Unique Check | Khóa định danh không bị trùng |
| Format Validation | Ngày tháng đúng định dạng |
| Business Rules | Thời gian giao hàng hợp lệ, ví dụ **`delivery_time`** không sớm hơn **`accept_time`** |

**Phân loại lỗi**

Cần phân biệt lỗi của từng bản ghi với lỗi nghiêm trọng khiến cả batch không thể tiếp tục.

| Mức lỗi | Ví dụ | Xử lý |
| :---: | :---: | :---: |
| Bản ghi | Thiếu khóa, sai định dạng, vi phạm quy tắc | Đưa vào Invalid Dataset kèm lý do, các bản ghi khác đi tiếp |
| Batch | Thiếu cột bắt buộc, không có bản ghi hợp lệ, tỷ lệ lỗi vượt ngưỡng | Đánh dấu **`failed`**, không nạp vào warehouse |

Ngưỡng tỷ lệ lỗi đề xuất ban đầu là 5%, cấu hình riêng cho từng nguồn và điều chỉnh sau khi khảo sát dữ liệu.

**Output**

* Valid Dataset.  
* Invalid Dataset.  
* Validation Report.

| Thành phần | Vị trí trong `dataengineer/` |
| :---: | :---: |
| Quy tắc | **`configs/rules/`** |
| Code | **`src/de/processing/validation/` (thêm `type_format_check.py`)** |
| Notebook | **`notebooks/05_data_validation.ipynb`** |
| Valid Dataset | **`data/processed/valid/`** |
| Invalid Dataset | **`data/quarantine/`** |
| Validation Report | **`data/reports/`** |

# **9\. Task 7 – Load Data Warehouse**

**Mục tiêu**

Đưa dữ liệu đã kiểm tra vào Data Warehouse để phục vụ truy vấn và Data Mining.

**Đầu vào:** Valid Dataset từ Task 6, chỉ với batch không bị đánh dấu **`failed`**.

**Công việc**

1. Kết nối PostgreSQL.  
2. Kiểm tra schema và bảng đích.  
3. Nạp dữ liệu vào staging.  
4. Insert dữ liệu mới.  
5. Update dữ liệu thay đổi nếu có khóa phù hợp.  
6. Kiểm tra số lượng bản ghi đã nạp.  
7. Tạo Load Report.

**Cấu trúc Data Warehouse đề xuất**

```
PostgreSQL Data Warehouse
├── staging/                  # bảng tạm cho mỗi lần nạp
├── source_lade/
│   ├── delivery_data
│   ├── pickup_data
│   ├── courier_trajectory
│   └── road_network
├── source_external/
│   ├── weather_data
│   ├── geographic_data       # dữ liệu OpenStreetMap
│   └── external_delivery_data
└── metadata/
    ├── ingestion_batches
    ├── data_sources
    └── ingestion_logs
```

Đây là cách tổ chức logic minh họa. Khi triển khai PostgreSQL, nhóm có thể dùng schema riêng hoặc tiền tố bảng tùy thiết kế.

**Khóa đề xuất** (cần kiểm tra tính duy nhất trên dữ liệu thật)

| Bảng | Khóa |
| :---: | :---: |
| **`delivery_data`, `pickup_data`** | **`order_id`** |
| **`courier_trajectory`** | **`courier_id` \+ `gps_time`** |
| **`geographic_data`** | **`osm_type` \+ `osm_id`** |

**Quy tắc nạp**

* Insert và update chạy trong một transaction. Nếu lỗi thì rollback, đánh dấu batch **`failed`**.  
* Mỗi bản ghi lưu **`batch_id`** để truy ngược về Raw Storage.  
* Đối soát: số bản ghi hợp lệ \= insert \+ update \+ không đổi.

**Output:** dữ liệu trong warehouse \+ Load Report \+ trạng thái batch **`loaded`** hoặc **`failed`**.

| Thành phần | Vị trí trong `dataengineer/` |
| :---: | :---: |
| Tạo bảng | **`sql/ddl/` (**thêm **`05_staging_tables.sql`)** |
| Code | **`src/dataengineer/warehouse/`** |
| Notebook | **`notebooks/06_load_warehouse.ipynb`** |
| Load Report | **`data/reports/`** |

# **10\. Nguyên tắc quan trọng: Tự do lựa chọn dữ liệu sau Data Warehouse**

Multi-source Data Warehouse **không đồng nghĩa** với việc tất cả dữ liệu phải được gộp chung thành một bảng.

Sau khi dữ liệu từ hai pipeline được lưu trữ, nhóm có thể lựa chọn:

| Trường hợp | Dữ liệu | Khai thác |
| :---: | :---: | :---: |
| 1\. Chỉ Pipeline 1 | LaDe only | Đơn hàng, thời gian giao hàng, hành trình shipper, mạng lưới đường sá |
| 2\. Chỉ Pipeline 2 | External only | Thời tiết, địa lý hoặc các dataset bên ngoài |
| 3\. Kết hợp Pipeline 1 và 2 | Combined data | Phân tích quan hệ giữa dữ liệu LaDe và dữ liệu bên ngoài |

**Ví dụ kết hợp**

* **LaDe \+ thời tiết:** phân tích ảnh hưởng của thời tiết đến thời gian giao hàng. Chỉ thực hiện được khi xác định được đúng ngày, tháng, năm của đơn hàng.  
* **LaDe \+ OpenStreetMap:** đếm số tiện ích quanh điểm giao để xem có liên quan đến thời gian giao hàng không. Cần cùng hệ tọa độ, và lưu ý dữ liệu OSM hiện tại có thể khác thời điểm của LaDe.

**Điều kiện kết hợp**

Việc kết hợp chỉ thực hiện khi có khóa hoặc tiêu chí liên kết hợp lý, ví dụ:

* Thời gian.  
* Khu vực hoặc thành phố.  
* Tọa độ địa lý.  
* Mã định danh chung.

Nếu không có quan hệ phù hợp, hai nguồn vẫn có thể được khai thác độc lập.

Định hướng này giúp Data Warehouse không bị phụ thuộc vào LaDe và cho phép nhóm mở rộng đề tài trong tương lai.

| Thành phần | Vị trí trong `dataengineer/` |
| :---: | :---: |
| Truy vấn chọn dữ liệu | **`src/dataengineer/selection/queries.py`** |
| View kết hợp | **`sql/views/` (**thêm **`lade_osm_combined.sql`** nếu dùng OSM**)** |
| Notebook | **`notebooks/07_data_selection.ipynb`** |
| Dữ liệu đã chọn | **`data/selected/`** |

# **11\. Công nghệ sử dụng**

**Stack được chọn ở mức vừa đủ để triển khai trong phạm vi dự án:**

| Thành phần | Công nghệ | Vai trò |
| :---: | :---: | :---: |
| Data Extraction | Python, Pandas | Đọc dataset |
| Web Crawling | Requests, BeautifulSoup / Scrapy | Thu thập web |
| API Collection | Python Requests | Gọi API |
| File Processing | Pandas, PyArrow | Đọc CSV, JSON, Parquet, Pickle (Pandas) |
| Data Cleaning | Pandas | Làm sạch |
| Data Transformation | Pandas | Biến đổi dữ liệu |
| Data Validation | Pandera hoặc kiểm tra Python | Kiểm tra chất lượng |
| Raw Storage | Local Storage / MinIO | Lưu dữ liệu gốc |
| Data Warehouse | PostgreSQL | Lưu dữ liệu đã xử lý |
| Database Connection | SQLAlchemy, psycopg | Kết nối và nạp vào PostgreSQL |
| Configuration | YAML (PyYAML) | Cấu hình nguồn, schema, quy tắc |
| Development | Jupyter Notebook | Chạy và trình bày từng bước |
| Testing | pytest | Kiểm thử cleaning, validation, idempotency |
| Version Control | Git, nbstripout | Quản lý code, xóa output notebook trước khi commit |

# **Cấu trúc thư mục:**

```
<thư mục dự án>/
├── requirements.txt                    # danh sách thư viện và phiên bản
│
└── dataengineer/                       # toàn bộ phần Data Engineering
    ├── README.md                       # hướng dẫn cài đặt và chạy
    ├── configs/                        # cấu hình, tách khỏi code
    │   ├── sources/                    # lấy dữ liệu ở đâu, bằng cách nào
    │   │   ├── lade.yaml               # file LaDe cần đọc
    │   │   ├── openstreetmap.yaml      # URL và truy vấn Overpass
    │   │   └── weather_api.yaml        # API thời tiết
    │   ├── schemas/                    # tên cột và kiểu dữ liệu
    │   │   ├── lade_delivery.yaml      # dữ liệu giao hàng
    │   │   ├── lade_pickup.yaml        # dữ liệu lấy hàng
    │   │   ├── lade_trajectory.yaml    # hành trình shipper
    │   │   ├── lade_road_network.yaml  # mạng lưới đường
    │   │   ├── openstreetmap.yaml      # dữ liệu địa lý
    │   │   └── weather.yaml            # dữ liệu thời tiết
    │   └── rules/                      # quy tắc làm sạch và kiểm tra
    │       ├── lade_rules.yaml         # quy tắc cho LaDe
    │       ├── openstreetmap_rules.yaml  # quy tắc cho OSM
    │       └── weather_rules.yaml      # quy tắc cho thời tiết
    │
    ├── src/
    │   └── dataengineer/               # package chứa logic xử lý
    │       ├── __init__.py             # đánh dấu thư mục là Python package
    │       ├── common/                 # phần dùng chung
    │       │   ├── __init__.py
    │       │   ├── base_collector.py   # khung chung cho các bộ thu thập
    │       │   ├── batch.py            # tạo batch ID
    │       │   ├── metadata.py         # tạo và ghi metadata
    │       │   ├── config_loader.py    # đọc file YAML
    │       │   └── logger.py           # ghi log
    │       ├── pipeline_1_lade/        # tiếp nhận LaDe
    │       │   ├── __init__.py
    │       │   ├── identify.py         # xác định file cần dùng
    │       │   ├── inspect_files.py    # kiểm tra file và định dạng
    │       │   └── extract.py          # đọc dữ liệu
    │       ├── pipeline_2_external/    # tiếp nhận nguồn bên ngoài
    │       │   ├── __init__.py
    │       │   ├── collectors/         # các cách thu thập
    │       │   │   ├── __init__.py
    │       │   │   ├── web_crawler.py  # crawl website
    │       │   │   ├── api_client.py   # gọi API
    │       │   │   └── file_importer.py  # nhập file ngoài
    │       │   ├── sources/            # xử lý riêng từng nguồn
    │       │   │   ├── __init__.py
    │       │   │   ├── openstreetmap.py  # trích trường OSM
    │       │   │   └── weather.py      # trích trường thời tiết
    │       │   ├── parsers.py          # đọc HTML, JSON, CSV, Parquet
    │       │   └── error_handling.py   # xử lý lỗi và thử lại
    │       ├── raw_storage/            # lưu dữ liệu gốc
    │       │   ├── __init__.py
    │       │   └── writer.py           # ghi batch, tính checksum
    │       ├── processing/             # xử lý dữ liệu
    │       │   ├── __init__.py
    │       │   ├── cleaning/           # làm sạch
    │       │   │   ├── __init__.py
    │       │   │   ├── missing.py      # dữ liệu thiếu
    │       │   │   ├── duplicates.py   # bản ghi trùng
    │       │   │   ├── types.py        # kiểm tra kiểu
    │       │   │   ├── text.py         # chuẩn hóa văn bản
    │       │   │   └── invalid.py      # dữ liệu không hợp lệ
    │       │   ├── transformation/     # biến đổi
    │       │   │   ├── __init__.py
    │       │   │   ├── mapping.py      # ánh xạ cột và schema
    │       │   │   ├── convert.py      # chuyển kiểu dữ liệu
    │       │   │   ├── standardize.py  # chuẩn hóa định dạng
    │       │   │   └── identifiers.py  # tạo định danh
    │       │   ├── validation/         # kiểm tra chất lượng
    │       │   │   ├── __init__.py
    │       │   │   ├── schema_check.py       # đủ cột theo schema
    │       │   │   ├── required_fields.py    # trường bắt buộc
    │       │   │   ├── type_format_check.py  # kiểu và định dạng
    │       │   │   ├── unique_check.py       # khóa không trùng
    │       │   │   └── business_rules.py     # quy tắc nghiệp vụ
    │       │   └── runner.py           # chạy lần lượt các bước xử lý
    │       ├── quality/                # theo dõi chất lượng và lỗi
    │       │   ├── __init__.py
    │       │   ├── quarantine.py       # lưu bản ghi bị loại
    │       │   ├── reports.py          # tạo báo cáo
    │       │   └── batch_status.py     # cập nhật trạng thái batch
    │       ├── warehouse/              # nạp vào PostgreSQL
    │       │   ├── __init__.py
    │       │   ├── connection.py       # kết nối database
    │       │   ├── loader.py           # staging, insert, update
    │       │   └── load_report.py      # báo cáo nạp dữ liệu
    │       └── selection/              # chọn dữ liệu khai thác
    │           ├── __init__.py
    │           └── queries.py          # truy vấn chọn dữ liệu
    │
    ├── notebooks/                      # chạy theo thứ tự
    │   ├── 00_explore_lade_schema.ipynb           # khảo sát LaDe
    │   ├── 01_pipeline1_lade_ingestion.ipynb      # chạy Pipeline 1
    │   ├── 02_pipeline2_external_ingestion.ipynb  # chạy Pipeline 2
    │   ├── 03_data_cleaning.ipynb                 # làm sạch
    │   ├── 04_data_transformation.ipynb           # biến đổi
    │   ├── 05_data_validation.ipynb               # kiểm tra
    │   ├── 06_load_warehouse.ipynb                # nạp warehouse
    │   ├── 07_data_selection.ipynb                # chọn dữ liệu
    │   └── 99_run_all.ipynb                       # chạy toàn bộ
    │
    ├── sql/
    │   ├── ddl/                        # lệnh tạo schema và bảng
    │   │   ├── 01_schemas.sql          # tạo schema
    │   │   ├── 02_lade_tables.sql      # bảng LaDe
    │   │   ├── 03_external_tables.sql  # bảng nguồn ngoài
    │   │   ├── 04_metadata_tables.sql  # bảng metadata
    │   │   └── 05_staging_tables.sql   # bảng tạm
    │   └── views/                      # view kết hợp dữ liệu
    │       ├── lade_osm_combined.sql       # LaDe + OSM
    │       └── lade_weather_combined.sql   # LaDe + thời tiết
    │
    ├── tests/                          # kiểm thử
    │   ├── fixtures/                   # dữ liệu mẫu để test
    │   ├── test_cleaning.py            # test làm sạch
    │   ├── test_validation.py          # test kiểm tra
    │   └── test_idempotency.py         # test chạy lại không trùng
    │
    └── data/                           # dữ liệu, không commit
        ├── input/                      # file đầu vào tải về
        │   ├── lade/
        │   └── external/
        ├── raw_storage/                # dữ liệu gốc theo batch
        │   ├── pipeline_1/
        │   └── pipeline_2/
        ├── processed/                  # kết quả từng bước
        │   ├── cleaned/                # sau làm sạch
        │   ├── transformed/            # sau biến đổi
        │   └── valid/                  # đạt kiểm tra
        ├── quarantine/                 # bản ghi bị loại
        ├── reports/                    # các báo cáo
        ├── selected/                   # dữ liệu cho Data Mining
        └── logs/                       # nhật ký chạy
```

# **12\. Quy tắc vận hành chung**

Để hai pipeline chạy ổn định và không gây ảnh hưởng lẫn nhau, cần thống nhất:

| Quy tắc | Ý nghĩa | Cách thực hiện |
| :---: | :---: | :---: |
| Source Separation | Phân biệt dữ liệu theo nguồn | Thư mục và bảng riêng theo nguồn |
| Batch Management | Mỗi lần ingestion có batch ID | **`<nguồn>_<ngày>_<giờ>`**, lưu trạng thái trong **`ingestion_batches`** |
| Raw Preservation | Không ghi đè dữ liệu gốc | Mỗi batch một thư mục, có checksum |
| Schema Independence | Mỗi nguồn có thể có schema riêng | Cấu hình trong **`configs/schemas/`** |
| Reusability | Tái sử dụng logic xử lý nhưng cho phép cấu hình riêng | Code chung trong **`src/dataengineer/`**, quy tắc trong **`configs/rules/`** |
| Idempotency | Chạy lại không tạo bản ghi trùng ngoài ý muốn | Insert/update theo khóa của từng bảng |
| Failure Isolation | Pipeline 1 lỗi không làm Pipeline 2 dừng và ngược lại | **`99_run_all.ipynb`** bắt lỗi riêng từng pipeline và ghi log |
| Extensibility | Có thể bổ sung nguồn dữ liệu mới | Thêm cấu hình và module nguồn mới |

**Ví dụ về Idempotency**

* Lần đầu nạp 1.000 bản ghi.  
* Lần sau nạp lại 800 bản ghi cũ và 200 bản ghi mới.  
* Hệ thống xác định khóa phù hợp, không tạo trùng 800 bản ghi cũ.  
* Tổng số bản ghi duy nhất là 1.200.

**Chạy lại khi lỗi:** nếu dữ liệu đã lưu vào Raw Storage nhưng lỗi ở bước xử lý hoặc nạp, chạy lại từ batch đó, không cần thu thập lại.

# **13\. Acceptance Criteria – Tiêu chí nghiệm thu**

| ID | Tiêu chí | Kết quả mong đợi | Cách kiểm tra |
| :---: | :---: | :---: | :---: |
| AC-01 | LADE Extraction | Đọc được dataset | Các file đã chọn đọc thành công, có báo cáo schema và số bản ghi |
| AC-02 | External Ingestion | Tiếp nhận được ít nhất một nguồn bên ngoài | Có batch OpenStreetMap trạng thái **`stored`** |
| AC-03 | Multi-format | Hỗ trợ định dạng phù hợp như CSV, JSON, Parquet | Đọc thành công file mẫu của từng định dạng sử dụng |
| AC-04 | Raw Storage | Lưu được dữ liệu gốc | Checksum file gốc không đổi sau khi xử lý |
| AC-05 | Cleaning | Phát hiện và xử lý lỗi dữ liệu | Dữ liệu mẫu có lỗi được xử lý đúng quy tắc, số bản ghi đối soát khớp |
| AC-06 | Transformation | Chuyển đổi dữ liệu theo schema đích | Tên cột và kiểu dữ liệu khớp **`configs/schemas/`** |
| AC-07 | Validation | Kiểm tra chất lượng dữ liệu | Bản ghi sai vào quarantine kèm lý do, batch lỗi nặng không được nạp |
| AC-08 | Data Warehouse | Nạp được dữ liệu từ cả hai pipeline | Truy vấn có dữ liệu ở **`source_lade`** và **`source_external`**, số lượng khớp Load Report |
| AC-09 | Independent Execution | Hai pipeline chạy độc lập | Cố ý làm một pipeline lỗi, pipeline còn lại vẫn hoàn thành |
| AC-10 | Batch Management | Theo dõi được từng batch | Tra **`batch_id`** ra nguồn, thời điểm, trạng thái |
| AC-11 | Data Selection | Có thể chọn dữ liệu từ từng pipeline | Xuất được dataset riêng của mỗi pipeline vào **`data/selected/`** |
| AC-12 | Data Combination | Có thể kết hợp khi có quan hệ dữ liệu phù hợp | Một truy vấn kết hợp chạy được, có ghi tiêu chí liên kết và tỷ lệ bản ghi ghép được |
| AC-13 | Extensibility | Có thể bổ sung nguồn dữ liệu mới | Thêm một nguồn thử mà không sửa code của nguồn cũ |
| AC-14 | Idempotency | Chạy lại không tạo bản ghi trùng | Nạp lại cùng một batch, số dòng trong warehouse không đổi |

# **15\. Kết luận định hướng**

Hệ thống được xây dựng theo tư tưởng:

1. **Pipeline 1:** tiếp nhận dataset LaDe có sẵn.  
2. **Pipeline 2:** tiếp nhận dữ liệu từ nhiều nguồn bên ngoài, không giới hạn ở web crawler.  
3. **Raw Storage:** lưu trữ dữ liệu gốc và metadata riêng theo nguồn.  
4. **Data Processing:** Cleaning, Transformation và Validation theo cấu trúc của từng nguồn.  
5. **Data Warehouse:** lưu trữ tập trung dữ liệu từ nhiều pipeline nhưng không ép chúng chung schema.  
6. **Data Mining:** cho phép nhóm tự chọn Pipeline 1, Pipeline 2 hoặc kết hợp cả hai để khai thác.

**Điểm cốt lõi:** xây dựng một hệ thống tiếp nhận và xử lý dữ liệu đa nguồn có khả năng mở rộng, thay vì chỉ xây dựng một pipeline phục vụ riêng cho dataset LaDe.

[image1]: <data:image/png;base64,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>

[image2]: <data:image/png;base64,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>