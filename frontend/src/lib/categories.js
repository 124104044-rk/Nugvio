// Keep EXPENSE_CATEGORIES the same as CATEGORIES in backend/finance.py.
export const EXPENSE_CATEGORIES = ["Food", "Travel", "Shopping", "Bills", "Healthcare", "Entertainment", "Rent", "EMI", "Education", "Investments", "Other"];
// "Income" is the general one, used by entries saved before sources existed.
export const INCOME_SOURCES = ["Income", "Salary", "Freelance", "Allowance", "Scholarship", "Business", "Interest", "Gift", "Refund"];

const COLORS = {
  Food: "#F97316", Travel: "#2563EB", Shopping: "#F43F5E", Bills: "#0EA5E9", Healthcare: "#16A34A",
  Entertainment: "#A855F7", Rent: "#0F172A", EMI: "#B45309", Education: "#0D9488", Investments: "#16A34A",
};
export const categoryColor = (c) => COLORS[c] || (INCOME_SOURCES.includes(c) ? "#16A34A" : "#64748B");
