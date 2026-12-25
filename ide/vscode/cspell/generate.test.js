//
// PartCAD, 2026
//
// Licensed under Apache License, Version 2.0.
//
// Unit tests for `dictionary()` in `generate.js`, run by name:
//   node --test cspell/generate.test.js
// They use fixture schema directories under the OS temp dir, never the live
// schemas and never the network.

'use strict';

const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

const { dictionary } = require('./generate.js');

function fixtureDir(files) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'partcad-cspell-fixture-'));
    for (const [name, content] of Object.entries(files)) {
        fs.writeFileSync(path.join(dir, name), JSON.stringify(content));
    }
    return dir;
}

test('dictionary() returns the words of a fixture schema directory, sorted and unique', async () => {
    const dir = fixtureDir({
        'assy.json': { properties: { connectPorts: { enum: ['cadquery'] } } },
        'partcad.json': { properties: { countPerSku: { const: 'openscad' } } },
    });
    try {
        const words = await dictionary(dir);
        for (const word of ['connect', 'ports', 'cadquery', 'count', 'per', 'sku', 'openscad', 'partcad']) {
            assert.ok(words.includes(word), `missing ${word}`);
        }
        assert.deepStrictEqual(words, [...words].sort());
        assert.strictEqual(new Set(words).size, words.length);
    } finally {
        fs.rmSync(dir, { recursive: true, force: true });
    }
});

test('dictionary() rejects, naming the file, when a schema is missing', async () => {
    const dir = fixtureDir({
        'partcad.json': { properties: { desc: {} } },
    });
    try {
        await assert.rejects(dictionary(dir), /assy\.json/);
    } finally {
        fs.rmSync(dir, { recursive: true, force: true });
    }
});
