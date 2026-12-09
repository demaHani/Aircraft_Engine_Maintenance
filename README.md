# AeroGuard

AeroGuard predicts when aircraft engines will need maintenance.

An airline exports engine sensor readings to a CSV file. A supervisor uploads the file. AeroGuard then:

1. checks the file,
2. saves the readings,
3. uses AI models to estimate each engine's **remaining useful life (RUL)**, in flight cycles,
4. gives each engine a **Health Score** (0–100) and a **risk level** (Low, Medium, High, Critical),
5. raises alerts and updates the dashboards.

The app analyses data when a file is uploaded. It does not monitor engines in real time.

> AeroGuard supports maintenance decisions. It does not replace them. Its risk levels come from rules set by the AI
> team. They are not checked against airline costs or real failure records.

**Built with:** React + TypeScript (frontend), Flask (backend), SQLite (database), XGBoost and Isolation Forest (AI).

**Demo data:** NASA's C-MAPSS dataset of 707 engines is in `backend/data/engine_sensor_history.csv`. The app starts
empty. Upload this file yourself to try the app.

---

## Quick start

You need **Python 3.12** (3.11 and 3.13 also work, 3.14 does not) and **Node.js 20+**.

**1. Create the settings file.** In the project folder, copy `.env.example` to `.env`. Set `SECRET_KEY` to a random
value. This command makes one:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Never share `.env`, because it holds your secret keys.

**2. Start the backend** (terminal 1):

```bash
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py create-admin       # first time only: creates the administrator account
flask --app wsgi run --port 8000
```

If PowerShell blocks `Activate.ps1`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

**3. Start the frontend** (terminal 2):

```bash
cd frontend
npm ci
npm run dev
```

**4. Open http://localhost:5173** and sign in.

If you change the backend code, restart the backend. You can also add `--reload` to the `flask` command, so it
restarts on its own.

### Run as one server instead

Build the frontend once. Flask then serves the whole app at http://localhost:8000:

```bash
cd frontend && npm ci && npm run build && cd ../backend
FRONTEND_DIST=../frontend/dist flask --app wsgi run --port 8000
# PowerShell: $env:FRONTEND_DIST = "../frontend/dist"; flask --app wsgi run --port 8000
```

---

## First use

1. **Administrator.** Sign in with the account you made with `create-admin`. Create the other user accounts on
   **Actor Management**.
2. **Supervisor.** Sign in and open **Data Batches**. Upload `backend/data/engine_sensor_history.csv` (it takes about
   15 seconds).
3. **Everyone.** Open the fleet dashboard. You can see the risk of each engine, open any engine to see why it got its
   score, and download a PDF report.

### Who can do what

| | Administrator | Supervisor | Maintenance Engineer |
|---|---|---|---|
| Manage users and alert rules | ✓ | | |
| View fleet, engines and PDF reports | ✓ | ✓ | ✓ |
| Upload data and see batch history | view history only | ✓ | |
| Re-run an analysis | | ✓ | one engine at a time |
| Record maintenance work | | | ✓ |

The backend checks these permissions on every request.

---

## Uploading data

**Format:** a CSV file in UTF-8 with one header row and **one row per engine per flight cycle**. You can download a
template from the Data Batches page.

| Columns | What they are |
|---|---|
| `subset`, `unit` | Which engine it is. `FD001` + `7` becomes engine `FD001_7`. The subset must be FD001 to FD004. |
| `cycle` | The flight cycle number (a whole number above 0) |
| `altitude`, `Mach`, `TRA` | The flight conditions: height (in thousands of feet), speed, and the thrust the pilot asked for |
| `T2`, `T24` … `W32` | 21 engine sensors (temperatures, pressures, speeds, flows) |

The column order does not matter, and upper or lower case does not matter. Extra columns are ignored. The meaning and
unit of every column is described in [backend/app/domain/sensors.py](backend/app/domain/sensors.py).

**What happens after an upload:**

- AeroGuard checks the whole file before it saves anything. If there is an error, it tells you the column and row,
  for example "phi contains non-numeric data at row 48."
- It saves a file completely or not at all.
- If a row is already saved, it skips the row. If a new row conflicts with a saved one, it rejects the whole file.
  It never overwrites saved data.
- It analyses each engine that got new data, using all of that engine's saved data. An engine needs at least 5
  cycles before it can be analysed.
- If the analysis fails for one engine, the other engines are still analysed. You can retry the failed engine later.
- Supervisors and engineers get one summary notification for each upload.

---

## How the AI works

1. **Normalise:** the app compares each sensor reading with normal readings taken in the same flight conditions.
2. **Predict RUL:** an XGBoost model estimates the remaining cycles (from 0 to 125).
3. **Find anomalies:** an Isolation Forest model detects unusual engine behaviour.
4. **Explain:** SHAP shows which sensors (up to 3) had the most effect on the prediction.
5. **Score:** Health Score = 0.7 × RUL score + 0.3 × anomaly score. This score sets the risk level and the
   recommended action.
6. **Describe** (optional): if a `GROQ_API_KEY` is set, a language model rewrites the explanation in plain words. It
   never changes the numbers or the risk level.

**Accuracy on the 707 NASA test engines:**

| Average error (RMSE) | Average error (MAE) | Within ±10 cycles | Within ±20 cycles |
|---|---|---|---|
| 11.17 cycles | 7.68 cycles | 72.7 % | 91.8 % |

---

## Settings

Put these in `.env`. Only `SECRET_KEY` is required.

| Setting | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | — | Required. 32 or more random characters. |
| `GROQ_API_KEY` | empty | Turns on explanations written by a language model |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_SENDER` | off | Sends alert e-mails |
| `SESSION_COOKIE_SECURE` | false | Set to true when the app runs behind HTTPS |
| `DATABASE_PATH` | `backend/instance/aeroguard.db` | Where the database is stored |
| `MAX_UPLOAD_MB` | 50 | The largest file you can upload |
| `TOKEN_TTL_MINUTES` | 480 | How long a sign-in lasts |
| `MAX_FAILED_LOGINS`, `LOCKOUT_MINUTES` | 5, 15 | How many wrong passwords lock sign-in, and for how long |
| `FRONTEND_DIST` | empty | The built frontend folder (see "Run as one server") |

You can find all the settings in `.env.example`.

---

## Security

- Passwords are salted and hashed (PBKDF2-SHA256, 600,000 rounds).
- Sign-in uses a secure cookie that scripts cannot read. The token stops working when you sign out.
- Requests from other websites are blocked.
- After 5 wrong passwords, sign-in is locked for 15 minutes.
- The backend checks the user's role on every request.

---

## Tests

```bash
cd backend && python -m unittest discover -s tests -t .   # 147 tests, includes AI accuracy checks
cd frontend && npm test                                   # 61 tests
```

Two PDF tests need `pdftotext`. If it is missing, those tests are skipped.

---

## Project structure

```
backend/
  app/ai/          AI models, preprocessing, explanations
  app/api/         web API routes
  app/services/    main logic: uploads, analysis, alerts, reports, users
  app/ingestion/   CSV checks
  app/security/    passwords, sign-in, roles
  data/            NASA demo data
  models/          trained AI models and the training notebook
frontend/src/      React pages and components
```

---

## Limitations

- The analysis runs inside the web server. Large uploads slow the app down. A server restart stops the analysis,
  but you can retry it.
- The app processes one upload at a time.
- The models only know the 6 flight conditions in the NASA data.
- The app does not support Excel files, real-time data or links to airline systems.
