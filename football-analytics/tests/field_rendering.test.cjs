const {test} = require('node:test');
const assert = require('node:assert/strict');
const field = require('../frontend/static/js/field-rendering.js');
const evidence = require('../frontend/static/js/analysis-context.js');

test('finite scalar values use hue, not varying alpha', () => {
  assert.equal(field.scalarColor(0)[3], 255);
  assert.equal(field.scalarColor(.2)[3], field.scalarColor(.9)[3]);
  assert.notDeepEqual(field.scalarColor(.2), field.scalarColor(.9));
  assert.notDeepEqual(field.scalarColor(-1), field.scalarColor(1));
});
test('null scalar data is transparent rather than neutral zero', () => {
  for (const v of [null, undefined, NaN, Infinity]) assert.equal(field.scalarColor(v)[3], 0);
});
test('positive and signed domains stay fixed across frames', () => {
  assert.deepEqual(field.scalarColor(0, 'home'), field.scalarColor(0));
  assert.deepEqual(field.scalarColor(11, 'home', 11), field.scalarColor(1, 'home'));
  assert.notDeepEqual(field.scalarColor(2, 'home', 11), field.scalarColor(8, 'home', 11));
});
test('fixed-level contours preserve a planar zero crossing', () => {
  const segments = field.contourSegments([[-1, 1], [-1, 1]], [0]);
  assert.equal(segments.length, 2);
  for (const segment of segments) {
    assert.equal(segment.start[0], .5); assert.equal(segment.end[0], .5);
  }
});
test('constant grids and missing cells do not create contours', () => {
  assert.equal(field.contourSegments([[0, 0], [0, 0]], [0]).length, 0);
  assert.equal(field.contourSegments([[-1, null], [-1, 1]], [0]).length, 0);
});
test('vector lengths keep increasing above former saturation point', () => {
  const lengths = [1, 8.5, 10, 20, 100].map(v => field.vectorGlyph(v, 0).length);
  lengths.slice(1).forEach((v, i) => assert.ok(v > lengths[i]));
  assert.equal(field.vectorGlyph(0, 0), null);
  assert.equal(field.vectorGlyph(null, 1), null);
});
test('vector direction and responsive reference scale are preserved', () => {
  const v = field.vectorGlyph(3, 4);
  assert.ok(Math.abs(v.dx / v.dy - .75) < 1e-12);
  assert.equal(field.vectorGlyph(3, 4, 480).length, v.length / 2);
});
test('scalar version is never promoted to a trajectory comparison', () => {
  const rows = Object.fromEntries(evidence.contextRows({interaction_field: {parameters: {model_version: 'v2'}}}));
  assert.match(rows['模型配置'], /v2/);
  assert.match(rows['比较口径'], /不适用/);
  assert.match(evidence.comparisonLabel(), /未声明/);
});
test('C requires explicit metadata and D has no invented definition', () => {
  assert.match(evidence.comparisonLabel({comparison_code: 'C'}), /对齐重拟合/);
  assert.match(evidence.comparisonLabel({comparison_code: 'D'}), /定义未提供/);
});
test('current manifest parameters and revision override aggregate metadata', () => {
  const rows = Object.fromEntries(evidence.contextRows({revision: 1, interaction_field: {parameters: {model_version: 'v1', grid_x: 60, grid_y: 40}}},
    {revision: 3, model_parameters: {scalar_field: {model_version: 'v2', grid_x: 30, grid_y: 20}}}));
  assert.equal(rows.revision, '3'); assert.match(rows['模型配置'], /30×20/);
});
test('unknown observation flags are not counted as observed', () => {
  const rows = Object.fromEntries(evidence.contextRows({}, {}, {timestamp: 1.234, players: [{}, {observed: true}, {observed: false}]}));
  assert.match(rows['数据质量'], /标记观测 1/); assert.match(rows['数据质量'], /状态未知 1/);
});
test('defensive anchor window does not inherit an unrelated analysis clip', () => {
  const rows = Object.fromEntries(evidence.contextRows({segment: {start_second: 0, end_second: 480}},
    {chunks: [{start_timestamp: 1093, end_timestamp: 1093.3}, {start_timestamp: 1100.8, end_timestamp: 1101}]},
    {timestamp: 1093}, 'defensive'));
  assert.match(rows['片段'], /1093.00–1101.00/);
});
test('three-point contract rejects missing endpoints or configuration', () => {
  assert.equal(evidence.validateComparison(null).available, false);
  const payload = {revision: 2, horizon_seconds: 1, coordinate_system: 'display_120x80',
    model_context: {model_config_id: 'test-only', comparison_code: 'C', comparison_definition: 'test', baseline_name: 'test baseline'},
    baseline_end: {x: 1, y: 2}, model_end: {x: 3, y: 4}, actual_end: {x: 4, y: 5}};
  assert.equal(evidence.validateComparison(payload).available, true);
  assert.equal(evidence.validateComparison({...payload, baseline_end: null}).available, false);
  assert.equal(evidence.validateComparison({...payload, model_context: {}}).available, false);
});
