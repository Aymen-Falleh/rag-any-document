import type { Evidence } from "@/lib/api";
import { Icon } from "./Icons";

export function EvidenceList({
  items,
  hot,
  active,
  onHot,
  onOpen,
}: {
  items: Evidence[];
  hot: number | null;
  active: Evidence | null;
  onHot: (n: number | null) => void;
  onOpen: (e: Evidence) => void;
}) {
  if (!items.length) return null;
  return (
    <div className="mt-5">
      <p className="settle flex items-center gap-1.5 text-sm font-medium text-accent">
        <Icon name="check" size={17} className="tick" />
        {items.length === 1 ? "Quote found in the source" : `${items.length} quotes found in the source`}
      </p>
      <ul className="mt-2 divide-y divide-line border-y border-line">
        {items.map((e, i) => {
          const on = active === e;
          return (
            <li key={`${e.n}-${i}`} className="settle" style={{ "--delay": `${120 + i * 90}ms` } as React.CSSProperties}>
              <button
                data-evidence={e.n}
                aria-pressed={on}
                onClick={() => onOpen(e)}
                onMouseEnter={() => onHot(e.n)}
                onMouseLeave={() => onHot(null)}
                className={`group grid w-full grid-cols-[1.75rem_1fr_auto] items-start gap-x-2 px-2 py-3 text-left transition-colors ${
                  hot === e.n && !on ? "bg-accent-soft" : "hover:bg-accent-soft"
                }`}
              >
                <span className="pt-0.5 text-sm font-semibold tabular-nums text-accent">{e.n}</span>
                <span className="min-w-0">
                  <span className="font-serif text-[15px] leading-relaxed">
                    <span className={on ? "ink-text" : ""}>
                      “{e.quote}”
                    </span>
                  </span>
                  <span className="mt-1.5 block truncate text-[13px] text-muted">
                    <span className="font-medium text-ink">{e.location}</span> in {e.filename}
                  </span>
                </span>
                <Icon
                  name="right"
                  size={18}
                  className="mt-1 text-accent opacity-40 transition group-hover:translate-x-0.5 group-hover:opacity-100"
                />
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
