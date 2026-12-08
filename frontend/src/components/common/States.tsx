import type { ReactNode } from "react";
import { errorDetail, errorMessage } from "../../services/errors";

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <div className="empty__title">{title}</div>
      {children && <div className="empty__body">{children}</div>}
    </div>
  );
}

export function ErrorMessage({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (!error) return null;
  const detail = errorDetail(error);
  return (
    <div className="alert alert--danger" role="alert">
      <div>
        <strong>{errorMessage(error)}</strong>
        {detail && <div className="alert__detail">Sunucu yanıtı: {detail}</div>}
      </div>
      {onRetry && (
        <button type="button" className="btn btn--ghost btn--sm" onClick={onRetry}>
          Tekrar dene
        </button>
      )}
    </div>
  );
}

export function Loading({ label = "Yükleniyor…" }: { label?: string }) {
  return <div className="loading">{label}</div>;
}
