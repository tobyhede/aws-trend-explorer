import assert from 'node:assert/strict';
import { test } from 'node:test';
import { choices, prepare, select, summarize } from './site/counting.js';
import { RELEASE } from './site/release.js';

const records = prepare(['aws-transform', 'aws-transform ', 'aws-transform ; aws-transform-vmware']
  .map((service, index) => ({
    announcement_date: '2025-05-15',
    title: `Test announcement ${index + 1}`,
    service,
    product_change_level: '3',
  })));

test('AWS Transform appears as one service choice and one matched category', () => {
  const summary = summarize(records, {}, RELEASE);
  assert.deepEqual(
    { choices: choices(records).service, breakdown: summary.breakdown.service },
    {
      choices: ['aws-transform', 'aws-transform-vmware'],
      breakdown: { 'aws-transform': { 2025: { 3: 3 } }, 'aws-transform-vmware': { 2025: { 3: 1 } } },
    },
  );
});

test('the AWS Transform filter includes rows with trailing service whitespace', () => {
  const filter = { service: 'aws-transform' };
  assert.deepEqual(
    { total: summarize(records, filter, RELEASE).total, rows: select(records, filter, RELEASE).length },
    { total: 3, rows: 3 },
  );
});
