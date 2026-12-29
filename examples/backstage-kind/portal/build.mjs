// SPDX-License-Identifier: Apache-2.0
import { build } from 'esbuild';
await build({
  entryPoints: ['app.jsx'],
  outdir: 'dist',
  bundle: true,
  jsx: 'automatic',
  minify: true,
  alias: { stream: 'stream-browserify' },
  inject: ['./browser.js'],
  define: {
    'process.env.NODE_ENV': '"production"',
    'process.env.APP_CONFIG': '"[]"',
    global: 'globalThis',
  },
  loader: Object.fromEntries(['.svg', '.png', '.woff2', '.woff', '.ttf'].map(ext => [ext, 'dataurl'])),
  logLimit: 8,
});
