// The website's rules must give the same answers as the installer's (spec 0010):
// both run every case in tests/fixtures/rules_cases.json, with the labels exported in catalog.json.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { check, switchOn, warnings } from "../../web/public/rules.js";

const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const { cases } = read("../fixtures/rules_cases.json");
const { rules: words } = read("../../web/public/catalog.json");

for (const c of cases) {
  test(c.name, () => {
    const on = new Set(c.on);
    assert.deepEqual(check(words, c.rule, c.facts, on), c.reasons);
    assert.deepEqual(warnings(words, c.rule, c.facts), c.warnings ?? []);
    assert.deepEqual(switchOn(c.rule, on), c.switch_on ?? []);
  });
}
