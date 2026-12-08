import { MISSING } from "../../utils/format";
import { Icon, type IconName } from "./Icon";

interface Props {
  icon: IconName;
  label: string;
  value: string;
  unit?: string;
  scope: string;
  human?: boolean;
  hint?: string;
}

/** Compact headline metric. "—" means not measurable (never shown as 0). */
export function Kpi({ icon, label, value, unit, scope, human = false, hint }: Props) {
  const missing = value === MISSING;
  return (
    <div className={`kpi ${human ? "kpi--human" : ""} ${missing ? "is-missing" : ""}`} title={hint}>
      <div className="kpi__top">
        <span className="kpi__icon"><Icon name={icon} size={15} /></span>
        <span className="kpi__label">{label}</span>
      </div>
      <div className="kpi__value">
        {value}
        {unit && !missing && <span className="kpi__unit">{unit}</span>}
      </div>
      <div className="kpi__scope">{scope}</div>
    </div>
  );
}
