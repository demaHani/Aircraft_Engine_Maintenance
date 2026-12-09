// "Previous / Page 2 of 15 / Next" controls under long tables. Pages are counted from 0 in code and from 1 on screen.
// Renders nothing when everything fits on one page.

// The two arrow icons for the previous and next buttons.
import { ChevronLeft, ChevronRight } from 'lucide-react';

// How many rows a page shows by default.
export const PAGE_SIZE = 50;

// The inputs the pager needs.
interface Props {
  page: number; // zero-based index of the page being shown
  total: number; // how many rows exist in all
  onPage: (page: number) => void; // called with the page number the user asks for
  pageSize?: number; // rows per page; defaults to PAGE_SIZE
}

// The fleet has hundreds of engines, so tables show one page at a time.
export default function Pager({ page, total, onPage, pageSize = PAGE_SIZE }: Props) {
  // How many pages exist: at least one, even when there are no rows.
  const pages = Math.max(1, Math.ceil(total / pageSize));
  // With a single page there is nothing to page through, so render nothing.
  if (pages === 1) return null;
  // The first row number shown on this page (counting from 1 for the screen).
  const first = page * pageSize + 1;
  // The last row number shown on this page, never more than the total.
  const last = Math.min(total, (page + 1) * pageSize);
  // The bar: the range on the left, the buttons on the right.
  return (
    // The bar: the range on the left, the buttons on the right.
    <div className="flex items-center justify-between px-6 py-2.5 border-t border-slate-200 bg-white text-xs text-slate-500">
      {/* The shown range, for example "51–100 of 320". */}
      <span>{first}–{last} of {total}</span>
      {/* The previous button, the page label, and the next button. */}
      <div className="flex items-center gap-1">
        {/* Disabled on the first page; asks for the page before. */}
        <button disabled={page === 0} onClick={() => onPage(page - 1)} className="p-1 rounded border border-slate-200 disabled:opacity-40 hover:bg-slate-50" aria-label="Previous page">
          {/* The left arrow icon. */}
          <ChevronLeft size={14} />
        {/* End of the previous-page button. */}
        </button>
        {/* The current page, counted from 1 on screen. */}
        <span className="px-2">Page {page + 1} / {pages}</span>
        {/* Disabled on the last page; asks for the page after. */}
        <button disabled={page >= pages - 1} onClick={() => onPage(page + 1)} className="p-1 rounded border border-slate-200 disabled:opacity-40 hover:bg-slate-50" aria-label="Next page">
          {/* The right arrow icon. */}
          <ChevronRight size={14} />
        {/* End of the next-page button. */}
        </button>
      {/* End of the pager row. */}
      </div>
    {/* End of the pager. */}
    </div>
  );
}
