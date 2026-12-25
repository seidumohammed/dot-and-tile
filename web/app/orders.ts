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

/** The heading and the first sentence of an order's page. */
export function describeOrder({ status, refund }: Pick<Order, "status" | "refund">) {
  if (refund) {
    return {
      heading: refund === "done" ? "We refunded this order" : "We are refunding this order",
      words: {
        waiting: "Your payment arrived, but this order could not go ahead. You will get all of it back.",
        sent: "Your payment arrived, but this order could not go ahead. All of it is on its way back to you.",
        done: "Your payment arrived, but this order could not go ahead. You got all of it back.",
        failed: "Your payment arrived, but this order could not go ahead. The refund did not go through the first time, and we are looking into it.",
      }[refund],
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

/** Dates in Ghana, whatever the clock of the server or the browser says. */
const inGhana = (options: Intl.DateTimeFormatOptions) => {
  const format = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Accra", ...options });
  return (when: string) => format.format(new Date(when));
};
export const day = inGhana({ day: "numeric", month: "long", year: "numeric" });
export const clock = inGhana({ hour: "2-digit", minute: "2-digit" });
