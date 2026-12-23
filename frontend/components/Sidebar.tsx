"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, type ChatSession, type User } from "@/lib/api";
import type { Confirmation } from "./ConfirmDialog";
import { Icon } from "./Icons";

export function Sidebar({
  user,
  sessions,
  activeId,
  onChange,
  onClose,
  onConfirm,
}: {
  user: User | null;
  sessions: ChatSession[];
  activeId: string;
  onChange: () => void;
  onClose: () => void;
  onConfirm: (c: Confirmation) => void;
}) {
  const router = useRouter();
  const [editing, setEditing] = useState<string | null>(null);

  async function create() {
    const s = await api.createSession();
    onChange();
    router.push(`/sessions/${s.id}`);
  }

  async function rename(s: ChatSession, value: string) {
    setEditing(null);
    const title = value.trim();
    if (title && title !== s.title) {
      await api.renameSession(s.id, title);
      onChange();
    }
  }

  const tool = "hidden size-8 shrink-0 place-items-center rounded-md hover:bg-line group-focus-within:grid group-hover:grid pointer-coarse:grid";

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-line bg-panel" aria-label="Sessions">
      <div className="flex h-14 items-center justify-between pl-5 pr-2">
        <span className="font-serif text-lg font-semibold tracking-[-0.01em]">Docs with proof</span>
        <button onClick={onClose} aria-label="Hide sessions" className="grid size-9 place-items-center rounded-lg text-muted hover:bg-accent-soft hover:text-accent">
          <Icon name="panel" />
        </button>
      </div>
      <div className="px-3 pb-3 pt-1">
        <button
          onClick={create}
          className="flex w-full items-center gap-2 rounded-lg bg-accent-soft px-3 py-2.5 text-[15px] font-medium text-accent transition-colors hover:bg-accent hover:text-accent-ink"
        >
          <Icon name="plus" />
          New session
        </button>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {sessions.map((s) => (
          <div
            key={s.id}
            className={`group flex min-h-10 items-center rounded-lg pr-1 text-[15px] ${
              s.id === activeId ? "bg-paper font-medium shadow-[inset_0_0_0_1px_var(--line)]" : "text-muted hover:bg-paper hover:text-ink"
            }`}
          >
            {editing === s.id ? (
              <input
                autoFocus
                aria-label="Session name"
                defaultValue={s.title}
                maxLength={120}
                onFocus={(e) => e.target.select()}
                onBlur={(e) => rename(s, e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") e.currentTarget.blur();
                  if (e.key === "Escape") {
                    e.currentTarget.value = s.title;
                    e.currentTarget.blur();
                  }
                }}
                className="m-1 w-full rounded-md bg-panel px-2 py-1"
              />
            ) : (
              <>
                <Link href={`/sessions/${s.id}`} aria-current={s.id === activeId ? "page" : undefined} className="min-w-0 flex-1 truncate rounded-lg px-3 py-2">
                  {s.title}
                </Link>
                <button onClick={() => setEditing(s.id)} className={tool} aria-label={`Rename ${s.title}`}>
                  <Icon name="pencil" size={16} />
                </button>
                <button
                  onClick={() =>
                    onConfirm({
                      title: `Delete “${s.title}”?`,
                      body: "Its documents and conversation are deleted too. This cannot be undone.",
                      action: "Delete session",
                      run: async () => {
                        await api.deleteSession(s.id);
                        onChange();
                        if (s.id === activeId) router.push("/");
                      },
                    })
                  }
                  className={`${tool} hover:text-danger`}
                  aria-label={`Delete ${s.title}`}
                >
                  <Icon name="trash" size={16} />
                </button>
              </>
            )}
          </div>
        ))}
      </nav>
      <div className="flex items-center justify-between gap-2 border-t border-line py-2 pl-5 pr-3 text-sm">
        <span className="truncate font-medium">{user?.username}</span>
        <button
          onClick={async () => {
            await api.logout();
            router.replace("/login");
          }}
          className="flex shrink-0 items-center gap-1.5 rounded-lg px-2 py-2 text-muted hover:bg-accent-soft hover:text-accent"
        >
          <Icon name="out" size={16} />
          Sign out
        </button>
      </div>
    </aside>
  );
}
