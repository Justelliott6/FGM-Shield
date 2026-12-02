# FGM Shield — Local Reconstruction (working MVP)

This is a **new functional reconstruction** based on recovered FGM Shield / FMG Shield project notes and Emergent source excerpts. It is **not a byte-for-byte recovery** of the original Emergent project. The original snippets showed FastAPI/MongoDB and some React code, but the complete original source was not available for export. This version uses FastAPI, a plain browser UI, and local SQLite to avoid external accounts and keep installation simple.

## Windows 11 setup

1. Extract the ZIP to a new folder **outside SKYNZ**.
2. Open that folder in VS Code, then open Terminal > New Terminal.
3. Run `py -m venv .venv`
4. Run `.venv\\Scripts\\python.exe -m pip install -r requirements.txt`
5. Run `.venv\\Scripts\\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8090`
6. Open **http://127.0.0.1:8090** in your browser.

Alternatively on macOS/Linux, use `python3 -m venv .venv`, `source .venv/bin/activate`, `pip install -r requirements.txt`, and `uvicorn server:app --host 127.0.0.1 --port 8090`.

## Included and working

- Add and list subscriptions
- Mark Keep / End / Not Sure / Not Mine (End **does not cancel** with providers)
- Calculate monthly and yearly equivalent cost; excludes End and Not Mine
- Flag upcoming renewals in the next 30 days when dates are provided
- Preview suggestions from pasted receipts or local UTF-8 .txt files
- Review and save suggestions (not automatic)
- Export CSV, delete individual or all records
- Sample demo data
- Local SQLite storage at `fgm_shield.db`

## Important limitations

- Receipt extraction is **rule-based**, not AI, and may misidentify services, amounts, or billing cycles. It does not verify a subscription exists. Review every field.
- No Gmail, Outlook, bank, payment, external account, or OpenAI integration.
- No login/authentication; use only on your own computer bound to 127.0.0.1. **Do not deploy publicly** as-is.
- No background renewal notifications; upcoming dates appear when the page is opened.
- This is not integrated into SKYNZ yet. SKYNZ's working files have not been changed.
- Data is stored locally and deleted via the UI; a copied database or system backup would be separate.

## Next integration step

Once the standalone app is validated on your machine, add a private link or embed to the personal SKYNZ creator page; for any public deployment, first implement authentication, tenant isolation, access controls, encryption, and a secure API boundary.
