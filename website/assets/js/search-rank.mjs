export function searchKey(text) {
  return text.toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu, '').replace(/[?\s]+/g, ' ').trim();
}

// Prefer exact aliases, then matches in headings and keywords. Keep versioned
// guides discoverable, but show current documentation first on a tie.
export function rankPages(pages, query) {
  const terms = query.split(/\s+/);
  const matches = [];
  for (const page of pages) {
    const keywords = (page.keywords || []).map(searchKey);
    const heading = [searchKey(page.title), ...keywords].join(' ');
    const full = heading + ' ' + searchKey(page.body);
    if (!terms.every(term => full.includes(term))) continue;

    const score = Number(keywords.includes(query)) + terms.filter(term => heading.includes(term)).length;
    matches.push({ page, score });
  }
  return matches
    .sort((a, b) => b.score - a.score || Number(a.page.archived) - Number(b.page.archived))
    .slice(0, 7)
    .map(match => match.page);
}
