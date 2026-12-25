/** Show whole pesewas as cedis: 6000 is "GH₵ 60" and 6050 is "GH₵ 60.50". */
export function cedis(pesewas: number): string {
  const whole = Math.floor(pesewas / 100).toLocaleString("en-GB");
  const rest = pesewas % 100;
  const text = rest ? `${whole}.${String(rest).padStart(2, "0")}` : whole;
  return `GH₵\u00a0${text}`; // The space does not break across lines.
}
