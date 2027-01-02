import { rankPages, searchKey } from './search-rank.mjs';

const searchIndexes = new Map();

for (const search of document.querySelectorAll('.iac-search')) {
  const input = search.querySelector('input');
  const results = search.querySelector('.iac-search__results');

  function close() {
    results.hidden = true;
  }

  async function update() {
    const query = searchKey(input.value);
    if (query.length < 2) {
      close();
      return;
    }

    try {
      if (!searchIndexes.has(search.dataset.index)) {
        searchIndexes.set(search.dataset.index, fetch(search.dataset.index).then((response) => {
          if (!response.ok) throw new Error('Search index unavailable');
          return response.json();
        }).catch((error) => {
          searchIndexes.delete(search.dataset.index);
          throw error;
        }));
      }

      const pages = await searchIndexes.get(search.dataset.index);
      if (document.activeElement !== input || query !== searchKey(input.value)) return;
      const matches = rankPages(pages, query);

      results.replaceChildren();
      if (matches.length === 0) results.textContent = search.dataset.empty;
      for (const page of matches) {
        const link = document.createElement('a');
        link.href = page.href;
        link.textContent = page.title;
        results.append(link);
      }
      results.hidden = false;
    } catch {
      if (document.activeElement !== input || query !== searchKey(input.value)) return;
      results.textContent = search.dataset.error;
      results.hidden = false;
    }
  }

  input.addEventListener('input', update);
  input.addEventListener('focus', update);
  search.closest('form')?.addEventListener('submit', (event) => event.preventDefault());
  search.addEventListener('focusout', (event) => {
    if (!search.contains(event.relatedTarget)) close();
  });
  search.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !results.hidden) {
      event.preventDefault();
      input.value = '';
      input.focus();
      close();
    }
    if (event.key === 'ArrowDown' && event.target === input && !results.hidden) {
      const first = results.querySelector('a');
      if (first) {
        event.preventDefault();
        first.focus();
      }
    }
  });
}
