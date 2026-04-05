# CD Benefit Analyzer

Extracts values from a **Closing Disclosure (CD) PDF** and computes a two-part Benefit Summary:

- **Part 1** — Savings Depicted by Cost (How Benefits Received)
- **Part 2** — Savings Depicted by Escrows & Payoff

---

## Files

| File | Purpose |
|---|---|
| `cd_extractor.py` | Python script — reads any CD PDF, extracts values, runs calculations, prints report |
| `cd_benefit_ui.html` | Web UI — manual entry form with live calculation (open in any browser) |
| `README.md` | This file |

---

## Quick Start

### Option A — Python Script (recommended, works on any CD PDF)

**1. Install dependencies**
```bash
pip install pdfplumber
```

**2. Run on your CD PDF**
```bash
python cd_extractor.py your_closing_disclosure.pdf
```

**3. Optional flags**
```bash
python cd_extractor.py your_cd.pdf --json    # Output as JSON (for integration)
python cd_extractor.py your_cd.pdf --debug   # Show which lines values were extracted from
```

---

### Option B — Web UI (no installation needed)

1. Open `cd_benefit_ui.html` in any browser (Chrome, Firefox, Safari, Edge)
2. Enter values manually from your CD
3. Click **Calculate Benefit Summary**
4. Or click **Load Sample CD Values** to see results from the sample CD instantly

---

## Sample CD Results

These results match the provided sample Closing Disclosure:

### Part 1 — Savings Depicted by Cost

| Line | Value |
|---|---|
| Section A — Origination Charges | $4,176.16 |
| Section B — Services You Cannot Shop For | $2,867.95 |
| Section C — Services You Can Shop For | $500.00 |
| **Section D = A + B + C** | **$7,544.11** |
| Section E — Taxes & Government Fees | $1,435.00 |
| **Total Cost of Loan (D + E)** | **$8,979.11** |
| Lenders Credit (Section J) | -$13,482.00 |
| **★ Benefits (Cost)** | **-$4,502.89** ← Borrower SAVING |

### Part 2 — Savings Depicted by Escrows & Payoff

| Line | Value |
|---|---|
| Loan Amount | $450,000.00 |
| Payoff Amount (8 payoff lines summed) | $461,229.00 |
| Principal Reduction to Consumer | $1,023.54 |
| **Excess Amount over Payoff** | **$12,252.54** |
| Section F: HO Insurance Prepaid | $0.00 (blank) |
| Section F: Prepaid Interest | $1,317.64 |
| **Prepaid (Section F)** | **$1,317.64** |
| Section G: 01 HO Insurance | $3,234.96 |
| Section G: 02 Mortgage Insurance | $0.00 (blank) |
| Section G: 03 Property Taxes | $3,501.20 |
| Section G: 04 City Property Tax | $0.00 (blank) |
| Section G: Aggregate Adjustment | -$1,078.29 |
| **Escrows (Section G)** | **$5,657.87** |
| **Escrows + Prepaid** | **$6,975.51** |
| **Escrows + Prepaid + Excess Payoff** | **$19,228.05** |
| Cash to Close | $14,210.16 |
| **★ Benefits (Escrow)** | **$5,017.89** ← Borrower BENEFIT |

---

## Formulas Used

### Part 1
```
Section D = Section A + Section B + Section C
Total Cost of Loan = Section D + Section E
Benefits (Cost) = Total Cost of Loan + Lenders Credit
  [negative result = borrower saving money]
```

### Part 2
```
Excess Amount over Payoff = Payoff Amount + Principal Reduction - Loan Amount
Prepaid (F) = HO Insurance Prepaid + Prepaid Interest
Escrows (G) = 01 HO Ins + 02 Mortgage Ins + 03 Property Tax + 04 City Tax + Aggregate Adjustment
Escrows + Prepaid = Escrows (G) + Prepaid (F)
Escrows + Prepaid + Excess Payoff = (Escrows + Prepaid) + Excess Amount over Payoff
Benefits (Escrow) = (Escrows + Prepaid + Excess Payoff) - Cash to Close
  [positive result = borrower benefit]
```

---

## Assumptions & Edge Cases

| Situation | Handling |
|---|---|
| **Lenders Credit** | Always stored as negative. If found as a positive number, sign is flipped. |
| **Aggregate Adjustment** | Sign is preserved exactly as found in PDF (usually negative). |
| **Blank / missing fields** | Default to $0.00. Calculations continue without error. |
| **Multiple "Payoff to…" lines** | All are detected and summed automatically. |
| **Principal Reduction** | Separate line item — NOT included in Payoff Amount total. |
| **Section A header vs sub-items** | Section A header total (borrower-paid column) is used, as some sub-items may be "Paid by Others". |
| **HO Insurance Prepaid blank** | Treated as $0.00 — common when policy is paid outside closing. |

---

## How Extraction Works

The script uses `pdfplumber` to extract text from all PDF pages, then applies keyword-based line matching:

- **Section headers** (A, B, C, E) are found by pattern-matching their label text and reading the last dollar amount on that line
- **Lenders Credit** is found by matching "lender" + "credit" and forcing a negative sign
- **Aggregate Adjustment** preserves its sign (often appears as `-$1,078.29`)
- **Payoff lines** are matched by `"Payoff to"` prefix and all amounts are summed
- **Fallback**: `--debug` flag shows exactly which line each value was pulled from

---

## Requirements

- Python 3.8+
- `pdfplumber` (`pip install pdfplumber`)
- Text-extractable PDF (not a scanned image). Most lender-generated CDs are text PDFs.
