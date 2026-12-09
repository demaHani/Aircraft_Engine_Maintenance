// The administrator's alert log: recent alerts with how many were delivered in-app and by e-mail (delivered, failed, skipped).
// Expanding an alert loads who received it (GET /api/alerts/<id>/deliveries).

// The React state hook, and the expand and collapse arrows.
import { useState } from 'react';
// The icons that open and close a row.
import { ChevronDown, ChevronRight } from 'lucide-react';
// The API functions, the data-loading hook, the date formatter, and the types.
import { api } from '../../api/endpoints';
// The hook that loads the alert log.
import { useAsync } from '../../hooks/useAsync';
// The date formatter.
import { formatTimestamp } from '../../lib/format';
// The alert and delivery types.
import type { AlertLogEntry, Delivery } from '../../types';
// The shared display pieces.
import RiskBadge from '../../components/RiskBadge';
// The status badge.
import StatusBadge from '../../components/StatusBadge';
// The error and loading boxes.
import { ErrorBlock, InlineError, LoadingBlock } from '../../components/AsyncState';

// The colour of each delivery result.
const DELIVERY_TONES = { delivered: 'success', failed: 'danger', skipped: 'neutral' } as const;

// The table of who received one alert. It loads its own data when it is shown.
function DeliveryList({ alertId }: { alertId: string }) {
  // Load the deliveries of this alert; reload when the alert changes.
  const deliveries = useAsync(() => api.deliveries(alertId), [alertId]);
  // While loading for the first time, show a short message.
  if (deliveries.loading && !deliveries.data) return <p className="text-xs text-slate-400 py-2">Loading deliveries…</p>;
  // A failure is shown in a small red box.
  if (deliveries.error) return <InlineError message={deliveries.error} />;
  // The table: one row per recipient and channel.
  return (
    // The table that lists each recipient's delivery result.
    <table className="w-full text-xs my-2">
      {/* The rows, separated by thin lines. */}
      <tbody className="divide-y divide-slate-100">
        {/* One row for each delivery of the expanded alert. */}
        {(deliveries.data ?? []).map((d: Delivery, i) => (
          // One delivery per row.
          <tr key={i}>
            {/* The recipient's name and role. */}
            <td className="py-1.5 pr-3 text-slate-700">{d.recipient} <span className="text-slate-400">({d.role})</span></td>
            {/* The channel: in-app or e-mail. */}
            <td className="py-1.5 pr-3 text-slate-500">{d.channel === 'in_app' ? 'In-app' : 'E-mail'}</td>
            {/* The result as a coloured badge. */}
            <td className="py-1.5 pr-3"><StatusBadge label={d.status} tone={DELIVERY_TONES[d.status]} /></td>
            {/* The reason, when there is one. */}
            <td className="py-1.5 pr-3 text-slate-500">{d.detail ?? ''}</td>
            {/* When the delivery was recorded. */}
            <td className="py-1.5 font-mono text-slate-400">{formatTimestamp(d.deliveredAt)}</td>
          {/* End of the delivery row. */}
          </tr>
        ))}
      {/* End of the table body. */}
      </tbody>
    {/* End of the table. */}
    </table>
  );
}

// A one-line summary of the deliveries of an alert, for example "2 in-app · e-mail: 1 delivered, 0 failed, 0 skipped".
function deliverySummary(d: AlertLogEntry['deliveries']): string {
  // The total number of e-mail attempts of any result.
  const email = d.emailDelivered + d.emailFailed + d.emailSkipped;
  // The in-app count always comes first.
  const parts = [`${d.inApp} in-app`];
  // The e-mail breakdown is added only when there were e-mail attempts.
  if (email) parts.push(`e-mail: ${d.emailDelivered} delivered, ${d.emailFailed} failed, ${d.emailSkipped} skipped`);
  // Join the parts with a middle dot.
  return parts.join(' · ');
}

/** Recent alerts and how each one was delivered to each recipient. */
export default function AlertLog() {
  // The recent alerts, loaded once.
  const log = useAsync(api.alertLog);
  // The id of the alert that is expanded, or null.
  const [open, setOpen] = useState<string | null>(null);
  // While loading for the first time, show a short message.
  if (log.loading && !log.data) return <LoadingBlock label="Loading recent alerts…" />;
  // A failure without data shows the error with a retry button.
  if (log.error && !log.data) return <ErrorBlock message={log.error} onRetry={log.reload} />;
  // The alerts to show; an empty list when there are none.
  const alerts = log.data ?? [];

  // The box: a heading with a refresh button, then the list of alerts.
  return (
    // The bordered box, limited in width.
    <div className="bg-white border border-slate-200 rounded-lg overflow-hidden max-w-5xl">
      {/* The heading row with the explanation and the refresh button. */}
      <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
        {/* The header block of the alerts section. */}
        <div>
          {/* The section heading. */}
          <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Recent Alerts and Delivery Status</p>
          {/* The explanation of the delivery statuses. */}
          <p className="text-[11px] text-slate-400 mt-0.5">Per recipient: delivered, failed (with the reason) or skipped (no e-mail address).</p>
        {/* End of the header block. */}
        </div>
        {/* Reload the alerts. */}
        <button onClick={log.reload} className="text-xs text-blue-600 hover:text-blue-700">Refresh</button>
      {/* End of the section header. */}
      </div>
      {/* The empty message, or the list. */}
      {alerts.length === 0 ? <p className="px-4 py-6 text-xs text-slate-500">No alerts have been raised yet.</p> : (
        // The list of alerts, one item each.
        <ul className="divide-y divide-slate-100">
          {/* One button per alert, which expands it. */}
          {alerts.map(a => (
            // One alert; clicking the summary expands or collapses its deliveries.
            <li key={a.id} className="px-4 py-2.5">
              {/* The clickable summary of the alert. */}
              <button onClick={() => setOpen(open === a.id ? null : a.id)} className="w-full flex items-start gap-3 text-left">
                {/* The arrow points down when open, right when closed. */}
                {open === a.id ? <ChevronDown size={14} className="mt-0.5 text-slate-400" /> : <ChevronRight size={14} className="mt-0.5 text-slate-400" />}
                {/* The severity badge. */}
                <RiskBadge risk={a.severity} size="sm" />
                {/* The message, engine and batch ids, and the summary line. */}
                <span className="flex-1 min-w-0">
                  {/* The alert message line. */}
                  <span className="text-xs text-slate-700 line-clamp-2">
                    {/* The engine id, when there is one. */}
                    {a.engineId && <span className="font-mono font-semibold mr-1.5">{a.engineId}</span>}
                    {/* The batch id, when there is one. */}
                    {a.batchId && <span className="font-mono font-semibold mr-1.5">{a.batchId}</span>}
                    {/* The alert message. */}
                    {a.message}
                  {/* The closing tag of the alert message. */}
                  </span>
                  {/* When it was raised, whether it is acknowledged, and the delivery counts. */}
                  <span className="block text-[11px] text-slate-400 mt-0.5">
                    {/* The timestamp, the acknowledgement and the delivery summary. */}
                    {formatTimestamp(a.createdAt)} · {a.status === 'acknowledged' ? `acknowledged by ${a.acknowledgedBy}` : 'open'} · {deliverySummary(a.deliveries)}
                  {/* End of the summary line. */}
                  </span>
                {/* End of the message block. */}
                </span>
              {/* End of the alert button. */}
              </button>
              {/* The delivery table, shown only for the expanded alert. */}
              {open === a.id && <div className="pl-7"><DeliveryList alertId={a.id} /></div>}
            {/* End of the alert row. */}
            </li>
          ))}
        {/* End of the alert list. */}
        </ul>
      )}
    {/* End of the alert log card. */}
    </div>
  );
}
