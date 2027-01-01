// The user's own calendar date as YYYY-MM-DD. (toISOString() gives the UTC date, which in India
// is still yesterday until 5:30 am.)
export const isoDay = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const daysFromToday = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return isoDay(d); };

const asDate = (v) => (/^\d{4}-\d{2}-\d{2}$/.test(v) ? new Date(`${v}T00:00:00`) : new Date(v));
export const dayOf = (v) => { const d = asDate(v); return isNaN(d) ? "" : isoDay(d); };
// "2026-12-01" -> "1 Dec 2026"
export const showDate = (v) => {
  const d = asDate(v);
  return isNaN(d) ? "–" : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
};
