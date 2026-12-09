// Platform Status card (administrators): database, AI engine, explanation source (Groq or built-in), e-mail, and record counts,
// from GET /api/system/status (backend: services/system_service.py). Checking the AI engine loads the model files, which proves they work.

// The API functions, the data-loading hook, the badge, and the loading and error boxes.
import { api } from '../../api/endpoints';
// The hook that loads the platform status.
import { useAsync } from '../../hooks/useAsync';
// The status badge shown for each part.
import StatusBadge from '../../components/StatusBadge';
// The error and loading boxes.
import { ErrorBlock, LoadingBlock } from '../../components/AsyncState';

/** Platform status for administrators only. */
export default function SystemStatusCard() {
  // The platform status, loaded once.
  const status = useAsync(api.systemStatus);
  // While loading for the first time, show a short message.
  if (status.loading && !status.data) return <LoadingBlock label="Checking the platform…" />;
  // A failure, or no data, shows the error with a retry button.
  if (status.error || !status.data) return <ErrorBlock message={status.error ?? 'The platform status is unavailable.'} onRetry={status.reload} />;
  // The loaded status, under a short name.
  const s = status.data;
  // The four status rows: label, readable value, whether it is healthy, and a note.
  const rows: [string, string, boolean, string][] = [
    // The database row.
    ['Database', s.database === 'ok' ? 'Connected' : 'Unavailable', s.database === 'ok', 'SQLite'],
    // The AI engine row, showing the model version as its note.
    ['AI engine', s.aiEngine === 'ready' ? 'Models loaded' : 'Unavailable', s.aiEngine === 'ready', s.modelVersion],
    // The explanation row: Groq when configured, otherwise the built-in templates; always counted as healthy.
    ['Explanations', s.narrator === 'groq' ? 'Groq language model' : 'Built-in templates', true,
      // The text that describes the language-model setting.
      s.narrator === 'groq' ? 'Groq rewrites the built-in wording when an engine is first opened' : 'Set GROQ_API_KEY to add language-model wording'],
    // The e-mail row: SMTP when configured; in-app alerts always work.
    ['E-mail alerts', s.email === 'smtp' ? 'SMTP configured' : 'In-app only', true, 'In-app alerts always work'],
  ];
  // The card: a heading with a refresh button, the status rows, and the record counts.
  return (
    // The bordered card.
    <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
      {/* The heading row with the refresh button. */}
      <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
        {/* The card heading. */}
        <p className="text-xs font-semibold text-slate-700 uppercase tracking-wide">Platform Status</p>
        {/* Load the status again. */}
        <button onClick={status.reload} className="text-xs text-blue-600 hover:text-blue-700">Refresh</button>
      {/* End of the heading block. */}
      </div>
      {/* The status rows, two per row on wide screens. */}
      <div className="grid sm:grid-cols-2 divide-y sm:divide-y-0 divide-slate-100">
        {/* One row per status entry. */}
        {rows.map(([label, value, ok, note]) => (
          // One row: the name and note on the left, the badge on the right.
          <div key={label} className="px-4 py-3 flex items-start justify-between gap-3 border-b border-slate-100">
            {/* The first status row. */}
            <div>
              {/* The name of the component. */}
              <p className="text-xs font-medium text-slate-700">{label}</p>
              {/* The note under it. */}
              <p className="text-[11px] text-slate-400 mt-0.5">{note}</p>
            {/* End of the first status row. */}
            </div>
            {/* The coloured badge: green when healthy, red otherwise. */}
            <StatusBadge label={value} tone={ok ? 'success' : 'danger'} />
          {/* End of the status list. */}
          </div>
        ))}
      {/* End of the card body. */}
      </div>
      {/* The record counts along the bottom. */}
      <dl className="grid grid-cols-5 gap-2 px-4 py-3 bg-slate-50 text-center">
        {/* The five counts: users, engines, observations, batches and assessments. */}
        {([['Users', s.counts.users], ['Engines', s.counts.engines], ['Observations', s.counts.observations],
          // The count figures: batches and assessments, shown as labelled rows.
          ['Batches', s.counts.batches], ['Assessments', s.counts.assessments]] as const).map(([label, value]) => (
          // One count, with its caption under it.
          <div key={label}>
            {/* The number, with thousands separators. */}
            <dd className="font-mono text-sm font-semibold text-slate-800">{value.toLocaleString('en-GB')}</dd>
            {/* The caption. */}
            <dt className="text-[10px] text-slate-500">{label}</dt>
          {/* End of one count row. */}
          </div>
        ))}
      {/* End of the count list. */}
      </dl>
    {/* End of the status card. */}
    </div>
  );
}
