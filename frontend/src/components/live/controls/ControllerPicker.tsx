import type { ControllerInfo } from "../../../types/api";
import { unavailableShort, unavailableText } from "../../../utils/controllers";
import { Icon } from "../../common/Icon";

interface Props {
  controllers: ControllerInfo[];
  value: string;
  onChange: (id: string) => void;
  disabled: boolean;
}

/**
 * Compact controller cards from GET /api/controllers.  Availability is read
 * from the backend only, so a newly registered DQN becomes selectable
 * without frontend changes.
 */
export function ControllerPicker({ controllers, value, onChange, disabled }: Props) {
  return (
    <div className="ctrl-picker" role="radiogroup" aria-label="Kontrol algoritması">
      {controllers.map((c) => {
        const selected = c.controller_id === value;
        const reason = unavailableText(c);
        return (
          <button
            key={c.controller_id}
              data-controller={c.controller_id}
            type="button"
            role="radio"
            aria-checked={selected}
            aria-disabled={!c.available || disabled}
            disabled={!c.available || disabled}
            className={`ctrl-option ${selected ? "is-selected" : ""} ${c.available ? "" : "is-unavailable"}`}
            onClick={() => onChange(c.controller_id)}
            title={reason ?? c.description}
          >
            <span className="ctrl-option__head">
              <span className="ctrl-option__name">{c.display_name}</span>
              {!c.available && <Icon name="lock" size={13} className="ctrl-option__lock" />}
              {selected && c.available && <Icon name="check" size={14} className="ctrl-option__check" />}
            </span>
            <span className="ctrl-option__desc">{c.available ? c.description : c.unavailable_reason || unavailableShort(c)}</span>
          </button>
        );
      })}
    </div>
  );
}
