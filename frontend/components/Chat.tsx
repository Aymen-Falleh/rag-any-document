"use client";

import { useEffect, useRef, useState } from "react";
import { streamChat, type Doc, type Evidence, type Message } from "@/lib/api";
import { EvidenceList } from "./EvidenceList";

const STAGES: Record<string, string> = {
  understanding: "Understanding your question",
  searching: "Searching this session's documents",
  answering: "Writing the answer",
  verifying: "Checking every quote against the source",
};

type Turn = Message & { pending?: boolean; stage?: string; error?: string; question?: string };

/** Render [n] markers as small superscript chips that open the proof. */
function AnswerText({ text, evidence, onOpen }: { text: string; evidence: Evidence[]; onOpen: (e: Evidence) => void }) {
  const parts = text.split(/(\[\d+\])/g);
  return (
    <p className="whitespace-pre-wrap leading-relaxed">
      {parts.map((p, i) => {
        const m = p.match(/^\[(\d+)\]$/);
        const ev = m && evidence.find((e) => e.n === Number(m[1]));
        return ev ? (
          <button
            key={i}
            onClick={() => onOpen(ev)}
            className="mx-0.5 rounded bg-accent-soft px-1 align-super font-mono text-[11px] text-accent hover:underline"
            title={`${ev.filename}, ${ev.location}`}
          >
            {m![1]}
          </button>
        ) : (
          <span key={i}>{p}</span>
        );
      })}
    </p>
  );
}

export function Chat({
  sid,
  initial,
  docs,
  onOpenEvidence,
}: {
  sid: string;
  initial: Message[];
  docs: Doc[];
  onOpenEvidence: (e: Evidence) => void;
}) {
  const [turns, setTurns] = useState<Turn[]>(initial);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const ready = docs.some((d) => d.status === "ready");

  useEffect(() => {
    setTurns(initial);
  }, [initial]);
  useEffect(() => {
    // braces matter: scrollIntoView returns a Promise in recent Chromium, and an
    // arrow returning it would be treated by React as a (non-function) cleanup
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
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
    <div className="flex h-full flex-col">
      <div className="flex-1 overflow-y-auto px-6 py-6">
        <div className="mx-auto max-w-2xl space-y-6">
          {!turns.length && (
            <div className="pt-16 text-center text-muted">
              <p className="font-serif text-2xl text-ink">Ask your documents anything</p>
              <p className="mt-2 text-sm">
                {ready
                  ? "Answers come only from this session's documents, with page, line and quote."
                  : "Upload a document on the right to get started."}
              </p>
            </div>
          )}
          {turns.map((t) =>
            t.role === "user" ? (
              <div key={t.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl bg-accent-soft px-4 py-2">{t.content}</div>
              </div>
            ) : (
              <div key={t.id} className="rounded-xl border border-line bg-panel px-5 py-4">
                {t.error ? (
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-danger">{t.error}</p>
                    {t.question && t === turns[turns.length - 1] && (
                      <button
                        onClick={() => retry(t.question!)}
                        disabled={busy}
                        className="shrink-0 rounded-md border border-line px-3 py-1 text-sm hover:border-accent hover:text-accent disabled:opacity-50"
                      >
                        Retry
                      </button>
                    )}
                  </div>
                ) : t.content ? (
                  <AnswerText text={t.content} evidence={t.citations} onOpen={onOpenEvidence} />
                ) : (
                  <p className="animate-pulse text-sm text-muted">{STAGES[t.stage ?? "understanding"] ?? "Working"}…</p>
                )}
                <EvidenceList items={t.citations} onOpen={onOpenEvidence} />
              </div>
            ),
          )}
          <div ref={end} />
        </div>
      </div>
      <form onSubmit={send} className="border-t border-line bg-panel px-6 py-4">
        <div className="mx-auto flex max-w-2xl gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={ready ? "Ask a question about your document…" : "Waiting for a processed document…"}
            disabled={!ready || busy}
            className="flex-1 rounded-lg border border-line bg-bg px-4 py-2.5 outline-none focus:border-accent disabled:opacity-60"
          />
          <button
            disabled={!ready || busy || !input.trim()}
            className="rounded-lg bg-accent px-4 font-medium text-white disabled:opacity-50 dark:text-black"
          >
            Ask
          </button>
        </div>
      </form>
    </div>
  );
}
