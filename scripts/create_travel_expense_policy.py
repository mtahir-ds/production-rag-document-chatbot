import os

OUT_DIR = "sample_docs"
os.makedirs(OUT_DIR, exist_ok=True)
OUT_PATH = os.path.join(OUT_DIR, "travel_expense_policy.md")

content = """# TechNova Solutions — Travel & Expense Policy

## 1. Pre-Approval Requirements
- All business travel must be approved by direct manager and Finance at least **5 business days** in advance.
- International travel requires CEO approval if exceeding **PKR 500,000** total cost.
- Emergency travel (< 24 hours notice) requires VP-level approval.

## 2. Flight Booking
- Economy class is standard for all flights under **6 hours**.
- Business class permitted for flights **6+ hours** with VP approval.
- Preferred booking window: **14–21 days** in advance for best rates.
- Employees must use the approved travel portal (Concur). Personal bookings require prior written approval.

## 3. Daily Allowance (Per Diem)
| Destination     | Meals (PKR) | Incidentals (PKR) | Total Per Diem (PKR) |
|----------------|-------------|-------------------|----------------------|
| Karachi        | 2,500       | 500               | 3,000                |
| Lahore         | 2,500       | 500               | 3,000                |
| Islamabad      | 2,500       | 500               | 3,000                |
| Dubai (AED)    | 150         | 50                | 200 AED              |
| London (GBP)   | 60          | 20                | 80 GBP               |

## 4. Hotel Accommodation
- Maximum hotel rate: PKR 15,000/night for domestic, USD 200/night for international.
- Hotel must be within **5 km** of the meeting venue unless approved otherwise.

## 5. Expense Submission
- All receipts must be submitted within **10 business days** of return.
- Expenses submitted after **30 days** are **not reimbursable**.
- Receipts required for any expense over **PKR 1,000**.
- Alcohol is **not reimbursable** under any circumstances.

## 6. Ground Transportation
- Taxis/ride-hailing: Reimbursable with receipt.
- Personal vehicle: PKR 18 per kilometer.
- Rental car: Requires manager pre-approval; compact class only.

## 7. International Travel
- Passports must be valid for at least **6 months** beyond the return date before tickets are issued.
- Visa fees and mandatory travel insurance are reimbursable with receipts; insurance must be booked through Concur.
- Where meals are included in the fare or event, the meal portion of the per diem is reduced by **25%**.
- Foreign currency expenses on a personal card are reimbursed at the bank conversion rate on the transaction date.
- Personal weekend extensions are permitted but all costs for the extension are the employee's responsibility.
- Travellers must check the current government travel advisory before booking; travel to advisory "red" regions requires CEO approval.

## 8. Corporate Card & Reconciliation
- Corporate cards are issued to managers and to employees who travel more than 6 times per year.
- The card may be used only for approved business expenses and never for personal purchases.
- Statements must be reconciled in Concur within **7 business days** of returning from travel.
- Any accidental personal charge must be repaid within **5 business days** and disclosed to Finance.
- A lost or stolen card must be reported to the card provider and Finance within **24 hours**.
- Repeated late reconciliation or misuse may result in the card being suspended.

## 9. Mileage & Local Transport
- Personal vehicle mileage is reimbursed at **PKR 18 per kilometer** for approved business travel; daily commuting to the regular office is not reimbursable.
- Ride-hailing and taxi receipts are required for any single journey above **PKR 1,000**.
- Airport transfers use a standard sedan; luxury vehicles are not reimbursable.
- Parking is reimbursable with a receipt up to **PKR 500 per day** while on approved business travel.
- Motorway tolls and bridge fees are reimbursable with receipts.
"""

with open(OUT_PATH, "w", encoding="utf-8") as f:
    f.write(content)
print(f"Generated: {OUT_PATH}")