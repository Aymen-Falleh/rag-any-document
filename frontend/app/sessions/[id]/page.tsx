"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Chat } from "@/components/Chat";
import { ConfirmDialog, type Confirmation } from "@/components/ConfirmDialog";
import { Desk, type View } from "@/components/Desk";
import { Icon } from "@/components/Icons";
import { Sidebar } from "@/components/Sidebar";
import { api, ApiError, type ChatSession, type Doc, type Evidence, type Message, type User } from "@/lib/api";

export default function SessionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [view, setView] = useState<View | null>(null);
  const [rail, setRail] = useState(false); // drawer below lg, column above
  const [desk, setDesk] = useState(false); // small screens show one side at a time
  const [error, setError] = useState("");
  const [drag, setDrag] = useState(false);
  const [confirm, setConfirm] = useState<Confirmation | null>(null);
  const depth = useRef(0);

  const loadSessions = useCallback(() => api.sessions().then(setSessions), []);
  const loadDocs = useCallback(() => api.documents(id).then(setDocs), [id]);
  const closeConfirm = useCallback(() => setConfirm(null), []);

  useEffect(() => {
    setRail(window.innerWidth >= 1440 && localStorage.getItem("rail") !== "closed");
  }, []);
  function toggleRail(open: boolean) {
    setRail(open);
    if (window.innerWidth >= 1024) localStorage.setItem("rail", open ? "open" : "closed");
  }

  useEffect(() => {
    // never show the previous session's content while the next one loads
    setView(null);
    setError("");
    setDocs([]);
    setMessages([]);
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

  const refresh = useCallback(() => {
    loadDocs();
    loadSessions(); // the first upload renames the session
  }, [loadDocs, loadSessions]);

  const upload = useCallback(
    async (files: FileList | null) => {
      if (!files?.length) return;
      setError("");
      setDesk(true);
      for (const f of Array.from(files)) {
        try {
          const d = await api.upload(id, f);
          setView((v) => ({ docId: d.id, page: 1, boxes: [], key: (v?.key ?? 0) + 1 }));
        } catch (e) {
          setError(`${f.name}: ${e instanceof Error ? e.message : "upload failed"}`);
        }
        refresh();
      }
    },
    [id, refresh],
  );

  // the whole window accepts files
  useEffect(() => {
    const files = (e: DragEvent) => !!e.dataTransfer?.types.includes("Files");
    const enter = (e: DragEvent) => {
      if (files(e) && ++depth.current === 1) setDrag(true);
    };
    const leave = (e: DragEvent) => {
      if (files(e) && --depth.current <= 0) {
        depth.current = 0;
        setDrag(false);
      }
    };
    const over = (e: DragEvent) => files(e) && e.preventDefault();
    const drop = (e: DragEvent) => {
      if (!files(e)) return;
      e.preventDefault();
      depth.current = 0;
      setDrag(false);
      upload(e.dataTransfer!.files);
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragleave", leave);
    window.addEventListener("dragover", over);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("dragover", over);
      window.removeEventListener("drop", drop);
    };
  }, [upload]);

  function openEvidence(e: Evidence) {
    if (!docs.some((d) => d.id === e.document_id)) {
      setError(`${e.filename} is no longer in this session, so its page cannot be opened.`);
      setDesk(true);
      return;
    }
    setError("");
    setView((v) => ({ docId: e.document_id, page: e.page_start, boxes: e.boxes, evidence: e, key: (v?.key ?? 0) + 1 }));
    setDesk(true);
  }

  const title = sessions.find((s) => s.id === id)?.title ?? "";

  return (
    <div className="flex h-dvh overflow-hidden">
      {rail && (
        <>
          <div onClick={() => toggleRail(false)} className="fixed inset-0 z-20 bg-[rgb(8_26_20/0.5)] lg:hidden" />
          <div className="fixed inset-y-0 left-0 z-30 lg:static lg:z-auto">
            <Sidebar
              user={user}
              sessions={sessions}
              activeId={id}
              onChange={loadSessions}
              onClose={() => toggleRail(false)}
              onConfirm={setConfirm}
            />
          </div>
        </>
      )}
      <main className={`min-w-0 flex-1 flex-col lg:flex lg:basis-0 ${desk ? "hidden" : "flex"}`}>
        <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line px-3">
          {!rail && (
            <button onClick={() => toggleRail(true)} aria-label="Show sessions" className="grid size-10 place-items-center rounded-lg text-muted hover:bg-accent-soft hover:text-accent">
              <Icon name="menu" />
            </button>
          )}
          <span className="min-w-0 flex-1 truncate px-1 font-medium">{title}</span>
          <button onClick={() => setDesk(true)} className="flex h-10 shrink-0 items-center gap-1.5 rounded-lg bg-accent-soft px-3 text-sm font-medium text-accent lg:hidden">
            <Icon name="page" size={16} />
            {docs.length ? "Document" : "Add document"}
          </button>
        </header>
        <div className="min-h-0 flex-1">
          <Chat key={id} sid={id} initial={messages} docs={docs} active={view?.evidence ?? null} onOpenEvidence={openEvidence} />
        </div>
      </main>
      <div className={`min-w-0 flex-1 lg:block lg:basis-0 lg:grow-[1.12] ${desk ? "block" : "hidden"}`}>
        <Desk
          sid={id}
          docs={docs}
          view={view}
          error={error}
          onOpen={(d) => setView((v) => ({ docId: d.id, page: 1, boxes: [], key: (v?.key ?? 0) + 1 }))}
          onUpload={upload}
          onChange={refresh}
          onBack={() => setDesk(false)}
          onConfirm={setConfirm}
        />
      </div>
      {drag && (
        <div className="pointer-events-none fixed inset-0 z-40 grid place-items-center bg-[rgb(22_59_50/0.93)] text-desk-ink">
          <div className="settle text-center">
            <div className="sheet mx-auto grid h-44 w-32 rotate-2 place-items-center text-[#17594a]">
              <Icon name="plus" size={40} />
            </div>
            <p className="mt-8 font-serif text-3xl">Drop it on the desk</p>
          </div>
        </div>
      )}
      <ConfirmDialog ask={confirm} onClose={closeConfirm} />
    </div>
  );
}
