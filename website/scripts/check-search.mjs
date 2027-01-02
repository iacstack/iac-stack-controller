import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { rankPages, searchKey } from '../assets/js/search-rank.mjs';

// Exercise the same localized index that the generated homepage loads.
for (const locale of ['en', 'pt-br']) {
  const pt = locale === 'pt-br';
  const prefix = pt ? '/pt-br/' : '/';
  const home = readFileSync('public' + prefix + 'index.html', 'utf8');
  const index = home.match(/data-index=["']?(\/search-index\.[\w.-]+\.json)/)?.[1];
  assert.ok(index?.startsWith('/search-index.' + locale + '.'), locale);
  const pages = JSON.parse(readFileSync('public' + index, 'utf8'));
  function expectTop(query, ...paths) {
    const hits = rankPages(pages, searchKey(query)).slice(0, paths.length).map(page => page.href);
    assert.deepEqual(hits.sort(), paths.map(path => prefix + 'docs/' + path + '/').sort(), query);
  }

  expectTop(pt ? 'governança' : 'governance', 'operations/approval', 'operations/rbac-identity');
  expectTop(pt ? 'visibilidade' : 'visibility', 'operations/observability', 'tutorials/fleet-dashboard');
  expectTop(pt ? 'por que Kubernetes' : 'why Kubernetes', 'concepts/kubernetes-api-first');
  expectTop(pt ? 'O que é o IaC Stack?' : 'What is IaC Stack?', 'what-is-iacstack');
  expectTop('Stack Composition', 'concepts');
  expectTop('IaCStackComposition', 'concepts');
  expectTop('OPA', 'tutorials/policy-gate', 'tutorials/build-pipeline');
  if (pt) expectTop('governanca', 'operations/approval', 'operations/rbac-identity');

  const archived = pages.find(page => page.href === prefix + 'docs/eks-labs/opa-governance/');
  assert.ok(archived?.archived && archived.title.includes('v0.8.5'));
}
