(() => {
  const root = document.documentElement;
  // Safari page zoom can scale viewport units differently from the layout width.
  // Size rem-based content from the space the columns actually have.
  let layoutWidth, resizeTimer;
  function sizeDesktop() {
    if (layoutWidth === root.clientWidth) return;
    layoutWidth = root.clientWidth;
    // At 1800px use the former 50% zoom reference (32px / 2).
    // Let type grow more slowly than the viewport on wider desktops.
    const unit = Math.min(layoutWidth / 112.5, 6 + layoutWidth / 180);
    root.style.setProperty('--desktop-unit', unit + 'px');
  }
  sizeDesktop();
  window.addEventListener('resize', sizeDesktop);
  // Safari may resize the layout without firing window.resize on page zoom.
  // Write after the observer callback so changing rem sizes cannot invalidate this delivery.
  new ResizeObserver(() => {
    if (layoutWidth === root.clientWidth) return;
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(sizeDesktop, 0);
  }).observe(root);

  const themeKey = 'vasha-theme';
  const languageKey = 'vasha-language';
  const motionKey = 'vasha-home-motion';
  const home = root.hasAttribute('data-home-motion');
  if (home && localStorage.getItem(motionKey) === 'paused') root.dataset.homeMotion = 'paused';
  root.dataset.theme = (localStorage.getItem(themeKey) ?? localStorage.getItem('vasha-login-theme')) === 'dark' ? 'dark' : 'light';
  root.lang = localStorage.getItem(languageKey) === 'en' ? 'en' : 'vi';

  const dictionary = new Map([
    ['Khám phá hệ thống sau khi đăng nhập', 'Explore the platform after signing in'],
    ['Xe tải lấy hàng tại kho trung tâm, chạy qua thành phố và giao hàng tại điểm nhận', 'A truck picks up goods at the central warehouse, crosses the city and delivers them to the pickup point'],
    ['Chuyển động', 'Motion'], ['Theo thiết bị', 'Use device setting'], ['Tạm dừng', 'Pause animations'],
    ["Bản đồ", "Map"],
    ["Điểm đánh dấu", "Map marker"],
    ["Phóng to", "Zoom in"],
    ["Thu nhỏ", "Zoom out"],
    ["Đặt lại hướng Bắc", "Reset bearing to north"],
    ["Bật toàn màn hình", "Enter fullscreen"],
    ["Thoát toàn màn hình", "Exit fullscreen"],
    ["Hiện hoặc ẩn nguồn bản đồ", "Toggle attribution"],
    ["Tải lại", "Reload"],
    ["Xóa vùng", "Clear areas"],
    ["Xoay trái", "Rotate left"],
    ["Xoay phải", "Rotate right"],
    ["Vừa khung", "Fit to view"],
    ["Mở góc đã lưu", "Open saved view"],
    ["Lưu góc nhìn", "Save view"],
    ["Trước", "Previous"],
    ["Tiếp", "Next"],
    ["Xếp hạng", "Ranking"],
    ["Góc nhìn cá nhân", "Saved view"],
    ["Chưa kết nối nguồn cảnh báo", "No alert source connected"],
    ["Khối lượng công việc", "Workload"],
    ["Giao thông", "Traffic"],
    ["Thời tiết", "Weather"],
    ["Lượng mưa", "Rainfall"],
    ["Nhiệt độ", "Temperature"],
    ["Gió", "Wind"],
    ["Nguy cơ chậm giao", "Late delivery risk"],
    ["Rủi ro tổng hợp", "Combined risk"],
    ["Khu vực ảnh hưởng", "Affected areas"],
    ["Không tìm thấy thành phố.", "City not found."],
    ["Giờ nhận tích lũy", "Acceptance hour cutoff"],
    ["Đang tải bản đồ…", "Loading map…"],
    ["Không khởi tạo được bản đồ. Kiểm tra WebGL và tải lại.", "The map could not start. Check WebGL and reload."],
    ["Không tải được một phần bản đồ OpenFreeMap.", "Some OpenFreeMap tiles could not load."],
    ["Góc nhìn", "Camera view"],
    ["Giữ chuột phải và kéo để xoay hoặc nghiêng.", "Right-click and drag to rotate or tilt."],
    ["Không có dữ liệu trong khoảng đã chọn.", "No data for the selected dates."],
    ["Dữ liệu một phần", "Partial data"],
    ["Dữ liệu cũ", "Outdated data"],
    ["Chỉ so sánh tối đa 4 thành phố. Hãy bỏ chọn một thành phố trước.", "Compare up to 4 cities. Deselect a city first."],
    ["Vị trí địa lý", "Location"],
    ["Số cảnh báo", "Alerts"],
    ["Đơn có nguy cơ chậm", "Orders at risk of delay"],
    ["Rủi ro vận hành", "Operational risk"],
    ["Ranh giới", "Boundaries"],
    ["Chưa có số liệu.", "No data available."],
    ["LaDe · Silver · giờ nhận theo dữ liệu gốc", "LaDe · Silver · original acceptance times"],
    ["Ngày kết thúc phải từ ngày bắt đầu.", "The end date must be on or after the start date."],
    ["Đang chọn", "Selected"],
    ["Chỉ so sánh tối đa 4 đối tượng.", "Select up to 4 items to compare."],
    ["Chọn điểm thứ hai trên bản đồ.", "Select the second point on the map."],
    ["Chọn vùng lớn hơn.", "Select a larger area."],
    ["Đã mở góc nhìn.", "Saved view opened."],
    ["Không đọc được góc nhìn đã lưu.", "Could not open the saved view."],
    ["Đã lưu trên trình duyệt này.", "View saved in this browser."],
    ["Không thể lưu góc nhìn.", "Could not save this view."],
    ["Thu gọn", "Collapse"],
    ["Cấu hình lớp", "Layer preset"],
    ["Chưa có nguồn khả dụng cho nhóm này.", "No data source is available for this group."],
    ["OpenFreeMap · OSM · chưa rõ ngày cập nhật", "OpenFreeMap · OSM · update date unknown"],
    ["OSM · tính theo khung nhìn", "OSM · calculated for the current view"],
    ["Chiều cao công trình có thể là ước lượng. Tài xế hiển thị tại tác vụ cuối trong bộ lọc. Chọn đối tượng để xem trình tự.", "Building heights may be estimates. Each courier appears at their last filtered task. Select a courier to see the sequence."],
    ["Chọn hai góc hoặc hai điểm trên bản đồ.", "Select two corners or points on the map."],
    ["10 ô nhiều tác vụ nhất", "10 busiest cells"],
    ["Kéo để di chuyển. Cuộn để thu phóng. Giữ chuột phải và kéo để xoay hoặc nghiêng.", "Drag to pan. Scroll to zoom. Right-click and drag to rotate or tilt."],
    ["OpenFreeMap · OpenStreetMap. Công trình hiện từ mức thu phóng 13, tác vụ từ mức 12. Chiều cao có thể là ước lượng.", "OpenFreeMap · OpenStreetMap. Buildings appear at zoom 13 and tasks at zoom 12. Heights may be estimates."],
    ["LaDe chỉ xác định tác vụ. Chưa có khóa ghép lấy và giao.", "LaDe identifies tasks. Pickup and delivery records cannot be paired."],
    ["Thời lượng", "Duration"],
    ["Thời lượng hợp lệ", "Valid duration"],
    ["Thiếu hoặc không hợp lệ", "Missing or invalid"],
    ["Chưa có kết quả AI, VLRI, thời tiết hoặc giao thông theo thời điểm tác vụ. Điểm nóng chỉ phản ánh mật độ logistics.", "AI, VLRI, weather and traffic data are unavailable for the task time. Hotspots show task density only."],
    ["Thu gọn thông tin", "Collapse details"],
    ["Ô lục giác bán kính 95 m. Chiều cao và màu theo tổng tác vụ trong bộ lọc.", "Each hexagon has a radius of 95 m. Height and color show the filtered task count."],
    ["Đang tải", "Loading"],
    ["Phóng đến mức 13 và đợi đường phố tải xong.", "Zoom to level 13 and wait for streets to load."],
    ["Không tìm được đường trong dữ liệu đã tải.", "No route found in the loaded data."],
    ["Thay thế", "Alternative"],
    ["Đề xuất", "Suggested"],
    ["A* · đường hai chiều trong các ô OSM đã tải. Ghép đỉnh trong 250 m. Chưa xét cấm rẽ, một chiều, thời gian hay rủi ro. Chỉ dùng để phân tích.", "A* treats roads in loaded OSM tiles as two-way and matches nodes within 250 m. It ignores turn restrictions, one-way rules, time and risk. For analysis only."],
    ["Sự kiện lịch sử · Chưa có ETA và rủi ro dự đoán.", "Historical events · ETA and risk predictions unavailable."],
    ['Số thành phố','Cities'], ['Độ rõ của cột','Column opacity'],
    ['Toàn cảnh','Network'], ['Tất cả thành phố','All cities'], ['Tìm thành phố','Find a city'],
    ['Chỉ số hiển thị','Display metric'], ['Cột dữ liệu 3D','3D columns'], ['Hiển thị toàn cảnh','Network display'],
    ['Tổng quan mạng lưới','Network overview'], ['Tác vụ / nhóm','Tasks per group'], ['Tác vụ lấy hàng','Pickup tasks'],
    ['Tác vụ giao hàng','Delivery tasks'], ['Phân bố nghiệp vụ','Task breakdown'], ['Khám phá thành phố','Explore city'],
    ['Khám phá cụm nhiều tác vụ nhất','Explore busiest cluster'], ['Xem đường phố','Street view'],
    ['So sánh thành phố','Compare cities'], ['Từ ngày','From'], ['Đến ngày','To'],
    ['Cụm tác vụ','Task cluster'], ['Cụm · số tác vụ','Cluster · tasks'], ['Ô lục giác','Hexagon'],
    ['Chọn tối đa 4 thành phố. Công trình, tuyến đường và tác vụ hiện khi khám phá sâu hơn.', 'Compare up to 4 cities. Zoom into a city to see buildings, routes and tasks.'],
    ['Nhóm tài xế tính riêng theo thành phố và nghiệp vụ. Chưa có nguồn cảnh báo và rủi ro.', 'Courier groups are counted by city and task type. Alert and risk data are unavailable.'],
    ['Dữ liệu LaDe chưa khả dụng. Bạn vẫn có thể xem bản đồ.', 'LaDe data unavailable. You can still explore the map.'],
    ['Luồng dữ liệu','Data pipeline'], ['Tối ưu hóa','Optimization'], ['Mô phỏng','Simulation'],
    ['Chi tiết vận hành','Operations detail'], ['Lớp dữ liệu','Map layers'], ['Tài xế','Couriers'],
    ['Đơn hàng','Orders'], ['Phân tích không gian','Spatial analysis'], ['Cảnh báo','Alerts'],
    ['Cài đặt bản đồ','Map settings'], ['Thông tin','Details'], ['Nhóm tài xế','Courier groups'],
    ['Ô có dữ liệu','Occupied cells'], ['LaDe · Lịch sử','LaDe · Historical'], ['Cả ngày','Full day'],
    ['Đặt lại','Reset'], ['Góc nghiêng','Oblique'], ['Từ trên xuống','Overhead'], ['Góc thấp','Low angle'],
    ['Tự do','Free'], ['Bản đồ nền','Base map'], ['Công trình 3D','3D buildings'], ['Đường phố','Streets'],
    ['Mật độ giao thông','Traffic density'], ['Mật độ giao thông · xe/km','Traffic density · vehicles/km'],
    ['Chưa có số liệu xe/km. Chọn tệp GeoJSON của thành phố này.','No vehicle density data. Select a GeoJSON file for this city.'],
    ['Chọn tệp giao thông','Choose traffic file'], ['Gỡ dữ liệu giao thông','Remove traffic data'],
    ['Hiện mật độ xe theo đoạn đường','Show vehicle density by road segment'],
    ['Thời điểm của tệp độc lập với bộ lọc tác vụ.','The file timestamp is independent of task filters.'],
    ['Kiểm tra thành phố, nguồn, thời điểm và số xe/km trong tệp GeoJSON (tối đa 5 MB).','Check the city, source, timestamp and vehicles/km in your GeoJSON file (5 MB maximum).'],
    ['Overture Maps bổ sung công trình từ mức 14. Khi thiếu chiều cao, bản đồ dùng 3 m mỗi tầng hoặc 8 m nếu chưa rõ số tầng.', 'Overture Maps adds buildings at zoom 14. Missing heights are estimated at 3 m per floor or 8 m if the floor count is unknown.'],
    ['Tên đường','Street names'], ['Số nhà','House numbers'], ['Đường sắt','Railways'],
    ['Cơ quan và dịch vụ công','Institutions and public services'], ['Tên sông hồ','River and lake names'],
    ['Tiện ích và điểm tham quan','Amenities and attractions'],
    ['Chọn một nhãn để xem tên và tọa độ.','Select a label to see its name and coordinates.'],
    ['Tên địa điểm','Place names'], ['Công viên','Parks'], ['Mặt nước','Water'], ['Địa giới','Boundaries'],
    ['Điểm lấy hàng','Pickup points'], ['Điểm giao hàng','Delivery points'], ['Trình tự tác vụ','Task sequence'],
    ['Tuyến đề xuất','Suggested route'], ['Tuyến thay thế','Alternative route'], ['Mật độ tác vụ','Task density'],
    ['Điểm nóng','Hotspots'], ['Môi trường','Environment'], ['Rủi ro','Risk'], ['Tùy chỉnh','Custom'],
    ['Tác vụ theo giờ nhận','Tasks by acceptance hour'], ['Nguồn dữ liệu','Data source'], ['Khoanh vùng','Select area'],
    ['Đo khoảng cách','Measure distance'], ['Bỏ chọn','Clear selection'], ['Tính tuyến tham khảo','Explore routes'],
    ['Tìm mã tài xế','Search courier ID'], ['Mã tác vụ hoặc tài xế','Task or courier ID'],
    ['Mọi khu vực','All regions'], ['Mọi thời lượng','All durations'], ['Chưa có nguồn','No source available'],
    ['Chọn điểm trên bản đồ hoặc tìm mã để so sánh. Mỗi nhóm tài xế được xác định theo thành phố và nghiệp vụ.', 'Select a point or search by ID to compare. Couriers are grouped by city and task type.'],
    ['LaDe → Bronze → silver.unified_tasks · WGS84 theo DE · năm tham chiếu 2021. Giờ gốc không kèm múi giờ. Tọa độ tác vụ không phải GPS trực tiếp.', 'LaDe → Bronze → silver.unified_tasks · WGS84 per DE · reference year 2021. No source time zone. Historical task locations only.'],
    ['Tổng quan','Overview'], ['Nhu cầu','Demand'], ['Khu vực','Regions'], ['Vận hành','Operations'],
    ['Không hợp lệ / 0','Invalid / 0'], ['Trên 24 giờ','Over 24 hours'],
    ['0–15 phút','0–15 min'], ['15–30 phút','15–30 min'], ['30–60 phút','30–60 min'],
    ['1–2 giờ','1–2 h'], ['2–4 giờ','2–4 h'], ['4–8 giờ','4–8 h'], ['8–24 giờ','8–24 h'],
    ['Số tác vụ theo nhóm','Tasks by group'], ['ID shipper','Courier ID'], ['Tác vụ','Tasks'],
    ['Chất lượng dịch vụ','Service quality'], ['Giao hàng · Lấy hàng · Tổng tác vụ','Delivery · Pickup · Total tasks'],
    ['Cài đặt giao diện', 'Display settings'], ['Giao diện', 'Appearance'], ['Ngôn ngữ', 'Language'],
    ['Chế độ sáng', 'Light mode'], ['Chế độ tối', 'Dark mode'], ['Trang chủ', 'Home'],
    ['Phân tích', 'Analytics'], ['Bản đồ 3D', '3D map'], ['Quản trị', 'Administration'],
    ['Quản trị viên · ADMIN', 'Administrator · ADMIN'], ['Người dùng · USER', 'User · USER'],
    ['Quản trị viên VASHA', 'VASHA Administrator'], ['VASHA Express — Trang chủ', 'VASHA Express — Home'],
    ['Đăng xuất', 'Sign out'], ['Đăng nhập', 'Sign in'], ['Hồ sơ cá nhân', 'My profile'],
    ['Nhìn toàn cảnh. Hiểu từng chuyển động', 'See the big picture. Understand every movement'],
    ['Chào mừng trở lại,', 'Welcome back,'],
    ['Nhìn toàn cảnh.', 'See the big picture.'], ['Hiểu từng chuyển động', 'Understand every movement'],
    ['Chức năng chính', 'Main navigation'], ['Điều hướng chính', 'Main navigation'],
    ['Bạn muốn bắt đầu từ đâu?', 'Where would you like to start?'], ['Các chức năng', 'Features'],
    ['Quản lý tài khoản', 'Manage accounts'], ['Khám phá phân tích', 'Explore analytics'],
    ['Cấp tài khoản, cập nhật và quản lý truy cập.', 'Create accounts, update details and manage access.'],
    ['Tổng quan, thời gian, khu vực và giao nhận.', 'Overview, trends, regions and delivery operations.'],
    ['Phân tích hoạt động', 'Operations analytics'], ['Khám phá không gian 3D', 'Explore the 3D map'],
    ['Phân bố tác vụ theo khu vực và thời gian.', 'Task distribution by region and time.'],
    ['Kiện hàng qua ba bước xử lý đến kho, cửa hàng và nhà ở. Cột màu cho biết số kiện chờ xe đến lấy.', 'Parcels pass through three stages on their way to a warehouse, shop and home. Colored bars show how many parcels await pickup.'],
    ['Mô hình minh họa · Chưa liên kết dữ liệu thực tế', 'Illustrative model · No live data connection'],
    ['Không gian làm việc của bạn trên VASHA Express. Kết nối dữ liệu, khám phá hoạt động logistics và quản lý quyền truy cập từ một nơi.', 'Your VASHA Express workspace for logistics data, analysis and access management.'],
    ['Không gian làm việc của bạn trên VASHA Express. Kết nối dữ liệu, khám phá hoạt động logistics và khai thác thông tin từ một nơi.', 'Your VASHA Express workspace for logistics data and analysis.'],
    ['Bản đồ mật độ 3D', '3D density map'], ['Khám phá sự phân bố hoạt động trong không gian địa lý.', 'Explore how logistics activity is distributed geographically.'],
    ['Lựa chọn khu vực', 'Select a region'], ['Thành phố và khu vực phân tích.', 'Cities and regions for analysis.'],
    ['Thời gian & lớp dữ liệu', 'Time and data layers'], ['Phân bố không gian', 'Spatial distribution'],
    ['Công việc', 'Work'],
    ['Thông tin cơ bản', 'Basic information'],
    ['Liên hệ', 'Contact'],
    ['Học vấn', 'Education'],
    ['Gia đình', 'Family'],
    ['Quá trình làm việc', 'Work history'],
    ['Kinh nghiệm', 'Experience'],
    ['Hợp đồng & nơi làm việc', 'Contract and workplace'],
    ['Công ty', 'Company'],
    ['Loại hợp đồng', 'Contract type'],
    ['Ngày ký hợp đồng', 'Contract signing date'],
    ['Thời hạn hợp đồng', 'Contract term'],
    ['Địa điểm làm việc', 'Work location'],
    ['Vị trí công việc', 'Job details'],
    ['Phòng ban', 'Department'],
    ['Chức danh', 'Job title'],
    ['Chức vụ', 'Position'],
    ['Thông tin cá nhân', 'Personal information'],
    ['Họ', 'Last name'],
    ['Chữ lót', 'Middle name'],
    ['Tên', 'First name'],
    ['Ngày tháng năm sinh', 'Date of birth'],
    ['Dân tộc', 'Ethnicity'],
    ['Tôn giáo', 'Religion'],
    ['Quốc tịch', 'Nationality'],
    ['Nguyên quán', 'Place of origin'],
    ['Trình độ học vấn', 'Education level'],
    ['Tình trạng hôn nhân', 'Marital status'],
    ['Giấy tờ định danh', 'Identity documents'],
    ['Căn cước công dân', 'Citizen ID'],
    ['Ngày cấp căn cước công dân', 'ID issue date'],
    ['Nơi cấp căn cước công dân', 'ID issuing authority'],
    ['Hộ chiếu', 'Passport'],
    ['Ngày cấp hộ chiếu', 'Passport issue date'],
    ['Nơi cấp hộ chiếu', 'Passport issuing authority'],
    ['Thuế, ngân hàng & bảo hiểm', 'Tax, banking and insurance'],
    ['Mã số thuế', 'Tax ID'],
    ['Tên ngân hàng', 'Bank name'],
    ['Số tài khoản', 'Account number'],
    ['Số sổ BHXH', 'Social insurance number'],
    ['Email & điện thoại', 'Email and phone'],
    ['Email nhân viên', 'Employee email'],
    ['Email công ty', 'Work email'],
    ['Điện thoại di động', 'Mobile phone'],
    ['Địa chỉ liên hệ', 'Contact address'],
    ['Hộ khẩu thường trú', 'Permanent address'],
    ['Địa chỉ tạm trú', 'Temporary address'],
    ['Người liên hệ khẩn cấp', 'Emergency contact'],
    ['Họ và tên người liên hệ', 'Contact name'],
    ['Vai trò / Mối quan hệ', 'Role / Relationship'],
    ['Số điện thoại liên hệ khẩn cấp', 'Emergency phone number'],
    ['Thêm học vấn', 'Add education'],
    ['Chuyên môn', 'Qualification'],
    ['Chuyên ngành', 'Major'],
    ['Loại tốt nghiệp', 'Degree classification'],
    ['Chứng chỉ', 'Certificate'],
    ['Ngày tốt nghiệp', 'Graduation date'],
    ['Nơi tốt nghiệp', 'Institution'],
    ['Thông tin gia đình', 'Family information'],
    ['Thêm thành viên', 'Add family member'],
    ['Thành viên', 'Family member'],
    ['Mối quan hệ', 'Relationship'],
    ['Nghề nghiệp', 'Occupation'],
    ['Số điện thoại', 'Phone number'],
    ['Địa chỉ', 'Address'],
    ['Thông tin người phụ thuộc', 'Dependent information'],
    ['Thêm quá trình làm việc', 'Add employment'],
    ['Ghi chú', 'Notes'],
    ['Kinh nghiệm làm việc', 'Work experience'],
    ['Thêm kinh nghiệm', 'Add experience'],
    ['Công ty / Đơn vị', 'Company / Organization'],
    ['Vị trí đảm nhiệm', 'Position held'],
    ['Công việc phụ trách', 'Responsibilities'],
    ['Kết quả / Thành tích', 'Results / Achievements'],
    ['Kỹ năng tích lũy', 'Skills gained'],
    ['Chưa cập nhật', 'Not provided'],
    ['Chưa cập nhật phòng ban', 'Department not set'],
    ['Chưa cập nhật công ty', 'Company not set'],
    ['Các mục hồ sơ', 'Profile sections'],
    ['Chỉnh sửa hồ sơ', 'Edit profile'],
    ['Hủy chỉnh sửa', 'Cancel editing'],
    ['Lưu hồ sơ', 'Save profile'],
    ['File đính kèm', 'Attachments'],
    ['Chọn file đính kèm', 'Choose attachments'],
    ['Tệp đính kèm được hiển thị trong phiên hiện tại.', 'Attachments are available during this session.'],
    ['Chưa có file đính kèm.', 'No attachments yet.'],
    ['Bỏ tệp', 'Remove file'],
    ['Xóa mục này', 'Remove entry'],
    ['Chưa có thông tin', 'No information yet'],
    ['Đang chỉnh sửa · Thay đổi chỉ được giữ sau khi chọn Lưu hồ sơ.', 'Editing · Select Save profile to keep your changes.'],
    ['Thông tin nhân viên, công việc và quá trình làm việc.', 'Employee information, job details and work history.'],
    ['Xem hồ sơ của tôi', 'View my profile'], ['Xem hồ sơ cá nhân', 'View profile'], ['Về trang chủ', 'Back to home'],
    ['Đổi mật khẩu', 'Change password'], ['Tài khoản', 'Accounts'], ['Tạo tài khoản', 'Create account'],
    ['Vai trò & phân quyền', 'Roles and permissions'], ['Cấp quyền truy cập đúng người, đúng vai trò.', 'Manage accounts and their access.'],
    ['Tìm tài khoản', 'Find accounts'], ['Họ tên, tên đăng nhập, email…', 'Name, username, email…'],
    ['Họ tên / Tên đăng nhập', 'Name / Username'], ['Họ và tên', 'Full name'], ['Tên đăng nhập', 'Username'],
    ['Tất cả vai trò', 'All roles'], ['Tất cả trạng thái', 'All statuses'], ['Vai trò', 'Role'],
    ['Người dùng', 'User'], ['Quản trị viên', 'Administrator'], ['Trạng thái', 'Status'],
    ['Đang hoạt động', 'Active'], ['Đã vô hiệu hóa', 'Disabled'], ['Lần đăng nhập gần nhất', 'Last sign-in'],
    ['Chưa đăng nhập', 'Never signed in'], ['Thao tác', 'Actions'], ['Chi tiết', 'Details'],
    ['Xoá bộ lọc', 'Clear filters'], ['Danh sách tài khoản', 'Account list'], ['Cập nhật tài khoản', 'Update account'],
    ['Cập nhật thông tin', 'Update details'], ['Cấp lại mật khẩu', 'Reset password'], ['Mật khẩu tạm thời', 'Temporary password'],
    ['Cấp mật khẩu', 'Issue password'], ['Lưu thay đổi', 'Save changes'], ['Hủy', 'Cancel'],
    ['Không bắt buộc', 'Optional'], ['Ngày tạo', 'Created'], ['Người tạo', 'Created by'],
    ['Thông tin và quyền truy cập của tài khoản.', 'Account details and access permissions.'],
    ['Tôi đồng ý với', 'I agree to the'], ['và', 'and'],
    ['Điều khoản và quyền riêng tư', 'Terms and privacy'], ['Điều khoản & Chính sách', 'Terms and policies'],
    ['Chính sách riêng tư', 'Privacy policy'], ['Điều khoản sử dụng', 'Terms of use'],
    ['Lưu trữ trình duyệt', 'Browser storage'], ['Sử dụng tài khoản', 'Account use'],
    ['Dữ liệu trên thiết bị này', 'Data on this device'], ['Dữ liệu phân tích', 'Analytics data'],
    ['Hỗ trợ tài khoản', 'Account support'], ['Giới thiệu', 'Overview'], ['Tính năng', 'Features'],
    ['Cách hoạt động', 'How it works'], ['Khám phá hệ thống', 'Explore the platform'],
    ['Phân tích hoạt động giao nhận', 'Pickup and delivery analytics'],
    ['Theo dõi khối lượng tác vụ, tải công việc và thời gian xử lý theo khu vực.', 'Track task volumes, workload and handling times by region.'],
    ['Bộ lọc', 'Filters'], ['Từ ngày', 'Start date'], ['Đến ngày', 'End date'], ['Khu vực', 'Region'],
    ['Nguồn tác vụ', 'Task type'], ['Thành phố', 'City'], ['Điểm tác vụ · AOI', 'Task location · AOI'],
    ['Nhân viên · courier_id', 'Courier · courier_id'], ['Mã tác vụ · order_id', 'Task ID · order_id'],
    ['Tất cả nghiệp vụ', 'All task types'], ['Tất cả thành phố', 'All cities'], ['Đặt lại', 'Reset'],
    ['Khoảng ngày áp dụng cho xu hướng. Các ô bị khóa cần dữ liệu chi tiết hơn từ Backend.', 'The date range applies to trends. Disabled filters require more detailed backend data.'],
    ['Phạm vi: toàn bộ thời gian trong kho dữ liệu', 'Scope: all dates in the data warehouse'],
    ['Cainiao LaDe · Dữ liệu lịch sử · tối đa 100.000 dòng/file', 'Cainiao LaDe · Historical data · Up to 100,000 rows per file'],
    ['Theo nhân viên, thành phố và nghiệp vụ', 'By courier, city and task type'], ['Tổng tác vụ', 'Total tasks'],
    ['Giao hàng', 'Delivery'], ['Lấy hàng', 'Pickup'], ['Nhóm nhân viên giao nhận', 'Courier groups'],
    ['Số tác vụ giao nhận theo ngày', 'Daily delivery and pickup volume'],
    ['Miền giao hàng và lấy hàng · Tổng tác vụ · Ước lượng 3 ngày', 'Delivery and pickup areas · Total tasks · Three-day forecast'],
    ['Ước lượng 3 ngày tới', 'Three-day forecast'], ['Ước lượng 3 ngày', 'Three-day forecast'],
    ['Chưa có dữ liệu dự báo để hiển thị.', 'Forecast data is unavailable.'],
    ['So sánh khu vực', 'Regional comparison'], ['Giao / lấy · Tỷ trọng · Nhân viên · Tải công việc · Thời gian xử lý', 'Delivery / pickup · Share · Couriers · Workload · Handling time'],
    ['So sánh khối lượng và tải công việc', 'Volume and workload comparison'], ['Chi tiết khu vực', 'Regional details'],
    ['Nhóm khu vực', 'Region group'], ['Khối lượng giao / lấy', 'Delivery / pickup volume'], ['Tổng · Tỷ trọng', 'Total · Share'],
    ['Nhân viên', 'Couriers'], ['Tác vụ / nhân viên', 'Tasks per courier'], ['Xử lý TB', 'Avg. handling time'],
    ['Chi tiết vận hành', 'Operations details'],
    ['Cơ cấu tác vụ · Khối lượng theo giờ · Nhân viên · AOI · Phân bố thời gian xử lý', 'Task mix · Hourly volume · Couriers · AOI · Handling time distribution'],
    ['Số liệu theo ngày', 'Daily figures'], ['Khoảng thời gian', 'Period'], ['Cơ cấu tác vụ', 'Task mix'],
    ['Khối lượng theo giờ', 'Hourly volume'], ['Giờ', 'Hour'], ['Thứ', 'Weekday'],
    ['Hiển thị khối lượng theo', 'Group volume by'], ['Số tác vụ', 'Tasks'],
    ['Nhân viên và điểm tác vụ', 'Couriers and task locations'], ['Nghiệp vụ', 'Task type'],
    ['Số dòng', 'Rows'], ['Sắp xếp theo', 'Sort by'], ['Tác vụ/ngày', 'Tasks per day'],
    ['Thời lượng tăng dần', 'Shortest duration first'], ['Ngày hoạt động', 'Active days'],
    ['Thời lượng TB', 'Avg. duration'], ['Phân bố thời gian xử lý', 'Handling time distribution'],
    ['Đang tải dữ liệu…', 'Loading data…'], ['Không có dữ liệu.', 'No data available.'],
    ['Không có dữ liệu trong phạm vi này.', 'No data in this range.'], ['Thử lại', 'Retry'],
    ['Không tải được dữ liệu từ FastAPI. Hãy thử lại.', 'Could not load data from FastAPI. Please retry.'],
    ['Kho Gold chưa sẵn sàng.', 'The Gold data warehouse is not ready.'],
    ['Ngày kết thúc phải từ ngày bắt đầu trở đi.', 'The end date must be on or after the start date.'],
    ['Thứ Hai', 'Monday'], ['Thứ Ba', 'Tuesday'], ['Thứ Tư', 'Wednesday'], ['Thứ Năm', 'Thursday'],
    ['Thứ Sáu', 'Friday'], ['Thứ Bảy', 'Saturday'], ['Chủ Nhật', 'Sunday'],
    ['Chuyển chế độ sáng hoặc tối', 'Toggle light or dark mode'], ['Sáng', 'Light'], ['Tối', 'Dark'],
    ['Hiểu từng', 'Understand every'], ['chuyển động', 'movement'],
    ['Theo dõi hành trình hàng hóa từ kho đến điểm giao trên bản đồ 3D của VASHA Express.', 'Follow goods from warehouse to delivery on the VASHA Express 3D map.'],
    ['Kho hàng', 'Warehouses'], ['Vận tải', 'Transport'], ['Giao nhận', 'Pickup and delivery'],
    ['Bỏ qua điều hướng', 'Skip navigation'], ['Kho trung tâm', 'Central warehouse'],
    ['Tuyến vận chuyển', 'Transport route'], ['Điểm giao nhận', 'Delivery point'],
    ["Nhìn","See the"],
    ["toàn cảnh","big picture"],
    ["Mạng lưới logistics 3D","3D logistics network"],
    ["Trực quan hóa mọi hành trình","Visualize every journey"],
    ['Xem toàn mạng lưới hoặc tập trung vào từng tuyến vận chuyển.', 'View the entire network or focus on a single route.'],
    ["Mạng lưới logistics trong không gian 3D","The logistics network in 3D"],
    ['Chọn một chặng bên dưới để xem xe lấy hàng, di chuyển hoặc giao hàng.', 'Select a stage below to see the truck pick up, transport or deliver goods.'],
    ["Hệ thống vận hành như thế nào?","How does the platform work?"],
    ["Sẵn sàng khám phá VASHA?","Ready to explore VASHA?"],
    ["Đăng nhập để xem bản đồ 3D và phân tích hoạt động giao nhận.","Sign in to view the 3D map and analyze pickup and delivery operations."],
    ["Từ kho hàng đến điểm giao","From warehouse to delivery"],
    ["Mô hình minh họa 3D","Illustrative 3D model"],
    ['Xác định vị trí các kho và điểm giao trên bản đồ 3D.', 'Locate warehouses and delivery points on the 3D map.'],
    ['Theo dõi đường đi của kiện hàng qua từng chặng.', 'Follow a parcel through each leg of its journey.'],
    ['Xem hoạt động lấy hàng và giao hàng theo khu vực.', 'Explore pickups and deliveries by area.'],
    ['Tập hợp dữ liệu', 'Collect data'],
    ['Hệ thống tổng hợp dữ liệu lấy hàng và giao hàng theo thời gian, địa điểm.', 'The system groups pickups and deliveries by time and location.'],
    ["Tái hiện trong không gian 3D","Build the 3D view"],
    ['Bản đồ hiển thị vị trí và số lượng tác vụ ở từng khu vực.', 'The map shows locations and task volumes for each area.'],
    ['So sánh hoạt động', 'Compare activity'],
    ['Chọn khu vực và khoảng thời gian để so sánh lượng hàng giao và nhận.', 'Select an area and a date range to compare delivery and pickup volumes.'],
    ['Không gian 3D trực quan', 'Intuitive 3D view'], ['Kết nối toàn hành trình', 'Connect the whole journey'],
    ['Khám phá từng lớp vận hành', 'Explore operational layers'],
    ["Cập nhật ngày 14 tháng 12 năm 2026 · Bản thử nghiệm nội bộ", "Updated 14 December 2026 · Internal test version"],
    ["VASHA Express giúp nhóm dự án tìm hiểu hoạt động giao nhận qua dữ liệu lịch sử. Chỉ dùng tài khoản và dữ liệu thử. Không nhập thông tin cá nhân thật hoặc mật khẩu bạn đang dùng ở nơi khác.", "VASHA Express helps the project team explore historical pickup and delivery data. Use test accounts and sample data only. Do not enter real personal information or a password you use elsewhere."],
    ["Mục lục", "Contents"],
    ["Thông tin tài khoản và mục đích sử dụng", "Account information and its use"],
    ["Quản trị viên cấp tài khoản và có thể xem tên hiển thị, tên đăng nhập, email nếu có, vai trò, trạng thái và thông tin tạo tài khoản. Ứng dụng dùng các thông tin này để hiển thị hồ sơ, xác định quyền truy cập và hỗ trợ cấp lại mật khẩu.", "Administrators issue accounts and can see the display name, username, optional email, role, status and account creation details. The app uses these details to display profiles, determine access and help reset passwords."],
    ["Trình duyệt kiểm tra mật khẩu tại chỗ. Khi bạn đổi mật khẩu, ứng dụng lưu giá trị băm để đối chiếu lần sau. Người có quyền truy cập cùng hồ sơ trình duyệt có thể xem hoặc sửa dữ liệu cục bộ. Hãy dùng hồ sơ trình duyệt riêng trên máy dùng chung.", "The browser checks passwords locally. When you change a password, the app stores a hash for future checks. Anyone with access to the same browser profile may be able to view or change local data. Use a separate browser profile on shared devices."],
    ["Hồ sơ nhân viên và tệp đính kèm", "Employee profiles and attachments"],
    ["Biểu mẫu có các mục liên hệ, công việc, học vấn và gia đình. Các mục chi tiết này chỉ phục vụ thử nghiệm trong trang đang mở và có thể mất khi tải lại. Khi chọn tệp, biểu mẫu ghi nhận tên tệp trong bộ nhớ trang. Bản thử nghiệm không tải nội dung tệp lên máy chủ.", "The form includes contact, employment, education and family details. These fields are for testing in the open page and may be lost on reload. When a file is selected, the form keeps its name in page memory. This version does not upload file contents to a server."],
    ["Không dùng giấy tờ tùy thân, địa chỉ thật, thông tin người thân hoặc hồ sơ nhân sự thật để thử biểu mẫu. Tên tệp cũng có thể tiết lộ thông tin cá nhân.", "Do not test the form with identity documents, real addresses, family information or actual personnel records. File names can also reveal personal information."],
    ["Dữ liệu gửi đến dịch vụ phân tích", "Data sent to the analytics service"],
    ["Khi bạn mở Phân tích hoặc Bản đồ, trình duyệt gửi yêu cầu đọc dữ liệu qua máy chủ VASHA Express đến dịch vụ dữ liệu nội bộ. Tùy báo cáo, yêu cầu có thể gồm khoảng ngày, thành phố và loại tác vụ. Bạn có thể xem mã nhân viên giao nhận và số liệu theo khu vực trong kết quả.", "When you open Analytics or Maps, the browser requests data through the VASHA Express server from the internal data service. Depending on the report, requests may include dates, city and task type. Results may show courier IDs and regional figures."],
    ["Đường dẫn và tham số truy vấn có thể xuất hiện trong nhật ký máy chủ cùng địa chỉ mạng và thời điểm truy cập. Người vận hành máy chủ có thể xem các bản ghi đó. Thời hạn lưu nhật ký phụ thuộc vào môi trường triển khai. Xóa dữ liệu trình duyệt không xóa nhật ký máy chủ.", "Server logs may contain request paths and query parameters, network addresses and access times. Server operators may see these records. Log retention depends on the deployment. Clearing browser data does not delete server logs."],
    ["Yêu cầu về dữ liệu cá nhân", "Personal data requests"],
    ["Để xem, nhận bản sao, sửa, xóa, hạn chế hoặc phản đối việc xử lý dữ liệu, hãy liên hệ quản trị viên qua kênh nội bộ đã cấp tài khoản. Bạn cũng có thể yêu cầu rút lại sự đồng ý nếu việc xử lý dựa trên sự đồng ý của bạn.", "To access, obtain a copy of, correct or delete data, restrict processing or object to it, contact the administrator through the internal channel used to issue your account. You can also withdraw consent where processing relies on it."],
    ["Nêu tên đăng nhập, mục dữ liệu liên quan và điều bạn muốn thay đổi. Không gửi mật khẩu. Nếu yêu cầu liên quan đến nhật ký hoặc dữ liệu nguồn, hãy đề nghị quản trị viên chuyển đến nhóm vận hành phụ trách. Bạn có thể phản ánh khiếu nại qua cùng kênh hoặc với cơ quan có thẩm quyền.", "Provide your username, the relevant data and the action you want taken. Never send a password. For logs or source data, ask the administrator to refer your request to the responsible operations team. You may raise a complaint through the same channel or with the competent authority."],
    ["Phạm vi sử dụng", "Permitted use"],
    ["Bản nội bộ dành cho thành viên được cấp quyền học tập, kiểm thử và phân tích dữ liệu mẫu. Chỉ sử dụng tính năng và dữ liệu được giao. Không dùng hệ thống để đặt đơn, điều phối giao hàng thật hoặc theo dõi vị trí cá nhân.", "This internal version is for authorized members to learn, test and analyze sample data. Use only the features and data assigned to you. Do not use it to place orders, dispatch real deliveries or track individuals."],
    ["Tài khoản và phân quyền", "Accounts and permissions"],
    ["Đổi mật khẩu tạm thời khi đăng nhập lần đầu hoặc sau khi được cấp lại. Không chia sẻ tài khoản hoặc dùng phiên của người khác. Khi quên mật khẩu, liên hệ quản trị viên để được cấp lại. Đăng xuất sau khi làm việc trên từng tab.", "Change your temporary password at first sign-in or after a reset. Do not share accounts or use another person’s session. Contact the administrator for a reset if you forget your password. Sign out of each tab when done."],
    ["Người dùng có thể xem hồ sơ, phân tích và bản đồ theo quyền được cấp. Quản trị viên có thể tạo, cập nhật, cấp lại mật khẩu và vô hiệu hóa tài khoản người dùng. Khi bạn rời nhóm hoặc nghi ngờ có truy cập trái phép, hãy đề nghị quản trị viên kiểm tra và thu hồi quyền khi cần.", "Users may view their profile, analytics and maps as authorized. Administrators can create, update and disable user accounts and reset passwords. If you leave the team or suspect unauthorized access, ask the administrator to review and revoke access as needed."],
    ["Bảo vệ hệ thống và báo cáo sự cố", "Protecting the system and reporting incidents"],
    ["Không vượt quyền, sửa trái phép dữ liệu, gây gián đoạn dịch vụ hoặc tìm cách xác định danh tính người giao nhận từ mã và tọa độ. Nếu thấy dữ liệu ngoài phạm vi được cấp, hãy dừng thao tác, không sao chép và báo ngay cho quản trị viên, kèm thời điểm và tên màn hình.", "Do not bypass permissions, change data without authorization, disrupt the service or try to identify couriers from IDs and coordinates. If you see data outside your permissions, stop, do not copy it and promptly report the time and screen name to the administrator."],
    ["Giới hạn của báo cáo và bản đồ", "Report and map limitations"],
    ["Báo cáo dùng dữ liệu lịch sử Cainiao LaDe. Mẫu thử có thể thiếu ngày hoặc khu vực. Một số chỉ số dùng toàn bộ kỳ dữ liệu dù bạn đã lọc ngày. Bản đồ thể hiện mật độ tác vụ theo ô địa lý. Mô hình trên trang chủ chỉ để minh họa.", "Reports use historical Cainiao LaDe data. Samples may omit dates or regions. Some metrics cover the full dataset even when a date filter is active. Maps show task density by geographic cell. The homepage model is illustrative."],
    ["Kiểm tra nguồn, phạm vi và bộ lọc trước khi trích dẫn. Không dùng riêng các kết quả này để dự báo nhu cầu thực tế, đánh giá nhân viên hoặc ra quyết định vận hành. Khi dịch vụ dữ liệu gián đoạn, báo cáo có thể không đầy đủ.", "Check sources, coverage and filters before quoting results. Do not rely on these results alone to predict actual demand, assess employees or make operational decisions. Reports may be incomplete during service interruptions."],
    ["Quyền sử dụng và chia sẻ", "Use and sharing rights"],
    ["Quyền truy cập không chuyển giao quyền sở hữu phần mềm, hình ảnh hoặc dữ liệu nguồn. Khi sử dụng lại, hãy ghi nguồn và tuân thủ giấy phép tương ứng. Chỉ chia sẻ báo cáo, ảnh chụp và tệp xuất với người được phép. Loại bỏ mã định danh và thông tin riêng tư trước khi chia sẻ.", "Access does not transfer ownership of software, images or source data. Attribute sources and follow the applicable licenses when reusing material. Share reports, screenshots and exports only with authorized recipients. Remove identifiers and private information first."],
    ["Thay đổi và hỗ trợ", "Changes and support"],
    ["Tính năng và dữ liệu mẫu có thể thay đổi trong quá trình thử nghiệm. Xem ngày cập nhật ở đầu trang để nhận biết phiên bản tài liệu. Nếu chưa rõ quyền sử dụng hoặc cần báo lỗi, hãy liên hệ người đã cấp tài khoản trước khi tiếp tục.", "Features and sample data may change during testing. The date at the top identifies this document version. If you are unsure about permissions or need to report an issue, contact the person who issued your account before continuing."],
    ["Dữ liệu nào còn lại sau khi đăng xuất?", "What stays after sign-out?"],
    ["Phiên đăng nhập (sessionStorage) gồm mã tài khoản và mã phiên bản thông tin đăng nhập của từng tab. Đăng xuất xóa hai mục này trong tab hiện tại. Nếu bạn mở nhiều tab, hãy đăng xuất ở từng tab.", "The sign-in session (sessionStorage) holds the account ID and credential revision for each tab. Signing out clears both items in the current tab. If several tabs are open, sign out in each one."],
    ["Bộ nhớ cục bộ (localStorage) giữ danh sách tài khoản, dữ liệu kiểm tra mật khẩu, chế độ sáng hoặc tối và ngôn ngữ. Các mục này không có thời hạn tự xóa do ứng dụng đặt và có thể còn sau khi đóng trình duyệt. Tài khoản thử không tự đồng bộ sang thiết bị khác.", "Local storage (localStorage) keeps the account list, password verification data, theme and language. The app sets no automatic expiry for these items. They may remain after the browser closes. Test accounts do not automatically sync to other devices."],
    ["Tệp CSV, PNG và ảnh chụp nằm ở nơi bạn lưu trên thiết bị. Đăng xuất hoặc xóa dữ liệu trang web không xóa những tệp này. Hãy xóa riêng các bản sao khi không còn cần thiết.", "CSV files, PNG files and screenshots stay where you saved them on your device. Signing out or clearing site data does not remove them. Delete copies separately when no longer needed."],
    ["Cách xóa dữ liệu an toàn", "Clearing data safely"],
    ["Nếu chỉ muốn ngừng dùng một tài khoản, hãy liên hệ quản trị viên. Vô hiệu hóa tài khoản sẽ chặn đăng nhập nhưng vẫn giữ bản ghi tài khoản.", "If you only want to stop using one account, contact the administrator. Disabling an account blocks sign-in but keeps its record."],
    ["Xóa dữ liệu trang web sẽ đặt lại toàn bộ tài khoản thử và tùy chọn của trang trong hồ sơ trình duyệt này, kể cả tài khoản của người khác. Hãy thống nhất với nhóm trước khi thực hiện trên máy dùng chung.", "Clearing site data resets all test accounts and preferences for this site in this browser profile, including other people’s accounts. Check with your team before doing this on a shared device."],
    ["Để đặt lại bản thử nghiệm, hãy đăng xuất, đóng các tab VASHA Express, mở phần quản lý dữ liệu trang web trong cài đặt trình duyệt và chọn đúng địa chỉ đang sử dụng. Kiểm tra các ứng dụng khác dùng chung địa chỉ trước khi xác nhận xóa.", "To reset the test version, sign out, close VASHA Express tabs, open website data management in your browser settings and select the correct site address. Check for other applications sharing that address before confirming removal."],
    ["Về đầu trang", "Back to top"],
    ['Đăng nhập · VASHA Express', 'Sign in · VASHA Express'], ['Chào mừng đến', 'Welcome to'],
    ['Mật khẩu', 'Password'], ['Mật khẩu mới', 'New password'], ['Mật khẩu hiện tại', 'Current password'],
    ['Nhập lại mật khẩu mới', 'Confirm new password'], ['Quên mật khẩu?', 'Forgot password?'],
    ['Quên mật khẩu', 'Forgot password'], ['Về đăng nhập', 'Back to sign in'],
    ['Hiện mật khẩu', 'Show password'], ['Ẩn mật khẩu', 'Hide password'],
    ['Lưu mật khẩu', 'Save password'], ['Quay lại', 'Go back'],
    ['Nhân vật VASHA lái xe giao hàng', 'VASHA courier on a scooter'],
    ['Liên hệ quản trị viên để được cấp mật khẩu tạm thời. Dùng mật khẩu đó để đăng nhập rồi đặt mật khẩu mới.', 'Contact your administrator for a temporary password. Sign in with it and set a new password.'],
    ['Đặt mật khẩu riêng để hoàn tất lần đăng nhập đầu tiên. Dùng ít nhất 8 ký tự.', 'Choose a password of at least eight characters to complete your first sign-in.'],
    ['Dùng ít nhất 8 ký tự và chọn mật khẩu khác với mật khẩu hiện tại.', 'Use at least eight characters and choose a different password.'],
  ]);
  const textSources = new WeakMap();
  const attributeSources = new WeakMap();
  const attributes = ['aria-label', 'title', 'placeholder', 'alt'];
  const ignored = 'script, style, textarea, [contenteditable], [data-no-translation]';

  // Only apply these patterns to map UI. Preserve city names, IDs and numeric values.
  function mapPhrase(text) {
    const label = value => dictionary.get(value) ?? value;
    const rank = text.match(/^Xếp hạng · (.+)$/);
    if (rank) return 'Ranking · ' + label(rank[1][0].toUpperCase()+rank[1].slice(1)).toLowerCase();
    if (text.startsWith('Độ rõ · ')) return 'Opacity · ' + label(text.split(' · ')[1]);
    if (text.endsWith(' · ẩn ở mức thu phóng này')) return label(text.split(' · ')[0]) + ' · hidden at this zoom';
    if (text.endsWith(' · chưa có dữ liệu')) return label(text.split(' · ')[0]) + ' · unavailable';
    if (text.startsWith('Thời tiết · ')) return text.split(' · ').map(label).join(' · ');
    if (text.startsWith('Vùng ')) return text.replace(/^Vùng /,'Area ');
    if (/^Tác vụ #\d+$/.test(text)) return text.replace('Tác vụ','Task');
    const result = text
      .replace(/^Chiều cao tuyến tính · /,'Linear scale · ')
      .replace(/^So sánh thành phố · /,'Compare cities · ')
      .replace(/^LaDe · Silver · giờ nhận theo dữ liệu gốc/,label('LaDe · Silver · giờ nhận theo dữ liệu gốc'))
      .replace(/ · [Tt]ải lúc /,' · Loaded at ').replace(/ · Đang tải$/,' · Loading')
      .replace(/^(Tài xế|Tác vụ|Khu vực|Lấy hàng) /,key=>label(key.trim())+' ')
      .replace(/ · (Giao hàng|Lấy hàng|Nhóm tài xế|Tác vụ lấy hàng|Tác vụ giao hàng|Tác vụ \/ nhóm)(?= |$)/g,(_,key)=>' · '+label(key))
      .replace(' ngày có tác vụ · ',' active days · ').replace('% lấy hàng','% pickups')
      .replace(/^Khoảng cách xấp xỉ /,'Approximate distance: ')
      .replace(' kết quả · chọn tối đa 4',' results · select up to 4')
      .replace(/^Mẫu /,'Sample: ').replace(' tác vụ theo giờ nhận.',' tasks by acceptance hour.')
      .replace(/^Hiển thị /,'Showing ').replace(' tác vụ. Thu hẹp khoảng ngày để xem đủ.',' tasks. Narrow the date range to see all tasks.')
      .replace(/ tác vụ(?= · |\/km²|$)/g,' tasks').replace(/ nhóm tài xế/g,' courier groups')
      .replace(/(^| )1 (tasks|results|courier groups|active days)(?= |$)/g,(_,prefix,noun)=>prefix+'1 '+noun.slice(0,-1))
      .replace(/^Theo giờ nhận · /,'By acceptance time · ').replace(/^Nhận · /,'Accepted · ')
      .replace(/^Kết thúc · /,'Finished · ').replace(/^(Thay thế|Đề xuất) · /,(_,key)=>label(key)+' · ');
    if (result !== text) return result;
  }

  function translate(source, element) {
    if (root.lang !== 'en') return source;
    const clean = source.trim();
    const record = element?.tagName === 'H3' && element.closest('.va-employee-record') && clean.match(/^(Học vấn|Thành viên|Quá trình làm việc|Kinh nghiệm) (\d+)$/);
    if (record) return dictionary.get(record[1]) + ' ' + record[2];
    if (element?.tagName === 'INPUT' && element.hasAttribute('data-employee') && clean.startsWith('Nhập ')) {
      const label = clean.slice(5);
      const key = label.charAt(0).toUpperCase() + label.slice(1);
      if (dictionary.has(key)) return dictionary.get(key);
    }
    const value = dictionary.get(clean)
      ?? (clean.endsWith(' lớp đang bật') ? clean.replace(' lớp đang bật',' active layers') : undefined)
      ?? (clean.startsWith('Ô cao nhất · ') ? clean.replace('Ô cao nhất','Peak cell').replace(' tác vụ',' tasks') : undefined)
      ?? (clean.startsWith('Tác vụ / ô · ') ? clean.replace('Tác vụ / ô','Tasks / cell') : undefined)
      ?? (element?.closest?.('.sp') ? mapPhrase(clean) : undefined)
      ?? (clean.includes(' · LaDe · Tải lúc ') ? clean.replace('Tải lúc','Loaded at') : undefined)
      ?? (clean.startsWith('VASHA Express · ') ? 'VASHA Express · ' + (dictionary.get(clean.slice(16)) ?? clean.slice(16)) : undefined)
      ?? (clean.startsWith('Vùng ') ? clean.replace(/^Vùng /, 'Region ').replace(/ · (Giao hàng|Lấy hàng)$/, (_, mode) => ' · ' + dictionary.get(mode)) : undefined)
      ?? (clean.match(/^([\d., /]+) nhóm nhân viên$/) ? clean.replace(' nhóm nhân viên', ' courier groups') : undefined)
      ?? (clean.match(/^Hiển thị [\d /]+ tài khoản$/) ? clean.replace('Hiển thị ', 'Showing ').replace(' tài khoản', ' accounts') : undefined);
    return value === undefined ? source : source.replace(clean, () => value);
  }

  function updateText(node) {
    if (!node.parentElement || node.parentElement.closest(ignored)) return;
    const current = node.data;
    const saved = textSources.get(node);
    const original = saved?.rendered === current ? saved.original : current;
    const rendered = translate(original, node.parentElement);
    if (rendered !== current) node.data = rendered;
    textSources.set(node, { original, rendered });
  }

  function updateAttributes(node) {
    if (node.closest(ignored)) return;
    let saved = attributeSources.get(node);
    if (!saved) attributeSources.set(node, saved = new Map());
    for (const attribute of attributes) {
      const current = node.getAttribute(attribute);
      if (current == null) continue;
      const previous = saved.get(attribute);
      const original = previous?.rendered === current ? previous.original : current;
      const rendered = translate(original, node);
      if (rendered !== current) node.setAttribute(attribute, rendered);
      saved.set(attribute, { original, rendered });
    }
  }

  function scan(node) {
    if (node.nodeType === Node.TEXT_NODE) return updateText(node);
    if (node.nodeType !== Node.ELEMENT_NODE || node.closest(ignored)) return;
    updateAttributes(node);
    node.querySelectorAll('[aria-label], [title], [placeholder], [alt]').forEach(updateAttributes);
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) updateText(walker.currentNode);
  }

  function initialize() {
    if (root.dataset.displayDock !== 'off') setupDock();
    scan(document.body);
    scan(document.querySelector('title'));
    new MutationObserver(records => {
      for (const record of records) {
        if (record.type === 'characterData') updateText(record.target);
        else if (record.type === 'attributes') updateAttributes(record.target);
        else record.addedNodes.forEach(scan);
      }
    }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: attributes });
  }

  function setupDock() {
    const host = document.querySelector('.header-actions, .va-session');
    if (!host) return;
    const icon = paths => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
    const sliders = icon('<path d="M3 7h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="7" r="2.5"/><circle cx="15" cy="17" r="2.5"/>');
    const palette = icon('<path d="M12 3a9 9 0 1 0 0 18c2 0 2.6-1.8 1.6-3.2-1.1-1.6 0-3.3 1.8-3.3H17c2.6 0 4-1.8 4-4C21 6.5 17 3 12 3Z"/><path stroke-width="3" d="M7 12h.01M10 8h.01M15 8h.01"/>');
    const globe = icon('<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>');
    const arrow = icon('<path d="m14 6-6 6 6 6"/>');
    const check = icon('<path d="m5 12 4 4L19 6"/>');
    const groups = [
      ['theme', 'Giao diện', palette, [['light', 'Chế độ sáng'], ['dark', 'Chế độ tối']]],
      ['language', 'Ngôn ngữ', globe, [['vi', 'Tiếng Việt'], ['en', 'English']]],
    ];
    if (home) {
      const motion = icon('<path d="M6 5v14M11 5v14M16 6l6 6-6 6Z"/>');
      groups.push(['motion', 'Chuyển động', motion, [['auto', 'Theo thiết bị'], ['paused', 'Tạm dừng']]]);
    }
    const dock = document.createElement('div');
    dock.className = 'vasha-settings';
    dock.innerHTML = `
      <button class="vasha-settings-trigger" type="button" aria-label="Cài đặt giao diện" aria-controls="vasha-preferences" aria-expanded="false">${sliders}</button>
      <div id="vasha-preferences" hidden>
        <div class="pref-card">
          ${groups.map(([id, label, symbol, options]) => `
            <div class="pref-group">
              <button type="button" class="pref-category" aria-expanded="false" aria-controls="pref-${id}">
                ${symbol}<span>${label}</span>${arrow}
              </button>
              <div class="pref-card pref-options" id="pref-${id}" role="group" aria-label="${label}" hidden>
                ${options.map(([value, name]) => `<button type="button" name="${id}" value="${value}"><span>${name}</span>${check}</button>`).join('')}
              </div>
            </div>`).join('')}
        </div>
      </div>`;
    host.append(dock);
    const trigger = dock.querySelector('.vasha-settings-trigger');
    const panel = dock.querySelector('#vasha-preferences');
    const categories = dock.querySelectorAll('.pref-category');
    function syncOptions() {
      const choices = { theme: root.dataset.theme, language: root.lang, motion: root.dataset.homeMotion };
      for (const option of panel.querySelectorAll('button[name]')) {
        const current = choices[option.name];
        option.setAttribute('aria-pressed', String(option.value === current));
      }
    }
    syncOptions();

    function expand(active) {
      for (const category of categories) {
        category.setAttribute('aria-expanded', String(category === active));
        category.nextElementSibling.hidden = category !== active;
      }
    }
    let pinned = false;
    let leaveTimer;
    function show(open, keepOpen = false) {
      clearTimeout(leaveTimer);
      pinned = open && keepOpen;
      trigger.setAttribute('aria-expanded', String(open));
      panel.hidden = !open;
      if (!open) expand(null);
    }
    dock.addEventListener('pointerenter', event => {
      clearTimeout(leaveTimer);
      if (event.pointerType === 'mouse' && panel.hidden) show(true);
    });
    dock.addEventListener('pointerleave', () => {
      if (!pinned) leaveTimer = setTimeout(() => show(false), 180);
    });
    trigger.addEventListener('click', () => show(!pinned, true));
    panel.addEventListener('click', event => {
      const button = event.target.closest('button');
      if (!button) return;
      if (button.classList.contains('pref-category')) {
        show(true, true);
        expand(button.nextElementSibling.hidden ? button : null);
        return;
      }
      if (button.name === 'motion') {
        root.dataset.homeMotion = button.value;
        localStorage.setItem(motionKey, button.value);
        dispatchEvent(new Event('vasha-home-motion'));
      } else if (button.name === 'theme') {
        root.dataset.theme = button.value;
        localStorage.setItem(themeKey, button.value);
        dispatchEvent(new Event('vasha-analysis-theme'));
        dispatchEvent(new Event('vasha-display-theme'));
      } else {
        root.lang = button.value;
        localStorage.setItem(languageKey, button.value);
        scan(document.body);
        scan(document.querySelector('title'));
        dispatchEvent(new Event('vasha-language'));
      }
      syncOptions();
      show(false);
      trigger.focus({preventScroll: true});
    });
    document.addEventListener('pointerdown', event => {
      if (!dock.contains(event.target)) show(false);
    });
    dock.addEventListener('focusout', event => {
      if (event.relatedTarget && !dock.contains(event.relatedTarget)) show(false);
    });
    document.addEventListener('keydown', event => {
      if (panel.hidden || event.key !== 'Escape') return;
      const active = panel.querySelector('[aria-expanded="true"]');
      if (active) {
        expand(null);
        active.focus();
      } else {
        show(false);
        trigger.focus();
      }
    });
  }

  globalThis.VashaPreferences = { translate };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize, { once: true });
  else initialize();
})();
