import { formatDayBn } from "@/lib/dates";

const text = (v: string | null) => (v === null ? "ছিল না" : /^\d{4}-\d{2}-\d{2}$/.test(v) ? formatDayBn(v).full : v);

/** A changed date: the old one struck through, then the new one. */
export function Change({ from, to }: { from: string | null; to: string | null }) {
  return (
    <p className="diff">
      <span className="sr-only">আগে</span>
      <s>{text(from)}</s>
      <span className="muted">এখন</span>
      <ins>{text(to)}</ins>
    </p>
  );
}
