import { Form } from "react-router";

type Props = { label: string; hint: string; start: string; keep?: Record<string, string> };

/** A search box for a staff list. */
export function Finder({ label, hint, start, keep = {} }: Props) {
  return (
    <Form className="search" role="search" key={start}>
      {Object.entries(keep).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <input type="search" name="find" aria-label={label} placeholder={hint} defaultValue={start} />
      <button type="submit" aria-label="Search">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="m15.5 15.5 5 5" />
        </svg>
      </button>
    </Form>
  );
}
