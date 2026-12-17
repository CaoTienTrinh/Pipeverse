export function attachRider() {
  const panel = document.querySelector(".login-panel");
  const mascot = document.querySelector(".mascot");
  const riderCanvas = mascot.querySelector("canvas");
  const credentials = document.querySelector(".credentials");
  const headlight = document.getElementById("headlight");
  const themeSwitch = document.getElementById("theme-switch");

  const mobileLogin = matchMedia("(max-width: 720px)");

  function positionHeadlight() {
    if (mobileLogin.matches) return;
    const bounds = panel.getBoundingClientRect();
    const image = mascot.getBoundingClientRect();
    const screen = panel.dataset.screen || "login";
    const target = document
      .querySelector(
        screen === "login"
          ? ".credentials"
          : screen === "forgot"
            ? "#recovery-screen"
            : "#change-form",
      )
      .getBoundingClientRect();
    const { width, height } = image;
    if (!height || !target.width) {
      delete headlight.dataset.ready;
      return;
    }
    // Lamp center in the shared 416 × 512 courier artwork.
    const lampX = 298 / 416;
    const driving = Number(mascot.style.getPropertyValue("--facing"));
    const mirrored = driving ? driving < 0 : screen !== "login";
    const x = image.left - bounds.left + width * (mirrored ? 1 - lampX : lampX);
    const y = image.top - bounds.top + height * (266 / 512);
    const dx = driving
      ? driving * width * 0.8
      : target.left + target.width / 2 - bounds.left - x;
    const dy = driving
      ? height * 0.04
      : target.top + target.height / 2 - bounds.top - y;
    const distance = Math.hypot(dx, dy);
    if (distance < 1) return;
    const ux = dx / distance;
    const uy = dy / distance;
    const spread = Math.min(105, Math.max(32, distance * 0.28));
    const reach = distance * 1.25;
    const point = (px, py) => `${px}px ${py}px`;
    const properties = {
      "lamp-x": x + "px",
      "lamp-y": y + "px",
      "lamp-size": Math.max(15, width * 0.105) + "px",
      "beam-near-top": point(x + uy * 3, y - ux * 3),
      "beam-far-top": point(
        x + ux * reach + uy * spread,
        y + uy * reach - ux * spread,
      ),
      "beam-far-bottom": point(
        x + ux * reach - uy * spread,
        y + uy * reach + ux * spread,
      ),
      "beam-near-bottom": point(x - uy * 3, y + ux * 3),
      "beam-length": reach + "px",
    };
    for (const [key, value] of Object.entries(properties))
      headlight.style.setProperty("--" + key, value);
    headlight.dataset.ready = "";
  }

  const layoutObserver = new ResizeObserver(positionHeadlight);
  for (const element of [
    panel,
    mascot,
    credentials,
    document.querySelector(".login-content"),
  ])
    layoutObserver.observe(element);

  let driveAnimation;
  let beamFrame;
  const dust = document.querySelector(".wheel-dust");

  function stopDrive() {
    driveAnimation?.cancel();
    cancelAnimationFrame(beamFrame);
    mascot.style.removeProperty("--facing");
    dust.replaceChildren();
  }

  function syncRiderLayout() {
    if (mobileLogin.matches) {
      stopDrive();
      delete headlight.dataset.ready;
      return;
    }
    // The static WebP remains visible until the desktop animation is ready.
    import("./ride.js").catch(() => {});
    positionHeadlight();
  }
  mobileLogin.addEventListener("change", syncRiderLayout);
  syncRiderLayout();

  function kickUpDust(direction, speed) {
    const bike = mascot.getBoundingClientRect();
    const layer = dust.getBoundingClientRect();
    const height = bike.height;
    const x =
      bike.left -
      layer.left +
      bike.width / 2 -
      direction * bike.width * (122 / 416);
    const y = bike.top - layer.top + height * (490 / 512);
    for (const grain of [false, true, true]) {
      const puff = document.createElement("i");
      const size = grain
        ? height * (0.006 + Math.random() * 0.01)
        : height * (0.055 + Math.random() * 0.065) +
          Math.min(38, height * 0.08);
      const drift =
        -direction * height * (0.035 + Math.random() * 0.12) * speed;
      // Keep grit low while the smoke rises to the rear body panel.
      const rise = grain
        ? height * (0.015 + Math.random() * 0.065) * speed
        : height * (0.14 + Math.random() * 0.025) * (0.8 + 0.2 * speed);
      puff.style.cssText = `left:${x - size / 2}px;top:${y - size / 2}px;font-size:${size}px`;
      dust.append(puff);
      const burst = puff.animate(
        [
          { transform: "translate(0, 0) scale(.25)", opacity: 0 },
          {
            transform: `translate(${drift * 0.45}px, ${-rise * 0.5}px) scale(1)`,
            opacity: (grain ? 0.8 : 0.36) * speed,
            offset: 0.3,
          },
          ...(grain
            ? []
            : [
                {
                  transform: `translate(${drift * 0.8}px, ${-rise * 0.8}px) scale(1.28)`,
                  opacity: 0.26 * speed,
                  offset: 0.65,
                },
              ]),
          {
            transform: `translate(${drift}px, ${grain ? 0 : -rise}px) scale(${grain ? 0.4 : 1.6})`,
            opacity: 0,
          },
        ],
        {
          duration: (grain ? 300 : 470) + Math.random() * 160,
          easing: "ease-out",
        },
      );
      burst.onfinish = () => puff.remove();
    }
  }

  function move(screen, update) {
    const switchingRecovery =
      (panel.dataset.screen === "login" && screen === "forgot") ||
      (panel.dataset.screen === "forgot" && screen === "login");
    const before = mobileLogin.matches ? null : mascot.getBoundingClientRect();
    stopDrive();
    update();
    if (!before) return;
    const after = mascot.getBoundingClientRect();
    if (
      switchingRecovery &&
      !matchMedia("(prefers-reduced-motion: reduce)").matches &&
      before.width &&
      after.width &&
      (before.x !== after.x || before.y !== after.y)
    ) {
      const dx = before.x - after.x + (before.width - after.width) / 2;
      const dy = before.y - after.y;
      const direction = -Math.sign(dx);
      if (direction) mascot.style.setProperty("--facing", direction);
      driveAnimation = mascot.animate(
        [
          {
            translate: `${dx}px ${dy}px`,
            rotate: "0deg",
            offset: 0,
            easing: "ease-in",
          },
          {
            translate: `${dx * 0.82}px ${dy * 0.82 - 3}px`,
            rotate: dx < 0 ? "-1.5deg" : "1.5deg",
            offset: 0.26,
          },
          {
            translate: `${dx * 0.19}px ${dy * 0.19 - 2}px`,
            rotate: dx < 0 ? "1deg" : "-1deg",
            offset: 0.72,
            easing: "ease-out",
          },
          { translate: "0 0", rotate: "0deg", offset: 1 },
        ],
        { duration: 1160 },
      );
      driveAnimation.onfinish = () => {
        mascot.style.removeProperty("--facing");
        positionHeadlight();
      };
      let lastX = before.left + before.width / 2;
      let wheelX = lastX;
      const track = () => {
        positionHeadlight();
        const bike = mascot.getBoundingClientRect();
        const center = bike.x + bike.width / 2;
        // Convert travel to the 416px artwork scale, including the mirrored return trip.
        const travel = ((center - wheelX) * direction * 416) / after.width;
        if (travel > 0) {
          riderCanvas.dispatchEvent(
            new CustomEvent("ride-distance", { detail: travel }),
          );
          wheelX = center;
        }
        // Emit by distance travelled so the trail thins out as the bike slows.
        if (
          direction &&
          Math.abs(center - lastX) >=
            Math.min(bike.width * 0.06, Math.abs(dx) / 10)
        ) {
          const progress =
            driveAnimation.effect.getComputedTiming().progress ?? 1;
          kickUpDust(direction, Math.sin(Math.PI * progress));
          lastX = center;
        }
        if (driveAnimation?.playState === "running")
          beamFrame = requestAnimationFrame(track);
      };
      beamFrame = requestAnimationFrame(track);
    }
    positionHeadlight();
  }

  return {
    move,
    positionHeadlight,
    dispose() {
      stopDrive();
      layoutObserver.disconnect();
      mobileLogin.removeEventListener("change", syncRiderLayout);
    },
  };
}
