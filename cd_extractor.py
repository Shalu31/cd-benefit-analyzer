"""
Closing Disclosure (CD) Benefit Summary Extractor & Calculator
==============================================================
Extracts values from a Closing Disclosure PDF and computes:
  Part 1 — Savings Depicted by Cost (How Benefits Received)
  Part 2 — Savings Depicted by Escrows & Payoff

Usage:
    python cd_extractor.py <path_to_cd.pdf>
    python cd_extractor.py <path_to_cd.pdf> --json    # output raw JSON
    python cd_extractor.py <path_to_cd.pdf> --debug   # show raw extraction debug

Dependencies:
    pip install pdfplumber

Assumptions:
  - Lenders Credit is always stored/displayed as a NEGATIVE value.
  - Aggregate Adjustment preserves its sign as found in the PDF (usually negative).
  - Missing or blank values default to $0.00 and do not break calculations.
  - All "Payoff to..." lines on the Payoffs page are summed for Payoff Amount.
  - Principal Reduction to Consumer is a SEPARATE line, NOT included in Payoff Amount.
  - Section A header total (borrower-paid column) is used, not the sum of sub-items.
"""

import sys
import re
import json
import argparse
import pdfplumber
from dataclasses import dataclass, field, asdict
from typing import Optional


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class CDValues:
    section_a: float = 0.0
    section_b: float = 0.0
    section_c: float = 0.0
    section_e: float = 0.0
    lenders_credit: float = 0.0

    loan_amount: float = 0.0
    payoff_amount: float = 0.0
    principal_reduction: float = 0.0

    homeowners_insurance_prepaid: float = 0.0
    prepaid_interest: float = 0.0

    escrow_homeowners: float = 0.0
    escrow_mortgage_insurance: float = 0.0
    escrow_property_taxes: float = 0.0
    escrow_city_property_tax: float = 0.0
    escrow_aggregate_adjustment: float = 0.0

    cash_to_close: float = 0.0


@dataclass
class BenefitSummary:
    values: CDValues = field(default_factory=CDValues)
    section_d: float = 0.0
    total_cost_of_loan: float = 0.0
    benefits_cost: float = 0.0
    excess_amount_over_payoff: float = 0.0
    prepaid_section_f: float = 0.0
    escrows_section_g: float = 0.0
    escrows_and_prepaid: float = 0.0
    escrows_prepaid_excess: float = 0.0
    benefits_escrow: float = 0.0

    def compute(self):
        v = self.values
        self.section_d = v.section_a + v.section_b + v.section_c
        self.total_cost_of_loan = self.section_d + v.section_e
        self.benefits_cost = self.total_cost_of_loan + v.lenders_credit

        self.excess_amount_over_payoff = v.payoff_amount + v.principal_reduction - v.loan_amount
        self.prepaid_section_f = v.homeowners_insurance_prepaid + v.prepaid_interest
        self.escrows_section_g = (
            v.escrow_homeowners + v.escrow_mortgage_insurance +
            v.escrow_property_taxes + v.escrow_city_property_tax +
            v.escrow_aggregate_adjustment
        )
        self.escrows_and_prepaid = self.escrows_section_g + self.prepaid_section_f
        self.escrows_prepaid_excess = self.escrows_and_prepaid + self.excess_amount_over_payoff
        self.benefits_escrow = self.escrows_prepaid_excess - v.cash_to_close
        return self


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def parse_money(text: str) -> Optional[float]:
    if not text:
        return None
    text = text.strip()
    negative = text.startswith("(") or text.startswith("-")
    m = re.search(r"[\d,]+\.?\d*", text)
    if not m:
        return None
    val = float(m.group(0).replace(",", ""))
    return -val if negative else val


def last_money(line: str) -> Optional[float]:
    """Return the last dollar amount on a line."""
    matches = list(re.finditer(r"-?\(?\$?([\d,]+\.?\d*)\)?", line))
    if not matches:
        return None
    return parse_money(matches[-1].group(0))


# ---------------------------------------------------------------------------
# Extractors
# ---------------------------------------------------------------------------

def extract_all(lines: list, v: CDValues, debug: bool):
    payoff_total = 0.0

    for line in lines:
        ll = line.lower().strip()

        # ── Page 1 ──────────────────────────────────────────────────
        if re.match(r"loan amount\b", ll) and v.loan_amount == 0:
            val = last_money(line)
            if val and val > 0:
                v.loan_amount = val
                if debug: print(f"[loan_amount]         {val}  |  {line.strip()}")

        if re.match(r"cash to close\b", ll) and v.cash_to_close == 0:
            val = last_money(line)
            if val and val > 0:
                v.cash_to_close = val
                if debug: print(f"[cash_to_close]       {val}  |  {line.strip()}")

        # ── Section A ───────────────────────────────────────────────
        if re.search(r"\ba\.?\s+origination\s+charge", ll) and v.section_a == 0:
            val = last_money(line)
            if val and val > 0:
                v.section_a = val
                if debug: print(f"[section_a]           {val}  |  {line.strip()}")

        # ── Section B ───────────────────────────────────────────────
        if ("cannot shop" in ll or "did not shop" in ll) and v.section_b == 0:
            val = last_money(line)
            if val and val > 0:
                v.section_b = val
                if debug: print(f"[section_b]           {val}  |  {line.strip()}")

        # ── Section C ───────────────────────────────────────────────
        if ("can shop" in ll or "did shop" in ll) and "cannot" not in ll and "not shop" not in ll and v.section_c == 0:
            val = last_money(line)
            if val and val > 0:
                v.section_c = val
                if debug: print(f"[section_c]           {val}  |  {line.strip()}")

        # ── Section E ───────────────────────────────────────────────
        if "taxes and other government" in ll and v.section_e == 0:
            val = last_money(line)
            if val and val > 0:
                v.section_e = val
                if debug: print(f"[section_e]           {val}  |  {line.strip()}")

        # ── Lenders Credit (Section J) ───────────────────────────────
        if "lender" in ll and "credit" in ll and v.lenders_credit == 0:
            val = last_money(line)
            if val is not None:
                v.lenders_credit = -abs(val)
                if debug: print(f"[lenders_credit]      {v.lenders_credit}  |  {line.strip()}")

        # ── Section F: HO Insurance Prepaid ─────────────────────────
        if ("homeowner" in ll or "hazard" in ll) and "insurance" in ll and "premium" in ll and v.homeowners_insurance_prepaid == 0:
            val = last_money(line)
            if val and val > 0:
                v.homeowners_insurance_prepaid = val
                if debug: print(f"[ho_prepaid]          {val}  |  {line.strip()}")

        # ── Section F: Prepaid Interest ──────────────────────────────
        if "prepaid interest" in ll and v.prepaid_interest == 0:
            val = last_money(line)
            if val and val > 0:
                v.prepaid_interest = val
                if debug: print(f"[prepaid_interest]    {val}  |  {line.strip()}")

        # ── Section G: 01 HO Insurance ──────────────────────────────
        if "01" in line and ("homeowner" in ll or "hazard" in ll) and "insurance" in ll and v.escrow_homeowners == 0:
            val = last_money(line)
            if val and val > 0:
                v.escrow_homeowners = val
                if debug: print(f"[escrow_ho]           {val}  |  {line.strip()}")

        # ── Section G: 02 Mortgage Insurance ─────────────────────────
        if "02" in line and "mortgage insurance" in ll and v.escrow_mortgage_insurance == 0:
            val = last_money(line)
            if val and val > 0:
                v.escrow_mortgage_insurance = val
                if debug: print(f"[escrow_mi]           {val}  |  {line.strip()}")

        # ── Section G: 03 Property Taxes ─────────────────────────────
        if "03" in line and "property tax" in ll and "city" not in ll and v.escrow_property_taxes == 0:
            val = last_money(line)
            if val and val > 0:
                v.escrow_property_taxes = val
                if debug: print(f"[escrow_ptax]         {val}  |  {line.strip()}")

        # ── Section G: 04 City Property Tax ──────────────────────────
        if "04" in line and "city" in ll and "property tax" in ll and v.escrow_city_property_tax == 0:
            val = last_money(line)
            if val and val > 0:
                v.escrow_city_property_tax = val
                if debug: print(f"[escrow_city]         {val}  |  {line.strip()}")

        # ── Section G: Aggregate Adjustment ──────────────────────────
        if "aggregate" in ll and "adjustment" in ll and v.escrow_aggregate_adjustment == 0:
            val = last_money(line)
            if val is not None:
                v.escrow_aggregate_adjustment = val
                if debug: print(f"[agg_adjustment]      {val}  |  {line.strip()}")

        # ── Payoffs page ──────────────────────────────────────────────
        if re.search(r"payoff\s+to\b", ll):
            val = last_money(line)
            if val and val > 0:
                payoff_total += val
                if debug: print(f"[payoff +{val}]  |  {line.strip()}")

        if "principal reduction" in ll and "consumer" in ll and v.principal_reduction == 0:
            val = last_money(line)
            if val and val > 0:
                v.principal_reduction = val
                if debug: print(f"[principal_reduction] {val}  |  {line.strip()}")

    if payoff_total > 0:
        v.payoff_amount = payoff_total
        if debug: print(f"[payoff_amount TOTAL] {payoff_total}")


# ---------------------------------------------------------------------------
# Main processor
# ---------------------------------------------------------------------------

def process_pdf(pdf_path: str, debug: bool = False) -> BenefitSummary:
    v = CDValues()
    with pdfplumber.open(pdf_path) as pdf:
        if debug:
            print(f"\nOpened: {pdf_path}  ({len(pdf.pages)} pages)\n")
        all_lines = []
        for page in pdf.pages:
            text = page.extract_text() or ""
            all_lines.extend(text.splitlines())

    extract_all(all_lines, v, debug)
    return BenefitSummary(values=v).compute()


# ---------------------------------------------------------------------------
# Formatting & output
# ---------------------------------------------------------------------------

def fmt(val: float) -> str:
    if val < 0:
        return f"-${abs(val):,.2f}"
    return f"${val:,.2f}"


def print_report(s: BenefitSummary):
    v = s.values
    W = 62
    COL = 46

    print("\n" + "=" * W)
    print("   CLOSING DISCLOSURE — BENEFIT SUMMARY REPORT")
    print("=" * W)

    print("\n── PART 1: Savings Depicted by Cost ─────────────────────────")
    def row(label, val, sub=False):
        prefix = "  " if sub else "► "
        print(f"  {prefix}{label:<{COL}} {fmt(val):>12}")
    def sep(): print(f"  {'─'*56}")

    row("Section A — Origination Charges",          v.section_a,          sub=True)
    row("Section B — Services You Cannot Shop For", v.section_b,          sub=True)
    row("Section C — Services You Can Shop For",    v.section_c,          sub=True)
    sep()
    row("Section D = A + B + C",                    s.section_d)
    row("Section E — Taxes & Government Fees",      v.section_e,          sub=True)
    sep()
    row("Total Cost of Loan (D + E)",               s.total_cost_of_loan)
    row("Lenders Credit (Section J)",               v.lenders_credit,     sub=True)
    print(f"  {'═'*56}")
    note = "← BORROWER SAVING" if s.benefits_cost < 0 else "← NET COST"
    print(f"  ★ Benefits (Cost)                              {fmt(s.benefits_cost):>12}  {note}")

    print("\n── PART 2: Savings Depicted by Escrows & Payoff ──────────────")
    row("Loan Amount (Page 1)",                            v.loan_amount,                    sub=True)
    row("Payoff Amount (sum of all payoff lines)",         v.payoff_amount,                  sub=True)
    row("Principal Reduction to Consumer",                 v.principal_reduction,            sub=True)
    sep()
    row("Excess Amount over Payoff",                       s.excess_amount_over_payoff)
    print(f"    (= Payoff + Principal Reduction − Loan Amount)")
    sep()
    row("Section F: HO Insurance Prepaid",                v.homeowners_insurance_prepaid,   sub=True)
    row("Section F: Prepaid Interest",                    v.prepaid_interest,               sub=True)
    row("Prepaid (Section F)",                             s.prepaid_section_f)
    sep()
    row("Section G: 01 Homeowners Insurance",             v.escrow_homeowners,              sub=True)
    row("Section G: 02 Mortgage Insurance",               v.escrow_mortgage_insurance,      sub=True)
    row("Section G: 03 Property Taxes",                   v.escrow_property_taxes,          sub=True)
    row("Section G: 04 City Property Tax",                v.escrow_city_property_tax,       sub=True)
    row("Section G: Aggregate Adjustment",                v.escrow_aggregate_adjustment,    sub=True)
    row("Escrows (Section G)",                             s.escrows_section_g)
    sep()
    row("Escrows + Prepaid",                               s.escrows_and_prepaid)
    row("Escrows + Prepaid + Excess Payoff",               s.escrows_prepaid_excess)
    row("Cash to Close (Page 1)",                          v.cash_to_close,                 sub=True)
    print(f"  {'═'*56}")
    note2 = "← BORROWER BENEFIT" if s.benefits_escrow > 0 else "← NET COST"
    print(f"  ★ Benefits (Escrow)                            {fmt(s.benefits_escrow):>12}  {note2}")
    print("=" * W + "\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CD Benefit Summary Calculator")
    parser.add_argument("pdf",    help="Path to Closing Disclosure PDF")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--debug",action="store_true", help="Show extraction debug lines")
    args = parser.parse_args()

    s = process_pdf(args.pdf, debug=args.debug)

    if args.json:
        print(json.dumps({
            "extracted_values": asdict(s.values),
            "part1": {
                "section_a": s.values.section_a, "section_b": s.values.section_b,
                "section_c": s.values.section_c, "section_d": s.section_d,
                "section_e": s.values.section_e, "total_cost_of_loan": s.total_cost_of_loan,
                "lenders_credit": s.values.lenders_credit, "benefits_cost": s.benefits_cost,
            },
            "part2": {
                "loan_amount": s.values.loan_amount, "payoff_amount": s.values.payoff_amount,
                "principal_reduction": s.values.principal_reduction,
                "excess_amount_over_payoff": s.excess_amount_over_payoff,
                "prepaid_section_f": s.prepaid_section_f, "escrows_section_g": s.escrows_section_g,
                "escrows_and_prepaid": s.escrows_and_prepaid,
                "escrows_prepaid_excess": s.escrows_prepaid_excess,
                "cash_to_close": s.values.cash_to_close, "benefits_escrow": s.benefits_escrow,
            },
        }, indent=2))
    else:
        print_report(s)
