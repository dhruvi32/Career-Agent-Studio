# 🎯 Career Agent Studio — Personalized Job Search & Career Copilot

A lightweight, **zero-dependency local desktop & web application** (for **macOS** and **Windows 10/11**) that lets any job seeker set up their profile **once** — by uploading a **PDF, DOCX, or TXT resume** (or pasting resume text) — and immediately discover live jobs, score ATS fit, export tailored resumes, build interview cheat-sheets, find alumni/recruiter referrals, and manage applications locally.

Works for **any profession, industry, experience level, location, and salary currency**.

---

## ✨ Key Features

1. **One-Time Guided Onboarding (UI & CLI)**
   - On first launch, a 3-step setup wizard opens automatically:
     1. **Resume Input**: Drag-and-drop or upload `.pdf`, `.docx`, or `.txt` resumes, **or** paste resume text directly.
     2. **Auto-Captured & Editable Profile**: Automatically extracts Name, Contact/Links, Skills, Certifications, Total Experience, Work History, and Education/University for quick review.
     3. **Job Search Preferences**: Set Target Roles, Preferred Locations, Expected Salary & Currency, Experience Range, Target Companies, and Minimum Match Threshold.
   - Saved locally — only prompts once! Edit anytime in-app via **`👤 Profile & Resume`** or **`⚙️ Preferences`**.

2. **On-Demand Live Job Discovery (`⚡ Scan Live Jobs`)**
   - Queries official public ATS boards (Greenhouse, Lever), remote & global tech boards (Arbeitnow, Remotive), Amazon Jobs API, and LinkedIn live search — dynamically filtered and scored against **your** profile and preferences.
   - Runs strictly on demand when you click **Scan Live Jobs** or **Refresh** (no surprise background scraping crons).

3. **4-Tab Career Copilot Drawer (`📄 Copilot Prep`)**
   - **📊 ATS Fit & Cover Pitch**: Real keyword gap analysis comparing each job description against your skills, plus a tailored **"Why Me"** pitch.
   - **🎯 Interview Prep**: Company intelligence, role-specific technical questions, and STAR stories mapped to your experience (printable as PDF).
   - **🤝 Alumni & Recruiters**: 1-click LinkedIn people searches for your **actual university alumni**, **past-company network**, **hiring managers**, and **recruiters**, plus ready-to-send outreach drafts.
   - **📄 Tailored ATS Resume**: Printable HTML/PDF, LaTeX (`.tex`), and Markdown (`.md`) resumes generated from your saved profile.

4. **Application Lifecycle Tracker & Follow-Up Watchdog**
   - Dual **Kanban Board** (`Identified` → `Tailored` → `Applied` → `Screening` → `Interview` → `Offer`) and **Data Table** view.
   - Save interview dates & recruiter notes (`📝`), get automatic 5-day follow-up alerts, and export to CSV (`data/applications.csv`).

5. **Daylight & Obsidian Night Modes**
   - Toggle themes anytime; opens in a dedicated standalone Desktop App Window via Chrome/Edge (`--app` mode) or your default browser.

---

## 💻 Quick Start (macOS & Windows)

### 📥 How to Download
- **Option A — macOS Installer (`.dmg`, Recommended for Mac)**: [Download Career-Agent-Studio-Mac.dmg](https://github.com/dhruvi32/Career-Agent-Studio/releases/latest/download/Career-Agent-Studio-Mac.dmg) (or visit [Releases](https://github.com/dhruvi32/Career-Agent-Studio/releases/latest)).
- **Option B — Windows (1-Click ZIP Download)**: [Download Career-Agent-Studio-main.zip](https://github.com/dhruvi32/Career-Agent-Studio/archive/refs/heads/main.zip), right-click → **Extract All**, and open the extracted folder.
- **Option C — Clone with Git**:
  ```bash
  git clone https://github.com/dhruvi32/Career-Agent-Studio.git
  cd Career-Agent-Studio
  ```

### 💾 Storage & System Requirements
- **App Footprint**: **~1.6 MB** total (including source code, UI, and the macOS Universal `.app` launcher).
- **Local Runtime Data**: **~2–15 MB** typical disk usage as you scan jobs, save resumes/prep PDFs, and track applications in SQLite.
- **OS**: macOS (Apple Silicon & Intel) or Windows 10/11.
- **Python 3.9+** ([python.org/downloads](https://www.python.org/downloads/) — on Windows, check **"Add Python to PATH"**).
- **Zero `pip install` required!** Built 100% on Python's built-in standard library (`http.server`, `sqlite3`, `zipfile`, `zlib`, `urllib`, `json`).
- **Browser**: **Google Chrome or Microsoft Edge** recommended for standalone Desktop App Window mode (any modern browser works).

### 🍎 macOS
1. **Using the `.dmg` Installer (Recommended)**:
   - [Download Career-Agent-Studio-Mac.dmg](https://github.com/dhruvi32/Career-Agent-Studio/releases/latest/download/Career-Agent-Studio-Mac.dmg), open it, and drag **Career Agent Studio** onto **Applications**.
   - Launch **Career Agent Studio** from **Applications** or **Launchpad**.
   - *(If macOS shows `"Career Agent Studio" Not Opened`: click **Done**, then go to **System Settings → Privacy & Security → Open Anyway**, or run `xattr -cr "/Applications/Career Agent Studio.app"` in Terminal.)*
2. **Or from the downloaded ZIP / cloned folder**:
   - Double-click **`Start_Career_Agent.command`** or **`Career Agent Studio.app`** in Finder (or run `python3 launch_app.py open` in Terminal).
3. Complete the one-time onboarding wizard in the app window and click **Save & Scan Live Jobs**.

### 🪟 Windows (10 / 11)
1. [Download Career-Agent-Studio-main.zip](https://github.com/dhruvi32/Career-Agent-Studio/archive/refs/heads/main.zip) and extract it anywhere (e.g., `Documents` or `Desktop`).
2. Double-click **`Start_Career_Agent.bat`** (or run `python launch_app.py open` in Command Prompt / PowerShell).
3. *(Optional)* Double-click **`Setup_Windows_AutoStart.bat`** if you want the local web server to start automatically on Windows login.
4. Complete the one-time onboarding wizard and start scanning!

### 🔄 Updating Career Agent Studio
- When a new release is published, an **Update Available** banner appears automatically inside the app:
  - **`git clone` users**: Click **⚡ Update & Restart** in the banner (or run `git pull`).
  - **`.dmg` / ZIP users**: Click **⬇️ Download .dmg / .zip** in the banner and replace the app—your saved profile, preferences, and job vault stay untouched.

---

## 🛠️ CLI Commands

| Command | Action |
|---|---|
| `python3 launch_app.py open` | Start local server & open Career Agent Studio window |
| `python3 launch_app.py status` | Check live server status, PID & data directory |
| `python3 launch_app.py start` / `stop` / `restart` | Manage local background server |
| `python3 quickstart.py` | Optional terminal setup wizard (alternative to UI onboarding) |
| `python3 runner.py` | Run an on-demand CLI discovery & resume tailoring pass |
| `python3 tracker.py list` | List tracked applications from CLI |
| `python3 -m unittest discover -s tests -v` | Run automated unit & integration test suite |

---

## 📁 Project Structure

```text
career-agent-studio/
├── Career Agent Studio.app/     # macOS Universal (arm64/x86_64) App Launcher
├── build_mac_dmg.sh             # Builds Career-Agent-Studio-Mac.dmg locally
├── Start_Career_Agent.command   # macOS double-click launcher
├── Start_Career_Agent.bat       # Windows double-click launcher
├── Setup_Windows_AutoStart.bat  # Windows optional login auto-start manager
├── start_app.sh                 # macOS / Linux shell launcher
├── launch_app.py                # Cross-platform launcher & server manager
├── server.py                    # Local HTTP server & REST API (127.0.0.1:8765)
├── runner.py                    # Optional CLI on-demand pipeline runner
├── tracker.py                   # CLI application lifecycle tracker
├── quickstart.py                # Optional CLI onboarding wizard
├── parsers/                     # Pure-Python PDF, DOCX, TXT & pasted text parser
├── scrapers/                    # Dynamic multi-board & ATS job scrapers
├── matcher/                     # Dynamic job scorer & ATS keyword gap analyzer
├── resume/                      # Dynamic LaTeX, HTML/PDF & Markdown resume builder
├── prep/                        # Role & company interview cheat-sheet generator
├── alumni/                      # Dynamic alumni & recruiter LinkedIn finder
├── linkedin/                    # Dynamic LinkedIn headline & bio optimizer
├── data/                        # Local SQLite DB (career_vault.db), JSON & CSV (gitignored)
├── config/
│   ├── profile_template.json    # Clean template (user's profile.json is gitignored)
│   └── criteria_template.json   # Clean template (user's criteria.json is gitignored)
├── ui/                          # Daylight/Night Studio frontend & SVG logo
└── tests/                       # Isolated unit & integration test suite
```

---

## 🔒 Privacy & Local Data Safety

- Binds strictly to `127.0.0.1` (`localhost`) — never exposed to external networks.
- Your uploaded resume, extracted profile (`config/profile.json`), preferences (`config/criteria.json`), SQLite vault (`data/career_vault.db`), and generated resumes (`output/`) stay **100% on your device** and are excluded from Git tracking via `.gitignore`.
- **Zero telemetry, zero cloud accounts, zero LinkedIn login/cookies required.**
