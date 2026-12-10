import type { ReactNode } from "react";

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="panel animate-pulse muted">
      {label}…
    </div>
  );
}

export function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="panel">
      <h2 className="font-semibold">{title}</h2>
      <div className="muted mt-1">{children}</div>
    </div>
  );
}

export function ErrorState({
  message,
  requestId,
  onRetry,
}: {
  message: string;
  requestId?: string;
  onRetry?: () => void;
}) {
  return (
    <div role="alert" className="panel" style={{ borderColor: "var(--critical)" }}>
      <p style={{ color: "var(--critical)" }}>{message}</p>
      {requestId && <p className="muted text-sm">Request ID: {requestId}</p>}
      {onRetry && (
        <button type="button" className="btn mt-3" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}
