import { type InputHTMLAttributes, useEffect, useRef } from "react";

type Props = InputHTMLAttributes<HTMLInputElement> & {
  name: string;
  label: string;
  hint?: string;
  problem?: string;
};

export function Field({ name, label, hint, problem, ...input }: Props) {
  const notes = [hint && `${name}-hint`, problem && `${name}-problem`].filter(Boolean);
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      {hint && (
        <p className="note" id={`${name}-hint`}>
          {hint}
        </p>
      )}
      <input
        id={name}
        name={name}
        aria-invalid={problem ? true : undefined}
        aria-describedby={notes.join(" ") || undefined}
        {...input}
      />
      {problem && (
        <p className="problem" id={`${name}-problem`}>
          {problem}
        </p>
      )}
    </div>
  );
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
