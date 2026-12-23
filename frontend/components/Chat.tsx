"use client";

import { useEffect, useRef, useState } from "react";
import { streamChat, type Doc, type Evidence, type Message } from "@/lib/api";
import { EvidenceList } from "./EvidenceList";
import { Icon } from "./Icons";

const STAGES = [
  ["understanding", "Understanding the question"],
  ["searching", "Searching the pages"],
  ["answering", "Writing the answer"],
  ["verifying", "Checking every quote against the source"],
] as const;

const STARTERS = [
  "What is this document about?",
  "What is the main argument, and what supports it?",
  "What surprising example does the author give?",
];

type Turn = Message & { pending?: boolean; stage?: string; error?: string; question?: string };

/** The four real steps the server reports while it works. */
function Progress({ stage }: { stage?: string }) {
  const at = Math.max(0, STAGES.findIndex(([k]) => k === stage));
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 14_000);
    return () => clearTimeout(t);
  }, []);
  return (
    <ol className="space-y-2" role="status" aria-label={STAGES[at][1]}>
      {STAGES.slice(0, at + 1).map(([k, label], i) => (
        <li key={k} className="settle flex items-center gap-2.5 text-[15px]">
          {i < at ? (
            <Icon name="check" size={17} className="tick text-accent" />
          ) : (
            <span className="reading mx-[4.5px] size-2 rounded-full bg-accent" />
          )}
          <span className={i < at ? "text-muted" : ""}>{label}</span>
        </li>
      ))}
      {slow && <li className="settle pl-[27px] text-sm text-muted">The free AI models are busy. This can take up to a minute.</li>}
    </ol>
  );
}

/** Answer text with [n] markers as buttons that open the proof. Live answers ink in word by word. */
function AnswerText({
  text,
  evidence,
  live,
  hot,
  onHot,
  onOpen,
}: {
  text: string;
  evidence: Evidence[];
  live: boolean;
  hot: number | null;
  onHot: (n: number | null) => void;
  onOpen: (e: Evidence) => void;
}) {
  let words = 0;
  return (
    <p className="max-w-[68ch] whitespace-pre-wrap text-[17px] leading-[1.65]">
      {text.split(/(\[\d+\]|\s+)/g).map((p, i) => {
        if (!p) return null;
        const m = p.match(/^\[(\d+)\]$/);
        const ev = m && evidence.find((e) => e.n === Number(m[1]));
        if (ev)
          return (
            <span key={i} className="whitespace-nowrap">
              <button
                data-cite={ev.n}
                onClick={() => onOpen(ev)}
                onMouseEnter={() => onHot(ev.n)}
                onMouseLeave={() => onHot(null)}
                aria-label={`Show proof ${ev.n}: ${ev.location}`}
                title={ev.location}
                className={`mx-0.5 inline-grid h-[1.35em] min-w-[1.35em] -translate-y-[0.12em] place-items-center rounded-md px-1 align-baseline text-[13px] font-semibold tabular-nums transition-colors ${
                  hot === ev.n ? "bg-hl text-[#14201b]" : "bg-accent-soft text-accent hover:bg-hl hover:text-[#14201b]"
                }`}
              >
                {ev.n}
              </button>
              {"\u2060" /* keeps a following full stop on the same line */}
            </span>
          );
        if (!live || /^\s+$/.test(p)) return <span key={i}>{p}</span>;
        const delay = Math.min(words++ * 24, 1400);
        return (
          <span key={i} className="word" style={{ animationDelay: `${delay}ms` }}>
            {p}
          </span>
        );
      })}
    </p>
  );
}

function Answer({ t, active, onOpen }: { t: Turn; active: Evidence | null; onOpen: (e: Evidence) => void }) {
  const [hot, setHot] = useState<number | null>(null);
  if (!t.content) return t.pending ? <Progress stage={t.stage} /> : null;
  // the server only answers with verified quotes, so an answer without any means "not in there"
  if (!t.pending && !t.citations.length)
    return (
      <div className="settle flex gap-3 rounded-xl border border-line bg-panel px-4 py-3.5" data-refused>
        <Icon name="missing" size={20} className="mt-0.5 text-muted" />
        <div>
          <p className="font-medium">Not in your documents</p>
          <p className="mt-0.5 text-[15px] text-muted">{t.content}</p>
        </div>
      </div>
    );
  return (
    <>
      <AnswerText text={t.content} evidence={t.citations} live={!!t.question} hot={hot} onHot={setHot} onOpen={onOpen} />
      <EvidenceList items={t.citations} hot={hot} active={active} onHot={setHot} onOpen={onOpen} />
    </>
  );
}

export function Chat({
  sid,
  initial,
  docs,
  active,
  onOpenEvidence,
}: {
  sid: string;
  initial: Message[];
  docs: Doc[];
  active: Evidence | null;
  onOpenEvidence: (e: Evidence) => void;
}) {
  const [turns, setTurns] = useState<Turn[]>(initial);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const lastQuestion = useRef<HTMLHeadingElement>(null);
  const ready = docs.some((d) => d.status === "ready");

  useEffect(() => {
    setTurns(initial);
  }, [initial]);
  useEffect(() => {
    // braces matter: scrollIntoView returns a Promise in recent Chromium, and an
    // arrow returning it would be treated by React as a (non-function) cleanup
    // The newest question goes to the top, so its answer is read from the first word.
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    lastQuestion.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  }, [turns.length]);

  async function send(e?: React.FormEvent) {
    e?.preventDefault();
    const q = input.trim();
    if (!q || busy) return;
    setInput("");
    await ask(q);
  }

  /** Retry a failed question: drop the failed pair, ask again. */
  async function retry(q: string) {
    if (busy) return;
    setTurns((t) => t.slice(0, -2));
    await ask(q);
  }

  async function ask(q: string) {
    setBusy(true);
    const now = new Date().toISOString();
    setTurns((t) => [
      ...t,
      { id: -Date.now(), role: "user", content: q, citations: [], created_at: now },
      {
        id: -Date.now() - 1,
        role: "assistant",
        content: "",
        citations: [],
        created_at: now,
        pending: true,
        question: q,
      },
    ]);
    const patch = (fn: (t: Turn) => Turn) => setTurns((all) => [...all.slice(0, -1), fn(all[all.length - 1])]);
    try {
      await streamChat(sid, q, (ev) => {
        if (ev.type === "status") patch((t) => ({ ...t, stage: ev.stage }));
        else if (ev.type === "token") patch((t) => ({ ...t, content: t.content + ev.text }));
        else if (ev.type === "evidence") patch((t) => ({ ...t, citations: ev.items }));
        else if (ev.type === "done") patch((t) => ({ ...t, id: ev.message_id, pending: false }));
        else if (ev.type === "error") patch((t) => ({ ...t, pending: false, error: ev.message }));
      });
    } catch {
      patch((t) => ({ ...t, pending: false, error: "Connection lost. Please try again." }));
    } finally {
      patch((t) => ({ ...t, pending: false }));
      setBusy(false);
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto px-5 sm:px-8">
        <div className="mx-auto max-w-2xl pb-10 pt-8">
          {!turns.length && (
            <div className="pt-[12vh]">
              <h1 className="text-balance font-serif text-[2rem] font-medium leading-tight tracking-[-0.015em]">
                {ready ? "What do you want to know?" : "Every answer shows its page."}
              </h1>
              <p className="mt-3 max-w-[48ch] text-[17px] leading-relaxed text-muted">
                {ready
                  ? "Answers come only from the documents in this session. Click a number in the answer to see the exact lines."
                  : docs.length
                    ? "Your document is being read. You can ask as soon as it is ready."
                    : "Add a book, an article or a report. Then ask a question and check the answer on the page it came from."}
              </p>
              {ready && (
                <ul className="mt-8 divide-y divide-line border-y border-line">
                  {STARTERS.map((q) => (
                    <li key={q}>
                      <button
                        onClick={() => ask(q)}
                        className="group flex w-full items-center justify-between gap-4 px-2 py-3.5 text-left text-[17px] hover:bg-accent-soft"
                      >
                        {q}
                        <Icon name="right" className="text-accent opacity-40 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {turns.map((t, i) =>
            t.role === "user" ? (
              <h2
                key={t.id}
                ref={i >= turns.length - 2 ? lastQuestion : undefined}
                className={`scroll-mt-8 text-balance font-serif text-[1.45rem] font-medium leading-snug tracking-[-0.01em] [overflow-wrap:anywhere] ${i ? "mt-14" : ""}`}
              >
                {t.content}
              </h2>
            ) : (
              <div key={`a${i}`} className={`mt-4 ${i && i === turns.length - 1 ? "min-h-[calc(100dvh-17rem)]" : ""}`} data-answer aria-busy={!!t.pending}>
                {t.error ? (
                  <div className="settle flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-panel px-4 py-3.5">
                    <p className="max-w-[52ch] text-[15px] text-danger">{t.error}</p>
                    {t.question && i === turns.length - 1 && (
                      <button
                        onClick={() => retry(t.question!)}
                        disabled={busy}
                        className="flex items-center gap-2 rounded-lg bg-accent-soft px-3.5 py-2 text-sm font-medium text-accent hover:bg-accent hover:text-accent-ink disabled:opacity-50"
                      >
                        <Icon name="retry" size={16} />
                        Retry
                      </button>
                    )}
                  </div>
                ) : (
                  <Answer t={t} active={active} onOpen={onOpenEvidence} />
                )}
              </div>
            ),
          )}
        </div>
      </div>
      <form onSubmit={send} className="px-5 pb-5 pt-2 sm:px-8">
        <div className="composer mx-auto flex max-w-2xl items-end gap-2 rounded-2xl border border-line bg-panel p-2 shadow-[0_6px_24px_-12px_rgb(10_40_30/0.35)] transition-colors focus-within:border-accent">
          <textarea
            aria-label="Your question"
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                send();
              }
            }}
            placeholder={ready ? "Ask about your documents" : docs.length ? "Ready once a document is read" : "Add a document first"}
            disabled={!ready}
            className="field-sizing-content max-h-40 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 text-[17px] leading-normal outline-none placeholder:text-muted disabled:cursor-not-allowed"
          />
          <button
            aria-label="Ask"
            disabled={!ready || busy || !input.trim()}
            className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent text-accent-ink transition hover:brightness-110 active:scale-95 disabled:bg-accent-soft disabled:text-muted disabled:hover:brightness-100"
          >
            <Icon name="up" size={20} />
          </button>
        </div>
      </form>
    </div>
  );
}
