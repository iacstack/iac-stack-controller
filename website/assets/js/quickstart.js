(() => {
  const redirect = document.querySelector('[data-qs-redirect]');
  if (redirect) {
    if (location.hash) redirect.hash = location.hash;
    location.replace(redirect.href);
    return;
  }
  const selector = document.querySelector('.qs-engine');
  if (!selector) return;
  const options = selector.querySelectorAll('input');
  const parts = document.querySelectorAll('[data-qs-engine]');
  function select(engine) {
    for (const input of options) input.checked = input.value === engine;
    for (const part of parts) part.hidden = part.dataset.qsEngine !== engine;
  }
  select(new URLSearchParams(location.search).get('engine') === 'tekton' ? 'tekton' : 'argo');
  selector.addEventListener('change', event => {
    const engine = event.target.value;
    select(engine);
    const url = new URL(location.href);
    url.searchParams.set('engine', engine);
    history.replaceState(history.state, '', url);
  });
})();

// Bookmarks from the separate guides refer to these earlier step identifiers.
(() => {
  if (!document.querySelector('.qs-engine')) return;
  const anchors = {
    'opentofu': 'plugin-download', 'plugin-install': 'plugin-download', 'engine-1': 'plugin-download',
    'tekton-kit': 'step-2', 'create-the-kind-cluster': 'plugin-download',
    'crie-o-cluster-kind': 'plugin-download', 'tekton-install': 'step-2',
    'tekton-pin': 'step-4', 'tekton-profile': 'step-3', 'eks-manifests': 'step-4',
    'step-6': 'review', 'tekton-approve': 'decision', 'step-7': 'verified',
    'tekton-state': document.getElementById('s3-state') ? 's3-state' : 'verified',
    'tekton-drift-test': document.getElementById('drift-test') ? 'drift-test' : 'verified',
    'step-8': 'cleanup', 'tekton-kind-cleanup': 'cleanup'
  };
  for (let n = 2; n <= 8; n++) anchors['engine-' + n] = anchors['step-' + n] || 'step-' + n;
  function resolveBookmark() {
    const id = location.hash.slice(1);
    const target = /^(choose|plugin)-(linux|windows|darwin)-/.test(id)
      ? 'plugin-download' : Object.hasOwn(anchors, id) && anchors[id];
    const section = document.getElementById(target || id);
    if (section instanceof HTMLDetailsElement) section.open = true;
    if (target || section instanceof HTMLDetailsElement) section?.scrollIntoView({ behavior: 'instant' });
  }
  window.addEventListener('hashchange', resolveBookmark);
  resolveBookmark();
})();
