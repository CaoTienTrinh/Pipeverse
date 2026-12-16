const form = document.getElementById('login-form');
const username = document.getElementById('username');
const password = document.getElementById('password');
const toggle = document.getElementById('password-toggle');
const status = document.getElementById('login-status');
const accountHelp = document.getElementById('account-help');
const panel = document.querySelector('.login-panel');
const mascot = document.querySelector('.mascot');
const riderCanvas = mascot.querySelector('canvas');
const credentials = document.querySelector('.credentials');
const headlight = document.getElementById('headlight');
const themeSwitch = document.getElementById('theme-switch');

const mobileLogin = matchMedia('(max-width: 720px)');

function positionHeadlight() {
  if (mobileLogin.matches) return;
  const bounds = panel.getBoundingClientRect();
  const image = mascot.getBoundingClientRect();
  const screen = panel.dataset.screen || 'login';
  const target = document.querySelector(screen === 'login' ? '.credentials' :
    screen === 'forgot' ? '#recovery-screen' : '#change-form').getBoundingClientRect();
  const { width, height } = image;
  if (!height || !target.width) {
    delete headlight.dataset.ready;
    return;
  }
  // Lamp center in the shared 416 × 512 courier artwork.
  const lampX = 298 / 416;
  const driving = Number(mascot.style.getPropertyValue('--facing'));
  const mirrored = driving ? driving < 0 : screen !== 'login';
  const x = image.left - bounds.left + width * (mirrored ? 1 - lampX : lampX);
  const y = image.top - bounds.top + height * (266 / 512);
  const dx = driving ? driving * width * .8 : target.left + target.width / 2 - bounds.left - x;
  const dy = driving ? height * .04 : target.top + target.height / 2 - bounds.top - y;
  const distance = Math.hypot(dx, dy);
  if (distance < 1) return;
  const ux = dx / distance;
  const uy = dy / distance;
  const spread = Math.min(105, Math.max(32, distance * .28));
  const reach = distance * 1.25;
  const point = (px, py) => `${px}px ${py}px`;
  const properties = {
    'lamp-x': x + 'px',
    'lamp-y': y + 'px',
    'lamp-size': Math.max(15, width * .105) + 'px',
    'beam-near-top': point(x + uy * 3, y - ux * 3),
    'beam-far-top': point(x + ux * reach + uy * spread, y + uy * reach - ux * spread),
    'beam-far-bottom': point(x + ux * reach - uy * spread, y + uy * reach + ux * spread),
    'beam-near-bottom': point(x - uy * 3, y + ux * 3),
    'beam-length': reach + 'px',
  };
  for (const [key, value] of Object.entries(properties)) headlight.style.setProperty('--' + key, value);
  headlight.dataset.ready = '';
}

function applyTheme(dark) {
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.querySelector('meta[name="theme-color"]').content = getComputedStyle(document.body).getPropertyValue('--paper').trim();
  themeSwitch.setAttribute('aria-pressed', String(dark));
  themeSwitch.querySelector('span').textContent = dark ? 'Sáng' : 'Tối';
  positionHeadlight();
}

let initialDark = false;
try { initialDark = (localStorage.getItem('vasha-theme') ?? localStorage.getItem('vasha-login-theme')) === 'dark'; } catch {}
applyTheme(initialDark);
themeSwitch.addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme !== 'dark';
  applyTheme(dark);
  try { localStorage.setItem('vasha-theme', dark ? 'dark' : 'light'); } catch {}
});
const layoutObserver = new ResizeObserver(positionHeadlight);
for (const element of [panel, mascot, credentials, document.querySelector('.login-content')]) layoutObserver.observe(element);

toggle.addEventListener('click', () => {
  const reveal = password.type === 'password';
  password.type = reveal ? 'text' : 'password';
  toggle.setAttribute('aria-pressed', String(reveal));
  toggle.setAttribute('aria-label', reveal ? 'Ẩn mật khẩu' : 'Hiện mật khẩu');
});

const recovery = document.getElementById('recovery-screen');
const changeForm = document.getElementById('change-form');
const title = document.getElementById('login-title');
const changeStatus = document.getElementById('change-status');
let driveAnimation;
let beamFrame;
const dust = document.querySelector('.wheel-dust');

function stopDrive() {
  driveAnimation?.cancel();
  cancelAnimationFrame(beamFrame);
  mascot.style.removeProperty('--facing');
  dust.replaceChildren();
}

function syncRiderLayout() {
  if (mobileLogin.matches) {
    stopDrive();
    delete headlight.dataset.ready;
    return;
  }
  // The static WebP remains visible until the desktop animation is ready.
  import('/vasha-home/ride.js?v=20261215t').catch(() => {});
  positionHeadlight();
}
mobileLogin.addEventListener('change', syncRiderLayout);
syncRiderLayout();

function kickUpDust(direction, speed) {
  const bike = mascot.getBoundingClientRect();
  const layer = dust.getBoundingClientRect();
  const height = bike.height;
  const x = bike.left - layer.left + bike.width / 2 - direction * bike.width * (122 / 416);
  const y = bike.top - layer.top + height * (490 / 512);
  for (const grain of [false, true, true]) {
    const puff = document.createElement('i');
    const size = grain
      ? height * (.006 + Math.random() * .01)
      : height * (.055 + Math.random() * .065) + Math.min(38, height * .08);
    const drift = -direction * height * (.035 + Math.random() * .12) * speed;
    // Keep grit low while the smoke rises to the rear body panel.
    const rise = grain
      ? height * (.015 + Math.random() * .065) * speed
      : height * (.14 + Math.random() * .025) * (.8 + .2 * speed);
    puff.style.cssText = `left:${x - size / 2}px;top:${y - size / 2}px;font-size:${size}px`;
    dust.append(puff);
    const burst = puff.animate([
      { transform: 'translate(0, 0) scale(.25)', opacity: 0 },
      { transform: `translate(${drift * .45}px, ${-rise * .5}px) scale(1)`, opacity: (grain ? .8 : .36) * speed, offset: .3 },
      ...grain ? [] : [{
        transform: `translate(${drift * .8}px, ${-rise * .8}px) scale(1.28)`,
        opacity: .26 * speed, offset: .65,
      }],
      { transform: `translate(${drift}px, ${grain ? 0 : -rise}px) scale(${grain ? .4 : 1.6})`, opacity: 0 },
    ], { duration: (grain ? 300 : 470) + Math.random() * 160, easing: 'ease-out' });
    burst.onfinish = () => puff.remove();
  }
}

function openWorkspace(account) {
  location.assign(account.role === 'ADMIN' ? '/vasha-admin.html' : '/vasha-user.html');
}

function showScreen(screen) {
  const switchingRecovery = (panel.dataset.screen === 'login' && screen === 'forgot') ||
    (panel.dataset.screen === 'forgot' && screen === 'login');
  const before = mobileLogin.matches ? null : mascot.getBoundingClientRect();
  stopDrive();
  panel.dataset.screen = screen;
  form.hidden = screen !== 'login';
  recovery.hidden = screen !== 'forgot';
  changeForm.hidden = screen !== 'change';
  title.innerHTML = screen === 'login' ? '<small>Chào mừng đến</small>VASHA Express'
    : '<small>VASHA Express</small>' + (screen === 'forgot' ? 'Quên mật khẩu' : 'Đổi mật khẩu');
  if (!before) return;
  const after = mascot.getBoundingClientRect();
  if (switchingRecovery && !matchMedia('(prefers-reduced-motion: reduce)').matches && before.width && after.width &&
      (before.x !== after.x || before.y !== after.y)) {
    const dx = before.x - after.x + (before.width - after.width) / 2;
    const dy = before.y - after.y;
    const direction = -Math.sign(dx);
    if (direction) mascot.style.setProperty('--facing', direction);
    driveAnimation = mascot.animate([
      { translate: `${dx}px ${dy}px`, rotate: '0deg', offset: 0, easing: 'ease-in' },
      { translate: `${dx * .82}px ${dy * .82 - 3}px`, rotate: dx < 0 ? '-1.5deg' : '1.5deg', offset: .26 },
      { translate: `${dx * .19}px ${dy * .19 - 2}px`, rotate: dx < 0 ? '1deg' : '-1deg', offset: .72, easing: 'ease-out' },
      { translate: '0 0', rotate: '0deg', offset: 1 },
    ], { duration: 1160 });
    driveAnimation.onfinish = () => {
      mascot.style.removeProperty('--facing');
      positionHeadlight();
    };
    let lastX = before.left + before.width / 2;
    let wheelX = lastX;
    const track = () => {
      positionHeadlight();
      const bike = mascot.getBoundingClientRect();
      const center = bike.x + bike.width / 2;
      // Convert travel to the 416px artwork scale, including the mirrored return trip.
      const travel = (center - wheelX) * direction * 416 / after.width;
      if (travel > 0) {
        riderCanvas.dispatchEvent(new CustomEvent('ride-distance', { detail: travel }));
        wheelX = center;
      }
      // Emit by distance travelled so the trail thins out as the bike slows.
      if (direction && Math.abs(center - lastX) >= Math.min(bike.width * .06, Math.abs(dx) / 10)) {
        const progress = driveAnimation.effect.getComputedTiming().progress ?? 1;
        kickUpDust(direction, Math.sin(Math.PI * progress));
        lastX = center;
      }
      if (driveAnimation?.playState === 'running') beamFrame = requestAnimationFrame(track);
    };
    beamFrame = requestAnimationFrame(track);
  }
  positionHeadlight();
}

function showChange(account) {
  const current = changeForm.elements.current_password;
  current.required = !account.change;
  current.closest('label').hidden = account.change;
  document.getElementById('change-note').textContent = account.change
    ? 'Đặt mật khẩu riêng để hoàn tất lần đăng nhập đầu tiên. Dùng ít nhất 8 ký tự.'
    : 'Dùng ít nhất 8 ký tự và chọn mật khẩu khác với mật khẩu hiện tại.';
  showScreen('change');
  (account.change ? changeForm.elements.new_password : current).focus();
}

accountHelp.addEventListener('click', () => {
  showScreen('forgot');
  document.getElementById('back-to-login').focus();
});
document.getElementById('back-to-login').addEventListener('click', () => {
  showScreen('login');
  username.focus();
});
document.getElementById('cancel-change').addEventListener('click', () => {
  const account = VashaAccounts.current();
  if (account && !account.change) return openWorkspace(account);
  VashaAccounts.signOut();
  consent.checked = false;
  syncConsent();
  changeForm.reset();
  showScreen('login');
  username.focus();
});
changeForm.addEventListener('submit', async event => {
  event.preventDefault();
  const accounts = VashaAccounts.list();
  const currentSession = VashaAccounts.current();
  const account = accounts.find(item => item.id === currentSession?.id);
  if (!account) {
    location.replace('/login.html');
    return;
  }
  const { current_password, new_password, confirm_password } = changeForm.elements;
  if (new_password.value !== confirm_password.value) {
    changeStatus.textContent = 'Hai mật khẩu mới chưa khớp.';
    return;
  }
  const submit = changeForm.querySelector('[type="submit"]');
  submit.disabled = true;
  try {
    if (!account.change && account.passwordHash !== await VashaAccounts.hashPassword(current_password.value)
      && account.password !== current_password.value) {
      changeStatus.textContent = 'Mật khẩu hiện tại chưa đúng.';
      return;
    }
    const hash = await VashaAccounts.hashPassword(new_password.value);
    if (hash === account.passwordHash || account.password === new_password.value) {
      changeStatus.textContent = 'Hãy chọn mật khẩu khác mật khẩu đã dùng để đăng nhập.';
      return;
    }
    account.passwordHash = hash;
    delete account.password;
    account.change = false;
    account.credentialRevision = crypto.randomUUID();
    VashaAccounts.save(accounts);
    VashaAccounts.signIn(account);
    changeForm.reset();
    openWorkspace(account);
  } finally {
    submit.disabled = false;
  }
});
const session = VashaAccounts.current();
if (session && (session.change || location.search.includes('change=1'))) showChange(session);
else showScreen(new URLSearchParams(location.search).get('view') === 'forgot' ? 'forgot' : 'login');

const consent = document.getElementById('login-consent');
const signInButton = form.querySelector('[type="submit"]');
function syncConsent() {
  signInButton.disabled = !consent.checked;
}
consent.addEventListener('change', syncConsent);
window.addEventListener('pageshow', () => {
  consent.checked = false;
  syncConsent();
});

form.addEventListener('input', () => { status.textContent = ''; });
form.addEventListener('submit', async event => {
  event.preventDefault();
  if (!consent.checked || signInButton.disabled) return;
  signInButton.disabled = true;
  consent.disabled = true;
  try {
    const account = VashaAccounts.list().find(candidate =>
      candidate.active && candidate.username.toLowerCase() === username.value.trim().toLowerCase()
    );
    const hash = await VashaAccounts.hashPassword(password.value);
    if (!account || (account.passwordHash ? account.passwordHash !== hash : account.password !== password.value)) {
      status.textContent = 'Tên đăng nhập hoặc mật khẩu chưa đúng, hoặc tài khoản đã bị khóa.';
      return;
    }
    VashaAccounts.signIn(account);
    if (account.change) showChange(account);
    else openWorkspace(account);
  } finally {
    consent.disabled = false;
    syncConsent();
  }
});
