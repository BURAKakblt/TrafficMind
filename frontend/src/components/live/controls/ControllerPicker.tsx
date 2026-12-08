import type { ControllerInfo } from "../../../types/api";
import { unavailableText } from "../../../utils/controllers";
import { Badge } from "../../common/Badge";

interface Props {
  controllers: ControllerInfo[];
  value: string;
  onChange: (id: string) => void;
  disabled: boolean;
}

/** Controller cards from GET /api/controllers; unavailable ones are shown but cannot be chosen. */
export function ControllerPicker({ controllers, value, onChange, disabled }: Props) {
  return (
    <div className="ctrl-picker" role="radiogroup" aria-label="Kontrol algoritması">
      {controllers.map((c) => {
        const selected = c.controller_id === value;
        const reason = unavailableText(c);
        return (
          <button
            key={c.controller_id}
            type="button"
            role="radio"
            aria-checked={selected}
            aria-disabled={!c.available || disabled}
            disabled={!c.available || disabled}
            className={`ctrl-option ${selected ? "is-selected" : ""} ${c.available ? "" : "is-unavailable"}`}
            onClick={() => onChange(c.controller_id)}
            title={c.unavailable_reason ?? c.description}
          >
            <span className="ctrl-option__head">
              <span className="ctrl-option__name">{c.display_name}</span>
              {c.available ? <Badge tone="ok">Kullanılabilir</Badge> : <Badge tone="muted">Pasif</Badge>}
            </span>
            <span className="ctrl-option__desc">{c.description}</span>
            {reason && <span className="ctrl-option__reason">{reason}</span>}
          </button>
        );
      })}
    </div>
  );
}
