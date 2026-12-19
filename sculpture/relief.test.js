const { test } = require('node:test');
const assert = require('node:assert/strict');
const { relief } = require('./relief.js');

test('a sloped surface changes with pose and returns at the loop seam', () => {
  const rgb = new Uint8Array(480 * 480 * 3).fill(128);
  const depth = new Uint8Array(480 * 480).map((_, i) => (i % 480) / 2);
  const frame = (t, x) => relief(rgb, depth, 120, 0, t, x, 0, 0);
  const a = frame(0, 0);
  assert.equal(a.length, 120 * 150 * 4);
  assert.deepEqual(a, frame(0, 0));
  assert.deepEqual(a, frame(8, 0));
  assert.notEqual(Buffer.compare(a, frame(0, 1)), 0);
});
