import { useCallback, useState, type ReactElement } from "react";
import { Card } from "./Card";
import { ChartFrame } from "./ChartFrame";
import { Icon } from "./Icon";
import { Modal } from "./Modal";

interface Props {
  title: string;
  subtitle?: string;
  height?: number;
  className?: string;
  /** Rendered once in the card and again, larger, in the expanded view. */
  chart: () => ReactElement;
  footer?: ReactElement | null;
}

/** Chart card with an "expand" button that opens the same live chart in a large dialog. */
export function ChartCard({ title, subtitle, height = 220, className, chart, footer }: Props) {
  const [expanded, setExpanded] = useState(false);
  const close = useCallback(() => setExpanded(false), []);
  return (
    <Card
      title={title}
      subtitle={subtitle}
      className={`chart-card ${className ?? ""}`}
      actions={
        <button type="button" className="icon-btn" onClick={() => setExpanded(true)} aria-label={`${title} grafiğini büyüt`} title="Büyüt">
          <Icon name="expand" />
        </button>
      }
    >
      <ChartFrame height={height}>{chart()}</ChartFrame>
      {footer}
      {expanded && (
        <Modal title={title} subtitle={subtitle} onClose={close}>
          <ChartFrame height={Math.max(360, Math.round(window.innerHeight * 0.62))}>{chart()}</ChartFrame>
        </Modal>
      )}
    </Card>
  );
}
