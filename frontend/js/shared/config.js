/** Tài nguyên đã tối ưu và lưu local. Đổi tại đây khi thay ảnh hoặc mô hình cá. */
// 1. Các tài nguyên dùng chung, đường dẫn tính theo module này.
export const ASSETS = {
  dayPlate: new URL(
    "../../assets/backgrounds/crystal-pond-refined-v2.webp",
    import.meta.url,
  ).href,
  nightPlate: new URL(
    "../../assets/backgrounds/crystal-pond-night.webp",
    import.meta.url,
  ).href,
  // Dùng ảnh vừa duyệt; không để video cũ phủ lên ảnh mới.
  pondVideo: null,
  koiModel: new URL("../../assets/models/crystal-koi-web.glb", import.meta.url)
    .href,
};

/** Các thông số thường chỉnh; góc quay và vị trí theo cuộn nằm trong koi.js. */
// 2. Thông số cá và kích thước nguồn dự phòng.
export const SCENE_SETTINGS = {
  desktopHeroFishSize: 0.63, // Chiều dài cá so với chiều cao vùng nhìn thấy.
  mobileHeroFishSize: 0.4025,
  fishExposure: 0.82, // Giảm số này để cá bớt sáng.
  pondVideoWidth: 1276,
  pondVideoHeight: 720,
};
