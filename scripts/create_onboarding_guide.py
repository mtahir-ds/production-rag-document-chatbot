import os
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER

OUT_DIR = "sample_docs"
os.makedirs(OUT_DIR, exist_ok=True)
OUT_PATH = os.path.join(OUT_DIR, "onboarding_guide.pdf")

styles = getSampleStyleSheet()
title_style = ParagraphStyle("Title2", parent=styles["Title"], alignment=TA_CENTER)
h1 = styles["Heading1"]
body = styles["BodyText"]

story = [
    Paragraph("TechNova Solutions — New Employee Onboarding Guide", title_style),
    Spacer(1, 18),

    Paragraph("Section 1 - First Week Schedule", h1),
    Paragraph("• <b>Day 1:</b> IT setup (laptop, email, Slack, VPN), HR documentation, office tour", body),
    Paragraph("• <b>Day 2–3:</b> Department introduction, team meetings, system access provisioning", body),
    Paragraph("• <b>Day 4–5:</b> Role-specific training begins, assigned a Buddy (senior colleague)", body),
    Paragraph("• <b>Week 2:</b> First 1:1 with manager, 30-day goal setting", body),
    Spacer(1, 12),

    Paragraph("Section 2 - IT Provisioning", h1),
    Paragraph("• Laptop ready within 2 hours of Day 1 arrival", body),
    Paragraph("• Standard software: Slack, Zoom, MS Office 365, Jira, Confluence, GitHub", body),
    Paragraph("• VPN credentials issued by IT Security team on Day 1", body),
    Paragraph("• Email format: firstname.lastname@technova.com", body),
    Spacer(1, 12),

    Paragraph("Section 3 - Policies to Acknowledge (Day 1)", h1),
    Paragraph("• HR Policy Handbook (this must be signed within 24 hours)", body),
    Paragraph("• Information Security Policy", body),
    Paragraph("• Remote Work Policy (if applicable)", body),
    Paragraph("• Code of Conduct Agreement", body),
    Spacer(1, 12),

    Paragraph("Section 4 - Benefits Enrollment", h1),
    Paragraph("• Health insurance enrollment window: First 30 days only. After that, must wait for annual open enrollment.", body),
    Paragraph("• Provident Fund enrollment: Automatic from Month 1 of employment", body),
    Paragraph("• Gym membership subsidy: PKR 3,000/month available from Month 3", body),
    Paragraph("• Annual leave begins accruing from Day 1 but cannot be taken in the first 60 days.", body),
    Spacer(1, 12),

    Paragraph("Section 5 - Key Contacts", h1),
    Paragraph("• HR Manager: hr@technova.com", body),
    Paragraph("• IT Helpdesk: it-support@technova.com | ext. 2001", body),
    Paragraph("• Payroll: payroll@technova.com", body),
    Paragraph("• Security Incidents: security@technova.com | emergency hotline: +92-21-111-SECURE", body),
    Spacer(1, 12),

    Paragraph("Section 6 - 30-60-90 Day Plan", h1),
    Paragraph("• <b>First 30 days:</b> Complete all mandatory compliance training, read the team charter and architecture notes, shadow at least two customer or stakeholder sessions, and ship one small documented deliverable with your buddy.", body),
    Paragraph("• <b>Days 31 to 60:</b> Own one small feature or process end to end, present progress at the team review, and complete the security refresher module. Your manager will confirm that system access matches your role.", body),
    Paragraph("• <b>Days 61 to 90:</b> Complete the probation review, agree on goals for the next quarter, and propose one improvement to a team process. The review form is submitted through the HR portal before day 90.", body),
    Paragraph("• <b>Check-ins:</b> Managers hold a weekly 1:1 during the first 90 days. Buddies meet weekly during the first month and biweekly afterwards. Short pulse surveys are sent on day 14 and day 90.", body),
    Spacer(1, 12),

    Paragraph("Section 7 - Learning &amp; Development", h1),
    Paragraph("• <b>Mandatory courses:</b> Security awareness, code of conduct and anti-harassment training must be completed within 14 days of joining. Refreshers are assigned every 12 months and tracked in the learning portal.", body),
    Paragraph("• <b>Learning budget:</b> After probation, each employee may use the annual education allowance described in the HR handbook for job-related certifications, courses or conferences, subject to manager approval.", body),
    Paragraph("• <b>Learning time:</b> Employees may reserve up to 4 hours per month of working time for approved learning. Team knowledge-sharing sessions are held every second Thursday afternoon.", body),
    Paragraph("• <b>Mentoring:</b> The mentoring program is open to employees after 6 months of tenure. Mentor and mentee pairs meet at least twice a month for one quarter.", body),
    Spacer(1, 12),

    Paragraph("Section 8 - Workspace &amp; Facilities", h1),
    Paragraph("• <b>Desks:</b> Floors 3 and 4 use hot-desking. Desks and meeting rooms are booked through the facilities portal; meeting rooms can be reserved up to 7 days in advance.", body),
    Paragraph("• <b>Parking:</b> Parking permits are issued by Facilities after the employee registers the vehicle plate number. Visitor parking must be requested 24 hours in advance.", body),
    Paragraph("• <b>Printing:</b> Print jobs are released with a badge tap at the printer. Confidential documents must be collected immediately and never left in the output tray.", body),
    Paragraph("• <b>Visitors:</b> All visitors must be registered at reception at least 24 hours before arrival and escorted by their host while on company premises. Facility issues are reported to facilities@technova.com.", body),
]

doc = SimpleDocTemplate(OUT_PATH, pagesize=A4)
doc.build(story)
print(f"Generated: {OUT_PATH}")