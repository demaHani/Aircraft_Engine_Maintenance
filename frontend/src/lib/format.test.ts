// Unit tests for lib/format.ts: counts with the right form of their noun, and file sizes.
// Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, and the checks.
import { describe, expect, it } from 'vitest';
// The functions under test.
import { countLabel, formatBytes, pluralize } from './format';

// The group of tests for the shared formatters.
describe('format helpers', () => {
  // Only exactly one takes the singular, and large counts get thousands separators.
  it('writes counts with the right form of the noun', () => {
    // One, zero, many with a separator, and an irregular plural.
    expect([countLabel(1, 'engine'), countLabel(0, 'engine'), countLabel(1200, 'valid row'), countLabel(2, 'analysis', 'analyses')])
      // The expected texts.
      .toEqual(['1 engine', '0 engines', '1,200 valid rows', '2 analyses']);
    // The noun alone, for a number that is styled separately (the remaining life in a table).
    expect([pluralize(1, 'cycle'), pluralize(42, 'cycle')]).toEqual(['cycle', 'cycles']);
  });

  // Small files are shown in whole kilobytes (at least 1), large ones in megabytes with one decimal.
  it('writes file sizes in readable units', () => {
    // A tiny file, a 2 KB file and a 3.5 MB file.
    expect([formatBytes(10), formatBytes(2048), formatBytes(3.5 * 1024 * 1024)]).toEqual(['1 KB', '2 KB', '3.5 MB']);
  });
});
