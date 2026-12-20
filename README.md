# PFE Hunter

**5 AI agents that find internship (PFE) and junior offers, tailor your CV and cover letter to each offer, apply by e-mail, and follow the recruiters' replies and your interviews, automatically and for free.**

Everything runs on your own PC: your data (CV, e-mails, applications) stays with you, with no subscription and no paid API.

| Agent | What it does |
|---|---|
| **1. Hunter** | Searches every 6 h on LinkedIn (Tunisia + 10 countries), Tanitjobs, Keejob, TunisieTravail, Stage.tn, France Travail, 1jeune1solution, jobs.ch, jobup.ch, Arbeitnow and the web. Also reads your **job-alert e-mails** (Indeed, Welcome to the Jungle, HelloWork, JobTeaser, Glassdoor, APEC…). Each offer gets a match score against your **real** skills. Only offers **in your field** (at least 2 of your core skills, or one in the title) are kept; work-study/apprenticeship and 2-year-diploma offers, and offers written in a language you don't list (German, Dutch, Italian, Spanish), are dropped. |
| **2. CV + letter** | For each matching offer: a CV (FR or EN, depending on the offer's language) with the offer's keywords that you really have, a motivation letter based on your own experiences, PDFs, and an **ATS score**. |
| **3. Application** | Sends CV + letter by e-mail to the recruiter (address in the offer, or the HR address found on the company's website). Best matches first, one application per company, 15 e-mails max per day. Generic addresses (info@, communications@…) are not used, except contact@ of small Tunisian companies; addresses whose domain doesn't exist are skipped. Offers that only accept their own careers portal are marked "Prête". |
| **4. Inbox** | Reads your Gmail every hour: interview, acceptance, refusal, "apply on our site", wrong address. Interviews get a **calendar invitation** in Gmail and a **reminder the day before**. Gmail's "address not found" notices are matched to the offer: the bad address is removed and the offer goes back to "Prête". |
| **5. Quality check** | Runs before each sending: checks that each offer has both PDFs, that the CV carries your e-mail and that the letter names the right company. Files that fail go back to agent 2 and are never sent until they pass. Logs sent / delivered / bounced / replied. |

The **dashboard** (http://127.0.0.1:8765) shows offers found, applications sent (delivered vs. bounced), reply rate, interviews with their dates, acceptances and refusals.

---

## Requirements

- **Windows 10 or 11**
- **Microsoft Word** (to convert the CVs to PDF)
- **Python 3.10 or newer**: https://www.python.org/downloads/. During install, tick **"Add python.exe to PATH"**.
- A **Gmail** account with **2-Step Verification** turned on

## Installation (10 minutes)

1. **Download the project**: green **Code** button, then **Download ZIP**, and unzip it (for example to `Documents\PFE_HUNTER`).
   Or: `git clone <repo URL>`
2. **Double-click `install_windows.cmd`.**
   On the first run it creates `profile.json` and opens it in Notepad.
3. **Fill in `profile.json` with YOUR data** (see below), save, then **double-click `install_windows.cmd` again**.
   It installs the packages, checks your profile, creates the automatic tasks and opens the dashboard.
4. **Connect Gmail:**
   - go to https://myaccount.google.com/apppasswords, name it "PFE Hunter" and click **Create**;
   - copy the **16 letters** (e.g. `abcd efgh ijkl mnop`);
   - in the dashboard: **Réglages**, paste them, **Enregistrer**. The dashboard checks the key with Gmail before saving.
   - ⚠️ A backup code (8 digits) and your normal password don't work.
5. Click **"Lancer les 5 agents"**. That's it: after that everything runs on its own.

## Filling in `profile.json`

`profile.json` contains everything personal. It is **never** pushed to GitHub (see `.gitignore`).

| Field | Content |
|---|---|
| `name`, `email`, `phone`, `linkedin`, `city` | Your details (the e-mail is the Gmail address that sends the applications) |
| `file_slug` | Used in file names: `CV_<file_slug>.pdf` |
| `letter` | The fixed sentences of your letter: introduction, the internship you are looking for, closing, short e-mail text |
| `evidence` | **Your experiences**, one paragraph each (FR + EN). The letter picks the 3 that best fit each offer, based on `keys` |
| `my_skills` | **Only the skills you really have.** The ATS score and the keywords added to the CV come from this list. List of keys: the `V = {` dictionary in `agents.py` |
| `cv` | Your CV: headline, profile, sections (experience, projects, education, skills, languages) |
| `cv_dir` | Leave empty `""` (the built-in generator is used). Advanced: a folder containing your own `build_cv.py` / `build_cv_en.py` |

**Honest ATS:** the score only counts the skills in `my_skills`. To raise it, add a skill you **really** master to your CV and to `my_skills`. Never a skill you don't have: the recruiter will check in the interview.

## Getting offers from Indeed, Welcome to the Jungle, HelloWork…

These sites block robots, but they send their new offers by e-mail. Create **job alerts** with your Gmail address:

- **Indeed** (fr.indeed.com, tn.indeed.com): search, then "Recevoir les nouvelles offres par e-mail"
- **Welcome to the Jungle**: search, then "Créer une alerte"
- **HelloWork, JobTeaser (your school), APEC, Glassdoor**: same

Agent 1 reads these e-mails and adds the offers automatically.

## Settings (`config.json`)

| Setting | Default | Role |
|---|---|---|
| `queries`, `queries_tunisia_boards`, `queries_abroad_boards`, `web_queries` | industrial engineering searches | **Adapt them to your field** |
| `locations` | Tunisia + 10 countries | LinkedIn countries |
| `sources` | all | Remove a source to disable it |
| `min_match` | 60 | Minimum match to prepare an application |
| `min_ats` | 98 | Minimum ATS score to send by e-mail |
| `daily_send_cap` | 15 | E-mails per day (stay under 40 so Gmail doesn't block you) |
| `title_must` / `title_blacklist` | | Words required / excluded in offer titles |

`min_ats`, `min_match`, the daily limit and automatic sending can also be changed in **Réglages** in the dashboard.

## Manual commands

```
python agents.py all        # all agents, in order (hunt, tailor, audit, apply, inbox)
python agents.py hunt       # agent 1 only (also: tailor, audit, apply, inbox)
python agents.py rescore    # recompute scores after changing my_skills
python agents.py selftest   # self-test
start_dashboard.cmd         # open the dashboard
uninstall_windows.cmd       # remove the automatic tasks
```

## Files

| File | Role |
|---|---|
| `agents.py` | The 5 agents |
| `server.py`, `dashboard.html` | Local dashboard (127.0.0.1 only) |
| `cv_builder.py` | Built-in ATS CV generator (one column, no tables or images) |
| `config.json` | Search settings |
| `profile.example.json` | Profile template, to copy to `profile.json` |
| `install_windows.cmd` / `uninstall_windows.cmd` | Install / uninstall |
| *(created locally)* `profile.json`, `secrets.json`, `pfe.db`, `candidatures\` | Your private data, never shared |

## Limits to know

- **Big companies** (Renault, Thales…) only accept their own careers site: the offer goes to "Prête", open the link and apply with the PDFs already prepared in `candidatures\`.
- **LinkedIn** sometimes limits the number of searches: the agent stops and continues at the next run.
- **No paid AI**: matching, ATS score, CV and letter use rules and templates, with no API key. The scoring vocabulary (`V` in `agents.py`) targets industrial / electromechanical / maintenance / automation engineering. For another field, add your keywords there.
- Windows only (Word is used for the PDFs).

## Troubleshooting

| Problem | Fix |
|---|---|
| "Gmail refuse ce mot de passe" | Create a new app password (16 letters), not a backup code |
| "profile.json missing" | Run `install_windows.cmd` or copy `profile.example.json` to `profile.json` |
| The dashboard doesn't open | Double-click `start_dashboard.cmd` |
| CVs without PDFs | Check that Microsoft Word is installed and activated |
| "Self-test failed" | A `my_skills` key doesn't exist in `V`: check the spelling |
