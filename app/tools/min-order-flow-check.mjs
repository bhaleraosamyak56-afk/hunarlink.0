/* Exercise the real decision path: addToCartRespectingMinimum.

   This is the function every button calls. It decides whether to add silently
   or to ask first, and it is where the "sold singly" case must stay untouched.

   Run: node tools/min-order-flow-check.mjs
*/
import { build } from 'esbuild';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = process.cwd();
const dir = mkdtempSync(path.join(tmpdir(), 'moq-flow-'));
const entry = path.join(dir, 'entry.js');

writeFileSync(entry, `
export { addToCartRespectingMinimum, minOrderFor } from '${root}/src/utils/minOrder.js';
`);

await build({
  entryPoints: [entry],
  bundle: true,
  format: 'cjs',
  platform: 'node',
  outfile: path.join(dir, 'out.cjs'),
  logLevel: 'error',
  absWorkingDir: root,
});

const require_ = createRequire(import.meta.url);
const { addToCartRespectingMinimum, minOrderFor } = require_(path.join(dir, 'out.cjs'));

let pass = 0;
let fail = 0;
const check = (label, ok, extra = '') => {
  console.log(`  ${ok ? 'PASS' : 'FAIL'}  ${label}${extra ? '  ' + extra : ''}`);
  ok ? pass++ : fail++;
};

/** A recording stand-in for the real store. */
function fakeStore() {
  const log = { added: [], modal: null };
  return {
    log,
    addToCart: (id, qty, ceiling) => log.added.push({ id, qty, ceiling }),
    openModal: (type, payload) => {
      log.modal = { type, payload };
    },
  };
}

const single = { id: 'p1', title: 'Shikara', price: 1800, minOrderQty: 1 };
const setOfFive = { id: 'p2', title: 'Kashmir Willow Bat', price: 189200, minOrderQty: 5, maxOrderQty: 24 };
const noField = { id: 'p3', title: 'Old Product', price: 500 };

console.log('sold singly — must behave exactly as before');
{
  const s = fakeStore();
  const added = addToCartRespectingMinimum({ product: single, qty: 1, store: s });
  check('relies on the store having added it', added === true);
  check('no dialog shown', s.log.modal === null);
  check('one unit added', s.log.added.length === 1 && s.log.added[0].qty === 1);
}

console.log('\nmissing the field (catalogue rows or demo products)');
{
  const s = fakeStore();
  const added = addToCartRespectingMinimum({ product: noField, qty: 1, store: s });
  check('treated as sold singly', added === true && s.log.modal === null);
  check('minOrderFor agrees', minOrderFor(noField) === 1);
}

console.log('\nsold in fives — must ask, never add silently');
{
  const s = fakeStore();
  const added = addToCartRespectingMinimum({ product: setOfFive, qty: 1, store: s });
  check('does not add yet', added === false && s.log.added.length === 0);
  check('opens the minimum dialog', s.log.modal?.type === 'minOrder');
  check('marks it as a below-minimum ask', s.log.modal?.payload?.reason === 'below');
  check('carries the product', s.log.modal?.payload?.product?.id === 'p2');
  check('carries what was asked', s.log.modal?.payload?.wantedQty === 1);

  // the buyer says yes
  s.log.modal.payload.onConfirm(5);
  check('confirming adds exactly five', s.log.added.length === 1 && s.log.added[0].qty === 5);
  check('and passes the real maximum through', s.log.added[0].ceiling === 24);
}

console.log('\nasking for more than the minimum is still asked');
{
  const s = fakeStore();
  addToCartRespectingMinimum({ product: setOfFive, qty: 8, store: s });
  check('dialog shown, marked as a set', s.log.modal?.payload?.reason === 'set');
  s.log.modal.payload.onConfirm(8);
  check('eight added as requested', s.log.added[0].qty === 8);
}

console.log('\nabsent product must not throw');
{
  const s = fakeStore();
  check('returns false quietly', addToCartRespectingMinimum({ product: null, store: s }) === false);
  check('nothing added or opened', s.log.added.length === 0 && s.log.modal === null);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
