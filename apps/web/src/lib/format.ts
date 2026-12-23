/**
 * Format integer paise (BIGINT) as INR currency without floating-point drift.
 */
export function formatPaiseToINR(amountMinor: number): string {
  const isNegative = amountMinor < 0;
  const abs = Math.abs(Math.trunc(amountMinor));
  const rupees = Math.floor(abs / 100);
  const paise = abs % 100;
  const formattedRupees = new Intl.NumberFormat("en-IN").format(rupees);
  const sign = isNegative ? "-" : "";
  return `${sign}₹${formattedRupees}.${String(paise).padStart(2, "0")}`;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}
