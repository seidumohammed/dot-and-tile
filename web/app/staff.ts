// Words the staff area uses in more than one place.

export const SHELVES = ["paid", "packed", "sent", "delivered"] as const;

export const STAFF_STATE = {
  paid: "To pack",
  packed: "Packed",
  sent: "On the way",
  delivered: "Delivered",
};

/** A paid order may also have been called off. */
export const ANY_STATE = { ...STAFF_STATE, cancelled: "Cancelled", expired: "Not sold", awaiting_payment: "Unpaid" };

export const ROLE = {
  owner: "Owner",
  packer: "Packer",
  editor: "Product editor",
};

export const ROLE_WORDS = {
  owner: "Everything, and the team",
  packer: "Orders, addresses and stock",
  editor: "Products, prices and pictures",
};

/** What an action sends back: which form it was, and how it went. */
export type Result = { of: string; done?: string; problems?: Record<string, string> };

/** The problems of one form, when a page has several. */
export const problemsFor = (result: Result | null | undefined, of: string) =>
  result?.of === of ? (result.problems ?? {}) : {};
