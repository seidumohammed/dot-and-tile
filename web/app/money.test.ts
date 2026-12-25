import { expect, test } from "vitest";
import { plainPrice, toPesewas } from "./money";

test.each([
  ["60", 6000],
  ["60.5", 6050],
  [" GH₵ 1,200.00 ", 120000],
  ["ghs 9.99", 999],
])("%s is a price", (typed, pesewas) => {
  expect(toPesewas(typed)).toBe(pesewas);
});

test.each(["", "free", "-5", "1.999", "1e3", "12.", ".5", "5 pounds"])(
  "%s is not a price",
  (typed) => {
    expect(toPesewas(typed)).toBeNull();
  },
);

test("a price survives being shown in a field", () => {
  expect(toPesewas(plainPrice(4505))).toBe(4505);
});
