/** Điểm bắt đầu: khởi tạo UI rồi mới khởi tạo các lớp hình ảnh. */
import { $, $$ } from "./dom.js";
import { pointer, reduced } from "./state.js";
import { ASSETS } from "../shared/config.js";
import { initCharts } from "./charts.js";
import { initTypewriter } from "./typewriter.js";
import { initPond } from "./pond.js";

// 1. Chuẩn bị ảnh nền và ưu tiên tải tài nguyên.
// Ảnh tĩnh vẫn hiển thị nếu video hoặc WebGL không hoạt động.
document.documentElement.style.setProperty(
  "--pond-day-image",
  `url("${ASSETS.dayPlate}")`,
);
let nightLoaded = false;
function loadNight() {
  if (nightLoaded) return;
  nightLoaded = true;
  document.documentElement.style.setProperty(
    "--pond-night-image",
    `url("${ASSETS.nightPlate}")`,
  );
}
addEventListener("load", () => {
  if ("requestIdleCallback" in window)
    requestIdleCallback(loadNight, { timeout: 2000 });
  else setTimeout(loadNight, 600);
});

// 2. Tọa độ chuột, đơn vị --u, đổi nền theo cuộn và hiệu ứng xuất hiện.

addEventListener(
  "pointermove",
  (e) => {
    pointer.u = e.clientX / innerWidth;
    pointer.v = 1 - e.clientY / innerHeight;
    pointer.tx = pointer.u * 2 - 1;
    pointer.ty = pointer.v * 2 - 1;
    pointer.inside = true;
  },
  { passive: true },
);
document.documentElement.addEventListener("pointerleave", () => {
  pointer.inside = false;
  pointer.tx = pointer.ty = 0;
});
const updateDesignUnit = () =>
  document.documentElement.style.setProperty(
    "--u",
    document.documentElement.clientWidth / (innerWidth <= 820 ? 390 : 1440) +
      "px",
  );
updateDesignUnit();
const smoothstep = (a, b, v) => {
  let t = Math.max(0, Math.min(1, (v - a) / (b - a)));
  return t * t * (3 - 2 * t);
};
// 3. Đổi nền theo cuộn, gom cập nhật vào animation frame.
const video = $("#pond");
let endTop = $("#end").offsetTop;
const updateBackgroundOnScroll = () => {
  const y = scrollY,
    h = innerHeight,
    v = smoothstep(0.15 * h, 1.05 * h, y),
    n = smoothstep(endTop - 1.1 * h, endTop - 0.1 * h, y);
  if (y > h * 0.7) loadNight();
  $(".day").style.opacity = 1 - v;
  $(".day").style.transform =
    `scale(${1 + 0.08 * v}) translateY(${-y * 0.06}px)`;
  $(".violet").style.opacity = v * (1 - n);
  $(".night").style.opacity = n;
  $(".nav").classList.toggle("scrolled", y > 0.5 * h);
  if (!reduced && ASSETS.pondVideo) {
    if (v < 0.999 && video.paused) video.play().catch(() => {});
    else if (v >= 0.999 && !video.paused) video.pause();
  }
};
let backgroundFrame = 0;
addEventListener(
  "scroll",
  () => {
    if (backgroundFrame) return;
    backgroundFrame = requestAnimationFrame(() => {
      backgroundFrame = 0;
      updateBackgroundOnScroll();
    });
  },
  { passive: true },
);
addEventListener("resize", () => {
  updateDesignUnit();
  endTop = $("#end").offsetTop;
  updateBackgroundOnScroll();
});
addEventListener("load", () => {
  endTop = $("#end").offsetTop;
  updateBackgroundOnScroll();
});
document.fonts.ready.then(() => {
  endTop = $("#end").offsetTop;
  updateBackgroundOnScroll();
});
updateBackgroundOnScroll();
// 4. Điều hướng và hiệu ứng xuất hiện của nội dung.
$(".scroll-card").addEventListener("click", () =>
  $("#studio").scrollIntoView({ behavior: reduced ? "instant" : "smooth" }),
);
setTimeout(() => document.documentElement.classList.remove("anim"), 3000);
if (!reduced) {
  const entries = [
    [".nav", 0, 900, "translateY(-14px)"],
    [".mask:nth-child(1) span", 250, 1100, "translateY(105%)"],
    [".mask:nth-child(2) span", 370, 1100, "translateY(105%)"],
    [".hero .buttons", 740, 900, "translateY(14px)"],
    [".scroll-card", 880, 1100, "translateY(40px) scale(.96)"],
  ];
  entries.forEach(([s, delay, duration, transform]) =>
    $(s).animate(
      [
        { opacity: 0, transform },
        { opacity: 1, transform: "none" },
      ],
      {
        delay,
        duration,
        easing: "cubic-bezier(.2,.75,.2,1)",
        fill: "backwards",
      },
    ),
  );
}
requestAnimationFrame(() => document.documentElement.classList.remove("anim"));
const observer = new IntersectionObserver(
  (entries) =>
    entries.forEach((e) => {
      if (e.isIntersecting) {
        e.target.classList.add("in");
        observer.unobserve(e.target);
      }
    }),
  { threshold: 0.15 },
);
$$(".reveal").forEach((el) =>
  reduced ? el.classList.add("in") : observer.observe(el),
);

// 5. Khởi tạo các chức năng minh họa và cảnh đồ họa.
initCharts();
initTypewriter();
if (reduced || !ASSETS.pondVideo) {
  video.removeAttribute("src");
  video.load();
} else {
  video.src = ASSETS.pondVideo;
  video.play().catch(() => {});
}

if (!reduced) initPond();

// Nạp động để UI và video vẫn chạy nếu CDN Three.js bị lỗi.
import("./koi.js")
  .then(({ initKoi }) => initKoi())
  .catch(() => {
    document.documentElement.dataset.koi = "unavailable";
  });
