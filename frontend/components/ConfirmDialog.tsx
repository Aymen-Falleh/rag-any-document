"use client";

import { useEffect, useRef } from "react";

export type Confirmation = { title: string; body: string; action: string; run: () => Promise<void> };

/** Native modal for the two things that cannot be undone: deleting a session or a document. */
export function ConfirmDialog({ ask, onClose }: { ask: Confirmation | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (ask) ref.current?.showModal();
    else ref.current?.close();
  }, [ask]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="confirm-title"
      className="w-[min(26rem,calc(100vw-2rem))] rounded-xl bg-panel p-6 text-ink shadow-2xl"
    >
      {ask && (
        <>
          <h2 id="confirm-title" className="text-lg font-semibold [overflow-wrap:anywhere]">{ask.title}</h2>
          <p className="mt-2 text-sm text-muted">{ask.body}</p>
          <div className="mt-6 flex justify-end gap-2">
            <button onClick={onClose} className="rounded-lg px-4 py-2 text-sm font-medium hover:bg-accent-soft">
              Keep it
            </button>
            <button
              onClick={async () => {
                await ask.run();
                onClose();
              }}
              className="rounded-lg bg-danger px-4 py-2 text-sm font-medium text-paper hover:opacity-90"
            >
              {ask.action}
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}
