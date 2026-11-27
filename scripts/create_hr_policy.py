import os
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER

OUT_DIR = "sample_docs"
os.makedirs(OUT_DIR, exist_ok=True)
OUT_PATH = os.path.join(OUT_DIR, "hr_policy.pdf")

styles = getSampleStyleSheet()
title_style = ParagraphStyle("Title2", parent=styles["Title"], alignment=TA_CENTER)
h1 = styles["Heading1"]
body = styles["BodyText"]

story = [
    Paragraph("TechNova Solutions — Human Resources Policy Handbook", title_style),
    Spacer(1, 18),

    Paragraph("Section 1 - Leave Policy", h1),
    Paragraph("• <b>Annual Leave:</b> Full-time employees receive 21 paid leave days per year. Part-time employees receive 10 days.", body),
    Paragraph("• <b>Sick Leave:</b> 10 days per year, non-carry-forward. Medical certificate required after 3 consecutive days.", body),
    Paragraph("• <b>Maternity Leave:</b> 16 weeks fully paid. <b>Paternity Leave:</b> 2 weeks fully paid.", body),
    Paragraph("• <b>Unpaid Leave:</b> Up to 6 months with 30 days written notice.", body),
    Paragraph("• <b>Public Holidays:</b> 11 gazetted holidays + 3 floating days.", body),
    Spacer(1, 12),

    Paragraph("Section 2 - Compensation &amp; Benefits", h1),
    Paragraph("• <b>Health Insurance:</b> TechNova covers 80% of premium. Dependent coverage available at 40% subsidy.", body),
    Paragraph("• <b>Annual Bonus:</b> Up to 15% of base salary, paid in March, subject to performance rating ≥ 3.5/5.", body),
    Paragraph("• <b>Provident Fund:</b> Company contributes 10% of gross salary. Employee mandatory contribution: 8%.", body),
    Paragraph("• <b>Gratuity:</b> 1 month salary per year of service after completing 3 years.", body),
    Paragraph("• <b>Education Allowance:</b> PKR 50,000 per year for job-related certifications.", body),
    Spacer(1, 12),

    Paragraph("Section 3 - Performance Management", h1),
    Paragraph("• Reviews are conducted bi-annually: in June and December.", body),
    Paragraph("• KPI categories: Technical Skills (40%), Collaboration (30%), Innovation (30%).", body),
    Paragraph("• Employees rated below 2.5/5 for two consecutive reviews are placed on a Performance Improvement Plan (PIP).", body),
    Paragraph("• Promotion decisions are made in January based on the December review.", body),
    Spacer(1, 12),

    Paragraph("Section 4 - Code of Conduct", h1),
    Paragraph("• Conflicts of interest must be disclosed to HR within 5 business days of occurrence.", body),
    Paragraph("• Gifts exceeding PKR 5,000 in value must be reported to the Ethics Committee.", body),
    Paragraph("• Social media policy: employees must not share client data or unreleased product information.", body),
    Paragraph("• Disciplinary process: Verbal Warning → Written Warning → Final Warning → Termination.", body),
    Spacer(1, 12),

    Paragraph("Section 5 - Leave Application &amp; Attendance", h1),
    Paragraph("• <b>Planning leave:</b> All planned annual leave must be requested through the HR portal at least 7 calendar days before the first day of absence. The line manager must approve or decline the request within 2 working days, and HR then confirms the remaining balance.", body),
    Paragraph("• <b>Reporting sick leave:</b> Employees must inform their line manager by 10:00 AM on the first day of sickness. A medical certificate is required for absences longer than 3 consecutive days, and the original certificate must reach HR within 5 working days of returning.", body),
    Paragraph("• <b>Carry-forward:</b> A maximum of 5 unused annual leave days may be carried into the following calendar year. Carried days must be consumed by 31 March, after which they expire without payment.", body),
    Paragraph("• <b>Unpaid leave:</b> Leave without pay requires written approval from both the department head and the HR Director. Unpaid leave may not exceed 6 months in any rolling 12-month period.", body),
    Paragraph("• <b>Attendance tracking:</b> Office attendance is recorded through the building access system. Employees working remotely must mark their attendance in the HR portal before 09:30 PKT on each working day.", body),
    Paragraph("• <b>Overtime:</b> Overtime must be pre-approved by the line manager. Approved overtime on weekdays is compensated at 1.5x the hourly rate, and on public holidays at 2x the hourly rate. Overtime is paid in the following payroll cycle or banked as time off.", body),
    Paragraph("• <b>Bereavement leave:</b> Up to 3 paid days are granted for the loss of an immediate family member. Additional unpaid days may be approved by HR on a case-by-case basis.", body),
    Spacer(1, 12),

    Paragraph("Section 6 - Probation, Notice &amp; Exit Process", h1),
    Paragraph("• <b>Probation period:</b> The standard probation period is 3 months. It may be extended once, by up to 3 months, with written notice given before the original end date. A confirmation letter is issued after a successful probation review.", body),
    Paragraph("• <b>Resignation notice:</b> Individual contributors must give 30 days written notice; managers and above must give 60 days. The company may choose to pay salary in lieu of the notice period.", body),
    Paragraph("• <b>Exit clearance:</b> Leaving employees must complete clearance with IT (laptop, badge, tokens), Finance (advances, corporate card), HR (records, benefits) and their line manager. Clearance must be completed within 3 working days of the last working day.", body),
    Paragraph("• <b>Final settlement:</b> Salary, reimbursements and encashed leave are processed within 45 days of the last working day, subject to completed clearance. Unused annual leave is paid at basic salary rate.", body),
    Paragraph("• <b>Exit interview:</b> An exit interview with HR is mandatory. Feedback is aggregated anonymously and reviewed quarterly by the leadership team. Experience letters are issued only after clearance is complete.", body),
]

doc = SimpleDocTemplate(OUT_PATH, pagesize=A4)
doc.build(story)
print(f"Generated: {OUT_PATH}")