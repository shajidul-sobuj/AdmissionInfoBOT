import { ChannelLink } from "./app-context";

export function EmptyState({
  title,
  body,
  loadError,
  titleAs: Title = "p",
  children,
}: {
  title: string;
  body: string;
  /** Marks a data-load failure; the service worker never caches pages containing it. */
  loadError?: boolean;
  /** Page-level states (404, error) use "h1" so the page still has one. */
  titleAs?: "p" | "h1";
  children?: React.ReactNode;
}) {
  return (
    <div className="empty" {...(loadError ? { "data-load-error": "true" } : {})}>
      <Title>
        <strong>{title}</strong>
      </Title>
      <p>{body}</p>
      <div className="mt-3 flex flex-wrap justify-center gap-2">
        {children}
        <ChannelLink className="btn" />
      </div>
    </div>
  );
}

export function LoadError() {
  return (
    <EmptyState
      loadError
      title="তথ্য আনা যায়নি"
      body="একটু পরে পেজটা আবার খোলো। জরুরি হলে চ্যানেলে দেখে নাও।"
    />
  );
}
