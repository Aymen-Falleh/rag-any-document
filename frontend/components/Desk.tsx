"use client";

import dynamic from "next/dynamic";
import { useRef } from "react";
import { api, type Doc, type Evidence } from "@/lib/api";
import type { Confirmation } from "./ConfirmDialog";
import { Icon } from "./Icons";
import { Specimen } from "./Specimen";

const PdfViewer = dynamic(() => import("./PdfViewer"), { ssr: false });
const ACCEPT = ".pdf,.docx,.epub,.txt,.md";

export type View = { docId: string; page: number; boxes: Evidence["boxes"]; evidence?: Evidence; key: number };

/** The desk: documents as tabs, the open page below, and the drop target when it is empty. */
export function Desk({
  sid,
  docs,
  view,
  error,
  onOpen,
  onUpload,
  onChange,
  onBack,
  onConfirm,
}: {
  sid: string;
  docs: Doc[];
  view: View | null;
  error: string;
  onOpen: (d: Doc) => void;
  onUpload: (files: FileList | null) => void;
  onChange: () => void;
  onBack: () => void;
  onConfirm: (c: Confirmation) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const doc = docs.find((d) => d.id === view?.docId) ?? docs[docs.length - 1];
  const evidence = doc && view?.docId === doc.id ? view.evidence : undefined;

  function remove(d: Doc) {
    onConfirm({
      title: `Remove “${d.filename}”?`,
      body: "Earlier answers keep their quotes, but you can no longer open the page. This cannot be undone.",
      action: "Remove document",
      run: async () => {
        await api.deleteDocument(sid, d.id);
        onChange();
      },
    });
  }

  return (
    <section className="desk flex h-full min-w-0 flex-col bg-desk text-desk-ink" aria-label="Documents">
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        multiple
        hidden
        onChange={(e) => {
          onUpload(e.target.files);
          e.target.value = "";
        }}
      />
      <div className="flex h-14 shrink-0 items-end gap-1 bg-desk-deep pl-2 pr-2">
        <button onClick={onBack} aria-label="Back to the conversation" className="mb-1.5 grid size-10 shrink-0 place-items-center rounded-lg hover:bg-desk-line lg:hidden">
          <Icon name="left" />
        </button>
        <div className="flex min-w-0 flex-1 items-end gap-1 overflow-x-auto pt-2">
          {docs.map((d) => {
            const on = d.id === doc?.id;
            return (
              <div
                key={d.id}
                className={`flex h-11 min-w-28 max-w-72 items-center rounded-t-lg pl-3 pr-1 text-sm ${
                  on ? "bg-desk font-medium" : "text-desk-muted hover:text-desk-ink"
                }`}
              >
                <button onClick={() => onOpen(d)} aria-pressed={on} title={d.filename} className="min-w-0 flex-1 truncate py-2 text-left">
                  {d.filename}
                </button>
                {d.status === "pending" || d.status === "processing" ? (
                  <span className="reading px-2 tabular-nums">{d.progress}%</span>
                ) : (
                  <button onClick={() => remove(d)} aria-label={`Remove ${d.filename}`} className="ml-1 grid size-8 shrink-0 place-items-center rounded-md opacity-70 hover:bg-desk-line hover:opacity-100">
                    <Icon name="close" size={14} />
                  </button>
                )}
              </div>
            );
          })}
        </div>
        {!!docs.length && (
          <button onClick={() => input.current?.click()} className="mb-1.5 flex h-10 shrink-0 items-center gap-1.5 rounded-lg px-3 text-sm font-medium hover:bg-desk-line">
            <Icon name="plus" size={16} />
            Add
          </button>
        )}
      </div>

      {error && (
        <p role="alert" className="bg-hl px-5 py-2.5 text-sm font-medium text-[#14201b]">
          {error}
        </p>
      )}

      {evidence && (
        <div key={view!.key} className="settle flex items-center gap-3 border-b border-desk-line px-5 py-3 text-[15px]" data-proof-bar>
          <span className="grid size-6 shrink-0 place-items-center rounded-md bg-hl text-[13px] font-semibold tabular-nums text-[#14201b]">{evidence.n}</span>
          <span className="font-medium first-letter:uppercase">{evidence.location}</span>
        </div>
      )}

      {!doc ? (
        <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-10 overflow-y-auto p-8">
          <Specimen className="w-full max-w-md text-[clamp(0.75rem,1.15vw,1rem)]" />
          <div className="text-center">
            <button
              onClick={() => input.current?.click()}
              className="inline-flex items-center gap-2 rounded-xl bg-desk-ink px-5 py-3 font-medium text-[#14392f] transition hover:bg-white active:scale-[0.98]"
            >
              <Icon name="page" />
              Choose a document
            </button>
            <p className="mt-3 text-sm text-desk-muted">or drop it anywhere. PDF, scanned PDF, DOCX, EPUB, TXT or MD.</p>
          </div>
        </div>
      ) : doc.status === "failed" ? (
        <div className="grid flex-1 place-items-center p-8 text-center">
          <div>
            <p className="font-serif text-xl">This document could not be read</p>
            <p className="mt-2 max-w-[44ch] text-desk-muted">{doc.error || "Remove it and try another file."}</p>
          </div>
        </div>
      ) : doc.status !== "ready" ? (
        <div className="grid flex-1 place-items-center p-8" role="status">
          <div className="w-full max-w-sm">
            <div className="sheet mx-auto w-44 space-y-2.5 p-5 pb-9" aria-hidden>
              {Array.from({ length: 11 }, (_, i) => (
                <div key={i} className="relative h-2 bg-[#e6eae8]" style={{ width: i % 5 === 4 ? "62%" : "100%" }}>
                  <div
                    className="absolute inset-0 origin-left bg-hl transition-transform duration-700"
                    style={{ transform: `scaleX(${Math.min(1, Math.max(0, (doc.progress / 100) * 11 - i))})` }}
                  />
                </div>
              ))}
            </div>
            <p className="mt-8 text-center font-serif text-xl tabular-nums">Reading, {doc.progress}%</p>
            <p className="mt-1.5 text-center text-desk-muted">{doc.progress_note ? `${doc.progress_note}…` : "Opening the file…"}</p>
          </div>
        </div>
      ) : doc.layout === "page_line" ? (
        <PdfViewer
          url={api.fileUrl(sid, doc.id)}
          page={view?.docId === doc.id ? view.page : 1}
          boxes={view?.docId === doc.id ? view.boxes : []}
          inkKey={view?.key ?? 0}
        />
      ) : (
        <div className="flex-1 overflow-y-auto p-6 sm:p-10">
          <div key={view?.key} className="sheet sheet-in mx-auto max-w-xl px-[9%] py-12 font-serif text-lg leading-[1.8] text-[#1a1a17]">
            {evidence ? (
              <span className="ink-text" style={{ "--hl-soft": "var(--hl)", "--delay": "350ms" } as React.CSSProperties}>
                {evidence.quote}
              </span>
            ) : (
              <p>{doc.summary || "Ask a question, then click a number in the answer to see the quoted passage here."}</p>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
