import assert from 'node:assert/strict';
import { selectCollection } from '../catalog/load.js';
import type { Catalog } from '../catalog/types.js';

export const smoke = 'verified-measurements-smoke';
export const full = 'verified-measurements';

export const registeredSmoke = 'registered-measurements-smoke';
export const registeredFull = 'registered-measurements';

const budgets = {
  [smoke]: { expected: 8, paths: 105, members: 2 * 1024 ** 2, downloads: 0 },
  [full]: { expected: 29, paths: 105, members: 768 * 1024 ** 2, downloads: 512 * 1024 ** 2 },
  [registeredSmoke]: { expected: 3, paths: 12, members: 32768, downloads: 0 },
  // Count shared ZIP transport once per member for a conservative upper bound.
  [registeredFull]: {
    expected: 16,
    paths: 33,
    members: 1640 * 1024 ** 2,
    downloads: 1440 * 1024 ** 2,
  },
};

// A collection change needs a review of its network, privacy and storage budgets.
export function measurementCases(catalog: Catalog, name: keyof typeof budgets) {
  const definition = catalog.collections.find((item) => item.id === name);
  const budget = budgets[name];
  const { expected } = budget;
  assert(definition && !definition.selectors.length && !definition.exclusions.length);
  assert.equal(definition.networkPolicy, budget.downloads ? 'optional' : 'offline');
  const cases = selectCollection(catalog, name);
  assert.equal(definition.caseIds.length, expected);
  assert.equal(cases.length, expected);
  let paths = 0;
  let members = 0;
  let downloads = 0;
  for (const item of cases) {
    const { privacy, rights } = item;
    assert(privacy.reviewStatus === 'not-required' || privacy.reviewStatus === 'passed');
    assert(!privacy.containsHumanData && privacy.phi === 'none');
    assert.notEqual(rights.redistribution, 'forbidden');
    for (const asset of item.assets) {
      paths++;
      members += asset.bytes;
      if (asset.storage !== 'external') {
        assert.equal(rights.redistribution, 'allowed');
        continue;
      }
      assert(budget.downloads, 'Smoke cases must be self-contained');
      assert(asset.resolvedUrl?.startsWith('https://') && !asset.mirrors?.length);
      downloads += asset.archive?.bytes ?? asset.bytes;
    }
  }
  assert(paths <= budget.paths && members <= budget.members);
  assert(downloads <= budget.downloads);
  return cases;
}

export function regressionCount(log: string, registered = false): number {
  const count = Number(/Ran (\d+) tests/u.exec(log)?.[1]);
  const minimum = registered ? 60 : 49;
  assert(
    Number.isSafeInteger(count) && count >= minimum && !log.includes('skipped='),
    `Expected at least ${minimum} Python regression tests without skips`,
  );
  return count;
}

// Without PUREJSIMAGE_EVAL_CORPUS only the first staging test runs.
export function evaluationCount(report: unknown, registered = false): number {
  const minimum = registered ? 4 : 3;
  assert(
    report &&
      typeof report === 'object' &&
      'success' in report &&
      report.success === true &&
      'numTotalTests' in report &&
      typeof report.numTotalTests === 'number' &&
      Number.isSafeInteger(report.numTotalTests) &&
      report.numTotalTests >= minimum &&
      'numPassedTests' in report &&
      report.numPassedTests === report.numTotalTests,
    `Expected at least ${minimum} companion evaluation tests and no failures or skips`,
  );
  return report.numPassedTests;
}
