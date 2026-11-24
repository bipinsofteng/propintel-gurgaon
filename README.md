# Gurgaon Property Buyer Intelligence — Phase 1

Python MVP for managing Gurgaon buyer enquiries and residential flat/plot inventory.

## Included
- Streamlit dashboard
- SQLite database created automatically
- Fictional demo leads and properties
- Manual buyer enquiry creation and lead status updates
- Manual flat and plot inventory management
- Rule-based lead scoring
- Buyer/property matching
- Follow-up activity history
- Location, property type, budget and timeline analytics
- Offline use after dependencies are installed

## Requirements
Python 3.10 or newer.

## Windows / VS Code PowerShell
```powershell
cd gurgaon_property_intelligence
py -m venv .venv
.venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```
If `py` is unavailable, use `python`.

## macOS / Linux
```bash
cd gurgaon_property_intelligence
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Open the local URL Streamlit prints, usually http://localhost:8501.

## Data
Database file: `data/property_intelligence.db`. Records persist after closing the app.
Seeded records are fictional examples, not real buyers, listings, prices or market statistics.
To reset the demo database, stop the app and delete that database file; it will be recreated on next launch.

## Phase 1 limitations
- No access to private Google search histories.
- No Google Ads / Google Lead Form integration yet.
- No live property feeds or verified real listings.
- No automated WhatsApp, SMS or email sending.
- Lead score is a transparent sample rule, not a validated prediction.
- This is a local single-user MVP, not yet hardened for public production.
- Before production, add authentication, encryption of personal data, audit logging, backups, proper consent/retention workflows and deployment security.
