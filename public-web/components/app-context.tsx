"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Mail, Send } from "lucide-react";
import { DEFAULT_APP, type App, type Notice } from "@/lib/app-config";

type State = { app: App; notices: Notice[] };

const Context = createContext<State>({ app: DEFAULT_APP, notices: [] });
const RECHECK_MS = 60_000;

/** Starts with what the page was made with, then takes the current state, also after a return to the tab. */
export function AppProvider({ initial, children }: { initial: State; children: ReactNode }) {
  const [state, setState] = useState(initial);

  useEffect(() => {
    let last = 0;
    async function check() {
      if (document.visibilityState === "hidden" || Date.now() - last < RECHECK_MS) return;
      last = Date.now();
      try {
        const res = await fetch("/app-state");
        if (!res.ok) return;
        const next: State = await res.json();
        // The same state keeps its identity, so nothing is drawn again.
        setState((now) => (JSON.stringify(now) === JSON.stringify(next) ? now : next));
      } catch {
        // Offline: keep what the page came with.
      }
    }
    void check();
    document.addEventListener("visibilitychange", check);
    return () => document.removeEventListener("visibilitychange", check);
  }, []);

  return <Context value={state}>{children}</Context>;
}

export const useApp = () => useContext(Context).app;
export const useNotices = () => useContext(Context).notices;

/** Shows its content unless the admin switched every one of these parts off. */
export function IfOn({ part, fallback = null, children }: { part: string | string[]; fallback?: ReactNode; children: ReactNode }) {
  const { hidden } = useApp();
  return [part].flat().every((p) => hidden.includes(p)) ? fallback : children;
}

export function ChannelLink({ className, label = "Telegram channel" }: { className: string; label?: string }) {
  return (
    <a href={useApp().channelUrl} target="_blank" rel="noopener noreferrer" className={className}>
      {className.includes("btn") && <Send aria-hidden="true" />}
      {label}
    </a>
  );
}

export function EmailLink({ label }: { label?: string }) {
  const { email } = useApp();
  return (
    <a href={`mailto:${email}`} className="btn">
      <Mail aria-hidden="true" />
      {label ?? email}
    </a>
  );
}
