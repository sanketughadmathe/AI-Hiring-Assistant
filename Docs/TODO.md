## BUG
 - Email is not sent

## feature
 - **Delete a candidate** — UI + API to remove a candidate from the pipeline (with confirmation); cascade or block per FK rules on `communications` / `interview_logs`.
 - **Create JD via form** — Dedicated flow (not only chat): pick from **frequently hired roles** (preset titles/templates) and **multi-select technical keywords** (e.g. Java, Python, Spring Boot, SQL, FastAPI, PostgreSQL); submit to generate/preview JD then save (wire to existing JD agent or `create_job`).

 - Job postings: **open / closed / draft / paused** — shown on Job Listings; use **Mark closed** / **Mark open**; Add Candidate form lists **open** jobs only (API `PATCH /jobs/{job_id}` + `GET /jobs/data`).


 - Check the interviewer availability in db before scheduling interview, and ask for other timeslot
 - Changing status sends email to candidate


### Send Email with JD


### improve the prompts
 - while creating a meeting send email & calendar invite
 - greetings in email like "congratulations on clearing the previous round/ on being shortlisted"

### add Authentication if possible
 - Multi tenancy
 - Authentication
 - Authorization


I have already scheduled an interview for Rachana for the Sales Director role. The interview is with Sanket (roc.sanket12@gmail.com) on April 5th, 2024, at 11:00 AM IST.

A calendar invite was sent to both Rachana (konikirachana@gmail.com) and Sanket.



## 6 April
- Table candidate_screenings is not populated on local and cloud as well only on Mounika's local

## 6th april
NEW TODO:

### 1. Show the reasoning live, not just the score, but why that score
### 2. Bulk screening demo
### 3. Bias detection flag
### 4. Analytics dashboard
### 5. Multi lingual JD support



### Responsive UI
### Guardrails for AI responses
### Deafult should be light mode or dark mode based on system preference
