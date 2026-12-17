// The CSS cube runs independently. Suspend the other effects only when confirmed offscreen.
(() => {
  if (!('IntersectionObserver' in window)) return;
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      entry.target.classList.toggle('offscreen', !entry.isIntersecting);
    }
  });
  document.querySelectorAll('.demo-carry, .demo-scan').forEach(demo => observer.observe(demo));
})();
