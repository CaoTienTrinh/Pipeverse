// Each feature has a permanent guide. Pause its demo outside the viewport.
(() => {
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      entry.target.classList.toggle('in-view', entry.isIntersecting);
    }
  });
  document.querySelectorAll('.feature-demo').forEach(demo => observer.observe(demo));
})();
