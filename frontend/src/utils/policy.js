// Preserve bookmarks from the original single document.
const legacyPages = new Map([
  ['#quyen-rieng-tu', '/quyen-rieng-tu.html'],
  ['#luu-tru', '/luu-tru.html'],
]);
function redirectBookmark() {
  const page = legacyPages.get(location.hash);
  if (page && location.pathname.endsWith('/dieu-khoan.html')) location.replace(page);
}
redirectBookmark();
window.addEventListener('hashchange', redirectBookmark);

const links = [...document.querySelectorAll('.policy-index a')];
const topics = links.map(link => document.querySelector(link.hash));
function updateIndex() {
  const atEnd = scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
  const active = atEnd ? topics.length - 1 : topics.reduce((current, topic, index) =>
    topic.getBoundingClientRect().top <= innerHeight * .25 ? index : current, 0);
  if (links[active].hasAttribute('aria-current')) return;
  for (const link of links) link.removeAttribute('aria-current');
  links[active].setAttribute('aria-current', 'location');
}
window.addEventListener('scroll', updateIndex, { passive: true });
window.addEventListener('resize', updateIndex);
window.addEventListener('vasha-language', updateIndex);
window.addEventListener('load', updateIndex);
updateIndex();
