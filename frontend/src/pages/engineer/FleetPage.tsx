// The engineers' Fleet page: every engine with its risk, Health Score, RUL and freshness, in the shared engine list
// (search box, risk filters, sortable columns, pages). Clicking a row opens the Engine Details page through App (only
// the engine id is passed back). App keeps the filters, so they are still in place when the engineer comes back.

// The API functions.
import { api } from '../../api/endpoints';
// The hook that loads data and tracks loading and errors.
import { useAsync } from '../../hooks/useAsync';
// The type of the list filters.
import type { EngineFilters } from '../../lib/engines';
// The shared engine list.
import EngineTable from '../../components/EngineTable';
// The message shown when the fleet is empty.
import EmptyFleet from '../../components/EmptyFleet';
// The error and loading boxes.
import { ErrorBlock, LoadingBlock } from '../../components/AsyncState';

// The inputs: the list filters with the function that changes them, and a function that opens an engine's page.
interface Props {
  filters: EngineFilters; // the search text and the risk level, kept by App
  onFiltersChange: (filters: EngineFilters) => void; // stores new filters in App
  onSelectEngine: (id: string) => void; // opens the chosen engine's details
}

// FleetPage loads the fleet and shows it in the shared engine list.
export default function FleetPage({ filters, onFiltersChange, onSelectEngine }: Props) {
  // The engine list, loaded once.
  const fleet = useAsync(api.engines);

  // While loading for the first time, show a message.
  if (fleet.loading && !fleet.data) return <LoadingBlock label="Loading fleet…" />;
  // A failure without data shows the error with a retry button.
  if (fleet.error && !fleet.data) return <ErrorBlock message={fleet.error} onRetry={fleet.reload} />;
  // No engines at all: show the first-run explanation.
  if (!fleet.data || fleet.data.length === 0) return <div className="p-6"><EmptyFleet role="engineer" /></div>;

  // The page: the engine list over the full height.
  return (
    // The full-height column the list fills.
    <div className="flex flex-col h-full">
      {/* The shared engine list with the filters App keeps. */}
      <EngineTable engines={fleet.data} filters={filters} onFiltersChange={onFiltersChange} onSelectEngine={onSelectEngine} />
    {/* End of the page. */}
    </div>
  );
}
