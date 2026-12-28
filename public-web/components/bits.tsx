import Link from "next/link";
import { ExternalLink } from "lucide-react";
import { formatDayBn } from "@/lib/dates";
import { IfOn } from "./app-context";
import { RESULT_LABELS, type Result } from "@/lib/eligibility";

// Small pieces used by both server and client components.

/** OMR answer bubble: filled, half or empty. `label={false}` when the words stand next to it. */
export function Bubble({ result, small, label = true }: { result: Result; small?: boolean; label?: boolean }) {
  return (
    <span className={`omr ${result} ${small ? "sm" : ""}`}>
      {label && <span className="sr-only">{RESULT_LABELS[result]}</span>}
    </span>
  );
}

/** Stands next to a fee, rule or result that no official notice backs yet. */
export const Unchecked = () => <span className="block text-sm font-semibold text-warn">অফিসিয়াল বিজ্ঞপ্তির সাথে মেলানো হয়নি</span>;

/** The first two written characters; older browsers without Segmenter get two code points. */
const initials = (name: string) =>
  ("Segmenter" in Intl ? [...new Intl.Segmenter("bn").segment(name)].map((s) => s.segment) : [...name]).slice(0, 2).join("");

export function Logo({ src, name, size = "" }: { src: string | null; name: string; size?: "" | "sm" | "lg" | "xl" }) {
  return (
    <span className={`logo ${size}`} aria-hidden="true">
      {src ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt="" loading="lazy" />
      ) : (
        <b>{initials(name)}</b>
      )}
    </span>
  );
}

export function Ext({ href, children, className = "link link-row" }: { href: string; children: React.ReactNode; className?: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={className}>
      {children}
      <ExternalLink size={15} aria-hidden="true" />
      <span className="sr-only">(opens in new tab)</span>
    </a>
  );
}

export function PageHead({ title, sub, children }: { title: string; sub?: string; children?: React.ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <h1 className="page-title">{title}</h1>
        {sub && <p className="page-sub">{sub}</p>}
      </div>
      {children}
    </div>
  );
}

export function Section({ title, link, id, children }: { title: string; link?: { href: string; label: string }; id?: string; children: React.ReactNode }) {
  return (
    <section className="section" id={id}>
      <div className="section-head">
        <h2>{title}</h2>
        {link && (
          <IfOn part={link.href}>
            <Link href={link.href} className="link">
              {link.label}
            </Link>
          </IfOn>
        )}
      </div>
      {children}
    </section>
  );
}

/** Ticket-shaped placeholders, so the page keeps its shape while dates load. */
export const Loading = () => (
  <div className="loading" role="status">
    <span className="sr-only">Loading…</span>
    <div className="tickets" aria-hidden="true">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="skel" />
      ))}
    </div>
  </div>
);

/** The exam-ticket date stub. */
export function Stub({ iso, children }: { iso: string; children?: React.ReactNode }) {
  const d = formatDayBn(iso);
  return (
    <div className="ticket-stub">
      {children}
      <div className="ticket-day">{d.day}</div>
      <div className="ticket-mon">{d.month}</div>
      <div className="ticket-wd">{d.weekday}</div>
    </div>
  );
}

export function Ticket({
  href,
  iso,
  title,
  logo,
  meta,
  saved,
}: {
  href: string;
  iso: string;
  title: string;
  logo?: React.ReactNode;
  meta?: React.ReactNode;
  saved?: boolean;
}) {
  return (
    <Link href={href} className={`ticket ${saved ? "saved" : ""}`}>
      <Stub iso={iso} />
      <div className="ticket-body">
        <div className="ticket-top">
          {logo}
          <div className="ticket-name">{title}</div>
        </div>
        <div className="ticket-meta">{meta}</div>
      </div>
    </Link>
  );
}
