"""Write the sample resumes into data/resumes/.

All people, companies and contact details are invented (dummy data).
8 real resumes (5 PDF, 3 text) + 3 bad inputs to test validation:
  scanned.pdf  a resume page saved only as an image (no text layer)
  blank.pdf    a PDF with one empty page
  empty.txt    a text file with only whitespace
The PDFs carry a repeated header, a footer and page numbers so that the
cleaning step in resume_reader.py has something to remove.
"""
from pathlib import Path

import pymupdf

OUT = Path(__file__).parent / "data" / "resumes"
OUT.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------- PDFs
# Each PDF: (file name, running header, list of page texts)
PDFS = [
    ("resume_01.pdf", "PRIYA RAMAN  |  Curriculum Vitae", [
        """Priya Raman
Backend Developer (Python)
Chennai, India  |  priya.raman@example.com  |  +91 90000 00001

SUMMARY
Backend developer with 6 years of experience building REST APIs and data-heavy
services in Python. Comfortable owning a service from design to production.

EXPERIENCE
Senior Software Engineer - Finlytics Pvt Ltd, Chennai          Jul 2023 - Present
\u2022 Built and maintain 7 FastAPI microservices that handle 2 million requests a day.
\u2022 Added Redis caching to the pricing API, which cut p95 latency by 40%.
\u2022 Moved deployments to Docker on AWS ECS with GitHub Actions pipelines.
\u2022 Mentor two junior engineers and run the weekly code review.

Software Engineer - CodeNest Solutions, Coimbatore              Jan 2021 - Jun 2023
\u2022 Developed REST APIs with Django REST Framework and PostgreSQL.
\u2022 Wrote background jobs with Celery and raised unit-test coverage with pytest
  from 35% to 80%.
""",
        """SKILLS
Languages: Python, SQL
Frameworks: FastAPI, Django, Django REST Framework, Celery
Data: PostgreSQL, Redis
DevOps: Docker, AWS (ECS, S3, Lambda), GitHub Actions, Git
Testing: pytest

EDUCATION
B.Tech in Computer Science and Engineering - Anna University, Chennai, 2020

CERTIFICATIONS
AWS Certified Developer - Associate, 2023
"""]),

    ("resume_02.pdf", "Arjun Nair - Resume", [
        """ARJUN NAIR
Data Analyst  |  Bengaluru  |  arjun.nair@example.com

PROFILE
Data analyst with 3 years of experience turning sales and store data into
dashboards and decisions.

WORK EXPERIENCE
Data Analyst, RetailMart Analytics, Bengaluru                   Apr 2025 - Present
\u2022 Write SQL on PostgreSQL and BigQuery to build weekly sales reports.
\u2022 Built 12 Power BI dashboards used by 40 store managers.
\u2022 Designed and analysed 6 A/B tests on store promotions.

Junior Analyst, Insightly Consulting, Bengaluru                 Jan 2024 - Mar 2025
\u2022 Cleaned client data in Python (pandas) and Excel.
\u2022 Prepared monthly KPI reports in Excel with pivot tables.

SKILLS
SQL, Excel, Power BI, Python, pandas, BigQuery, statistics, A/B testing,
Tableau (basic)

EDUCATION
B.Com (Hons) - Christ University, Bengaluru, 2023
Google Data Analytics Professional Certificate, 2023
"""]),

    ("resume_04.pdf", "Daniel Kim \u2014 Resume", [
        """DANIEL KIM
Lead Software Engineer  |  Seoul, South Korea  |  daniel.kim@example.com

SUMMARY
Engineer with over 10 years of experience designing payment systems in Java.
Led teams of up to 8 engineers.

EXPERIENCE
Lead Engineer - CloudPay, Seoul                                 Mar 2019 - Present
\u2022 Designed Java / Spring Boot microservices processing 5 million payments a month.
\u2022 Run the services on Kubernetes; introduced Kafka for event streaming.
\u2022 Wrote Python scripts to automate deployment checks.
\u2022 Led a team of 8 engineers; hired 4 of them.
""",
        """Software Engineer - Telenet Systems, Busan                     Jan 2016 - Feb 2019
\u2022 Built Java EE services on Oracle Database.
\u2022 Set up Jenkins build pipelines for 15 services.

SKILLS
Java, Spring Boot, Microservices, Kubernetes, Kafka, Docker, Oracle Database,
Jenkins, Terraform, Python (scripting)

EDUCATION
B.S. in Computer Engineering - Seoul National University, 2015
"""]),

    ("resume_06.pdf", "Vikram Sethi - Resume - CONFIDENTIAL", [
        # deliberately messy: odd spacing, tabs, mixed bullets, typos,
        # a word split over two lines and an unclear experience line
        """VIKRAM   SETHI
   data   engineer  ||  Pune   ||   vikram.s@example.com

SUMMARY :-   8+ yrs   exp in data  engg.  Total Exp  -  2017 to date
building ETL pipe lines &  data   platforms.

EXPERIENCE
* Data Engineer   @ Quantix Analytics   (2017 -  now)
  -  ETL pipelines in python  + Airflow ,   daily loads into Redshift
  >  spark jobs for 3 TB/day click data ;  AWS glue  catalog
  \u25aa  reduced nightly load time  from 6 hrs to 1.5 hrs
  -  develop-
ment of data quality checks (great expectations)

skills  :  Pyhton, sql ,pandas,,  airflow ; spark| AWS-glue  redshift
""",
        """EDUCATION
B.E (mech)   -   VTU   -   2016

misc :   kafka (basic),  docker ,
\t\tlinux shell  scripting
"""]),

    ("resume_08.pdf", "Tom\u00e1s Ferreira  \u00b7  Portfolio & CV", [
        """Tom\u00e1s Ferreira
Senior Graphic Designer  |  Porto, Portugal  |  tomas.ferreira@example.com

ABOUT
Graphic designer with 7 years of experience in branding and print.

EXPERIENCE
Senior Designer - Studio Norte, Porto                           Jan 2022 - Present
\u2022 Lead brand identity projects for 20+ clients, from logo to style guide.
\u2022 Design packaging and print campaigns in Adobe Illustrator and InDesign.

Designer - Ink & Co, Lisbon                                     Jan 2020 - Dec 2021
\u2022 Created social media graphics and posters in Adobe Photoshop.
\u2022 Built simple landing pages in HTML and CSS.

SKILLS
Adobe Photoshop, Adobe Illustrator, Adobe InDesign, Figma, Typography,
Branding, HTML, CSS

EDUCATION
BA in Graphic Design - University of Porto, 2019
"""]),
]

# ----------------------------------------------------------------- text files
TEXTS = {
    "resume_03.txt": """Sarah Okafor
Leeds, UK | sarah.okafor@example.com | github.com/sarah-okafor-demo

PROFILE
Recent MSc Data Science graduate. Looking for a first full-time role in data.

EDUCATION
MSc Data Science, University of Leeds, 2026
BSc Mathematics, University of Lagos, 2024

EXPERIENCE
Data Science Intern, HealthBridge, Leeds (Jun 2025 - Sep 2025)
- Built a patient no-show prediction model with scikit-learn (0.81 AUC).
- Wrote SQL queries to pull appointment data.

PROJECTS
- Sentiment analysis of product reviews with Hugging Face transformers.
- Interactive Streamlit dashboard of UK house prices.

SKILLS
Python, pandas, NumPy, scikit-learn, SQL, Matplotlib, Streamlit, Git, statistics
""",

    "resume_05.txt": """LAKSHMI KRISHNAN
Business Data Analyst | Hyderabad | lakshmi.k@example.com

SUMMARY
Analyst with 7 years of analytics experience across marketing and energy.
Returned to work in 2023 after a career break.

EXPERIENCE
Business Data Analyst - GreenGrid Energy, Hyderabad (Jan 2023 - Present)
* Build Tableau dashboards on energy demand for the operations team.
* Forecast monthly demand in Python (pandas, statsmodels); error down 18%.
* Present findings to senior stakeholders every month.

Career break (Sep 2019 - Dec 2022)
* Full-time caregiver for a family member.
* Completed online courses in SQL and Tableau.

Marketing Analyst - BrightAds, Chennai (Jun 2016 - Aug 2019)
* Reported campaign results with Google Analytics and Excel.
* Wrote basic SQL queries for campaign data.

SKILLS
SQL, Tableau, Excel, Google Analytics, Python, pandas, statsmodels, forecasting,
stakeholder communication

EDUCATION
MBA (Marketing) - Symbiosis Institute, Pune, 2016
BSc Statistics - University of Madras, 2014
""",

    "resume_07.txt": """Candidate ID: C-4471
Contact through the recruitment portal (c4471.applicant@example.com)

ROLE
Full-Stack Developer, about 6 years of experience.

EXPERIENCE
Full-Stack Developer, ShopSphere (Jan 2023 - Present)
- Build the storefront in React and TypeScript.
- Write Node.js / Express APIs backed by MongoDB.
- Cut page load time by 35% with code splitting.

Frontend Developer, PixelCraft (Feb 2021 - Dec 2022)
- Built responsive web apps in React and JavaScript.
- Wrote a small internal tool in Python with Flask.

SKILLS
JavaScript, TypeScript, React, Node.js, Express, MongoDB, HTML, CSS, Git,
Python (basic), Flask
""",
}

SCANNED_TEXT = """Nadia Petrova
QA Engineer | Sofia, Bulgaria | nadia.petrova@example.com

EXPERIENCE
QA Engineer - TestLab, Sofia (2021 - Present)
- Automated web tests with Selenium and Python.

SKILLS
Selenium, Python, Jira, Postman
"""


def text_page(doc, body, header=None, footer=None):
    page = doc.new_page(width=595, height=842)  # A4
    if header:
        page.insert_textbox(pymupdf.Rect(50, 25, 545, 45), header, fontsize=8,
                            fontname="helv", align=pymupdf.TEXT_ALIGN_CENTER)
    rest = page.insert_textbox(pymupdf.Rect(50, 60, 545, 790), body,
                               fontsize=10, fontname="helv")
    assert rest >= 0, "text did not fit on the page"
    if footer:
        page.insert_textbox(pymupdf.Rect(50, 800, 545, 820), footer, fontsize=8,
                            fontname="helv", align=pymupdf.TEXT_ALIGN_CENTER)
    return page


def make_pdfs():
    for name, header, pages in PDFS:
        doc = pymupdf.open()
        for i, body in enumerate(pages, 1):
            text_page(doc, body, header=header, footer=f"Page {i} of {len(pages)}")
        doc.save(OUT / name)
        print("wrote", name, f"({len(pages)} page(s))")


def make_texts():
    for name, body in TEXTS.items():
        (OUT / name).write_text(body, encoding="utf-8")
        print("wrote", name)


def make_bad_inputs():
    # scanned.pdf: draw the page, turn it into a picture, keep only the picture
    src = pymupdf.open()
    text_page(src, SCANNED_TEXT, footer="Page 1 of 1")
    pix = src[0].get_pixmap(dpi=110, colorspace=pymupdf.csGRAY)
    scan = pymupdf.open()
    page = scan.new_page(width=595, height=842)
    page.insert_image(page.rect, pixmap=pix)
    scan.save(OUT / "scanned.pdf")
    print("wrote scanned.pdf (image only)")

    blank = pymupdf.open()
    blank.new_page(width=595, height=842)
    blank.save(OUT / "blank.pdf")
    print("wrote blank.pdf (one empty page)")

    (OUT / "empty.txt").write_text("   \n\n \t \n", encoding="utf-8")
    print("wrote empty.txt (whitespace only)")


if __name__ == "__main__":
    make_pdfs()
    make_texts()
    make_bad_inputs()
