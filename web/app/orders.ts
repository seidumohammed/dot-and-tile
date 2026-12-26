import type { components } from "./schema";

export type Order = components["schemas"]["OrderOut"];
type State = Order["status"];

/** One or two words, for lists. */
export const STATE: Record<State, string> = {
  awaiting_payment: "Waiting for payment",
  paid: "Paid",
  packed: "Packed",
  sent: "On its way",
  delivered: "Delivered",
  cancelled: "Cancelled",
  expired: "Not paid in time",
};

type About = Pick<Order, "status"> & { refunds: Pick<Order["refunds"][number], "status">[] };

/** The heading and the first sentence of an order's page. */
export function describeOrder({ status, refunds }: About) {
  const isOff = status === "cancelled" || status === "expired";
  if (isOff && refunds.length > 0) {
    const all = (wanted: string) => refunds.every((refund) => refund.status === wanted);
    return {
      heading: status === "cancelled" ? "This order was cancelled" : "This order could not go ahead",
      words: all("done")
        ? "You got your money back."
        : refunds.some((refund) => refund.status === "failed")
          ? "A refund did not go through the first time, and we are looking into it."
          : "Your money is on its way back to you.",
    };
  }
  return {
    awaiting_payment: { heading: "Waiting for your payment", words: "" },
    paid: { heading: "Thank you, your order is paid", words: "We have everything we need." },
    packed: { heading: "Your order is packed", words: "It leaves us soon." },
    sent: { heading: "Your order is on its way", words: "The rider will call your number." },
    delivered: { heading: "Your order was delivered", words: "We hope you like it." },
    cancelled: { heading: "This order was cancelled", words: "You have not paid anything." },
    expired: {
      heading: "This order was not paid in time",
      words: "You have not paid anything, and the items are back on sale.",
    },
  }[status];
}

export const REFUND_STATE = {
  waiting: "Being sent",
  sent: "On its way to you",
  done: "Paid back",
  failed: "Did not go through yet",
};

export const RETURN_REASON = {
  damaged: "It arrived damaged",
  wrong_item: "It is not what I ordered",
  changed_mind: "I changed my mind",
};

export const RETURN_STATE = {
  asked: "We are looking at your request.",
  agreed: "You can return these. We will call your number to collect them.",
  refused: "We cannot take these back.",
  withdrawn: "You withdrew this request.",
  received: "These are back with us.",
};

/** The steps of a paid order, and when each happened. */
export function progress(steps: Order["steps"]) {
  return [
    { name: "Paid", at: steps.paid },
    { name: "Packed", at: steps.packed },
    { name: "Sent", at: steps.sent },
    { name: "Delivered", at: steps.delivered },
  ];
}

/** Dates in Ghana, whatever the clock of the server or the browser says. */
const inGhana = (options: Intl.DateTimeFormatOptions) => {
  const format = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Accra", ...options });
  return (when: string) => format.format(new Date(when));
};
export const day = inGhana({ day: "numeric", month: "long", year: "numeric" });
export const clock = inGhana({ hour: "2-digit", minute: "2-digit" });
