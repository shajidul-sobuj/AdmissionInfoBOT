"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Megaphone, X } from "lucide-react";
import { headingNotices, nextPopup, type Notice } from "@/lib/app-config";
import { dhakaToday } from "@/lib/dates";
import { markSeen, useSeen } from "@/lib/use-seen";
import { useApp, useNotices } from "./app-context";
import { Ext } from "./bits";
import { EmptyState } from "./empty-state";

function NoticeLink({ n, className, onClick }: { n: Notice; className: string; onClick?: () => void }) {
  if (!n.href) return null;
  const label = n.linkLabel ?? "Read more";
  return n.href.startsWith("/") ? (
    <Link href={n.href} className={className} onClick={onClick}>
      {label}
    </Link>
  ) : (
    <Ext href={n.href} className={className}>
      {label}
    </Ext>
  );
}

function Picture({ src }: { src: string }) {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt="" className="notice-img" referrerPolicy="no-referrer" />;
}

/** Notices and ads at the top of every page. The server draws them all; closed ones go at hydration. */
function HeadingNotices() {
  const { notices } = useNotices();
  const seen = useSeen();
  // The clock is read in the browser only, never while the server draws the page.
  const now = seen && new Date();
  const shown = now ? headingNotices(notices, seen, dhakaToday(now), now.getTime()) : notices.filter((n) => n.place === "heading").slice(0, 3);
  return shown.map((n) => (
    <section key={n.id} aria-label={n.ad ? "Ad" : "Notice"} className={`notice-bar no-print ${seen ? "" : "unchecked"}`}>
      {n.image ? <Picture src={n.image} /> : <Megaphone aria-hidden="true" />}
      <div>
        <b>
          {n.ad && <span className="pill plain pill-muted">Ad</span>} {n.title}
        </b>
        {n.body && <p>{n.body}</p>}
        <NoticeLink n={n} className="link link-row" />
      </div>
      <button type="button" className="icon-btn" aria-label={`Close: ${n.title}`} onClick={() => markSeen(n.id, dhakaToday(new Date()))}>
        <X aria-hidden="true" />
      </button>
    </section>
  ));
}

/** The page with the admin's notices on top, or only a message in maintenance mode. */
export function SiteBody({ children }: { children: React.ReactNode }) {
  const { maintenance, maintenanceText } = useApp();
  if (maintenance) {
    // Marked as a load error, so an offline copy of the real page is kept.
    return <EmptyState loadError titleAs="h1" title="সাইটে কাজ চলছে" body={maintenanceText || "একটু পরে আবার এসো। জরুরি খবর চ্যানেলে পাবে।"} />;
  }
  return (
    <>
      <HeadingNotices />
      {children}
    </>
  );
}

/** At most one popup per visit to the site, a moment after the page is ready. */
export function PopupNotice() {
  const { notices, checked } = useNotices();
  const { maintenance } = useApp();
  const ref = useRef<HTMLDialogElement>(null);
  const [popup, setPopup] = useState<Notice | null>(null);
  const seen = useSeen();
  const latest = useRef(seen);
  useEffect(() => {
    latest.current = seen;
  }, [seen]);

  useEffect(() => {
    if (popup || maintenance || !checked) return;
    // Tries again while the student is typing or has another window of the site open.
    const tick = setInterval(() => {
      if (document.querySelector("dialog[open]") || document.activeElement?.matches("input, select, textarea")) return;
      clearInterval(tick);
      const now = new Date();
      setPopup(nextPopup(notices, latest.current ?? {}, dhakaToday(now), now.getTime()));
    }, 1200);
    return () => clearInterval(tick);
  }, [notices, popup, maintenance, checked]);

  useEffect(() => {
    if (!popup || !ref.current || ref.current.open) return;
    ref.current.showModal();
    markSeen(popup.id, dhakaToday(new Date()));
  }, [popup]);

  const close = () => ref.current?.close();
  if (!popup) return null;
  return (
    <dialog ref={ref} aria-labelledby="popup-h" className="popup" onClick={(e) => e.target === ref.current && close()}>
      <div className="sheet-head">
        <span className={`pill plain ${popup.ad ? "pill-muted" : "pill-brand"}`}>{popup.ad ? "Ad" : "Notice"}</span>
        <button type="button" className="icon-btn" onClick={close} aria-label="Close">
          <X aria-hidden="true" />
        </button>
      </div>
      {popup.image && <Picture src={popup.image} />}
      <h2 id="popup-h">{popup.title}</h2>
      {popup.body && <p>{popup.body}</p>}
      <NoticeLink n={popup} className="btn btn-primary" onClick={close} />
    </dialog>
  );
}
