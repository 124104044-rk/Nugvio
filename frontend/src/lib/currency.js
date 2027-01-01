const SYMBOLS = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };
export const CURRENCIES = Object.keys(SYMBOLS);

export const getCurrency = () => localStorage.getItem("nugvio_currency") || "INR";
export const setCurrencyLocal = (c) => localStorage.setItem("nugvio_currency", c);
export const sym = () => SYMBOLS[getCurrency()] || "₹";

// "Hide amounts": for using the app on a bus or while sharing the screen.
const HIDE_KEY = "nugvio_hide_amounts";
export const amountsHidden = () => localStorage.getItem(HIDE_KEY) === "1";
export const AMOUNTS_EVENT = "nugvio:amounts";
export const setAmountsHidden = (on) => {
  if (on) localStorage.setItem(HIDE_KEY, "1");
  else localStorage.removeItem(HIDE_KEY);
  window.dispatchEvent(new Event(AMOUNTS_EVENT));
};

// Money for display: 150000 -> "₹1,50,000", -500 -> "-₹500", missing -> "–".
export const inr = (n) => {
  const v = typeof n === "number" ? n : parseFloat(n);
  if (!Number.isFinite(v)) return "–";
  if (amountsHidden()) return `${sym()}••••`;
  const r = Math.round(v);
  return `${r < 0 ? "-" : ""}${sym()}${Math.abs(r).toLocaleString("en-IN")}`;
};

// Short form for chart axes: 250000 -> "2.5L".
export const inrShort = (n) => {
  if (amountsHidden()) return "••";
  const a = Math.abs(n);
  const [div, unit] = a >= 1e7 ? [1e7, "Cr"] : a >= 1e5 ? [1e5, "L"] : a >= 1e3 ? [1e3, "K"] : [1, ""];
  return `${Number((n / div).toFixed(1))}${unit}`;
};

// Sentences written by the server contain amounts like "₹1,200": apply the same symbol and hiding.
export const moneyText = (s) =>
  typeof s !== "string" ? s : s.replace(/₹\s?[\d,]+(?:\.\d+)?/g, (m) => (amountsHidden() ? `${sym()}••••` : m.replace("₹", sym())));
