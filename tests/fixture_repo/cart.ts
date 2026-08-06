export interface CartLine {
  quantity: number;
  unitPrice: number;
}

export const calculateCartTotal = (lines: CartLine[]): number => {
  return lines.reduce((total, line) => total + line.quantity * line.unitPrice, 0);
};
