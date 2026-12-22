"use client";

import { useRef, useState } from "react";
import { api, type Doc } from "@/lib/api";

const ACCEPT = ".pdf,.docx,.epub,.txt,.md";
const STATUS: Record<Doc["status"], string> = {
  pending: "Queued",
  processing: "Reading…",
  ready: "Ready",
  failed: "Failed",
};

export function Documents({
  sid,
  docs,
  onChange,
  onOpen,
}: {
  sid: string;
  docs: Doc[];
  onChange: () => void;
  onOpen: (d: Doc) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState("");

  async function send(files: FileList | null) {
    if (!files?.length) return;
    setError("");
    for (const f of Array.from(files)) {
      try {
        await api.upload(sid, f);
      } catch (e) {
        setError(`${f.name}: ${e instanceof Error ? e.message : "upload failed"}`);
      }
      onChange();
    }
  }

  return (
    <div className="space-y-2">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          send(e.dataTransfer.files);
        }}
        onClick={() => input.current?.click()}
        className={`cursor-pointer rounded-lg border border-dashed px-4 py-3 text-center text-sm ${
          drag ? "border-accent bg-accent-soft" : "border-line text-muted hover:border-accent"
        }`}
      >
        Drop a PDF, DOCX, EPUB, TXT or MD here, or <span className="text-accent underline">browse</span>
        <input ref={input} type="file" accept={ACCEPT} multiple hidden onChange={(e) => send(e.target.files)} />
      </div>
      {error && <p className="text-xs text-danger">{error}</p>}
      <ul className="space-y-1">
        {docs.map((d) => (
          <li key={d.id} className="flex items-center gap-2 rounded-md bg-panel px-3 py-2 text-sm">
            <button
              onClick={() => d.status === "ready" && onOpen(d)}
              className="flex-1 truncate text-left hover:text-accent"
              title={d.summary ?? d.filename}
            >
              {d.filename}
            </button>
            <span
              className={`text-xs ${
                d.status === "ready" ? "text-accent" : d.status === "failed" ? "text-danger" : "text-muted"
              }`}
              title={d.error ?? ""}
            >
              {STATUS[d.status]}
              {d.status === "ready" && d.layout === "page_line" ? ` · ${d.page_count} p.` : ""}
              {d.ocr_pages ? ` · OCR ${d.ocr_pages}` : ""}
            </span>
            <button
              onClick={async () => {
                await api.deleteDocument(sid, d.id);
                onChange();
              }}
              className="text-muted hover:text-danger"
              title="Remove document"
            >
              ×
            </button>
          </li>
        ))}
      </ul>
      {docs.some((d) => d.status === "failed") && (
        <p className="text-xs text-danger">{docs.find((d) => d.status === "failed")?.error}</p>
      )}
    </div>
  );
}
