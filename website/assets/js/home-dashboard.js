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

const demo = document.querySelector('.iac-film');
demo?.addEventListener('toggle', () => {
  if (!demo.open) demo.querySelector('video')?.pause();
});
