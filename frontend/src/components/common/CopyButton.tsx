import { useEffect, useState } from "react";
import { Icon } from "./Icon";

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Fallback for non-secure contexts.
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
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
      {state === "done" ? "Kopyalandı" : state === "failed" ? "Kopyalanamadı" : label}
      <span className="sr-only" aria-live="polite">{state === "done" ? "Komut panoya kopyalandı" : ""}</span>
    </button>
  );
}
