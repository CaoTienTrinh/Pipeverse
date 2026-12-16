// Keep the transparent still visible until the first video frame is ready.
customElements.define('logistics-scene', class extends HTMLElement {
  connectedCallback() {
    const video = this.querySelector('video');
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const compact = matchMedia('(max-width: 900px)');
    let visible = false;
    let disposed = false;
    let source, request, objectURL;

    function release() {
      request?.abort();
      video.hidden = true;
      video.pause();
      if (objectURL) {
        video.removeAttribute('src');
        video.load();
        URL.revokeObjectURL(objectURL);
      }
      source = objectURL = request = null;
    }

    async function update() {
      if (disposed) return;
      const theme = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
      const size = compact.matches || navigator.connection?.saveData ? 'small' : 'large';
      const url = '/assets/logistics-' + theme + '-' + size + '.mp4';
      if (reduced.matches || source !== url) release();
      if (reduced.matches || !video.canPlayType('video/mp4')) return;
      if (!visible || document.hidden) {
        video.pause();
        return;
      }
      if (!source) {
        source = url;
        request = new AbortController();
        const { signal } = request;
        try {
          // Local serve.py does not serve byte ranges. A blob lets Safari seek and loop.
          const response = await fetch(url, { signal });
          if (!response.ok) throw new Error(response.statusText);
          const blob = await response.blob();
          if (signal.aborted) return;
          objectURL = URL.createObjectURL(blob);
          video.src = objectURL;
        } catch {
          if (!signal.aborted) release();
          return;
        }
      }
      if (objectURL && visible && !document.hidden) {
        video.muted = true;
        video.play().catch(() => {
          if (video.paused) video.hidden = true;
        });
      }
    }

    video.onplaying = () => { video.hidden = false; };
    video.onerror = release;
    const intersection = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      update();
    });
    intersection.observe(this);
    const theme = new MutationObserver(update);
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    reduced.addEventListener('change', update);
    compact.addEventListener('change', update);
    document.addEventListener('visibilitychange', update);
    this.cleanup = () => {
      disposed = true;
      intersection.disconnect();
      theme.disconnect();
      reduced.removeEventListener('change', update);
      compact.removeEventListener('change', update);
      document.removeEventListener('visibilitychange', update);
      video.onplaying = video.onerror = null;
      release();
    };
  }

  disconnectedCallback() {
    this.cleanup();
  }
});
