(() => {
  const media = document.querySelector('.showroom-hero-media');
  if (!media) return;

  const desktopMotion = window.matchMedia('(min-width: 1024px) and (hover: hover) and (prefers-reduced-motion: no-preference)');
  function updateVideo() {
    const existing = media.querySelector('video');
    if (!desktopMotion.matches || navigator.connection?.saveData) {
      if (existing) {
        existing.pause();
        existing.removeAttribute('src');
        existing.load();
        existing.remove();
      }
      return;
    }
    if (existing) return;
    const video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    video.loop = true;
    video.addEventListener('playing', () => video.classList.add('is-playing'));
    for (const event of ['pause', 'error', 'waiting']) {
      video.addEventListener(event, () => video.classList.remove('is-playing'));
    }
    video.src = media.dataset.videoSrc;
    media.append(video);
    video.play().catch(() => video.classList.remove('is-playing'));
  }
  updateVideo();
  desktopMotion.addEventListener('change', updateVideo);
})();
