(() => {
  const scene = document.querySelector('.system-scene');
  const canvas = scene.querySelector('.scene-traffic');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');

  // Ground coordinates in the original 1180 × 510 illustration.
  function route(d) {
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', d);
    path.line = new Path2D(d);
    return path;
  }
  const bay = route('M690 357 L744 379');
  const outbound = route('M690 357 L733 375 Q770 390 722 414 L632 459');
  const inbound = route('M632 459 C676 437 592 407 631 384 Q684 355 744 379');
  const steps = [...document.querySelectorAll('.system-legend button')];
  const stepMs = 6000;
  const cycleMs = steps.length * stepMs;
  const ease = t => t * t * (3 - 2 * t);
  const clamp = t => Math.max(0,Math.min(1,t));
  const warehouse = scene.querySelector('.scene-warehouse');
  const city = scene.querySelector('.scene-city');
  // Clip the pavement at the top face of ground.svg, not the canvas bounds.
  const pavement = new Path2D('M45 307 L490 130 Q510 123 522 126 L1134 301 Q1158 310 1135 317 L730 463 Q714 469 700 464 L48 325 Q22 316 45 307 Z');
  const streetPath = 'M0 265 L420 369 Q463 380 502 361 L706 265 Q749 245 795 258 L1180 364';
  const deliveryRoute = route(streetPath);
  const mainStreet = route('M0 265 L527 392 Q585 406 642 387 L778 341 Q829 324 883 338 L1180 414');
  const deliveryLane = route('M82 285 L329 344 C391 359 415 328 471 341 L550 360');
  const routeLength = deliveryRoute.getTotalLength();

  function checkpoint(x, y, t) {
    const pulse = (t * 3) % 1;
    ctx.strokeStyle = 'rgba(255,180,12,' + (1-pulse) + ')';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.ellipse(x,y,10+26*pulse,5+13*pulse,0,0,2*Math.PI);
    ctx.stroke();
  }

  function marker(x, y, t, delivered) {
    ctx.save();
    ctx.translate(x,y + 4*Math.cos(t*4*Math.PI));
    const size = ease(clamp(t*8)) * ease(clamp((1-t)*8));
    ctx.scale(size,size);
    ctx.fillStyle = '#075953';
    ctx.strokeStyle = '#fff';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(0,0,22,0,2*Math.PI);
    ctx.fill();
    ctx.stroke();
    ctx.lineCap = 'round';
    if (delivered) {
      ctx.strokeStyle = '#7af3cc';
      ctx.lineWidth = 4;
      ctx.stroke(new Path2D('M-10 0 L-3 7 L11 -7'));
    } else {
      ctx.strokeStyle = '#ffcf60';
      ctx.stroke(new Path2D('M0 -12 L11 -6 V6 L0 12 L-11 6 V-6 Z M-11 -6 L0 0 L11 -6 M0 0 V12'));
    }
    ctx.restore();
  }

  function tree(x,y,h) {
    ctx.fillStyle = '#44867433';
    ctx.beginPath();
    ctx.ellipse(x+5,y,13,5,0,0,2*Math.PI);
    ctx.fill();
    ctx.fillStyle = '#267967';
    ctx.fillRect(x-1.5,y-h/2,3,h/2);
    ctx.fillStyle = '#19ac95';
    ctx.beginPath();
    ctx.ellipse(x,y-h*.67,h*.29,h*.46,0,0,2*Math.PI);
    ctx.fill();
    ctx.fillStyle = '#62dbc0';
    ctx.beginPath();
    ctx.ellipse(x,y-h*.67,h*.29,h*.46,0,Math.PI/2,1.5*Math.PI);
    ctx.fill();
  }

  function street(path, width) {
    ctx.save();
    ctx.clip(pavement);
    const line = path.line;
    for (const [size,ink] of [[width+7,'#f7fff5'],[width,'#478e89'],[2,'#d5f8e8']]) {
      ctx.lineWidth = size;
      ctx.strokeStyle = ink;
      if (size === 2) ctx.setLineDash([13,10]);
      ctx.stroke(line);
    }
    ctx.restore();
  }

  // Anchor each building at its nearest corner, using the warehouse roof axes.
  function annex(x,y,w,d,h,kind) {
    const at = (u,v,z) => [x-u+v, y-.28*u-.42*v-z];
    const slab = (a,b,c,e,z,ink) =>
      polygon(ink,at(a,c,z),at(b,c,z),at(b,e,z),at(a,e,z));
    slab(-14,w+6,-6,d+8,0,'#82d5c2');
    slab(-6,w+6,-6,d+6,3,'#e2f7ec');
    polygon('#b0efdd',at(0,0,3),at(w,0,3),at(w,0,h),at(0,0,h));
    polygon('#60cbb9',at(0,0,3),at(0,d,3),at(0,d,h),at(0,0,h));
    const face = (side,draw) => {
      ctx.save();
      ctx.transform(1,side ? -.42 : .28,0,1,x,y);
      draw();
      ctx.restore();
    };
    face(false, () => {
      ctx.fillStyle = '#147d75';
      if (kind === 'sorting') {
        for (const u of [-113,-75,-37]) {
          ctx.fillRect(u,-36,26,33);
          ctx.fillStyle = '#48b3a4';
          for (let z=0;z<3;z++) ctx.fillRect(u+2,-34+z*5,22,3);
          ctx.fillStyle = '#147d75';
        }
        ctx.fillRect(-w+7,-h+10,w-14,7);
      } else {
        for (let z=h-12;z>12;z-=29) {
          for (let u=6;u<w-12;u+=20) {
            if (z <= 28 && u+17 > w-24) continue;
            ctx.fillRect(-w+u,-z,17,13);
          }
        }
        ctx.fillRect(-21,-28,15,25);
        ctx.fillStyle = '#dbf7ed';
        ctx.fillRect(-18,-25,9,10);
      }
      ctx.fillStyle = kind === 'office' ? '#ffc756' : '#31ad9d';
      ctx.fillRect(-w-4,-h,w+4,5);
    });
    face(true, () => {
      ctx.fillStyle = '#08756d';
      for (let z=h-12;z>12;z-=29) {
        for (let v=6;v<d-12;v+=20) ctx.fillRect(v,-z,16,12);
      }
      ctx.fillRect(0,-h,d+4,5);
    });
    slab(-4,w+4,-4,d+4,h,'#fffef3');
    if (kind === 'sorting') {
      for (const u of [19,72]) {
        slab(u,u+33,14,d-14,h+1,'#66cbbb');
        for (let v=22;v<d-14;v+=11) slab(u,u+33,v,v+2,h+1,'#dbf7ed');
      }
    } else {
      slab(6,w-6,6,d-6,h+1,'#c6e9dd');
      slab(10,w-10,10,d-10,h+1,'#eff8ea');
    }
  }

  function warehouseYard() {
    annex(281,321,124,84,60,'sorting');
    parcel(169,302,.85);
    parcel(193,308,.88);
    parcel(181,290,.78);
    tree(114,318,28);
    tree(345,339,32);
    annex(947,325,90,67,64,'office');
    tree(1027,308,31);
    tree(991,333,26);
  }

  function loading(t,color) {
    // Preserve the original dock and gate coordinates for the reversing truck.
    ctx.drawImage(warehouse,374,131,445,warehouse.naturalHeight*445/warehouse.naturalWidth);
    for (const x of [650,694,738,782]) {
      const y = 344 - (x-650)*.47;
      polygon('#ffffff99',[x,y],[x+4,y-2],[x+72,y+25],[x+68,y+27]);
    }
    warehouseYard();
    checkpoint(665,342,t);
    marker(590,141,t,false);
    if (t < .36) van(inbound,ease(t/.36),color);
    else if (t < .68) van(bay,1-ease(clamp((t-.38)/.19)),color);
    else van(outbound,Math.pow((t-.68)/.32,1.4),color);
  }

  function district(x,y,width,mirror) {
    ctx.save();
    ctx.translate(x,y);
    if (mirror) ctx.scale(-1,1);
    const height = width * city.naturalHeight / city.naturalWidth;
    ctx.drawImage(city,-width/2,-height,width,height);
    ctx.restore();
  }

  function transport(t,color) {
    // Blocks are anchored at street level, with smaller lots on the near side.
    district(525,223,177,false);
    district(682,245,122,true);
    district(282,292,152,true);
    district(435,322,194,false);
    district(885,286,126,false);
    for (const [x,y,h] of [[187,275,31],[366,302,28],[554,284,36],[611,245,25],
      [810,230,25],[1010,291,28],[586,395,30],[954,357,26]]) tree(x,y,h);
    street(deliveryRoute,28);
    const progress = .08 + .84 * t;
    ctx.save();
    ctx.clip(pavement);
    ctx.strokeStyle = '#ffca4e';
    ctx.lineWidth = 4;
    ctx.setLineDash([progress * routeLength,routeLength]);
    ctx.stroke(deliveryRoute.line);
    ctx.restore();
    ctx.save();
    ctx.globalAlpha *= ease(clamp(Math.min(t,1-t)*9));
    van(deliveryRoute,progress,color);
    ctx.restore();
    district(814,393,114,true);
    district(694,429,128,false);
  }

  function parcel(x,y,size) {
    ctx.save();
    ctx.translate(x,y);
    ctx.scale(size,size);
    polygon('#f9bd51',[-12,-4],[0,1],[0,15],[-12,10]);
    polygon('#d88e32',[0,1],[12,-4],[12,10],[0,15]);
    polygon('#ffe49c',[-12,-4],[0,-9],[12,-4],[0,1]);
    polygon('#fff5cc',[-8,-6],[-4,-8],[8,-2],[4,0]);
    ctx.restore();
  }

  function pickupPoint() {
    // Paved forecourt, reception desk and sheltered parcel lockers.
    polygon('#7dcebc',[300,272],[549,164],[896,251],[654,354]);
    polygon('#e1f3e5',[300,265],[549,157],[896,244],[654,347]);
    polygon('#b0dece',[393,261],[549,189],[875,266],[681,332]);
    polygon('#54bcad',[695,186],[838,126],[838,244],[695,307]);
    polygon('#fffdf0',[411,115],[550,56],[848,129],[695,193]);
    polygon('#d7ede0',[435,113],[550,64],[824,131],[694,184]);
    polygon('#fffdf0',[461,111],[553,73],[797,133],[692,175]);
    polygon('#87d7c6',[695,193],[848,129],[848,140],[695,204]);
    ctx.save();
    ctx.transform(1,.25,0,1,411,115);
    ctx.fillStyle = '#f9fbec';
    ctx.fillRect(0,0,284,121);
    ctx.fillStyle = '#08746f';
    ctx.fillRect(0,8,284,36);
    ctx.fillStyle = '#fffdf1';
    ctx.font = 'bold 20px system-ui';
    ctx.fillText('VASHA Express',62,33);
    ctx.fillStyle = '#105954';
    ctx.fillRect(16,48,150,67);
    ctx.fillRect(182,48,82,73);
    for (const x of [186,225]) {
      ctx.fillStyle = '#469e99';
      ctx.fillRect(x,52,35,65);
      ctx.fillStyle = '#fffadd';
      ctx.fillRect(x===186?215:228,82,3,11);
    }
    ctx.fillStyle = '#6dd8c6';
    ctx.fillRect(16,100,150,19);
    ctx.fillStyle = '#fffdf0';
    ctx.fillRect(11,96,160,5);
    ctx.restore();
    polygon('#ffd16a',[411,159],[695,230],[675,239],[391,168]);
    polygon('#e7a837',[391,168],[675,239],[675,246],[391,175]);
    parcel(445,207,.85);
    parcel(472,216,.72);
    parcel(497,221,.79);
    // Locker doors follow the angle of the right facade.
    ctx.save();
    ctx.transform(1,-.43,0,1,706,233);
    ctx.fillStyle = '#086661';
    ctx.fillRect(0,0,122,68);
    for (let i=0;i<5;i++) for (let j=0;j<3;j++) {
      const x = 3+i*24, y = 3+j*22;
      ctx.fillStyle = i===1 && j===1 ? '#ffcd61' : '#baf0dc';
      ctx.fillRect(x,y,20,18);
      ctx.fillStyle = '#348e82';
      ctx.fillRect(x+13,y+8,4,2);
    }
    ctx.restore();
  }

  function delivery(t,color) {
    street(mainStreet,28);
    polygon('#478e89',[316,331],[433,312],[625,359],[641,377],[594,393],[468,362]);
    polygon('#fff1b4',[431,318],[602,360],[598,362],[427,320]);
    for (let i=0;i<5;i++) {
      const x = 459+i*30, y = 348+i*7.25;
      polygon('#fffadb',[x,y],[x+14,y+3.4],[x+11,y+5],[x-3,y+1.6]);
    }
    pickupPoint();
    for (const [x,y,h] of [[220,285,45],[262,296,33],[299,302,44],
      [888,298,40],[933,312,33],[977,322,41],[672,431,29],[713,418,34]]) tree(x,y,h);
    const progress = 1 - (1-clamp(t/.53))**2;
    checkpoint(546,300,t);
    marker(610,108,t,t>.76);
    ctx.save();
    ctx.globalAlpha *= ease(clamp(t*10));
    van(deliveryLane,progress,color);
    ctx.restore();
    if (t>.52) {
      const drop = ease(clamp((t-.52)/.24));
      parcel(510+36*drop,340-53*drop,drop);
    }
  }

  function polygon(color, ...points) {
    ctx.fillStyle = color;
    ctx.beginPath();
    for (const [x,y] of points) ctx.lineTo(x,y);
    ctx.closePath();
    ctx.fill();
  }

  // Project the van in the direction of travel so the cab leads through each bend.
  function van(road, fraction, color) {
    const length = road.getTotalLength();
    const distance = fraction * length;
    const at = d => road.getPointAtLength(Math.max(0, Math.min(length, d)));
    const pos = at(distance), a = at(distance - 8), b = at(distance + 8);
    // Fade just as the truck reaches the front lip of ground.svg.
    if (road === inbound || road === outbound) ctx.globalAlpha *= ease(clamp((315 + .213 * pos.x - pos.y) / 17));
    const pitch = .39;
    const yaw = Math.atan2((b.y - a.y) / pitch, b.x - a.x);
    const c = Math.cos(yaw), s = Math.sin(yaw);
    const point = (x,y,z) => [pos.x + c*x - s*y, pos.y + pitch*(s*x + c*y) - z];
    const side = c >= 0 ? 14 : -14;
    function box(start,end,base,top,roof,wall,face) {
      const edge = s >= 0 ? end : start;
      polygon(face, point(edge,-14,base),point(edge,14,base),point(edge,14,top),point(edge,-14,top));
      polygon(wall, point(start,side,base),point(end,side,base),point(end,side,top),point(start,side,top));
      polygon(roof, point(start,-14,top),point(end,-14,top),point(end,14,top),point(start,14,top));
    }
    polygon('#114c4233',point(-35,-14,0),point(39,-14,0),point(39,18,0),point(-35,18,0));
    for (const x of [-22,22]) {
      for (const y of [-13,13]) {
        const [cx,cy] = point(x,y,6);
        for (const radius of [6,2.6]) {
          ctx.fillStyle = radius === 6 ? '#073e3c' : '#bdebdc';
          ctx.beginPath();
          ctx.ellipse(cx,cy,radius*Math.max(.42,Math.abs(c)),radius,0,0,2*Math.PI);
          ctx.fill();
        }
      }
    }
    box(-34,34,7,13,'#297e72','#155851','#114942');
    function cargo() {
      box(-35,6,12,40,'#fffdf3','#e1f8ec','#9bdccc');
      polygon(color,point(-32,side,16),point(3,side,16),point(3,side,19),point(-32,side,19));
    }
    if (s >= 0) cargo();
    box(6,34,12,21,'#61d3bf','#0bc2b9','#088c87');
    box(6,24,21,32,'#8ce4d1','#11bbb4','#0a5452');
    polygon('#114945',point(10,side,23),point(22,side,23),point(22,side,30),point(10,side,30));
    polygon('#068b84',point(24,side,32),point(34,side,21),point(24,side,21));
    if (s >= 0) {
      polygon('#063e3c',point(24,-12,32),point(24,12,32),point(34,12,21),point(34,-12,21));
      for (const y of [-11,5]) {
        polygon('#ffefac',point(34,y,15),point(34,y+6,15),point(34,y+6,18),point(34,y,18));
      }
    } else cargo();
  }

  let elapsed = 0, last = 0, frame = 0, visible = false;
  const stages = [loading, transport, delivery];
  const paused = () => reduced.matches || document.documentElement.dataset.homeMotion === 'paused';
  let previousStage = -1;
  function draw() {
    ctx.clearRect(0,0,1180,510);
    const position = (elapsed % cycleMs) / stepMs;
    const stage = Math.floor(position);
    // A manually selected stage should show the van, not the fade at time zero.
    const t = paused() && position === stage ? .5 : position - stage;
    const color = Math.floor(elapsed / cycleMs) % 2 ? '#f8bc39' : '#16bdb2';
    if (previousStage !== stage) {
      steps.forEach((button,i) => {
        if (i === stage) button.setAttribute('aria-current','step');
        else button.removeAttribute('aria-current');
        button.style.setProperty('--progress', i < stage ? 1 : 0);
      });
      previousStage = stage;
    }
    steps[stage].style.setProperty('--progress', t);
    ctx.save();
    ctx.globalAlpha = .85 + .15 * ease(clamp(Math.min(t,1-t)*15));
    stages[stage](t,color);
    ctx.restore();
  }
  function tick(now) {
    // Match the scooter's frame budget instead of redrawing at 120 Hz.
    if (!last || now - last >= 1000 / 32) {
      if (last) elapsed += Math.min(80, now - last);
      last = now;
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    cancelAnimationFrame(frame);
    last = 0;
    const enabled = [warehouse,city].every(img => img.naturalWidth > 0);
    scene.classList.toggle('is-animated',enabled && visible);
    for (const button of steps) {
      button.disabled = !enabled;
      if (!enabled) {
        button.removeAttribute('aria-current');
        button.style.removeProperty('--progress');
      }
    }
    if (!enabled) {
      previousStage = -1;
      ctx.clearRect(0,0,1180,510);
    } else if (visible && !document.hidden) {
      draw();
      if (!paused()) frame = requestAnimationFrame(tick);
    }
  }
  steps.forEach((button,index) => button.addEventListener('click', () => {
    elapsed = Math.floor(elapsed / cycleMs) * cycleMs + index * stepMs;
    sync();
  }));
  for (const img of [warehouse,city]) img.addEventListener('load',sync);
  new ResizeObserver(() => {
    if (!scene.clientWidth) return;
    const scale = Math.min(2, Math.max(devicePixelRatio, 1180 / scene.clientWidth), 2360 / scene.clientWidth);
    canvas.width = Math.round(scene.clientWidth * scale);
    canvas.height = Math.round(scene.clientHeight * scale);
    ctx.setTransform(canvas.width/1180,0,0,canvas.height/510,0,0);
    sync();
  }).observe(scene);
  new IntersectionObserver(entries => {
    visible = entries[entries.length - 1].isIntersecting;
    sync();
  }).observe(scene);
  document.addEventListener('visibilitychange',sync);
  reduced.addEventListener('change',sync);
  window.addEventListener('vasha-home-motion', sync);
})();
