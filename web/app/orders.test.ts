import { expect, test } from "vitest";
import { clock, day, describeOrder, STATE } from "./orders";

test("every state has words", () => {
  for (const status of Object.keys(STATE) as (keyof typeof STATE)[]) {
    expect(describeOrder({ status, refunds: [] }).heading).toBeTruthy();
  }
});

test("nobody who paid may read that they did not", () => {
  for (const status of ["expired", "cancelled"] as const) {
    for (const refund of ["waiting", "sent", "done", "failed"] as const) {
      expect(describeOrder({ status, refunds: [{ status: refund }] }).words).not.toContain("not paid");
    }
  }
});

test("a part refund does not change what the parcel is doing", () => {
  const order = { status: "delivered", refunds: [{ status: "done" }] } as const;
  expect(describeOrder({ ...order, refunds: [...order.refunds] }).heading).toContain("delivered");
});

test("a finished refund is not said to be on its way", () => {
  const order = { status: "cancelled" } as const;
  expect(describeOrder({ ...order, refunds: [{ status: "done" }] }).words).toContain("got your money");
  expect(describeOrder({ ...order, refunds: [{ status: "sent" }] }).words).toContain("on its way");
});

test("times are Ghana's", () => {
  expect(clock("2026-12-25T23:30:00+02:00")).toBe("21:30");
  expect(day("2026-12-26T00:30:00+02:00")).toBe("25 December 2026");
});
