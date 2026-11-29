import { scenePixelRatio } from "../shared/performance.js";
import { motion, pointer, sceneFrames } from "./motion.js";
import {
  POND_VERTEX_SHADER,
  POND_FRAGMENT_SHADER,
} from "../shared/shaders/pond.js";

const background = new URL(
  "../../assets/backgrounds/crystal-pond-refined-v2.webp",
  import.meta.url,
);
// Align the crop with the CSS fallback on narrow screens so the lotus remains in view.
const fragment = POND_FRAGMENT_SHADER.replace(
  "uniform vec2 scale;",
  "uniform vec2 scale;\nuniform float cropCenter;",
).replace("(uv - .5) * scale + .5", "(uv - .5) * scale + vec2(cropCenter, .5)");

function compile(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
    throw new Error(gl.getShaderInfoLog(shader));
  return shader;
}

export function initPond() {
  const canvas = document.getElementById("pondfx");
  const gl = canvas.getContext("webgl", { alpha: false, antialias: false });
  if (!gl) return;
  try {
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, POND_VERTEX_SHADER));
    gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, fragment));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
    gl.useProgram(program);

    const quad = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]),
      gl.STATIC_DRAW,
    );
    const position = gl.getAttribLocation(program, "position");
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const axis of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) {
      gl.texParameteri(gl.TEXTURE_2D, axis, gl.CLAMP_TO_EDGE);
    }
    for (const filter of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) {
      gl.texParameteri(gl.TEXTURE_2D, filter, gl.LINEAR);
    }
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    const uniforms = Object.fromEntries(
      [
        "tex",
        "texel",
        "mouse",
        "scale",
        "tilt",
        "time",
        "presence",
        "cropCenter",
      ].map((name) => [name, gl.getUniformLocation(program, name)]),
    );
    gl.uniform1i(uniforms.tex, 0);

    const panel = document.querySelector(".ambient-scene");
    const image = new Image();
    let ready = false;
    let elapsed = 0;
    let presence = 0;
    let tx = 0;
    let ty = 0;
    const request = sceneFrames(
      (dt) => {
        if (!ready) return;
        if (motion.reduced) {
          canvas.classList.remove("ready");
          return;
        }
        elapsed += dt;
        const tilt = 1 - Math.exp(-dt / 0.65);
        tx += (pointer.tx - tx) * tilt;
        ty += (pointer.ty - ty) * tilt;
        presence +=
          ((pointer.inside ? 1 : 0) - presence) * (1 - Math.exp(-2 * dt));
        gl.uniform2f(uniforms.mouse, pointer.u, pointer.v);
        gl.uniform2f(uniforms.tilt, tx * 0.0015, ty * 0.0015);
        gl.uniform1f(uniforms.time, elapsed);
        gl.uniform1f(uniforms.presence, presence);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        canvas.classList.add("ready");
      },
      { fps: 30 },
    );

    function resize() {
      if (!ready) return;
      const ratio = scenePixelRatio(1.25);
      canvas.width = Math.round(panel.clientWidth * ratio);
      canvas.height = Math.round(panel.clientHeight * ratio);
      gl.viewport(0, 0, canvas.width, canvas.height);
      const viewport = panel.clientWidth / panel.clientHeight;
      const picture = image.naturalWidth / image.naturalHeight;
      const x = Math.min(1, viewport / picture) * 0.995;
      const y = Math.min(1, picture / viewport) * 0.995;
      gl.uniform2f(uniforms.scale, x, y);
      gl.uniform1f(uniforms.cropCenter, 0.5);
      request();
    }
    image.addEventListener("load", () => {
      if (gl.isContextLost()) return;
      try {
        gl.texImage2D(
          gl.TEXTURE_2D,
          0,
          gl.RGB,
          gl.RGB,
          gl.UNSIGNED_BYTE,
          image,
        );
        gl.uniform2f(
          uniforms.texel,
          1 / image.naturalWidth,
          1 / image.naturalHeight,
        );
        ready = true;
        resize();
      } catch {
        canvas.classList.remove("ready");
      }
    });
    canvas.addEventListener("webglcontextlost", () => {
      ready = false;
      canvas.classList.remove("ready");
    });
    addEventListener("resize", resize);
    if (window.ResizeObserver) new ResizeObserver(resize).observe(panel);
    image.src = background.href;
  } catch {
    canvas.classList.remove("ready");
  }
}
