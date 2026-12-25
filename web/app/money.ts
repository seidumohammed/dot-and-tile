/** Read a typed price such as "60", "60.5" or "GH₵ 1,200.00" as pesewas. */
export function toPesewas(typed: string): number | null {
  const parts = /^(?:GH[₵S])?(\d{1,7})(?:\.(\d{1,2}))?$/i.exec(typed.replace(/[\s,]/g, ""));
  if (!parts) return null;
  return Number(parts[1]) * 100 + Number((parts[2] ?? "").padEnd(2, "0"));
}

/** A price for a field, without the currency. */
export const plainPrice = (pesewas: number) => (pesewas / 100).toFixed(2);

/** Show whole pesewas as cedis: 6000 is "GH₵ 60" and 6050 is "GH₵ 60.50". */
export function cedis(pesewas: number): string {
  const whole = Math.floor(pesewas / 100).toLocaleString("en-GB");
  const rest = pesewas % 100;
  const text = rest ? `${whole}.${String(rest).padStart(2, "0")}` : whole;
  return `GH₵\u00a0${text}`; // The space does not break across lines.
}
