"use client";

import dynamic from "next/dynamic";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Chat } from "@/components/Chat";
import { Documents } from "@/components/Documents";
import { Sidebar } from "@/components/Sidebar";
import { api, ApiError, type ChatSession, type Doc, type Evidence, type Message, type User } from "@/lib/api";

const PdfViewer = dynamic(() => import("@/components/PdfViewer"), { ssr: false });

type View = { doc: Doc; page: number; boxes: Evidence["boxes"]; evidence?: Evidence };

export default function SessionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [view, setView] = useState<View | null>(null);

  const loadSessions = useCallback(() => api.sessions().then(setSessions), []);
  const loadDocs = useCallback(() => api.documents(id).then(setDocs), [id]);

  useEffect(() => {
    setView(null);
    Promise.all([api.me(), api.messages(id), loadSessions(), loadDocs()])
      .then(([u, m]) => {
        setUser(u);
        setMessages(m);
      })
      .catch((e) => router.replace(e instanceof ApiError && e.status === 401 ? "/login" : "/"));
  }, [id, loadDocs, loadSessions, router]);

  // poll while any document is still being processed
  useEffect(() => {
    if (!docs.some((d) => d.status === "pending" || d.status === "processing")) return;
    const t = setInterval(loadDocs, 2000);
    return () => clearInterval(t);
  }, [docs, loadDocs]);

  function openEvidence(e: Evidence) {
    const doc = docs.find((d) => d.id === e.document_id);
    if (doc) setView({ doc, page: e.page_start, boxes: e.boxes, evidence: e });
  }

  return (
    <div className="flex h-full">
      <Sidebar user={user} sessions={sessions} activeId={id} onChange={loadSessions} />
      <main className="min-w-0 flex-1">
        <Chat sid={id} initial={messages} docs={docs} onOpenEvidence={openEvidence} />
      </main>
      <aside className="flex w-[420px] shrink-0 flex-col gap-4 overflow-y-auto border-l border-line bg-bg p-4">
        <Documents
          sid={id}
          docs={docs}
          onChange={() => {
            loadDocs();
            loadSessions(); // first upload renames the session
          }} onOpen={(d) => setView({ doc: d, page: 1, boxes: [] })} />
        {view && (
          <section className="space-y-2">
            <div className="flex items-center justify-between text-sm">
              <span className="truncate font-medium">{view.doc.filename}</span>
              <button onClick={() => setView(null)} className="text-muted hover:text-ink">
                Close
              </button>
            </div>
            {view.evidence && (
              <div className="rounded-md border border-line bg-panel px-3 py-2 text-sm">
                <div className="text-xs text-muted">[{view.evidence.n}] {view.evidence.location}</div>
                <div className="quote mt-1">“{view.evidence.quote}”</div>
              </div>
            )}
            {view.doc.layout === "page_line" ? (
              <PdfViewer url={api.fileUrl(id, view.doc.id)} page={view.page} boxes={view.boxes} />
            ) : (
              <p className="text-xs text-muted">
                Preview is available for PDFs. For this format the proof above gives the exact {view.doc.layout === "line" ? "line" : "paragraph"}.
              </p>
            )}
          </section>
        )}
      </aside>
    </div>
  );
}
