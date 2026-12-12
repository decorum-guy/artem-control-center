import { useId, type ReactNode } from "react";
import { Icon } from "../../icons";

export function CollapsibleGroup({
  label,
  detail,
  children,
  open,
  onToggle,
  testId
}: {
  label: string;
  detail: string;
  children: ReactNode;
  open: boolean;
  onToggle: () => void;
  testId?: string;
}) {
  const bodyId = useId();
  return (
    <section className={`collapsible-group${open ? " collapsible-group--open" : ""}`} data-testid={testId}>
      <button
        type="button"
        className="collapsible-group__summary"
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={onToggle}
      >
        <span className="collapsible-group__copy">
          <strong>{label}</strong>
          <span>{detail}</span>
        </span>
        <span className="collapsible-group__disclosure" aria-hidden="true"><Icon name="chevron-down" /></span>
      </button>
      <div id={bodyId} className="collapsible-group__body" hidden={!open}>{open && children}</div>
    </section>
  );
}
