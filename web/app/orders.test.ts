import { expect, test } from "vitest";
import { clock, day, describeOrder, STATE } from "./orders";

test("every state has words", () => {
  for (const status of Object.keys(STATE) as (keyof typeof STATE)[]) {
    expect(describeOrder({ status, refund: null }).heading).toBeTruthy();
  }
});

test("a refund matters more than the state", () => {
  const order = { status: "expired", refund: "sent" } as const;
  expect(describeOrder(order).words).toContain("on its way back");
  // Nobody who paid may read that they did not.
  for (const refund of ["waiting", "sent", "done", "failed"] as const) {
    expect(describeOrder({ status: "expired", refund }).words).not.toContain("not paid");
  }
});

test("times are Ghana's", () => {
  expect(clock("2026-12-25T23:30:00+02:00")).toBe("21:30");
  expect(day("2026-12-26T00:30:00+02:00")).toBe("25 December 2026");
});
