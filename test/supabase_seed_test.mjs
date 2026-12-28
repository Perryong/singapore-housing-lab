// Supabase seed (#33): project rows and chunking. No network.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { projectRow, chunkText, chunkMarkdown, chunkLayout, isDrawing, SUN_DAYS } from '../tools/supabase_seed.mjs';

// geometry dropped; nested arrays stay as-is inside jsonb; index fields merged in
const r = projectRow({ id: 'p', name: 'P', town: 'T', surround: [1], commute: { hubs: [[1, 2]] } }, { flatTypes: ['3-room'], cmp: { radiusM: 900 } }, '2026-11-01');
assert.equal(r.data.surround, undefined);
assert.deepEqual(r.data.commute, { hubs: [[1, 2]] });
assert.deepEqual(r.flat_types, ['3-room']);
assert.deepEqual(r.data.cmp, { radiusM: 900 });
assert.equal(r.status, null);

const c = chunkText('a b\n\n' + 'x'.repeat(25) + '\n\nc', 10);
assert.ok(c.every(t => t.length <= 10), c);
assert.equal(c.join('').replace(/\s/g, ''), 'ab' + 'x'.repeat(25) + 'c');  // nothing lost
assert.deepEqual(chunkText('aaaa bbbb cccc', 10), ['aaaa bbbb', 'cccc']);  // long paragraph cut at a space, not mid-word

const m = chunkMarkdown('intro\n# Sun\nafternoon sun\n## Value\nprice');
assert.deepEqual(m, [{ section: '', text: 'intro' }, { section: 'Sun', text: 'afternoon sun' }, { section: 'Value', text: 'price' }]);
// sun hours per stack for the chatbot; map outlines (reach) left out; no stacks, no sun
const kk = JSON.parse(readFileSync(new URL('../projects/kim-keat-crest/project.json', import.meta.url))), row = projectRow(kk);
assert.equal(row.data.sun.length, kk.stacks.length);
assert.deepEqual(Object.keys(row.data.sun[0].afternoon), Object.keys(SUN_DAYS));
assert.ok(row.data.commute.hubs && !('reach' in row.data.commute) && 'reach' in kk.commute);
assert.equal(r.data.sun, undefined);

const table = 'Flat      Short lease   99-year\n\n2-room    $14,000       $7,000';
assert.deepEqual(chunkLayout(table), [table.replace('\n\n', '\n')]);          // columns still line up
assert.equal(chunkLayout(table, 30).length, 2);

assert.ok(isDrawing('4 ROOM UNIT 224 W1 W1 MAIN BEDROOM BATH/WC'));
assert.ok(!isDrawing('OPTIONAL COMPONENT SCHEME The Optional Component Scheme (OCS) is an opt-in scheme for our buyers.'));
console.log('supabase_seed ok');
