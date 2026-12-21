import { test } from 'node:test';
import { strict as assert } from 'node:assert';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';

test('plan validator checks slice anchors and duplicate task IDs', () => {
  const root = mkdtempSync(join(tmpdir(), 'plan-validator-'));
  try {
    mkdirSync(join(root, 'tasks'));
    writeFileSync(join(root, 'README.md'), '[Task](tasks/slice.md#t-abc-12-01)\n');
    writeFileSync(join(root, 'tasks/slice.md'), '# T-ABC-12-01\n');
    const run = () => spawnSync('python3', ['skills/tech-lead-planner/scripts/validate-plan.py', root], { encoding: 'utf8' });
    assert.equal(run().status, 0);
    writeFileSync(join(root, 'tasks/other.md'), '# T-ABC-12-01\n');
    assert.match(run().stdout, /DUPLICATE T-ABC-12-01/);
    writeFileSync(join(root, 'README.md'), '[Task](tasks/slice.md#missing)\n');
    assert.match(run().stdout, /ANCHOR/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
