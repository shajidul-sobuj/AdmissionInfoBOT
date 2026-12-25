"use client";

import { createContext, startTransition, useContext, useEffect, useState, type ReactNode } from "react";
import { ExternalLink, Mail, Send } from "lucide-react";
import { DEFAULT_APP, type App, type Notice } from "@/lib/app-config";

type State = { app: App; notices: Notice[] };

const Context = createContext<State & { checked: boolean }>({ app: DEFAULT_APP, notices: [], checked: false });
const RECHECK_MS = 60_000;

/** Starts with what the page was made with, then takes the current state, also after a return to the tab. */
export function AppProvider({ initial, children }: { initial: State; children: ReactNode }) {
  const [state, setState] = useState(initial);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    let last = 0;
    async function check() {
      if (document.visibilityState === "hidden" || Date.now() - last < RECHECK_MS) return;
      last = Date.now();
      try {
        const res = await fetch("/app-state", { signal: AbortSignal.timeout(6000) });
        if (!res.ok) return;
        const next: State | null = await res.json();
        if (!next) return;
        // The same state keeps its identity, so nothing is drawn again. As a transition, it never sends
        // a page that is still coming in back to its loading state.
        startTransition(() => setState((now) => (JSON.stringify(now) === JSON.stringify(next) ? now : next)));
      } catch {
        // Offline: keep what the page came with.
      } finally {
        startTransition(() => setChecked(true));
      }
    }
    void check();
    document.addEventListener("visibilitychange", check);
    return () => document.removeEventListener("visibilitychange", check);
  }, []);

  return <Context value={{ ...state, checked }}>{children}</Context>;
}

export const useApp = () => useContext(Context).app;
/** `checked` turns true once the current state was asked for, whether or not it came. */
export const useNotices = () => useContext(Context);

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
      {className === "link link-row" && <ExternalLink size={15} aria-hidden="true" />}
      <span className="sr-only">(opens in new tab)</span>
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
