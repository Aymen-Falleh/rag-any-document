"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { api } from "@/lib/api";

export default function Home() {
  const router = useRouter();
  useEffect(() => {
    api
      .me()
      .then(() => api.sessions())
      .then(async (list) => {
        const s = list[0] ?? (await api.createSession());
        router.replace(`/sessions/${s.id}`);
      })
      .catch(() => router.replace("/login"));
  }, [router]);
  return <div className="grid h-full place-items-center text-muted"><span className="reading">Opening your sessions…</span></div>;
}
