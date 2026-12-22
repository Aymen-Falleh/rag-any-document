export type User = { id: string; username: string };
export type ChatSession = { id: string; title: string; created_at: string };
export type Doc = {
  id: string;
  filename: string;
  mime: string;
  layout: "page_line" | "paragraph" | "chapter_paragraph" | "line";
  status: "pending" | "processing" | "ready" | "failed";
  error: string | null;
  page_count: number;
  ocr_pages: number;
  progress: number;
  progress_note: string;
  summary: string | null;
  created_at: string;
};
export type Evidence = {
  n: number;
  document_id: string;
  filename: string;
  chunk_id: string;
  quote: string;
  page_start: number;
  line_start: number;
  page_end: number;
  line_end: number;
  location: string;
  layout: string;
  score: number;
  boxes: [number, number, number, number, number][];
};
export type Message = {
  id: number;
  role: "user" | "assistant";
  content: string;
  citations: Evidence[];
  created_at: string;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    credentials: "include",
    ...init,
    headers: init.body instanceof FormData ? init.headers : { "Content-Type": "application/json", ...init.headers },
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const api = {
  me: () => req<User>("/auth/me"),
  login: (username: string, password: string) =>
    req<User>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  register: (username: string, password: string) =>
    req<User>("/auth/register", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => req<void>("/auth/logout", { method: "POST" }),
  sessions: () => req<ChatSession[]>("/sessions"),
  createSession: (title = "New session") =>
    req<ChatSession>("/sessions", { method: "POST", body: JSON.stringify({ title }) }),
  renameSession: (id: string, title: string) =>
    req<ChatSession>(`/sessions/${id}`, { method: "PATCH", body: JSON.stringify({ title }) }),
  deleteSession: (id: string) => req<void>(`/sessions/${id}`, { method: "DELETE" }),
  documents: (sid: string) => req<Doc[]>(`/sessions/${sid}/documents`),
  upload: (sid: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<Doc>(`/sessions/${sid}/documents`, { method: "POST", body: fd });
  },
  deleteDocument: (sid: string, did: string) =>
    req<void>(`/sessions/${sid}/documents/${did}`, { method: "DELETE" }),
  fileUrl: (sid: string, did: string) => `/api/sessions/${sid}/documents/${did}/file`,
  messages: (sid: string) => req<Message[]>(`/sessions/${sid}/messages`),
};

export type ChatEvent =
  | { type: "status"; stage: string; query?: string }
  | { type: "token"; text: string }
  | { type: "evidence"; items: Evidence[] }
  | { type: "done"; message_id: number; provider: string | null }
  | { type: "error"; message: string };

/** POST a chat message and parse the SSE stream incrementally. */
export async function streamChat(
  sid: string,
  message: string,
  onEvent: (e: ChatEvent) => void,
  signal?: AbortSignal,
) {
  const res = await fetch(`/api/sessions/${sid}/chat`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
    signal,
  });
  if (!res.ok || !res.body) throw new ApiError(res.status, "Chat request failed");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const data = block.split("\n").find((l) => l.startsWith("data: "));
      if (data) onEvent(JSON.parse(data.slice(6)));
    }
  }
}
