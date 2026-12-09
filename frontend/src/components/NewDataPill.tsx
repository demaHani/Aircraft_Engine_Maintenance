// A small amber "New data" label shown next to engines whose assessment is outdated.

/** Marks an engine whose newest data has not been assessed successfully yet. */
export default function NewDataPill() {
  // The amber pill with its label; the title (the tooltip) explains the meaning on hover.
  return (
    // The amber pill; its title (the tooltip) explains the meaning when the mouse rests on it.
    <span className="ml-2 text-[10px] font-semibold text-amber-800 bg-amber-50 border border-amber-200 rounded px-1 whitespace-nowrap"
          // The tooltip that explains the badge when hovered.
          title="New data was received after this assessment and has not been assessed successfully yet.">
      {/* The visible label. */}
      New data
    {/* End of the badge. */}
    </span>
  );
}
