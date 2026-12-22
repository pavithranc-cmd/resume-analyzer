# Bonus: keyword score vs LLM score

| Job | Candidate | Keyword score | LLM v2 | v2 − keyword | LLM v1 | Required items missing (keywords) |
|---|---|---|---|---|---|---|
| data_analyst | Priya Raman | 27 | 85 | +58 | 85 | Excel, BI tool, Statistics |
| data_analyst | ARJUN NAIR | 80 | 85 | +5 | 85 | - |
| data_analyst | Sarah Okafor | 40 | 95 | +55 | 85 | Excel, BI tool |
| data_analyst | Daniel Kim | 13 | 85 | +72 | 85 | SQL, Excel, BI tool, Statistics |
| data_analyst | Lakshmi Krishna | 87 | 75 | -12 | 85 | - |
| data_analyst | VIKRAM SETHI (human-corrected) | 33 | 85 | +52 |  | Excel, BI tool, Statistics |
| data_analyst | C-4471 | 13 | 95 | +82 | 85 | SQL, Excel, BI tool, Statistics |
| data_analyst | Tomás Ferreira | 0 | 85 | +85 | 85 | SQL, Excel, BI tool, Python/pandas, Statistics |
| python_developer | Priya Raman | 100 | 85 | -15 | 85 | - |
| python_developer | ARJUN NAIR | 27 | 75 | +48 | 85 | Python web framework, REST APIs, Git |
| python_developer | Sarah Okafor | 40 | 85 | +45 | 85 | Python web framework, REST APIs |
| python_developer | Daniel Kim | 27 | 75 | +48 | 88 | Python web framework, REST APIs, SQL database, Git |
| python_developer | Lakshmi Krishna | 27 | 85 | +58 | 85 | Python web framework, REST APIs, Git |
| python_developer | VIKRAM SETHI (human-corrected) | 40 | None |  |  | Python web framework, REST APIs, Git |
| python_developer | C-4471 | 40 | 85 | +45 | 85 | REST APIs, SQL database |
| python_developer | Tomás Ferreira | 0 | 75 | +75 | 85 | Python, Python web framework, REST APIs, SQL database, Git |

**data_analyst**: Spearman rank correlation keyword vs LLM v2 = -0.34; vs LLM v1 = nan (nan = one side gives everyone the same score). Mean absolute difference keyword vs v2: 52.6 points; LLM v2 score spread 75-95, keyword spread 0-87.
- keyword top 3: Lakshmi Krishna (87), ARJUN NAIR (80), Sarah Okafor (40)
- LLM v2 top 3: Sarah Okafor (95), C-4471 (95), Priya Raman (85)

**python_developer**: Spearman rank correlation keyword vs LLM v2 = 0.76; vs LLM v1 = -0.21 (nan = one side gives everyone the same score). Mean absolute difference keyword vs v2: 47.7 points; LLM v2 score spread 75-85, keyword spread 0-100.
- keyword top 3: Priya Raman (100), Sarah Okafor (40), VIKRAM SETHI (human-corrected) (40)
- LLM v2 top 3: Priya Raman (85), Sarah Okafor (85), Lakshmi Krishna (85)

