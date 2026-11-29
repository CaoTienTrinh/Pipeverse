import { scenePixelRatio } from "../shared/performance.js";
import { $ } from "./dom.js";
import { pointer } from "./state.js";
import { ASSETS, SCENE_SETTINGS } from "../shared/config.js";
import {
  POND_VERTEX_SHADER,
  POND_FRAGMENT_SHADER,
} from "../shared/shaders/pond.js";

/** Gợn nước chậm trên ảnh hoặc video; ảnh CSS là lớp dự phòng. */
export function initPond() {
  const video = $("#pond");
  const still = !ASSETS.pondVideo;
  const image = still ? new Image() : null;
  let playing = false,
    sourceWidth = SCENE_SETTINGS.pondVideoWidth,
    sourceHeight = SCENE_SETTINGS.pondVideoHeight;
  const canvas = $("#pondfx"),
    gl = canvas.getContext("webgl", { alpha: false, antialias: false });
  const fallback = () => {
    canvas.classList.remove("ready");
    if (!still) video.classList.add("fallback");
  };
  if (!gl) {
    fallback();
    return;
  }
  try {
    const vs = POND_VERTEX_SHADER;
    const fs = POND_FRAGMENT_SHADER;
    function shader(type, src) {
      let s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
        throw Error("Pond shader");
      return s;
    }
    let program = gl.createProgram();
    gl.attachShader(program, shader(gl.VERTEX_SHADER, vs));
    gl.attachShader(program, shader(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      fallback();
      return;
    }
    gl.useProgram(program);
    let buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
      gl.STATIC_DRAW,
    );
    let pos = gl.getAttribLocation(program, "position");
    gl.enableVertexAttribArray(pos);
    gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);
    let texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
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
        "homeLight",
        "lotusHover",
      ].map((k) => [k, gl.getUniformLocation(program, k)]),
    );
    gl.uniform1i(uniforms.tex, 0);
    // Ánh nước/sen riêng trang chủ; trang xác thực giữ mức sáng hiện tại.
    gl.uniform1f(uniforms.homeLight, 1);
    gl.uniform2f(
      uniforms.texel,
      1 / SCENE_SETTINGS.pondVideoWidth,
      1 / SCENE_SETTINGS.pondVideoHeight,
    );
    let scale = [1, 1];
    function resize() {
      let d = scenePixelRatio(1.25);
      canvas.width = innerWidth * d;
      canvas.height = innerHeight * d;
      gl.viewport(0, 0, canvas.width, canvas.height);
      let a = innerWidth / innerHeight,
        v = sourceWidth / sourceHeight;
      scale = (a > v ? [1, v / a] : [a / v, 1]).map((x) => x * 0.995);
      gl.uniform2fv(uniforms.scale, scale);
    }
    resize();
    addEventListener("resize", resize);
    if (still) {
      image.onload = () => {
        sourceWidth = image.naturalWidth;
        sourceHeight = image.naturalHeight;
        try {
          gl.texImage2D(
            gl.TEXTURE_2D,
            0,
            gl.RGB,
            gl.RGB,
            gl.UNSIGNED_BYTE,
            image,
          );
          gl.uniform2f(uniforms.texel, 1 / sourceWidth, 1 / sourceHeight);
          resize();
          playing = true;
          canvas.classList.add("ready");
          schedule();
        } catch {
          fallback();
        }
      };
      image.onerror = fallback;
      image.src = ASSETS.dayPlate;
    } else {
      video.addEventListener(
        "playing",
        () => {
          playing = true;
          canvas.classList.add("ready");
          schedule();
        },
        { once: true },
      );
    }
    let prev = performance.now(),
      elapsed = 0,
      presence = 0,
      lotusHover = 0,
      tx = 0,
      ty = 0,
      failed = false;
    let frame = 0,
      painted = 0;
    function schedule() {
      if (!frame && !failed && !document.hidden && scrollY < innerHeight * 1.1)
        frame = requestAnimationFrame(loop);
    }
    function loop(now) {
      frame = 0;
      if (failed || document.hidden || scrollY >= innerHeight * 1.1) {
        prev = now;
        return;
      }
      if (painted && now - painted < 1000 / 30 - 1) {
        schedule();
        return;
      }
      painted = now;
      let dt = Math.min((now - prev) / 1000, 0.05);
      prev = now;
      elapsed += dt;
      presence +=
        ((pointer.inside ? 1 : 0) - presence) * (1 - Math.exp(-2 * dt));
      // Tính hover theo tọa độ ảnh đã cover-fit, đúng cả trên mobile.
      const flowerX = ((pointer.u - 0.5) * scale[0] + 0.5 - 0.88) / 0.29;
      const flowerY = ((pointer.v - 0.5) * scale[1] + 0.5 - 0.48) / 0.33;
      const overLotus = pointer.inside && Math.hypot(flowerX, flowerY) < 0.86;
      lotusHover +=
        ((overLotus ? 1 : 0) - lotusHover) * (1 - Math.exp(-5 * dt));
      let k = 1 - Math.exp(-dt / 0.65);
      tx += (pointer.tx - tx) * k;
      ty += (pointer.ty - ty) * k;
      if (!playing || (!still && (video.paused || video.readyState < 2)))
        return;
      try {
        if (!still)
          gl.texImage2D(
            gl.TEXTURE_2D,
            0,
            gl.RGB,
            gl.RGB,
            gl.UNSIGNED_BYTE,
            video,
          );
      } catch {
        failed = true;
        canvas.classList.remove("ready");
        fallback();
        return;
      }
      gl.uniform2f(uniforms.mouse, pointer.u, pointer.v);
      gl.uniform2f(
        uniforms.tilt,
        tx * 0.0015 * scale[0],
        ty * 0.0015 * scale[1],
      );
      gl.uniform1f(uniforms.time, elapsed);
      gl.uniform1f(uniforms.presence, presence);
      gl.uniform1f(uniforms.lotusHover, lotusHover);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
      schedule();
    }
    addEventListener("scroll", schedule, { passive: true });
    document.addEventListener("visibilitychange", () => {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      prev = performance.now();
      schedule();
    });
    schedule();
  } catch {
    fallback();
  }
}
