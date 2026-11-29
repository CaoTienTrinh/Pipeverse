/** Hạn mức GPU: ưu tiên chuyển động ổn định trên màn hình Retina và điện thoại. */
export function scenePixelRatio(max = 1.5) {
  const mobile = innerWidth <= 820;
  return Math.min(devicePixelRatio || 1, mobile ? 1.25 : max);
}
export const fishFrameInterval = () => 1000 / (innerWidth <= 820 ? 30 : 60);
