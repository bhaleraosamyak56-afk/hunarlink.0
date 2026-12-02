import { build } from 'esbuild';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
const root = process.cwd();
const dir = mkdtempSync(path.join(tmpdir(), 'plus-'));
writeFileSync(path.join(dir,'e.js'), `export { maxOrderFor, minOrderFor } from '${root}/src/utils/minOrder.js';`);
await build({entryPoints:[path.join(dir,'e.js')],bundle:true,format:'cjs',platform:'node',outfile:path.join(dir,'o.cjs'),logLevel:'error',absWorkingDir:root});
const { maxOrderFor, minOrderFor } = createRequire(import.meta.url)(path.join(dir,'o.cjs'));

// mirror the exact condition used in CartDrawer
const canIncrease = (p, qty) => qty + 1 <= maxOrderFor(p, 500);
const message = (p, qty) => {
  const ceiling = maxOrderFor(p, 500);
  return ceiling === 1 ? `${p.title} is a single piece — only one available.`
                       : `Only ${ceiling} of ${p.title} available.`;
};

let pass=0, fail=0;
const t=(l,a,b)=>{const ok=Object.is(a,b);console.log(`  ${ok?'PASS':'FAIL'}  ${l}  (${a} vs ${b})`);ok?pass++:fail++;};

console.log('Sozani — the item in your bag (max 2)');
const sozani = { title:'Kashmir Sozani Craft', minOrderQty:1, maxOrderQty:2 };
t('at 1, + works', canIncrease(sozani,1), true);
t('at 2, + blocked', canIncrease(sozani,2), false);
console.log('  message at the ceiling: "' + message(sozani,2) + '"');

console.log('\nWillow Bat — stock of one (max 1)');
const bat = { title:'Kashmir Willow Bat', minOrderQty:1, maxOrderQty:1 };
t('at 1, + blocked', canIncrease(bat,1), false);
console.log('  message: "' + message(bat,1) + '"');

console.log('\nShikara — large stock (max 12)');
const shikara = { title:'Shikara', minOrderQty:1, maxOrderQty:12 };
t('at 11, + works', canIncrease(shikara,11), true);
t('at 12, + blocked', canIncrease(shikara,12), false);

console.log('\nno max recorded — falls back to 500, so never fights the buyer');
const unknown = { title:'Old Product' };
t('at 499, + works', canIncrease(unknown,499), true);
t('floor falls back to sold singly', minOrderFor(unknown), 1);

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
