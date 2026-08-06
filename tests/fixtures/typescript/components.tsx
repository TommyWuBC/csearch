import React from "react";
import type { ReactNode } from "react";

type RowProps<T> = {
  item: T;
  render: (item: T) => ReactNode;
};

export function DataRow<T extends { id: string }>({
  item,
  render,
}: RowProps<T>) {
  return <section data-id={item.id}>{render(item)}</section>;
}

export const CheckoutSummary = <T extends { total: number },>({
  item,
}: {
  item: T;
}) => {
  const formatted = item.total.toFixed(2);
  return <strong>{formatted}</strong>;
};

export class CheckoutController {
  validate<T extends { valid: boolean }>(payload: T): boolean {
    return payload.valid;
  }
}
