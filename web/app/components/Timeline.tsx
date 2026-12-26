import { clock, day, progress, type Order } from "../orders";

/** How far a paid order has come. A step without a time has not happened. */
export function Timeline({ steps }: { steps: Order["steps"] }) {
  return (
    <ol className="timeline" aria-label="Progress">
      {progress(steps).map(({ name, at }) => (
        <li key={name} className={at ? "is-done" : undefined}>
          <strong>{name}</strong>
          <span className="note">{at ? `${day(at)}, ${clock(at)}` : "Not yet"}</span>
        </li>
      ))}
    </ol>
  );
}
