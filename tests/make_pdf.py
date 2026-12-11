from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
def make(path):
    c = canvas.Canvas(path, pagesize=A4)
    pages = [
     ['Test Tyres Limited - Business Responsibility and Sustainability Report FY 2025-26', 'This report covers all manufacturing plants of the company.', 'About the company and its governance.'],
     ['Principle 6: environment. Energy and emissions summary.', 'Total Scope 1 and Scope 2 emissions were 477,049 tCO2e in FY26.', 'Renewable energy accounted for 21.3 % of total energy consumed.', 'Total waste generated was 1,234 MT in the year. Waste share total consumption 2024.'],
     ['Principle 3 and 5: employees, safety and suppliers.', 'LTIFR for workers was 0.74 per million hours worked.', '78% of upstream suppliers signed the Sustainable Procurement Policy.', 'Our targets were validated by SBTi.'],
    ]
    for lines in pages:
        y = 780
        for l in lines: c.drawString(50, y, l); y -= 22
        c.showPage()
    c.save()
if __name__ == '__main__': make('/tmp/test_brsr.pdf')
