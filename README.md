---
title: Membership Dashboard
sdk: streamlit
app_file: app.py
python_version: 3.11
---
# Membership Dashboard (Online)

## What you get
- Interactive Streamlit dashboard (Arabic/RTL-friendly)
- Year filter: All + each year
- Values shown on top of bars
- Auto recalculation from Excel
- Admin password protects:
  - Uploading a new Excel file (replaces server data)
  - Editing chart titles (stored on server)

## Data expectations
- Excel file contains a sheet named **Data** (preferred). If not, the first sheet is used.
- Must include a date column named: **Number issue date**

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy online (recommended options)
### Option 1: Streamlit Community Cloud
1. Push these files to GitHub
2. Create a new Streamlit app pointing to `app.py`
3. Add secret `ADMIN_PASSWORD` in Streamlit settings

### Option 2: Render / Railway / Any Python server
Use a Dockerfile or start command:
```bash
streamlit run app.py --server.port $PORT --server.address 0.0.0.0
```
Set env var:
- `DASH_ADMIN_PASSWORD=...`

## Notes on security
This is **app-level authentication** for edits (good for internal use).
If you need stronger security (multiple users/roles, audit log), we can add:
- streamlit-authenticator (hashed passwords)
- SSO / reverse-proxy auth (Nginx basic auth / OAuth)
