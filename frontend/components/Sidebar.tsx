"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, type ChatSession, type User } from "@/lib/api";

export function Sidebar({
  user,
  sessions,
  activeId,
  onChange,
}: {
  user: User | null;
  sessions: ChatSession[];
  activeId: string;
  onChange: () => void;
}) {
  const router = useRouter();

  async function create() {
    const s = await api.createSession();
    onChange();
    router.push(`/sessions/${s.id}`);
  }

  async function rename(s: ChatSession) {
    const title = window.prompt("Rename session", s.title)?.trim();
    if (title) {
      await api.renameSession(s.id, title);
      onChange();
    }
  }

  async function remove(s: ChatSession) {
    if (!window.confirm(`Delete "${s.title}" and its documents?`)) return;
    await api.deleteSession(s.id);
    onChange();
    if (s.id === activeId) router.push("/");
  }

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-line bg-panel">
      <div className="p-4">
        <div className="font-serif text-lg">Docs with proof</div>
        <button
          onClick={create}
          className="mt-3 w-full rounded-md border border-line px-3 py-1.5 text-sm hover:border-accent hover:text-accent"
        >
          + New session
        </button>
      </div>
      <nav className="flex-1 overflow-y-auto px-2">
        {sessions.map((s) => (
          <div
            key={s.id}
            className={`group flex items-center rounded-md px-2 text-sm ${
              s.id === activeId ? "bg-accent-soft text-accent" : "hover:bg-bg"
            }`}
          >
            <Link href={`/sessions/${s.id}`} className="flex-1 truncate py-2">
              {s.title}
            </Link>
            <button onClick={() => rename(s)} className="hidden px-1 text-muted group-hover:block" title="Rename">
              ✎
            </button>
            <button onClick={() => remove(s)} className="hidden px-1 text-muted group-hover:block" title="Delete">
              ×
            </button>
          </div>
        ))}
      </nav>
      <div className="flex items-center justify-between border-t border-line p-4 text-sm text-muted">
        <span className="truncate">{user?.username}</span>
        <button
          onClick={async () => {
            await api.logout();
            router.replace("/login");
          }}
          className="hover:text-ink"
        >
          Sign out
        </button>
      </div>
    </aside>
  );
}
