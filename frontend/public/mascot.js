(() => {
  const main = document.getElementById('va-main');
  const host = document.createElement('div');
  host.id = 'vasha-buddy';
  const root = host.attachShadow({ mode: 'open' });
  root.innerHTML = `
    <link rel="stylesheet" href="/mascot.css">
    <button id="buddy" aria-expanded="false" aria-controls="bubble">
      <span class="portrait"><img src="/vasha-home/assets/homepage/courier-carry.webp" alt="" draggable="false"></span>
      <span class="badge" aria-hidden="true"><svg viewBox="0 0 20 20" fill="currentColor"><path d="M8 2Q9 9 16 10Q9 11 8 18Q7 11 0 10Q7 9 8 2M16 0Q16.5 3.5 20 4Q16.5 4.5 16 8Q15.5 4.5 12 4Q15.5 3.5 16 0"/></svg>AI</span>
    </button>
    <section id="bubble" hidden aria-labelledby="buddy-title">
      <header><strong id="buddy-title">VASHA AI</strong><button id="close"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round"><path d="m5 5 10 10M5 15 15 5"/></svg></button></header>
      <div id="reply" role="status" aria-live="polite"></div>
      <button id="action"></button>
      <form hidden><input maxlength="600" autocomplete="off" required><button type="submit"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="M10 17V3m-6 6 6-6 6 6"/></svg></button></form>
      <button id="quiet"></button>
    </section>`;
  const get = selector => root.querySelector(selector);
  const buddy = get('#buddy'), bubble = get('#bubble'), close = get('#close');
  const reply = get('#reply'), action = get('#action'), quiet = get('#quiet');
  const form = get('form'), input = get('input'), send = get('[type=submit]');
  const lang = () => document.documentElement.lang === 'en' ? 'en' : 'vi';
  const t = (vi, en) => lang() === 'en' ? en : vi;
  const page = () => main?.dataset.view || (document.querySelector('#login-form') ? 'login' :
    document.body.classList.contains('policy') ? 'policy' : 'landing');
  const key = 'vasha-mascot-v1';
  let state = {};
  try { state = JSON.parse(sessionStorage.getItem(key)) || {}; } catch {}
  const mark = (name, value = true) => {
    state[name] = value;
    try { sessionStorage.setItem(key, JSON.stringify(state)); } catch {}
  };
  let view, timer, handler, pending, auto = false, lastActivity = Date.now();

  function tip() {
    if (view === 'landing') return [
      t('Chào bạn! Mình là VASHA.\nCùng xem một kiện hàng đi từ kho đến tay người nhận nhé?', 'Hi, I’m VASHA!\nWant to follow a parcel from the warehouse to its destination?'),
      t('Xem hành trình', 'See the journey'), () => document.querySelector('a[href="#he-thong"]').click()
    ];
    if (view === 'login') return [
      t('Chào bạn! Cứ từ từ nhé.\nNếu quên mật khẩu, bạn có thể xem hướng dẫn ngay ở màn hình đăng nhập.', 'Welcome! Take your time.\nIf you forgot your password, help is available on the sign-in screen.'),
      t('Quên mật khẩu?', 'Forgot password?'), () => document.getElementById('account-help').click()
    ];
    if (view === 'policy') return [
      t('Có nhiều thông tin cần đọc nhỉ?\nBạn có thể chọn từng mục để xem phần mình quan tâm.', 'Quite a bit to read?\nUse the contents to jump to the section you need.'),
      t('Về đầu trang', 'Back to top'), () => window.scrollTo(0, 0)
    ];
    if (view === 'map' && document.querySelector('.sp-top select')?.value) return [
      t('Bạn đã chọn được thành phố rồi!\nThử kéo thanh thời gian để xem số tác vụ thay đổi theo giờ nhé.', 'You’ve chosen a city!\nTry moving the time slider to see how task counts change by hour.'),
      t('Đến thanh thời gian', 'Go to time slider'), () => document.querySelector('.sp-bottom input')?.focus()
    ];
    if (view === 'map') return [
      t('Bạn muốn nhìn kỹ hơn không?\nChọn một thành phố rồi thử góc nghiêng để xem các công trình 3D.', 'Want a closer look?\nPick a city and try the oblique view to explore 3D buildings.'),
      t('Chọn thành phố', 'Choose a city'), () => document.querySelector('.sp-top select')?.focus()
    ];
    if (state.map && state.analysis) return [
      t('Bạn đã khám phá cả bản đồ và báo cáo rồi đấy!\nNghỉ mắt một chút nhé, mình vẫn ở đây.', 'You’ve explored both the map and the reports!\nTake a short break. I’ll be here.'),
      t('Cảm ơn VASHA', 'Thanks, VASHA'), () => buddy.focus()
    ];
    if (!state.map) return [
      t('Hôm nay bạn thế nào?\nThử mở bản đồ 3D để tìm nơi có nhiều tác vụ nhất nhé!', 'How’s your day going?\nTry the 3D map to find the busiest places.'),
      t('Mở bản đồ 3D', 'Open 3D map'), () => document.querySelector('.va-nav [data-nav="map"]').click()
    ];
    return [
      t('Mình cùng xem số liệu nhé?\nBắt đầu với một ngày để xem lúc nào có nhiều đơn nhất.', 'Shall we explore the numbers?\nStart with one day to see when orders peak.'),
      t('Xem phân tích', 'Explore analytics'), () => document.querySelector('.va-nav [data-nav="analysis"]').click()
    ];
  }

  function labels() {
    buddy.ariaLabel = buddy.title = t('Trợ lý VASHA AI', 'VASHA AI assistant');
    get('#buddy-title').textContent = handler ? 'VASHA AI' : t('VASHA AI · Gợi ý có sẵn', 'VASHA AI · Built-in tips');
    close.ariaLabel = t('Đóng', 'Close');
    quiet.textContent = state.quiet ? t('Bật lời nhắc', 'Enable tips') : t('Tắt lời nhắc trong phiên này', 'Mute tips for this session');
    input.placeholder = input.ariaLabel = t('Hỏi VASHA…', 'Ask VASHA…');
    send.ariaLabel = t('Gửi', 'Send');
    const [text, label, run] = tip();
    reply.textContent = text;
    action.textContent = label;
    action.hidden = view === 'login' && !document.getElementById('account-help')?.getClientRects().length;
    action.onclick = () => { hide(); run(); };
    form.hidden = !handler || auto;
  }

  function hide() {
    clearTimeout(timer);
    pending?.abort();
    pending = null;
    send.disabled = false;
    input.value = '';
    bubble.hidden = true;
    buddy.setAttribute('aria-expanded', 'false');
    auto = false;
  }
  function show(passive) {
    clearTimeout(timer);
    auto = passive;
    labels();
    buddy.setAttribute('aria-expanded', 'true');
    bubble.hidden = false;
    if (passive) {
      mark('hint:' + view);
      timer = setTimeout(() => {
        if (auto && !root.activeElement && !host.matches(':hover')) hide();
      }, 12000);
    } else (handler ? input : close).focus({ preventScroll:true });
  }
  function dismiss() {
    hide();
    buddy.focus({ preventScroll:true });
  }
  buddy.onclick = () => bubble.hidden || auto ? show(false) : hide();
  close.onclick = dismiss;
  quiet.onclick = () => { mark('quiet', !state.quiet); dismiss(); };
  root.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !bubble.hidden) { e.stopPropagation(); dismiss(); }
  });
  document.addEventListener('pointerdown', e => {
    if (!bubble.hidden && !e.composedPath().includes(host)) hide();
  }, true);

  // Only an explicit submit calls the optional provider. Never read login or page fields.
  form.onsubmit = async event => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message || !handler || pending) return;
    const controller = pending = new AbortController();
    send.disabled = true;
    reply.textContent = t('Để mình xem nhé…', 'Let me check…');
    try {
      const answer = await handler({ message, view, language:lang(), signal:controller.signal });
      if (controller.signal.aborted) return;
      if (typeof answer !== 'string' || !answer.trim()) throw new Error();
      reply.textContent = answer;
      if (input.value.trim() === message) input.value = '';
    } catch {
      if (!controller.signal.aborted) reply.textContent = t('Mình chưa trả lời được. Bạn thử lại nhé.', 'I couldn’t answer. Please try again.');
    } finally {
      if (pending === controller) { pending = null; send.disabled = false; }
    }
  };
  window.VashaMascot = {
    connect(provider) {
      if (provider != null && typeof provider !== 'function') throw new TypeError('Expected a function');
      handler = provider;
      if (!bubble.hidden) { hide(); show(false); }
    }
  };

  function idle() {
    const left = 25000 - (Date.now() - lastActivity);
    if (left > 0) { timer = setTimeout(idle, left); return; }
    if (state.quiet || state['hint:' + view] || !bubble.hidden || document.hidden) return;
    if ((view === 'map' && document.querySelector('.sp-bottom input')?.value !== '24') ||
        (view === 'landing' && window.scrollY > innerHeight)) return;
    if (document.activeElement.matches('input,textarea,select,[contenteditable=true]') ||
        document.querySelector('dialog[open],.vasha-settings-trigger[aria-expanded=true]')) {
      timer = setTimeout(idle, 10000);
      return;
    }
    show(true);
  }
  function schedule() {
    clearTimeout(timer);
    lastActivity = Date.now();
    if (!document.hidden && bubble.hidden && !state.quiet && !state['hint:' + view]) timer = setTimeout(idle, 25000);
  }
  function sync() {
    const next = page();
    if (next === view) return;
    view = next;
    if (view === 'map' || view === 'analysis') mark(view);
    host.toggleAttribute('map', view === 'map');
    host.toggleAttribute('overview', view === 'home');
    hide();
    schedule();
  }
  for (const name of ['pointerdown','keydown','wheel','touchmove','pointermove']) {
    document.addEventListener(name, () => { lastActivity = Date.now(); }, { passive:true });
  }
  document.addEventListener('visibilitychange', () => {
    if (auto) hide();
    if (bubble.hidden) schedule();
  });
  document.addEventListener('fullscreenchange', () => {
    (document.fullscreenElement || document.body).append(host);
  });
  window.addEventListener('pagehide', () => { hide(); });
  window.addEventListener('pageshow', event => { if (event.persisted) schedule(); });
  window.addEventListener('vasha-language', () => {
    if (pending) hide();
    labels();
  });
  if (main) new MutationObserver(sync).observe(main, { attributes:true, attributeFilter:['data-view'] });
  host.hidden = true;
  get('link').onload = () => { host.hidden = false; };
  const theme = () => host.toggleAttribute('dark', document.documentElement.dataset.theme === 'dark');
  new MutationObserver(theme).observe(document.documentElement, { attributes:true, attributeFilter:['data-theme'] });
  theme();
  document.body.append(host);
  sync();
  labels();
})();
