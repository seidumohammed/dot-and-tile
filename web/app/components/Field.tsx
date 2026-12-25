import { type InputHTMLAttributes, type ReactNode, useEffect, useRef } from "react";

type Shared = {
  name: string;
  /** Needed when two forms on a page have a field with the same name. */
  id?: string;
  label: ReactNode;
  hint?: string;
  problem?: string;
};

/** The label, hint and problem around a control, and what ties them to it. */
function around({ name, id = name, label, hint, problem }: Shared, control: (ties: object) => ReactNode) {
  const notes = [hint && `${id}-hint`, problem && `${id}-problem`].filter(Boolean);
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint && (
        <p className="note" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {control({
        id,
        name,
        "aria-invalid": problem ? true : undefined,
        "aria-describedby": notes.join(" ") || undefined,
      })}
      {problem && (
        <p className="problem" id={`${id}-problem`}>
          {problem}
        </p>
      )}
    </div>
  );
}

export function Field({
  name,
  id,
  label,
  hint,
  problem,
  ...input
}: Shared & InputHTMLAttributes<HTMLInputElement>) {
  return around({ name, id, label, hint, problem }, (ties) => <input {...ties} {...input} />);
}

export function TextArea({ start, ...shared }: Shared & { start?: string }) {
  return around(shared, (ties) => <textarea {...ties} rows={4} defaultValue={start} />);
}

type SelectProps = Shared & {
  start?: string;
  empty: string;
  choices: { slug: string; name: string }[];
};

export function Select({ start = "", empty, choices, ...shared }: SelectProps) {
  return around(shared, (ties) => (
    <select {...ties} defaultValue={start}>
      <option value="">{empty}</option>
      {choices.map(({ slug, name }) => (
        <option key={slug} value={slug}>
          {name}
        </option>
      ))}
    </select>
  ));
}

/** A problem with the form as a whole. */
export function FormProblem({ children }: { children?: string }) {
  if (!children) return null;
  return (
    <p className="problem" role="alert">
      {children}
    </p>
  );
}

/** After a refused form, move to the first field that needs attention. */
export function useFirstProblem(problems: Record<string, string> | undefined) {
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (problems) form.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus();
  }, [problems]);
  return form;
}
