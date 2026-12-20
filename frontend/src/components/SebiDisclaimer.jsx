export const SEBI_DISCLAIMER =
  "NUGVIO is not registered with SEBI as an Investment Adviser or Research Analyst. All insights, including those from the AI Coach, are for educational and informational purposes only and are not investment, tax or legal advice. Investments are subject to market risks. Please consult a SEBI-registered adviser before making investment decisions.";

export default function SebiDisclaimer({ className = "" }) {
  return (
    <p className={`text-xs leading-relaxed text-[var(--ink-soft)] ${className}`} data-testid="sebi-disclaimer">
      {SEBI_DISCLAIMER}
    </p>
  );
}
