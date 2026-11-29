// Chỉ chia sẻ trạng thái focus, không đọc hoặc lưu nội dung mật khẩu.
export const eyeState = { passwordFocused: false };
const listeners = new Set();
export function setPasswordFocused(focused) {
  if (eyeState.passwordFocused === focused) return;
  eyeState.passwordFocused = focused;
  for (const listener of listeners) listener();
}
export const subscribeEyes = (listener) => listeners.add(listener);

// Vùng mắt được đo trên tọa độ mô hình đã chuẩn hóa, hai bên đầu cá.
export const EYE_DECLARATIONS = `
uniform float eyeClosed;
varying float vEyeMask;
`;
export const EYE_TRANSFORM = `
vec2 eyeLocal = (position.xy - vec2(.405, -.034)) / vec2(.031, .028);
float eyeRegion = (1. - smoothstep(.55, 1., length(eyeLocal)))
  * smoothstep(.059, .074, abs(position.z));
vEyeMask = eyeRegion;
float lidCurve = -.034 + .002 * (1. - clamp(eyeLocal.x * eyeLocal.x, 0., 1.));
transformed.y = mix(transformed.y, lidCurve, eyeClosed * eyeRegion * .97);
`;
