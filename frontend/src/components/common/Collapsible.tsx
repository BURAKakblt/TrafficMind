import { useId, useState, type ReactNode } from "react";
import { Icon } from "./Icon";

interface Props {
  title: ReactNode;
  summary?: ReactNode;
  defaultOpen?: boolean;
  className?: string;
  children: ReactNode;
}

/**
 * Disclosure section.  The content stays mounted while closed (only hidden),
 * so form values and component state survive closing and reopening.
 */
export function Collapsible({ title, summary, defaultOpen = false, className, children }: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const id = useId();
  return (
    <div className={`collapsible ${open ? "is-open" : ""} ${className ?? ""}`}>
      <button type="button" className="collapsible__toggle" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <span className="collapsible__title">{title}</span>
        {summary && !open && <span className="collapsible__summary">{summary}</span>}
        <Icon name="chevron" className="collapsible__chevron" />
      </button>
      <div id={id} className="collapsible__body" hidden={!open}>
        {children}
      </div>
    </div>
  );
}
