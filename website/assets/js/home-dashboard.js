// The link still opens the full image without JavaScript or dialog support.
const dashboard = document.querySelector('.iac-dashboard');
const viewer = document.querySelector('.iac-zoom');
if (dashboard && viewer?.showModal) {
  dashboard.setAttribute('aria-haspopup', 'dialog');
  dashboard.addEventListener('click', (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    viewer.showModal();
  });
  viewer.addEventListener('click', (event) => {
    if (event.target === viewer) viewer.close();
  });
}

// Chapter links open the equivalent MP4 fragment when JavaScript is disabled.
const demo = document.querySelector('#reconciliation-demo');
const player = demo?.querySelector('video');
if (player) {
  const gif = demo.querySelector('details');
  gif.addEventListener('toggle', () => { if (gif.open) player.pause(); });
  player.addEventListener('play', () => { gif.open = false; });
  const play = () => player.play().catch(() => player.focus());
  const watch = document.querySelector('a[href="#reconciliation-demo"]');
  watch?.addEventListener('click', (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    play();
  });
  for (const chapter of demo.querySelectorAll('[data-start]')) {
    chapter.addEventListener('click', (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      player.currentTime = Number(chapter.dataset.start);
      play();
    });
  }
}
