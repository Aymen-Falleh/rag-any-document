import type { Evidence } from "@/lib/api";

export function EvidenceList({ items, onOpen }: { items: Evidence[]; onOpen: (e: Evidence) => void }) {
  if (!items.length) return null;
  return (
    <div className="mt-3 space-y-2 border-t border-line pt-3">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">Proof</div>
      {items.map((e, i) => (
        <button
          key={`${e.n}-${i}`}
          onClick={() => onOpen(e)}
          className="block w-full rounded-md border border-line bg-bg px-3 py-2 text-left hover:border-accent"
        >
          <div className="text-xs text-muted">
            <span className="mr-1 rounded bg-accent-soft px-1.5 py-0.5 font-mono text-accent">[{e.n}]</span>
            {e.filename} · <span className="text-ink">{e.location}</span>
          </div>
          <div className="quote mt-1 text-[15px] leading-snug">“{e.quote}”</div>
        </button>
      ))}
    </div>
  );
}
