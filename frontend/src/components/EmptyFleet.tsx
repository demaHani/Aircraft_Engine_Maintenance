// What the fleet pages show on a new installation (no engines yet): a role-specific explanation, the real database counts,
// and the next step (supervisors upload or download the CSV template; administrators check accounts).

// useState keeps the error message of the template download.
import { useState } from 'react';
// The icons used on the buttons and the header.
import { Database, Download, Upload } from 'lucide-react';
// The API functions (the template download) and the Role type.
import { api } from '../api/endpoints';
// The role type used to choose the text shown.
import type { Role } from '../types';
// The small red error box shown when the download fails.
import { InlineError } from './AsyncState';

// The inputs: the role, optional counts from the database, and optional button actions.
interface Props {
  role: Role; // who is looking at the page
  counts?: { engines: number; batches: number; assessments: number }; // database values, never hardcoded
  onImport?: () => void; // opens the import action, when the page offers it
  onViewBatches?: () => void; // opens the Data Batches page, when the page offers it
}

// The explanation shown to each role.
const EXPLANATION: Record<Role, string> = {
  // Supervisors are told to upload the first batch.
  supervisor: 'AeroGuard is ready to assess the fleet. Upload the first sensor-data batch exported from the airline\'s '
    // The first line of the explanation.
    + 'systems; every engine in it is validated, stored and assessed automatically.',
  // Engineers are told assessments will appear after a supervisor uploads.
  engineer: 'AeroGuard is ready to assess the fleet. Engine assessments will appear here as soon as a supervisor '
    // The second line of the explanation.
    + 'uploads the first sensor-data batch.',
  // Administrators are told where to upload and to check the accounts.
  admin: 'No sensor data has been imported yet. Supervisors upload sensor-data batches on the Data Batches page; make sure '
    // The last line of the explanation.
    + 'the supervisor and engineer accounts exist.',
};

/** First-deployment state: an honest, role-aware explanation instead of empty charts. */
export default function EmptyFleet({ role, counts, onImport, onViewBatches }: Props) {
  // The message of a failed template download, or null.
  const [error, setError] = useState<string | null>(null);
  // Download the blank CSV template; a failure is shown on the page.
  const downloadTemplate = async () => {
    // The download may fail, so it is inside a try block.
    try { await api.downloadTemplate(); } catch (err) { setError(err instanceof Error ? err.message : 'The template could not be downloaded.'); }
  };

  // The page: a centred card with an icon, a heading, the explanation, counts, and the action buttons.
  return (
    // The card, labelled for screen readers.
    <section className="max-w-2xl mx-auto my-8 bg-white border border-slate-200 rounded-lg p-8 text-center" aria-label="No fleet data yet">
      {/* The round database icon at the top. */}
      <div className="mx-auto w-12 h-12 rounded-full bg-blue-50 flex items-center justify-center">
        {/* The database icon itself. */}
        <Database size={22} className="text-blue-600" />
      {/* End of the explanation box. */}
      </div>
      {/* The heading that says no fleet data exists yet. */}
      <h2 className="text-base font-semibold text-slate-900 mt-4">Your fleet data is not available yet</h2>
      {/* The role-specific explanation. */}
      <p className="text-sm text-slate-600 mt-2 leading-relaxed">{EXPLANATION[role]}</p>

      {/* The database counts, shown only when they are given. */}
      {counts && (
        // A row of three figures.
        <dl className="grid grid-cols-3 gap-3 mt-6">
          {/* Each figure: its label and its value. */}
          {[['Registered engines', counts.engines], ['Imported batches', counts.batches], ['Completed assessments', counts.assessments]].map(([label, value]) => (
            // One figure box, keyed by its label.
            <div key={label} className="rounded-lg border border-slate-200 p-3">
              {/* The number. */}
              <dd className="font-mono text-2xl font-bold text-slate-900">{value}</dd>
              {/* Its caption. */}
              <dt className="text-[11px] text-slate-500 mt-1">{label}</dt>
            {/* End of the first item. */}
            </div>
          ))}
        {/* End of the details list. */}
        </dl>
      )}

      {/* The download error, shown only when there is one. */}
      {error && <div className="mt-4"><InlineError message={error} /></div>}
      {/* The row of action buttons. */}
      <div className="flex flex-wrap items-center justify-center gap-2 mt-6">
        {/* The import button, when the page offers one. */}
        {onImport && (
          // Calls the import action when clicked.
          <button onClick={onImport} className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white rounded" style={{ backgroundColor: '#1d4ed8' }}>
            {/* The upload icon and the button label. */}
            <Upload size={14} /> Import Engine Data
          {/* End of the first button. */}
          </button>
        )}
        {/* The template button, shown to supervisors only. */}
        {role === 'supervisor' && (
          // Downloads the blank CSV template.
          <button onClick={() => void downloadTemplate()} className="flex items-center gap-2 px-4 py-2 text-sm font-medium rounded border border-slate-200 text-slate-700 hover:bg-slate-50">
            {/* The download icon and the button label. */}
            <Download size={14} /> Download CSV Template
          {/* End of the second button. */}
          </button>
        )}
        {/* The button to the Data Batches page, when the page offers one. */}
        {onViewBatches && (
          // Opens the batches page when clicked.
          <button onClick={onViewBatches} className="px-4 py-2 text-sm font-medium rounded border border-slate-200 text-slate-700 hover:bg-slate-50">
            {/* The label of the batches button. */}
            View data batches
          {/* End of the batches button. */}
          </button>
        )}
      {/* End of the action area. */}
      </div>
      {/* A hint for supervisors about the demonstration file. */}
      {role === 'supervisor' && (
        // The hint paragraph.
        <p className="text-[11px] text-slate-400 mt-5">
          {/* The instruction to load demonstration data. */}
          To explore AeroGuard with demonstration data, upload the NASA C-MAPSS file from the project repository:{' '}
          {/* The file path, in monospace. */}
          <span className="font-mono">backend/data/engine_sensor_history.csv</span> (707 engines).
        {/* End of the instruction paragraph. */}
        </p>
      )}
    {/* End of the empty-state section. */}
    </section>
  );
}
