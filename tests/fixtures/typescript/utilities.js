import { clamp } from "./math.js";

export function calculateDiscount(subtotal) {
  return clamp(subtotal * 0.1, 0, 50);
}

export const formatCurrency = (amount) => {
  return `$${amount.toFixed(2)}`;
};

export class Receipt {
  render(order) {
    return formatCurrency(order.total);
  }
}
