for (const figure of document.querySelectorAll('.iac-architecture')) {
  const preview = figure.querySelector('a');
  const frame = preview.querySelector('.iac-architecture__frame');
  const diagram = frame.querySelector('svg');
  const dialog = figure.querySelector('dialog');
  const canvas = dialog.querySelector('.iac-architecture__canvas');
  if (!dialog.showModal) continue;

  const zoomIn = dialog.querySelector('[data-zoom="in"]');
  const zoomOut = dialog.querySelector('[data-zoom="out"]');
  function zoom(width, reset = false) {
    // Keep the part the reader is inspecting centered when the scale changes.
    const x = reset ? 0.5 : (canvas.scrollLeft + canvas.clientWidth / 2) / canvas.scrollWidth;
    const y = reset ? 0 : (canvas.scrollTop + canvas.clientHeight / 2) / canvas.scrollHeight;
    const limit = diagram.viewBox.baseVal.width * 2;
    const size = Math.min(limit, Math.max(canvas.clientWidth, Math.round(width)));
    canvas.style.setProperty('--zoom', size + 'px');
    canvas.scrollTo(x * canvas.scrollWidth - canvas.clientWidth / 2,
                    y * canvas.scrollHeight - canvas.clientHeight / 2);
    zoomIn.disabled = size >= limit;
    zoomOut.disabled = size <= canvas.clientWidth;
    dialog.querySelector('small').hidden = zoomOut.disabled;
  }
  zoomIn.addEventListener('click', () => zoom(diagram.clientWidth * 1.25));
  zoomOut.addEventListener('click', () => zoom(diagram.clientWidth / 1.25));
  preview.setAttribute('aria-haspopup', 'dialog');
  preview.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    // Move the original so marker and accessibility IDs remain unique.
    canvas.append(diagram);
    dialog.showModal();
    // Fit the central column of the 920-unit diagram on narrow screens.
    zoom(Math.min(canvas.clientWidth * 1.8, 1088), true);
  });
  dialog.addEventListener('close', () => frame.append(diagram));
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
}
