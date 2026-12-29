// Display-only formatting. These functions never feed calculations.

const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
});

// "300.00" -> "₹300.00". Falls back to the raw string if it isn't a number.
export function formatAmount(amount: string): string {
  const value = Number(amount);
  return Number.isFinite(value) ? rupees.format(value) : amount;
}

// "2026-07-31" -> "31 Jul 2026", without timezone conversion
// (new Date("2026-07-31") would be read as UTC midnight).
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  if (!year || !month || !day) return isoDate;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${day} ${months[month - 1]} ${year}`;
}
