/* Verify the minimum-order popup without a browser.

   Chromium cannot be downloaded in this sandbox, so rather than screenshot the
   dialog we render the real component with react-dom/server and assert the
   words a buyer would read. The store is replaced by a stub because the real
   one opens modals from effects, which never run outside a browser.

   Run: node tools/moq-ssr-check.mjs
*/
import { build } from 'esbuild';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = process.cwd();
const dir = mkdtempSync(path.join(tmpdir(), 'moq-ssr-'));
const entry = path.join(dir, 'entry.jsx');

writeFileSync(entry, `
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import MinOrderModal from '${root}/src/components/modals/MinOrderModal.jsx';

export function render() {
  return renderToStaticMarkup(<MemoryRouter><MinOrderModal /></MemoryRouter>);
}
`);

await build({
  entryPoints: [entry],
  bundle: true,
  format: 'cjs',
  platform: 'node',
  outfile: path.join(dir, 'out.cjs'),
  loader: { '.js': 'jsx', '.jsx': 'jsx' },
  logLevel: 'error',
  absWorkingDir: root,
  nodePaths: [path.join(root, 'node_modules')],
  define: { 'process.env.NODE_ENV': '"development"' },
  plugins: [{
    name: 'stub-store',
    setup(b) {
      b.onResolve({ filter: /StoreContext\.jsx$/ }, () => ({ path: 'store-stub', namespace: 'stub' }));
      b.onLoad({ filter: /.*/, namespace: 'stub' }, () => ({
        contents: `
          export function useStore() {
            var PAYLOAD = globalThis.__moqPayload || null;
            return {
              ui: { modal: PAYLOAD ? { type: 'minOrder', payload: PAYLOAD } : null },
              closeModal: function () { globalThis.__closed = true; },
              addToCart: function () {}
            };
          }
          export var StoreProvider = function (p) { return p.children; };
        `,
        loader: 'js',
      }));
    },
  }],
});

const require_ = createRequire(import.meta.url);
const mod = require_(path.join(dir, 'out.cjs'));

// The real shipped values: minimum 5, maximum 10.
const PRODUCT = {
  id: 'h1',
  title: 'Kashmir Willow Bat',
  artisan: 'Ustad Bashir Tarkhan Heritage Atelier',
  price: 189200,
  mrp: 260250,
  guildLabel: 'Walnut Woodcarving',
  minOrderQty: 5,
  maxOrderQty: 10,
};

let pass = 0;
let fail = 0;
function check(label, ok) {
  console.log(`  ${ok ? 'PASS' : 'FAIL'}  ${label}`);
  ok ? pass++ : fail++;
}

// --- sold in sets -----------------------------------------------------------
globalThis.__moqPayload = { product: PRODUCT, reason: 'set', wantedQty: 1, onConfirm() {} };
const html = mod.render();
const text = html.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();

console.log('\nRendered text:\n  ' + text + '\n');

check('dialog rendered', html.includes('min-order-modal'));
check('names the artisan', text.includes('Ustad Bashir Tarkhan'));
check('names the craft', text.includes('Kashmir Willow Bat'));
check('states the minimum', /5\s*minimum/i.test(text));
check('per-piece price', text.includes('1,89,200'));
check('line total for five', text.includes('9,46,000'));
check('button offers five', /Add 5 to bag/i.test(text));
check('an honest way out', /Not now/i.test(text));
check('warns about the floor', /never below 5/i.test(text));
check('says it is a set', /set of 5/i.test(text));
check('no broken values', !/NaN|undefined|null/.test(text));

// --- asked for fewer than allowed -------------------------------------------
globalThis.__moqPayload = { product: PRODUCT, reason: 'below', wantedQty: 2, onConfirm() {} };
const belowText = mod.render().replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
check('explains a refused quantity', /You asked for 2/.test(belowText));

// --- sold singly: if the dialog were ever opened, it must still read sensibly.
//     (The decision *not* to open it lives in addToCartRespectingMinimum, and
//     is covered by tools/min-order-flow-check.mjs.)
globalThis.__moqPayload = { product: { ...PRODUCT, minOrderQty: 1 }, reason: 'set', onConfirm() {} };
const singleText = mod.render().replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
check('a singly-sold product would still say "minimum 1"', /1\s*minimum/i.test(singleText));
check('and offer to add one', /Add 1 to bag/i.test(singleText));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
