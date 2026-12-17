(() => {
  const canvas = document.querySelector('.hero-ride');
  const riderOnly = canvas.hasAttribute('data-rider-only');
  const rider = canvas.parentElement.querySelector('img.mascot, .login-rider');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  // Work in original artwork pixels. The scooter stays at the same anchor
  // while the road, wheel rims and exhaust move past the camera.
  const width = riderOnly ? 416 : 416 / .56;
  const height = riderOnly ? 512 : width * 690 / 720;
  const left = riderOnly ? 0 : width * .22;
  const top = riderOnly ? 0 : height * .115;
  const speed = 320;
  const tau = 2 * Math.PI;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let visible = false, ready = false, frame, last, time = 0;
  const blinkInterval = () => 6 + Math.random() * 4;
  let nextBlink = blinkInterval();

  // Project longitudinal and lateral distances on the road onto the
  // image plane. Both tyre contacts lie on the same longitudinal line.
  function project(u, v) {
    const depth = 1 - .00055 * u - .003 * v;
    return [(u - .65 * v) / depth, (.05 * u + .36 * v) / depth];
  }

  function stripe(a, b, v, thickness, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(...project(a, v));
    ctx.lineTo(...project(b, v));
    ctx.lineTo(...project(b, v + thickness));
    ctx.lineTo(...project(a, v + thickness));
    ctx.closePath();
    ctx.fill();
  }

  function road(distance) {
    ctx.save();
    ctx.translate(208, 502);
    // Feather the edges into the existing mint illustration.
    const fade = ctx.createLinearGradient(-361, 0, 361, 0);
    for (const [stop, alpha] of [[0, 0], [.24, 1], [.76, 1], [1, 0]]) {
      fade.addColorStop(stop, 'rgba(0,0,0,' + alpha + ')');
    }
    stripe(-700, 520, -152, 255, '#77b8b1');
    stripe(-700, 520, -152, 246, '#a6d8d0');
    stripe(-700, 520, -139, 6, '#ebfffa');
    stripe(-700, 520, 80, 5, '#effffb');
    for (let u = -576 - distance % 144; u < 500; u += 144) {
      stripe(u, u + 76, 45, 13, '#fffdf5');
      stripe(u, u + 76, -90, 13, '#fffdf5');
    }
    ctx.globalCompositeOperation = 'destination-in';
    ctx.fillStyle = fade;
    ctx.fillRect(-width / 2, -height, width, height * 2);
    ctx.restore();
  }

  function shadow(x, y, rx, ry) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(.05);
    ctx.scale(rx, ry);
    const shade = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
    shade.addColorStop(0, 'rgba(0,43,42,.45)');
    shade.addColorStop(1, 'rgba(0,43,42,0)');
    ctx.fillStyle = shade;
    ctx.fillRect(-1, -1, 2, 2);
    ctx.restore();
  }

  const crowns = {
    spreading: new Path2D('M-10 -145 Q-38 -135 -55 -164 C-106 -153 -132 -211 -92 -230 Q-98 -273 -53 -270 C-33 -313 28 -307 43 -277 Q84 -286 90 -243 C145 -205 97 -151 59 -169 Q30 -137 -10 -145Z'),
    slender: new Path2D('M0 -68 C-44 -72 -55 -124 -40 -167 Q-45 -228 -18 -276 Q0 -320 17 -277 C29 -247 47 -209 38 -176 Q65 -87 0 -68Z'),
    round: new Path2D('M-5 -116 C-52 -110 -95 -151 -70 -206 C-73 -253 -42 -304 5 -298 Q63 -292 61 -236 C102 -177 61 -113 -5 -116Z'),
    pine: new Path2D('M0 -300 Q-12 -246 -44 -220 L-23 -222 Q-32 -192 -65 -160 L-34 -166 Q-52 -124 -82 -99 Q-51 -85 -9 -92 Q33 -80 79 -92 Q46 -128 34 -164 L63 -155 Q35 -199 23 -220 L41 -215 Q14 -258 0 -300Z')
  };

  // Bake the soft focus once per layer. The trees repeat outside the
  // halo, so wrapping a strip never resets a tree in the visible area.
  function grove(trees, blur, color) {
    const strip = document.createElement('canvas');
    strip.width = 1440;
    strip.height = 520;
    const g = strip.getContext('2d');
    g.fillStyle = color;
    const trunk = new Path2D('M-7 0 Q-3 -72 -8 -111 L-45 -177 L-5 -131 L0 -232 L5 -147 L42 -192 L6 -132 L8 0Z');
    trees.forEach(([x, h, type, breadth, lean]) => {
      g.save();
      g.translate(x, 515);
      g.transform(h / 300 * breadth, 0, lean, h / 300, 0, 0);
      g.fill(trunk);
      g.fill(crowns[type]);
      g.restore();
    });
    const soft = document.createElement('canvas');
    soft.width = strip.width;
    soft.height = strip.height;
    const brush = soft.getContext('2d');
    brush.filter = 'blur(' + blur + 'px)';
    brush.drawImage(strip, 0, 0);
    return soft;
  }

  // Irregular clusters and gaps keep the two moving skylines distinct.
  const farTrees = !riderOnly && grove([
    [85, 228, 'round', 1, .04], [165, 278, 'slender', .87, -.03],
    [260, 192, 'spreading', .98, 0], [405, 312, 'pine', .82, .02],
    [483, 239, 'pine', .94, -.03], [596, 202, 'round', 1.2, .06],
    [744, 284, 'slender', .9, .04], [801, 229, 'slender', .82, -.02],
    [956, 268, 'spreading', 1, .04], [1085, 185, 'round', .9, -.05],
    [1222, 243, 'pine', .85, 0], [1348, 274, 'round', .97, .02]
  ], 7, '#78b9af');
  const nearTrees = !riderOnly && grove([
    [112, 324, 'round', 1, .05], [221, 407, 'slender', .78, -.04],
    [467, 282, 'spreading', 1.18, -.055], [687, 382, 'pine', .87, .02],
    [808, 244, 'pine', .91, -.03], [964, 353, 'round', 1.12, -.05],
    [1156, 419, 'slender', .95, .04], [1318, 269, 'spreading', .94, .02]
  ], 3, '#439b8b');

  function scenery(t) {
    ctx.save();
    // Match the circular backdrop, behind the feathered edge of the road.
    ctx.globalCompositeOperation = 'destination-over';
    ctx.beginPath();
    ctx.arc(width * 379 / 720, width * 339 / 720, width * 295 / 720, 0, tau);
    ctx.clip();
    for (const [strip, velocity, opacity] of [[nearTrees, 77, .24], [farTrees, 27, .31]]) {
      ctx.globalAlpha = opacity;
      const x = -(velocity * t % strip.width);
      ctx.drawImage(strip, x, 35);
      ctx.drawImage(strip, x + strip.width, 35);
    }
    ctx.restore();
  }

  function exhaust(t) {
    // Muffler tip just below the rear mudguard, behind the wheel.
    ctx.save();
    ctx.translate(27, 439);
    const metal = ctx.createLinearGradient(0, -7, 0, 7);
    metal.addColorStop(0, '#423f40');
    metal.addColorStop(.35, '#aaa6a1');
    metal.addColorStop(1, '#343333');
    ctx.fillStyle = metal;
    ctx.fillRect(0, -7, 40, 14);
    ctx.beginPath();
    ctx.ellipse(0, 0, 4, 7, 0, 0, tau);
    ctx.fillStyle = '#373334';
    ctx.fill();
    if (!motion.matches) {
      for (let i = 0; i < 13; i++) {
        const age = (t * 1.08 + i / 13) % 1;
        const x = -age * 132;
        const y = -age * (32 * age + 11 * Math.sin(i * 4 + age * 5));
        const radius = 7 + age * (27 + 9 * Math.cos(i * 2));
        const puff = ctx.createRadialGradient(x, y, 0, x, y, radius);
        puff.addColorStop(0, '#ffffff');
        puff.addColorStop(.58, '#c0d9d7');
        puff.addColorStop(1, 'rgba(192,217,215,0)');
        ctx.globalAlpha = .93 * (1 - age);
        ctx.fillStyle = puff;
        ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
      }
    }
    ctx.restore();
  }

  // Spin the highlights on the inclined metal rims, masking the fenders
  // and stationary front fork. Angular speed follows travel / tyre radius.
  function rim(x, y, radius, angle, front) {
    ctx.save();
    ctx.translate(x, y);
    ctx.beginPath();
    if (front) {
      ctx.moveTo(-38, -7);
      ctx.lineTo(-20, -13);
      ctx.lineTo(-9, 4);
      ctx.lineTo(5, -6);
      ctx.lineTo(-8, -40);
      ctx.lineTo(38, -40);
    } else {
      ctx.moveTo(-36, -12);
      ctx.lineTo(36, -8);
    }
    ctx.lineTo(38, 40);
    ctx.lineTo(-38, 40);
    ctx.closePath();
    ctx.clip();
    ctx.transform(.83, 0, .12, 1, 0, 0);
    ctx.rotate(angle);
    for (let i = 0; i < 5; i++) {
      ctx.rotate(tau / 5);
      ctx.fillStyle = 'rgba(65,58,57,.46)';
      ctx.fillRect(13, -2, radius - 16, 4);
      ctx.fillStyle = 'rgba(255,255,255,.8)';
      ctx.fillRect(13, 2, radius - 16, 2);
      ctx.beginPath();
      ctx.arc(0, 0, radius + 10, 0, .29);
      ctx.strokeStyle = 'rgba(255,255,255,.13)';
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    ctx.restore();
  }

  // Two curved lids slide over the eye. The iris and its highlights
  // remain visible through the opening until the lids meet.
  function eyelids(x, y, scale, amount) {
    if (amount <= 0) return;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(-.22);
    ctx.scale(scale, 1);
    ctx.beginPath();
    ctx.ellipse(0, 0, 17.5, 17.5, 0, 0, tau);
    ctx.clip();
    const skin = ctx.createLinearGradient(0, -19, 0, 19);
    skin.addColorStop(0, '#de9778');
    skin.addColorStop(.42, '#ffcba7');
    skin.addColorStop(.78, '#ffd4b3');
    skin.addColorStop(1, '#f8b28b');
    const edge = 1.5 * amount;
    const curve = 10 * amount;
    const lash = new Path2D();
    lash.moveTo(-16, edge);
    lash.quadraticCurveTo(0, curve - 41 * (1 - amount), 16, edge);
    const cover = new Path2D(lash);
    cover.lineTo(22, 0);
    cover.lineTo(22, -23);
    cover.lineTo(-22, -23);
    cover.lineTo(-22, 0);
    cover.closePath();
    cover.moveTo(-16, edge);
    cover.quadraticCurveTo(0, curve + 40 * (1 - amount), 16, edge);
    cover.lineTo(22, 0);
    cover.lineTo(22, 22);
    cover.lineTo(-22, 22);
    cover.lineTo(-22, 0);
    cover.closePath();
    ctx.globalAlpha = Math.min(1, amount * 4);
    ctx.fillStyle = skin;
    ctx.fill(cover);
    // Taper the lash before the corners of the glasses.
    const yMid = (edge + curve - 41 * (1 - amount)) / 2;
    const tip = edge + (yMid - edge) * (1 - (14 / 16) ** 2);
    const thickness = 1 + 3 * amount;
    ctx.beginPath();
    ctx.moveTo(-14, tip);
    ctx.quadraticCurveTo(0, 2 * yMid - tip - thickness, 14, tip);
    ctx.quadraticCurveTo(0, 2 * yMid - tip + thickness, -14, tip);
    ctx.fillStyle = '#40231b';
    ctx.shadowColor = 'rgba(108,50,27,.34)';
    ctx.shadowBlur = 2;
    ctx.shadowOffsetY = 1;
    ctx.fill();
    ctx.restore();
  }

  function blink(t) {
    const elapsed = t - nextBlink;
    if (elapsed < 0) return;
    if (elapsed >= .24) {
      nextBlink = t + blinkInterval();
      return;
    }
    // Both lids follow the same curve, opening slightly more slowly.
    const phase = Math.min(1, elapsed / .09, (.24 - elapsed) / .13);
    const amount = .5 - .5 * Math.cos(Math.PI * phase);
    eyelids(176, 132, 1, amount);
    eyelids(233.5, 119, .77, amount);
  }

  // Login uses measured travel only. The homepage has a continuous moving road.
  let travel = 0;
  if (riderOnly) canvas.addEventListener('ride-distance', event => {
    if (motion.matches || document.hidden) return;
    travel += event.detail;
    if (ready && visible) paint();
  });

  function paint() {
    ctx.clearRect(0, 0, width, height);
    const distance = riderOnly ? travel : time * speed;
    if (!riderOnly) {
      ctx.save();
      ctx.translate(left, top);
      road(distance);
      ctx.restore();
      scenery(time);
    }
    ctx.save();
    ctx.translate(left, top);
    if (!riderOnly) shadow(202, 496, 195, 23);
    shadow(92, 496, 54, 9);
    shadow(317, 507, 54, riderOnly ? 4 : 9);
    // A small pitch around the wheelbase simulates the suspension.
    ctx.translate(207, 486);
    ctx.rotate(.005 * Math.sin(time * 7));
    ctx.translate(-207, -486 + 1.1 * Math.sin(time * 12));
    if (!riderOnly) exhaust(time);
    ctx.drawImage(rider, 0, 0, 416, 512);
    rim(86, 446, 26, distance / 50, false);
    rim(311, 453, 30, distance / 54, true);
    if (!riderOnly && !motion.matches && document.documentElement.dataset.homeMotion !== 'paused') blink(time);
    ctx.restore();
  }

  function tick(now) {
    if (motion.matches || !visible || document.hidden) return;
    if (now - last >= 1000 / 32) {
      time += Math.min(now - last, 80) / 1000;
      last = now;
      paint();
    }
    frame = requestAnimationFrame(tick);
  }

  function refresh() {
    cancelAnimationFrame(frame);
    if (!ready || !visible || document.hidden) return;
    const scale = Math.min(2, devicePixelRatio) * canvas.clientWidth / width;
    if (!scale) return;
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    ctx.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
    paint();
    rider.classList.add('ride-ready');
    last = performance.now();
    if (!riderOnly && !motion.matches && document.documentElement.dataset.homeMotion !== 'paused') {
      frame = requestAnimationFrame(tick);
    }
  }

  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    refresh();
  }).observe(canvas);
  new ResizeObserver(refresh).observe(canvas);
  motion.addEventListener('change', refresh);
  window.addEventListener('vasha-home-motion', refresh);
  document.addEventListener('visibilitychange', refresh);
  rider.decode().then(() => {
    ready = true;
    refresh();
  }).catch(() => { /* Keep the original image as the fallback. */ });
})();
