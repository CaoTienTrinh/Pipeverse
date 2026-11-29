/** Trạng thái chuột dùng chung giữa hồ nước và cảnh Three.js. */
export const pointer = { u: 0.5, v: 0.5, tx: 0, ty: 0, inside: false };
// Dừng chuyển động trang trí khi người dùng bật Reduce Motion.
export const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
