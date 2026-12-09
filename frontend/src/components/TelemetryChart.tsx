// The sensor chart on the engine page. The user picks a sensor and a window (last 10, 20 or 40 cycles, or the full history);
// the chart loads GET /api/engines/<id>/telemetry/<sensor>?limit=N and draws the value per cycle with Recharts.
// The tooltip names the batch that delivered each reading. useMemo recomputes the header statistics only when the data changes.
// The values are the raw readings as uploaded. An FD002 or FD004 engine flies in six flight conditions, so its readings
// jump between six levels from one cycle to the next (T2 is 518.67 °R at sea level and 445 °R at 42,000 ft): such a jump
// is a change of flight condition, not a fault. A 5-cycle change would then compare different conditions, so the chart
// shows it only for one-condition engines (FD001, FD003) and explains the jumps for the others. The AI does not have
// this problem: it compares each reading only with readings from the same flight condition.

// The React tools: unique ids that link the labels to the selectors, state for the choices, and a memo that remembers
// a computed value until its inputs change.
import { useId, useState, useMemo } from 'react';
// The chart pieces from the Recharts library.
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
// The API functions, the data-loading hook, the statistics helper, and the types.
import { api } from '../api/endpoints';
// The hook that loads data and tracks loading and errors.
import { useAsync } from '../hooks/useAsync';
// The helper that computes the trend statistics of a sensor.
import { computeSensorStats, countLabel } from '../lib/format';
// The types of the sensor description and the telemetry points.
import type { MeasurementInfo, TelemetryPoint } from '../types';
// The loading and error boxes.
import { ErrorBlock, LoadingBlock } from './AsyncState';

/** Where a reading came from: the batch that delivered it (its receipt time is not the measurement time). */
function source(point: TelemetryPoint): string {
  // A reading with a batch id names the batch; older readings predate batch tracking.
  return point.batchId ? `Received in Batch ${point.batchId}` : 'Recorded before batch tracking';
}

// The inputs: the engine, the list of sensors offered in the selector, and how many flight conditions the engine flies in.
interface Props {
  engineId: string; // which engine to chart
  sensors: MeasurementInfo[]; // the sensors the user can choose from
  operatingConditions: number; // flight conditions of the engine's dataset: 1 (FD001, FD003) or 6 (FD002, FD004)
}

// Each option is the number of most recent cycles to request; "Full history" asks the server for every recorded cycle.
const TIME_WINDOWS = [
  // The newest 10 cycles.
  { label: 'Last 10 cycles', limit: 10 },
  // The newest 20 cycles.
  { label: 'Last 20 cycles', limit: 20 },
  // The newest 40 cycles.
  { label: 'Last 40 cycles', limit: 40 },
  // Every recorded cycle (no limit).
  { label: 'Full history', limit: null },
// The list of time windows the chart offers; it cannot be changed at run time.
] as const;

// The props the tooltip receives from Recharts, plus the unit of the sensor.
interface TooltipProps {
  active?: boolean; // true while the mouse is over the chart
  payload?: Array<{ value: number; payload: TelemetryPoint }>; // the points under the mouse
  label?: string | number; // the x-axis value (the cycle)
  unit: string; // the sensor's unit, shown after the value
}

// Recharts supplies the active point, while this tooltip adds the sensor's unit and the batch that supplied the reading.
function CustomTooltip({ active, payload, label, unit }: TooltipProps) {
  // Show nothing unless a point is under the mouse.
  if (!active || !payload?.length) return null;
  // The tooltip box: the cycle, the value with its unit, and the batch.
  return (
    // The white box with a border and shadow.
    <div className="bg-white border border-slate-200 rounded shadow-lg px-3 py-2 text-xs">
      {/* The cycle number. */}
      <p className="text-slate-500 mb-1">Cycle {label}</p>
      {/* The value and its unit. */}
      <p className="font-mono font-semibold text-slate-800">{payload[0].value} {unit}</p>
      {/* The batch that supplied this reading. */}
      <p className="text-[10px] text-slate-400 mt-1">{source(payload[0].payload)}</p>
    {/* End of the chart header. */}
    </div>
  );
}

// The chart component: the selectors, the header figures, and the line chart.
export default function TelemetryChart({ engineId, sensors, operatingConditions }: Props) {
  // The selected sensor key; starts with sensor 3, or the first sensor when that is not present.
  const [sensorKey, setSensorKey] = useState(sensors.find(s => s.key === 'sensor_3')?.key ?? sensors[0].key);
  // The index of the selected time window; 2 is "Last 40 cycles".
  const [windowIdx, setWindowIdx] = useState(2);
  // The start of the ids that link each label to its selector.
  const fieldId = useId();

  // The sensor object for the selected key, falling back to the first sensor.
  const sensor = sensors.find(s => s.key === sensorKey) ?? sensors[0];
  // The selected time window's settings.
  const range = TIME_WINDOWS[windowIdx];
  // Load the readings again whenever the engine, the sensor or the window changes.
  const readings = useAsync(() => api.telemetry(engineId, sensor.key, range.limit), [engineId, sensor.key, range.limit]);

  // The loaded points, or an empty list while loading.
  const chartData = readings.data ?? [];
  // The sensor's unit of measurement.
  const unit = sensor.unit;
  // These summary values use the same visible samples as the chart, so the trend agrees with the selected window.
  // The latest value and its percentage change, recalculated only when the chart data changes.
  const { current, changePct } = useMemo(() => computeSensorStats(chartData.map(p => p.value), 5), [chartData]);

  // The word for the trend: rising above 0.2 %, falling below minus 0.2 %, otherwise stable.
  const trendLabel = changePct > 0.2 ? 'Increasing' : changePct < -0.2 ? 'Decreasing' : 'Stable';
  // The colour of the trend text (fixed grey).
  const trendColor = 'text-slate-500';
  // Consecutive readings are comparable only when the engine always flies in one flight condition. With six conditions,
  // neighbouring cycles come from different altitudes, Mach numbers and throttle settings, so a raw 5-cycle change
  // would compare different conditions and is not shown (the AI Analysis tab gives trends within one condition).
  const comparable = operatingConditions === 1;

  // All the plotted values, used to set the vertical axis range.
  const yValues = chartData.map(d => d.value);
  // The smallest value, or 0 when there is no data.
  const yMin = yValues.length ? Math.min(...yValues) : 0;
  // The largest value, or 1 when there is no data.
  const yMax = yValues.length ? Math.max(...yValues) : 1;
  // A margin above and below the data, 20 % of the range (5 when the range is zero).
  const yPad = (yMax - yMin) * 0.2 || 5;

  // The layout: the selectors and figures on top, the chart box below.
  return (
    // The outer column with spacing between its two parts.
    <div className="space-y-4">
      {/* The top row: the two selectors on the left, the current value and the trend on the right. */}
      <div className="flex flex-wrap items-end gap-4">
        {/* The sensor selector. */}
        <div className="space-y-1">
          {/* The label above the selector. */}
          <label htmlFor={`${fieldId}-sensor`} className="text-xs font-medium text-slate-500 uppercase tracking-wide">Sensor Metric</label>
          {/* The drop-down of sensors; choosing one changes the chart. */}
          <select
            // Linked to its label.
            id={`${fieldId}-sensor`}
            // The sensor selector shows the chosen sensor's key.
            value={sensorKey}
            // Update the chosen sensor when the selector changes.
            onChange={e => setSensorKey(e.target.value)}
            // The selector's layout and focus style.
            className="border border-slate-200 rounded bg-white text-sm px-3 py-1.5 text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          // End of the sensor selector's attributes.
          >
            {/* One option per sensor, showing its name and symbol. */}
            {sensors.map(s => (
              // One option for each sensor, showing its name and symbol.
              <option key={s.key} value={s.key}>{s.name} ({s.symbol})</option>
            ))}
          {/* End of the sensor selector. */}
          </select>
        {/* End of the sensor selector box. */}
        </div>
        {/* The time window selector. */}
        <div className="space-y-1">
          {/* The label above the selector. */}
          <label htmlFor={`${fieldId}-window`} className="text-xs font-medium text-slate-500 uppercase tracking-wide">Time Window</label>
          {/* The drop-down of windows; the value is the index into TIME_WINDOWS. */}
          <select
            // Linked to its label.
            id={`${fieldId}-window`}
            // The window selector shows the chosen window's position.
            value={windowIdx}
            // Update the chosen window when the selector changes.
            onChange={e => setWindowIdx(Number(e.target.value))}
            // The window selector's layout and focus style.
            className="border border-slate-200 rounded bg-white text-sm px-3 py-1.5 text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          // End of the window selector's attributes.
          >
            {/* One option per window. */}
            {TIME_WINDOWS.map((w, i) => (
              // One option for each time window.
              <option key={i} value={i}>{w.label}</option>
            ))}
          {/* End of the window selector. */}
          </select>
        {/* End of the window selector box. */}
        </div>
        {/* The figures on the right: the current value and the 5-cycle trend. */}
        <div className="flex items-center gap-6 ml-auto">
          {/* The latest value, with the unit. */}
          <div>
            {/* The caption. */}
            <p className="text-xs text-slate-500">Current Value</p>
            {/* The number, with at most three decimal places, and the unit. */}
            <p className="font-mono font-semibold text-slate-800">{current.toLocaleString(undefined, { maximumFractionDigits: 3 })} <span className="text-slate-400 text-xs font-normal">{unit}</span></p>
          {/* End of the current value box. */}
          </div>
          {/* The percentage change over the last five cycles, with its word, when the readings are comparable. */}
          <div>
            {/* The caption. */}
            <p className="text-xs text-slate-500">5-Cycle Trend</p>
            {comparable ? (
              // The signed percentage and the word.
              <p className={`font-mono font-semibold text-sm ${trendColor}`}>
                {/* The percentage change, with a plus sign when it rises. */}
                {changePct >= 0 ? '+' : ''}{changePct.toFixed(1)}%
                {/* The trend label, in small grey text. */}
                <span className="text-xs ml-1 font-sans font-normal text-slate-500">{trendLabel}</span>
              {/* End of the change line. */}
              </p>
            ) : (
              // Several flight conditions: say why no percentage is shown.
              <p className="text-xs text-slate-500" title="Neighbouring cycles were flown in different flight conditions, so their readings cannot be compared directly.">
                Not comparable
              </p>
            )}
          {/* End of the change box. */}
          </div>
        {/* End of the statistics area. */}
        </div>
      {/* End of the chart header box. */}
      </div>

      {/* The chart box. */}
      <div className="border border-slate-200 rounded bg-white p-4">
        {/* The chart title: the window, the sensor name and its unit. */}
        <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">
          {/* The chart title with the sensor's name and unit. */}
          Sensor Telemetry — {range.label}
          {/* The sensor name and unit, in lighter text. */}
          <span className="ml-2 font-normal text-slate-400">· {sensor.name}{unit ? ` · ${unit}` : ''}</span>
        {/* End of the chart title. */}
        </p>
        {/* The newest reading and the batch it came from, shown only when there is data. */}
        {chartData.length > 0 && (
          // The latest reading line.
          <p className="text-[11px] text-slate-400 mt-0.5">
            {/* The latest reading: cycle number and where it came from. */}
            Latest available reading: Cycle {chartData[chartData.length - 1].cycle} · {source(chartData[chartData.length - 1])}
          {/* End of the latest reading line. */}
          </p>
        )}
        {/* For an engine with several flight conditions: why the line jumps, and where to read real trends. */}
        {!comparable && (
          // The explanation, in small grey text under the title.
          <p className="text-[11px] text-slate-500 mt-1 max-w-3xl">
            This engine flies in {countLabel(operatingConditions, 'flight condition')}, so the readings jump between levels whenever
            the altitude, Mach number or throttle setting changes. Those jumps are not faults. The AI Analysis tab shows each
            sensor&apos;s trend measured within the same flight condition.
          </p>
        )}
        {/* A small gap before the chart. */}
        <div className="mb-3" />
        {/* Show loading, then an error, then the empty message, then the chart. */}
        {readings.loading && !readings.data ? <LoadingBlock label="Loading telemetry…" /> : readings.error ? (
          // The error box with a retry button.
          <ErrorBlock message={readings.error} onRetry={readings.reload} />
        // When there is no data, a message is shown instead of the chart.
        ) : chartData.length === 0 ? (
          // No readings: a short message.
          <p className="py-10 text-center text-sm text-slate-500">No sensor readings are recorded for this engine.</p>
        // Otherwise the chart is drawn.
        ) : (
        // The chart area, 220 pixels high.
        <div style={{ height: 220 }}>
          {/* The responsive wrapper makes the chart fill its width. */}
          <ResponsiveContainer width="100%" height="100%">
            {/* The line chart with its margins. */}
            <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 4, left: 8 }}>
              {/* The faint background grid. */}
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              {/* The horizontal axis: the flight cycle. */}
              <XAxis
                // The horizontal axis reads the flight cycle.
                dataKey="cycle"
                // The axis tick labels: small grey monospace text.
                tick={{ fontSize: 11, fill: '#94a3b8', fontFamily: 'JetBrains Mono, monospace' }}
                // The axis line colour.
                axisLine={{ stroke: '#e2e8f0' }}
                // No tick marks on the horizontal axis.
                tickLine={false}
                // The axis title: Flight Cycle.
                label={{ value: 'Flight Cycle', position: 'insideBottom', offset: -2, fontSize: 10, fill: '#94a3b8' }}
              // End of the horizontal axis.
              />
              {/* The vertical axis: the sensor value, with a margin above and below. */}
              <YAxis
                // The vertical axis range, with padding above and below.
                domain={[yMin - yPad, yMax + yPad]}
                // The vertical axis tick labels: small grey monospace text.
                tick={{ fontSize: 11, fill: '#94a3b8', fontFamily: 'JetBrains Mono, monospace' }}
                // No vertical axis line.
                axisLine={false}
                // No tick marks on the vertical axis.
                tickLine={false}
                // The width reserved for the vertical axis labels.
                width={52}
              // End of the vertical axis.
              />
              {/* The hover box, given the unit. */}
              <Tooltip content={<CustomTooltip unit={unit} />} />
              {/* The line itself: a thin blue curve with no point markers, a larger marker when hovered. */}
              <Line
                // A smooth line through the points.
                type="monotone"
                // The field of each point that is plotted.
                dataKey="value"
                // The line colour: dark blue.
                stroke="#1d4ed8"
                // The line thickness.
                strokeWidth={1.5}
                // No dots on the line.
                dot={false}
                // The highlighted dot under the mouse: radius 4 and no outline.
                activeDot={{ r: 4, fill: '#1d4ed8', strokeWidth: 0 }}
              // End of the line's attributes.
              />
            {/* End of the line chart. */}
            </LineChart>
          {/* End of the responsive container. */}
          </ResponsiveContainer>
        {/* End of the chart box. */}
        </div>
        )}
        {/* The footnote that says the data is measured, not generated. */}
        <p className="text-[10px] text-slate-400 mt-2">Measured telemetry data from the engine's recorded sensor history — not AI-generated.</p>
      {/* End of the chart area. */}
      </div>
    {/* End of the telemetry card. */}
    </div>
  );
}
