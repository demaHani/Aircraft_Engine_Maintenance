// The upload card on the Data Batches page: choose or drag-and-drop a CSV, see the format rules and the data dictionary
// (from /api/meta: every column's name, meaning and unit), download the template, and upload. checkFile() catches obvious
// mistakes in the browser (wrong extension, empty, too large) before sending; the backend validates everything else.
// Disabled while another batch is processing.

// The React tools: a reference to the hidden file input, and state values for the chosen file and the messages.
import { useRef, useState } from 'react';
// The icons: download, spreadsheet, upload and close.
import { Download, FileSpreadsheet, Upload, X } from 'lucide-react';
// The API functions, the size formatter, and the types.
import { api } from '../../api/endpoints';
// The formatter that shows a file size in readable units.
import { formatBytes } from '../../lib/format';
// The batch, column-description and schema types used by the upload form.
import type { Batch, MeasurementInfo, Meta } from '../../types';
// The small red error box.
import { InlineError } from '../AsyncState';

// The inputs: the upload rules from the server, a reason to block uploads, and the callbacks for the upload.
interface Props {
  schema: Meta['batchUpload']; // the upload rules (columns, subsets, size limit)
  operatingSettings: MeasurementInfo[]; // the flight-condition columns (altitude, Mach, TRA)
  sensors: MeasurementInfo[]; // the 21 sensor columns
  disabledReason: string | null; // e.g. another batch is still being processed
  onUploading: (uploading: boolean) => void; // told when an upload starts and ends
  onUploaded: (batch: Batch) => void; // given the new batch once the upload succeeds
}

/** Problems the browser can see before sending anything; the server validates everything else. */
export function checkFile(file: File, maxUploadMb: number): string | null {
  // The file name must end in .csv, whatever the letter case.
  if (!file.name.toLowerCase().endsWith('.csv')) return 'Only .csv files are accepted. Export the data as CSV (comma-separated values).';
  // An empty file has nothing to upload.
  if (file.size === 0) return 'The file is empty.';
  // A file larger than the limit (in megabytes) is refused.
  if (file.size > maxUploadMb * 1024 * 1024) return `The file is ${formatBytes(file.size)}; the upload limit is ${maxUploadMb} MB.`;
  // No problem found.
  return null;
}

// The upload card component.
export default function BatchUploadCard({ schema, operatingSettings, sensors, disabledReason, onUploading, onUploaded }: Props) {
  // A reference to the hidden file input, so the card can clear it.
  const input = useRef<HTMLInputElement>(null);
  // The file the user has chosen, or null.
  const [file, setFile] = useState<File | null>(null);
  // Why the last request failed (the upload or the template download), or null. A problem with the chosen file itself
  // is worked out from the file below, so a failed upload can simply be tried again with the same file.
  const [error, setError] = useState<string | null>(null);
  // True while the file is being sent.
  const [uploading, setUploading] = useState(false);
  // True while a file is dragged over the drop area.
  const [dragging, setDragging] = useState(false);

  // Remember the chosen file and check it straight away.
  const choose = (chosen: File | undefined) => {
    // Nothing chosen: do nothing.
    if (!chosen) return;
    // Keep the file (its own problems, if any, are shown from fileProblem below).
    setFile(chosen);
    // A new file starts without the message of an earlier request.
    setError(null);
  };

  // Forget the chosen file and any message, and empty the file input.
  const clear = () => {
    // No file.
    setFile(null);
    // No message.
    setError(null);
    // Empty the hidden input so the same file can be chosen again.
    if (input.current) input.current.value = '';
  };

  // Send the chosen file to the server.
  const submit = async () => {
    // Stop if there is no file, the file has a problem, or an upload is already running (one submission at a time).
    if (!file || fileProblem || uploading) return;
    // Mark the upload as running, here and in the page.
    setUploading(true);
    // Tell the parent page the upload has started.
    onUploading(true);
    // Clear any old message.
    setError(null);
    // The upload may fail, so it is inside a try block.
    try {
      // Send the file; the server returns the new batch.
      const batch = await api.uploadBatch(file);
      // Reset the card.
      clear();
      // Tell the page about the new batch.
      onUploaded(batch);
    // If the upload fails, catch the error.
    } catch (err) {
      // Show why the upload failed.
      setError(err instanceof Error ? err.message : 'The file could not be uploaded.');
    // Whatever happens, tell the parent page the upload has ended.
    } finally {
      // Whatever happened, the upload is no longer running.
      setUploading(false);
      // The upload has finished, so clear the uploading flag.
      onUploading(false);
    }
  };

  // Download the blank template; a failure is shown on the card.
  const downloadTemplate = async () => {
    // The download may fail, so it is inside a try block.
    try { await api.downloadTemplate(); } catch (err) { setError(err instanceof Error ? err.message : 'The template could not be downloaded.'); }
  };

  // A problem the browser can see in the chosen file (wrong type, empty, too large), or null.
  const fileProblem = file ? checkFile(file, schema.maxUploadMb) : null;
  // The message on the card: the file's own problem first, otherwise why the last request failed.
  const message = fileProblem ?? error;
  // Uploads are blocked while one is running or when another batch is being processed.
  const blocked = uploading || disabledReason !== null;

  // The card: a header with the template button, the drop area, the messages, the format details, and the upload button.
  return (
    // The card, labelled for screen readers.
    <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-4" aria-label="Upload sensor data">
      {/* The header: the title, the explanation, and the template download button. */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        {/* The title and the explanation. */}
        <div>
          {/* The upload heading. */}
          <h2 className="text-sm font-semibold text-slate-800">Upload sensor data</h2>
          {/* The upload description. */}
          <p className="text-xs text-slate-500 mt-0.5">
            {/* The supported format and what happens to the file. */}
            CSV is the supported format. AeroGuard validates the file, stores the readings and assesses every engine in it automatically.
          {/* End of the description. */}
          </p>
        {/* End of the heading area. */}
        </div>
        {/* The button that downloads the blank template. */}
        <button onClick={() => void downloadTemplate()}
                // The template button's layout and style.
                className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded border border-slate-200 text-slate-700 hover:bg-slate-50">
          {/* The download icon and the button label. */}
          <Download size={13} /> Download CSV template
        {/* End of the template button. */}
        </button>
      {/* End of the button row. */}
      </div>

      {/* The drop area: drag a file here, or click to choose one. */}
      <div
        // Accept a dragged file while it is over the drop area.
        onDragOver={e => { e.preventDefault(); setDragging(true); }}
        // Stop highlighting the drop area when the file leaves it.
        onDragLeave={() => setDragging(false)}
        // Accept the file when it is dropped.
        onDrop={e => { e.preventDefault(); setDragging(false); choose(e.dataTransfer.files[0]); }}
        // The drop area's border and colour, highlighted while dragging.
        className={`rounded-lg border-2 border-dashed px-4 py-6 text-center transition-colors ${dragging ? 'border-blue-500 bg-blue-50' : 'border-slate-200 bg-slate-50'}`}
      // End of the drop area's attributes.
      >
        {/* The hidden file input; the label below opens it. */}
        <input ref={input} id="batch-file" type="file" accept=".csv,text/csv" className="sr-only"
               // Choose the file when the file picker changes.
               onChange={e => choose(e.target.files?.[0])} />
        {/* Show the chosen file with a remove button, or the choose prompt. */}
        {file ? (
          // The chosen file: its icon, name, size, and a remove button.
          <div className="flex items-center justify-center gap-3">
            {/* The spreadsheet icon. */}
            <FileSpreadsheet size={20} className="text-blue-600" />
            {/* The name and size. */}
            <div className="text-left">
              {/* The name of the chosen file. */}
              <p className="text-sm font-medium text-slate-800 break-all">{file.name}</p>
              {/* The size of the chosen file. */}
              <p className="text-xs text-slate-500">{formatBytes(file.size)}</p>
            {/* End of the chosen-file details. */}
            </div>
            {/* The remove button, disabled while uploading. */}
            <button onClick={clear} disabled={uploading} className="p-1 rounded hover:bg-slate-200 text-slate-500" aria-label="Remove the selected file">
              {/* The remove icon. */}
              <X size={14} />
            {/* End of the remove button. */}
            </button>
          {/* End of the chosen-file box. */}
          </div>
        // When no file is chosen, the drop prompt is shown.
        ) : (
          // No file yet: a clickable label that opens the file chooser.
          <label htmlFor="batch-file" className="cursor-pointer block">
            {/* The upload icon. */}
            <Upload size={22} className="mx-auto text-slate-400" />
            {/* The prompt text. */}
            <p className="text-sm text-slate-700 mt-2"><span className="font-medium text-blue-700">Choose a CSV file</span> or drop it here</p>
            {/* The size limit. */}
            <p className="text-xs text-slate-400 mt-1">Up to {schema.maxUploadMb} MB</p>
          {/* End of the drop prompt. */}
          </label>
        )}
      {/* End of the drop area. */}
      </div>

      {/* The current problem, shown in a red box. */}
      {message && <InlineError message={message} />}
      {/* The reason uploads are blocked, shown in amber. */}
      {disabledReason && <p className="text-xs text-amber-700">{disabledReason}</p>}

      {/* The row with the format details and the upload button. */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* The expandable format description. */}
        <details className="text-xs text-slate-500 max-w-2xl">
          {/* The summary line that opens the description. */}
          <summary className="cursor-pointer font-medium text-slate-600">Required format ({schema.requiredColumns.length} columns)</summary>
          {/* The description text. */}
          <div className="mt-2 space-y-1 leading-relaxed">
            {/* How the file is laid out. */}
            <p>One row per engine per operating cycle, with a header row. Columns are matched by name, in any order.</p>
            {/* How an engine and a cycle are identified, with the supported subsets. */}
            <p><span className="font-mono text-slate-700">subset</span> and <span className="font-mono text-slate-700">unit</span> identify the engine
              {/* The subset and column rules for the upload. */}
              (subset {schema.supportedSubsets.join(', ')}; unit a whole number greater than 0), <span className="font-mono text-slate-700">cycle</span> is a whole number greater than 0.</p>
            {/* The flight-condition columns. The AI compares each sensor only with readings from the same flight condition. */}
            <ColumnList title="Operating settings: the flight condition of the cycle, not sensor readings" columns={operatingSettings} />
            {/* The sensor columns. */}
            <ColumnList title="Sensor readings: the engine's measured response" columns={sensors} />
            {/* The value rule and the note about extra columns. */}
            <p>Every setting and sensor value must be a finite number. Extra columns such as RUL are ignored.</p>
            {/* Where to find demonstration data. */}
            <p>Demonstration data: the NASA C-MAPSS file in the repository, <span className="font-mono text-slate-700">backend/data/engine_sensor_history.csv</span>.</p>
          {/* End of the rules box. */}
          </div>
        {/* End of the details panel. */}
        </details>
        {/* The upload button: disabled when there is no file, the upload is blocked, or the file has a problem. After a
            failed upload it stays available, so the same file can be sent again. */}
        <button onClick={() => void submit()} disabled={!file || blocked || fileProblem !== null}
                // The upload button's layout, and disabled look while uploading.
                className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white rounded disabled:opacity-50" style={{ backgroundColor: '#1d4ed8' }}>
          {/* The upload icon and the button label. */}
          <Upload size={14} /> {uploading ? 'Uploading…' : 'Validate and upload'}
        {/* End of the upload button. */}
        </button>
      {/* End of the upload card's action area. */}
      </div>
    {/* End of the upload section. */}
    </section>
  );
}

/** One group of the data dictionary: each file column name with its readable name and unit. */
function ColumnList({ title, columns }: { title: string; columns: MeasurementInfo[] }) {
  // A title line, then the columns in two lists side by side on wider screens.
  return (
    // The group, with a little space before it.
    <div className="pt-1">
      {/* The group's title. */}
      <p className="font-medium text-slate-600">{title}</p>
      {/* One item per column: the name to use in the file, then its meaning and unit. */}
      <ul className="grid sm:grid-cols-2 gap-x-6">
        {columns.map(c => (
          // One column of the dictionary.
          <li key={c.key}>
            {/* The column name exactly as the file must write it. */}
            <span className="font-mono text-slate-700">{c.symbol}</span>{' '}
            {/* The readable name, and the unit in brackets when there is one. */}
            {c.name}{c.unit && ` (${c.unit})`}
          </li>
        ))}
      {/* End of the list. */}
      </ul>
    {/* End of the group. */}
    </div>
  );
}
