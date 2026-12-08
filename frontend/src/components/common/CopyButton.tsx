import { useEffect, useState } from "react";
import { Icon } from "./Icon";

/** Clipboard API first, then the legacy textarea fallback; never throws. */
async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Non-secure context, missing permission or unfocused document.
  }
  const area = document.createElement("textarea");
  try {
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    area.remove();
  }
}

export function CopyButton({ text, label = "Kopyala" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const t = setTimeout(() => setState("idle"), 2000);
    return () => clearTimeout(t);
  }, [state]);
  return (
    <button type="button" className="btn btn--sm" onClick={async () => setState((await copyText(text)) ? "done" : "failed")}>
      <Icon name={state === "done" ? "check" : "copy"} />
      {state === "done" ? "Kopyalandı" : state === "failed" ? "Kopyalanamadı; elle seçin" : label}
      <span className="sr-only" aria-live="polite">
        {state === "done" ? "Komut panoya kopyalandı" : state === "failed" ? "Kopyalanamadı; komutu elle seçip kopyalayın" : ""}
      </span>
    </button>
  );
}
