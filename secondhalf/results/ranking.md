# Ranking with prompt match_v2 (LLM score, run 1; run 2 shown for consistency)

## Python Developer

| Rank | Candidate | File | Score run 1 | Score run 2 | Same output? | Matched skills | Missing skills |
|---|---|---|---|---|---|---|---|
| 1 | Priya Raman | resume_01.pdf | 85 | 85 | yes | Python, SQL, FastAPI, Django, Django REST Framework, Redis, PostgreSQL, Celery, pytest, AWS Certified Developer, B.Tech in Computer Science and Engineering, 2020, 2023 | Docker, AWS or another cloud, CI/CD pipelines, Automated testing with pytest |
| 2 | Sarah Okafor | resume_03.txt | 85 | 85 | yes | Python, pandas, NumPy, scikit-learn, SQL, Matplotlib, Streamlit, Git, statistics | Docker, AWS, CI/CD pipelines, Automated testing with pytest |
| 3 | Lakshmi Krishna | resume_05.txt | 85 | 85 | yes | SQL, Tableau, Excel, Google Analytics, Python, pandas, statsmodels, forecasting, stakeholder communication | Docker, AWS, Celery, CI/CD pipelines, Automated testing with pytest |
| 4 | C-4471 | resume_07.txt | 85 | 85 | yes | JavaScript, TypeScript, React, Node.js, Express, MongoDB, HTML, CSS, Git, Python, Flask | Docker, AWS, Celery, CI/CD pipelines, Automated testing with pytest |
| 5 | ARJUN NAIR | resume_02.pdf | 75 | 75 | yes | SQL, Excel, Power BI, Python, pandas, BigQuery, statistics, A/B testing, Tableau, basic | Docker, AWS or another cloud, Celery or Redis, CI/CD pipelines (GitHub Actions, Jenkins), Automated testing with pytest |
| 6 | Daniel Kim | resume_04.pdf | 75 | 75 | yes | Java, Spring Boot, Microservices, Kubernetes, Kafka, Docker, Oracle Database, Jenkins, Terraform, Python (scripting) | Docker, AWS or another cloud, Celery or Redis, CI/CD pipelines (GitHub Actions, Jenkins), Automated testing with pytest |
| 7 | Tomás Ferreira | resume_08.pdf | 75 | 75 | yes | Adobe Photoshop, Adobe Illustrator, Adobe InDesign, Figma, Typography, Branding, HTML, CSS | Docker, AWS or another cloud, Celery or Redis, CI/CD pipelines (GitHub Actions, Jenkins), Automated testing with pytest |
| – | VIKRAM SETHI (human-corrected) | resume_06.pdf | failed | failed | – | matching failed 3 times in both runs: send to human review | |

## Data Analyst

| Rank | Candidate | File | Score run 1 | Score run 2 | Same output? | Matched skills | Missing skills |
|---|---|---|---|---|---|---|---|
| 1 | Sarah Okafor | resume_03.txt | 95 | 95 | yes | Python, pandas, NumPy, scikit-learn, SQL, Matplotlib, Streamlit, Git, statistics | Statistics |
| 2 | C-4471 | resume_07.txt | 95 | 95 | yes | JavaScript, TypeScript, React, Node.js, Express, MongoDB, HTML, CSS, Git, Python, Flask | SQL, Excel, BI tool, Power BI, Tableau, Python (pandas) for data cleaning, Statistics, A/B testing, BigQuery or another cloud data warehouse, Google Analytics, Presenting findings to stakeholders, Forecasting |
| 3 | Priya Raman | resume_01.pdf | 85 | 85 | yes | Python, SQL, Django, Django REST Framework, Redis, PostgreSQL, Celery, pytest, AWS Certified Developer, B.Tech in Computer Science and Engineering, 2020, 2023 | FastAPI, BigQuery, Google Analytics, Forecasting, Presentation, AWS Certified Developer, B.Tech in Engineering |
| 4 | ARJUN NAIR | resume_02.pdf | 85 | 85 | yes | SQL, Excel, Power BI, Python, pandas, BigQuery, statistics, A/B testing, Tableau, basic | BI tool: Power BI or Tableau |
| 5 | Daniel Kim | resume_04.pdf | 85 | 85 | yes | Java, Spring Boot, Microservices, Kubernetes, Kafka, Docker, Oracle Database, Jenkins, Terraform, Python (scripting) | BigQuery, Google Analytics, Forecasting |
| 6 | Tomás Ferreira | resume_08.pdf | 85 | 85 | yes | Adobe Photoshop, Adobe Illustrator, Adobe InDesign, Figma, Typography, Branding, HTML, CSS | SQL, Excel, BI tool, Python (pandas), Statistics |
| 7 | VIKRAM SETHI (human-corrected) | resume_06.pdf | 85 | 85 | yes | Python, SQL, Pandas, Spark, AWS-Redshift, Kafka, Docker, Linux Shell Scripting | Airflow, BigQuery, Google Analytics, Forecasting |
| 8 | Lakshmi Krishna | resume_05.txt | 75 | 75 | yes | SQL, Tableau, Excel, Google Analytics, Python, pandas, statsmodels, forecasting, stakeholder communication | A/B testing, BigQuery, Google Analytics, Forecasting |

Consistency (pairs where both runs gave a valid answer: 15 of 16): 15/15 got the same score twice; 15/15 identical outputs (score, skills and reasoning).
