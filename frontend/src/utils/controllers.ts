import type { ControllerInfo } from "../types/api";

/**
 * Turkish explanation of a backend `unavailable_reason`.  Availability itself
 * always comes from the backend (`available`); nothing here is keyed on a
 * controller id, so a DQN controller registered later becomes selectable
 * without frontend changes.
 */
export function unavailableText(controller: ControllerInfo): string | null {
  if (controller.available) return null;
  const reason = controller.unavailable_reason ?? "";
  if (reason.startsWith("not implemented yet")) {
    return "Henüz kullanılamıyor: DQN controller'ı ve eğitilmiş model backend'e kaydedilmedi.";
  }
  if (reason) return `Kullanılamıyor: ${reason}`;
  return "Kullanılamıyor.";
}

export function controllerName(controllers: ControllerInfo[] | undefined, id: string): string {
  return controllers?.find((c) => c.controller_id === id)?.display_name ?? id;
}

export function formatParam(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

/** One-line version of unavailableText for compact cards (full text goes in the tooltip). */
export function unavailableShort(controller: ControllerInfo): string | null {
  if (controller.available) return null;
  return (controller.unavailable_reason ?? "").startsWith("not implemented yet")
    ? "Eğitilmiş model henüz kayıtlı değil"
    : "Şu anda kullanılamıyor";
}
