/** Vertex shader: vẽ một hình chữ nhật phủ kín màn hình. */
export const POND_VERTEX_SHADER = `
attribute vec2 position;
varying vec2 vUv;
void main() {
  vUv = position * .5 + .5;
  gl_Position = vec4(position, 0., 1.);
}
`;

/** Fragment shader: cover-fit, gợn nước chậm, sen lay nhẹ và sương trôi ngang. */
export const POND_FRAGMENT_SHADER = `
precision highp float;
varying vec2 vUv;
uniform sampler2D tex;
uniform vec2 texel;
uniform vec2 mouse;
uniform vec2 scale;
uniform vec2 tilt;
uniform float time;
uniform float presence;
uniform float homeLight;
uniform float lotusHover;

// Tương đương object-fit: cover. Các vùng chuyển động bám tọa độ ảnh gốc.
vec2 fit(vec2 uv) {
  return (uv - .5) * scale + .5;
}

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x),
    mix(hash(i + vec2(0., 1.)), hash(i + vec2(1., 1.)), f.x), f.y);
}
void main() {
  vec2 base = fit(vUv);
  float waterTime = time * mix(1., 2., homeLight);
  // Gợn nhỏ chỉ nằm trên mặt hồ, không kéo theo núi và bầu trời.
  float water = (1. - smoothstep(.40, .53, base.y))
    * (1. - smoothstep(.59, .70, base.x));
  float dist = distance(vUv, mouse);
  float ripple = sin(dist * 20. - waterTime * 1.1) * .0018;
  float strength = (1. - smoothstep(0., .25, dist)) * presence * water;
  vec2 offset = normalize(vUv - mouse + vec2(.00001)) * ripple * strength;
  offset += vec2(
    sin(base.y * 105. + waterTime * .40) * .00065,
    sin(base.x * 65. + base.y * 31. - waterTime * .30) * .00035
  ) * water;
  offset += tilt * water;
  vec2 uv = fit(vUv + offset);

  // Bông sen lớn nghiêng quanh chân hoa, chu kỳ khoảng 26 giây, dịch dưới vài pixel.
  float lotus = 1. - smoothstep(.72, 1.,
    length((base - vec2(.88, .48)) / vec2(.29, .33)));
  vec2 pivot = vec2(.87, .23);
  float angle = sin(time * .24) * .0035;
  mat2 turn = mat2(cos(angle), -sin(angle), sin(angle), cos(angle));
  vec2 flowerUV = pivot + turn * (uv - pivot);
  flowerUV.y -= sin(time * .30) * .0009;
  uv = mix(uv, flowerUV, lotus);


  // Lấy bốn điểm lân cận để tăng nét cục bộ, giới hạn để tránh viền sáng giả.
  vec3 center = texture2D(tex, uv).rgb;
  vec3 nearby = (
    texture2D(tex, uv + vec2(texel.x, 0.)).rgb
    + texture2D(tex, uv - vec2(texel.x, 0.)).rgb
    + texture2D(tex, uv + vec2(0., texel.y)).rgb
    + texture2D(tex, uv - vec2(0., texel.y)).rgb
  ) * .25;
  vec3 detail = clamp((center - nearby) * .85, vec3(-.065), vec3(.065));
  vec3 sharp = center + detail;

  // Dải sương có tương phản rõ hơn, trôi ngang chậm; không kéo theo cảnh núi.
  float fogBand = smoothstep(.43, .54, base.y)
    * (1. - smoothstep(.72, .84, base.y)) * (1. - lotus);
  vec2 drift = vec2(base.x - time * .008 * mix(1., 2.5, homeLight), base.y);
  float wisps = noise(drift * vec2(6., 28.)) * .65
    + noise(drift * vec2(13., 47.)) * .35;
  float veil = smoothstep(.30, .70, wisps) * fogBand * (.24 + .12 * homeLight);
  sharp = mix(sharp, vec3(.76, .79, .90), veil);

  // Ánh phản chiếu bám vùng sáng của ảnh, chuyển động chậm theo các vân nước.
  // Dùng màu ảnh làm mặt nạ để tránh chấm sáng rải lên núi và nền tối.
  float lake = 1. - smoothstep(.40, .53, base.y);
  float luminance = dot(center, vec3(.2126, .7152, .0722));
  float reflection = smoothstep(.28, .68, luminance) * lake;
  float glimmer = pow(.5 + .5 * sin(base.y * 430.
    + noise(base * vec2(34., 9.)) * 5. - waterTime * .65), 10.);
  float driftLight = .5 + .5 * sin(base.x * 37. + base.y * 16. + waterTime * .38);
  sharp += vec3(.18, .16, .21) * reflection * glimmer * driftLight * homeLight;

  // Sen chỉ tăng sáng khi rê chuột lên hoa; chuyển tiếp mượt từ JS.
  float petals = lotus * smoothstep(.40, .76, luminance);
  sharp += center * petals * .52 * lotusHover * homeLight;
  gl_FragColor = vec4(clamp(sharp, 0., 1.), 1.);
}
`;
