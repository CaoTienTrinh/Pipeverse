/** Uniform: giá trị JavaScript cập nhật mỗi frame; attribute: trọng số của từng đỉnh. */
export const KOI_VERTEX_DECLARATIONS = `
uniform float swimTime;
uniform float swimAmp;
uniform float windTime;
uniform float windStrength;
attribute float barbelWeight;
`;

/** Uốn thân khi bơi và lay râu: gốc râu đứng yên, ngọn râu lay mạnh hơn. */
export const KOI_VERTEX_TRANSFORM = `
vec3 transformed = vec3(position);

// Đầu cá hướng +X; trọng số uốn tăng về phía đuôi.
float tail = clamp((0.32 - position.x) / 0.82, 0.0, 1.0);
transformed.z += sin(position.x * 5.2 - swimTime * 6.5)
  * swimAmp * (0.15 + 1.6 * tail * tail);
transformed.y += cos(position.x * 5.2 * 0.5 - swimTime * 6.5 * 0.5)
  * swimAmp * 0.12 * tail;

// Hai bên râu có pha khác nhau để không lay đồng thời như một vật cứng.
float side = sign(position.z);
float gust = 0.75 + 0.25 * sin(windTime * 0.7);
float bend = barbelWeight * windStrength * gust;
float wave = windTime * 2.6 - position.x * 24.0 + side * 0.8;
transformed.z += sin(wave) * 0.017 * bend;
transformed.y += (cos(wave * 0.82) * 0.011 + sin(windTime * 1.1) * 0.004) * bend;
transformed.x += sin(wave * 0.65) * 0.005 * bend;
`;
