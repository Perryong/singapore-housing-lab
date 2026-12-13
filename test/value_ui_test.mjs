import assert from 'node:assert/strict';
import { gapText, driverBars } from '../web/value.js';

assert.equal(gapText(982000, 455000, 624000), '≈ $358k above the highest BTO price');
assert.equal(gapText(500000, 455000, 624000), 'within the BTO price range');
assert.equal(gapText(400000, 455000, 624000), '≈ $55k below the lowest BTO price');
const h = driverBars({ location: 172000, floor: 31000, size: -29000 });
assert.match(h, /Location[\s\S]*class="bar pos"[\s\S]*\+\$172k/);
assert.match(h, /Size[\s\S]*class="bar neg"[\s\S]*−\$29k/);
console.log('ok');
// rough: HDB's annex compared no young resale flats of this type nearby, so the estimate is an extrapolation
import { rough, roughType } from '../web/value.js';
import { sizeOf } from '../web/project.js';
import { readFileSync } from 'node:fs';
const KK = JSON.parse(readFileSync('projects/kim-keat-crest/project.json'));
assert.ok(rough(KK, '2RF1') && roughType(KK, '2 ROOM'));
assert.ok(!rough(KK, '4RM') && !roughType(KK, '4 ROOM'));
assert.ok(!rough({ prices: KK.prices }, '2RF1'), 'no annex comparables at all: nothing to judge by');
// one floor area everywhere: HDB's own figure for the project, not the legend's generic size
assert.deepEqual(sizeOf(KK, '4RM'), [89, 958]);
assert.equal(sizeOf(KK, 'RENT')[0], KK.categories.RENT.size[0]);
console.log('ok: rough estimates, floor areas');
