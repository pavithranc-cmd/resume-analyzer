| # | Failure case | Status code | Message | LLM calls |
|---|---|---|---|---|
| 1 | LLM does not answer in time | 503 | The AI model did not answer within 1 seconds. Please try again in a minute. | 3 |
| 2 | LLM rate limit (429) | 503 | The AI service is busy right now. Please try again in a minute. | 3 |
| 3 | LLM returns invalid JSON every time | 502 | The AI model gave an unusable answer 3 times. Please try again, or have a person review this resume. | 3 |
| 4 | LLM server error (500) | 502 | The AI service returned an error. Please try again later. | 3 |
| 5 | LLM rejects the API key (401) | 502 | The AI service rejected our request. This is a problem on our side; please contact the administrator. | 1 |
| 6 | API key missing in .env | 503 | The AI service is not set up yet. Please contact the administrator. | 0 |
| 7 | Resume over the token limit | 413 | The resume has 6300 tokens; the limit is 3000. Please shorten it. | 0 |
| 8 | File over 2 MB | 413 | 'big.pdf' is too large. The limit is 2 MB per file. | 0 |
| 9 | Request far over the limit | 413 | The upload is too large. The limit is 2 MB per file. | 0 |
| 10 | Wrong file type (.png) | 415 | 'photo.png' is not supported. Please upload a .pdf, .txt or .md file. | 0 |
| 11 | Image renamed to .pdf | 415 | The content of 'photo.pdf' does not match its file type. | 0 |
| 12 | Scanned PDF without text | 422 | The resume could not be read: no text found (scanned file). | 0 |
| 13 | Empty file | 422 | The resume could not be read: file is empty (0 bytes). | 0 |
| 14 | Corrupt PDF | 422 | The resume could not be read: cannot open PDF (FileDataError). | 0 |
| 15 | No resume sent | 422 | Please send either resume_file or resume_text. | 0 |
| 16 | Job description missing | 422 | Please check your request: job_description: Field required. | 0 |
