// Unit tests for lib/engines.ts: the search, the risk filter, the counts per risk level and the table order that the
// fleet pages share. Run with npm test from the frontend folder.

// The test framework functions: grouping, one test, and the checks.
import { describe, expect, it } from 'vitest';
// The functions under test.
import { countByRisk, filterEngines, findMatch, normalizeSearch, searchEngines, sortEngines } from './engines';
// The sample engine builder.
import { fleetEngine } from '../test/fixtures';
// The engine type, for the helper below.
import type { Engine } from '../types';

// The ids of a list of engines, in order, so a test can compare a whole order in one line.
const ids = (engines: Engine[]) => engines.map(engine => engine.id);

// A small sample fleet: one engine per risk level, and one never assessed.
const fleet = [
  // A Critical engine with very few cycles left.
  fleetEngine('FD001_1', 'Critical', { healthScore: 3, rul: 4 }),
  // A Low-risk engine.
  fleetEngine('FD001_10', 'Low', { healthScore: 95, rul: 120 }),
  // A High-risk engine.
  fleetEngine('FD002_103', 'High', { healthScore: 40, rul: 30 }),
  // A second Critical engine, with more cycles left than the first.
  fleetEngine('FD004_58', 'Critical', { healthScore: 10, rul: 9 }),
  // An engine that has not been assessed yet.
  fleetEngine('FD003_5'),
];

// The group of tests for the engine-list rules.
describe('engine list rules', () => {
  // The search text is read the way engine ids are written.
  it('reads the search text in engine-id form and finds where it matches', () => {
    // Spaces around the text are ignored, the case does not matter, and a space stands for the id's underscore.
    expect(normalizeSearch('  FD002 103 ')).toBe('fd002_103');
    // A hyphen also stands for the underscore.
    expect(normalizeSearch('fd002-103')).toBe('fd002_103');
    // The match range, used for highlighting: "d002_1" covers positions 1 to 7 of FD002_103.
    expect(findMatch('FD002_103', 'd002 1')).toEqual([1, 7]);
    // Nothing typed: nothing to highlight.
    expect(findMatch('FD002_103', '')).toBeNull();
    // Text that does not appear: nothing to highlight.
    expect(findMatch('FD002_103', 'FD003')).toBeNull();
  });

  // The search and the risk filter apply together.
  it('keeps the engines that pass both the search text and the risk level', () => {
    // No filter keeps every engine, including the one not assessed.
    expect(ids(filterEngines(fleet, { search: '', risk: 'All' }))).toEqual(ids(fleet));
    // A risk level keeps only the assessed engines at that level.
    expect(ids(filterEngines(fleet, { search: '', risk: 'Critical' }))).toEqual(['FD001_1', 'FD004_58']);
    // A dataset name finds that dataset's engines, because every id starts with its dataset.
    expect(ids(filterEngines(fleet, { search: 'fd001', risk: 'All' }))).toEqual(['FD001_1', 'FD001_10']);
    // Both together: FD001 engines at Low risk.
    expect(ids(filterEngines(fleet, { search: 'FD001', risk: 'Low' }))).toEqual(['FD001_10']);
  });

  // Suggestions put the most likely engine first.
  it('ranks search matches: the exact id, the exact unit number, the start of the id, then anywhere', () => {
    // A fleet where "58" appears in several ways.
    const engines = [fleetEngine('FD001_580'), fleetEngine('FD004_58'), fleetEngine('FD001_158'), fleetEngine('FD001_58'), fleetEngine('FD002_5')];
    // Typing 58 puts unit 58 of every dataset first (in id order), then the other ids that contain 58.
    expect(ids(searchEngines(engines, '58'))).toEqual(['FD001_58', 'FD004_58', 'FD001_158', 'FD001_580']);
    // Typing an exact id puts that engine first, then the ids that start with it.
    expect(ids(searchEngines(engines, 'fd001 58'))).toEqual(['FD001_58', 'FD001_580']);
    // Nothing typed: no suggestions.
    expect(searchEngines(engines, '  ')).toEqual([]);
  });

  // The filter buttons show these counts.
  it('counts every engine under All and the assessed engines under their risk level', () => {
    // Five engines in all; two Critical, one High, none Medium, one Low; the unassessed one only counts under All.
    expect(countByRisk(fleet)).toEqual({ All: 5, Critical: 2, High: 1, Medium: 0, Low: 1 });
  });

  // The table order.
  it('sorts by a column, breaks ties by urgency, reverses for descending order, and keeps unassessed engines last', () => {
    // By risk: Critical first, the one with fewer cycles left first; the unassessed engine last.
    expect(ids(sortEngines(fleet, 'risk', true))).toEqual(['FD001_1', 'FD004_58', 'FD002_103', 'FD001_10', 'FD003_5']);
    // Descending reverses the assessed engines (Low first); the unassessed engine stays last, like a blank spreadsheet cell.
    expect(ids(sortEngines(fleet, 'risk', false))).toEqual(['FD001_10', 'FD002_103', 'FD004_58', 'FD001_1', 'FD003_5']);
    // By Health Score: the least healthy first, the unassessed engine last.
    expect(ids(sortEngines(fleet, 'health', true))).toEqual(['FD001_1', 'FD004_58', 'FD002_103', 'FD001_10', 'FD003_5']);
    // By id: numbers inside the id count as numbers (FD001_1 before FD001_10).
    expect(ids(sortEngines(fleet, 'id', true))).toEqual(['FD001_1', 'FD001_10', 'FD002_103', 'FD003_5', 'FD004_58']);
    // The given list keeps its own order: every sort works on a copy.
    expect(ids(fleet)).toEqual(['FD001_1', 'FD001_10', 'FD002_103', 'FD004_58', 'FD003_5']);
  });
});
