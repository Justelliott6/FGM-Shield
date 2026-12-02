"""FGM Shield local-first reconstruction. No credentials or bank connections."""
import csv
import io
import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv('FGM_DB_PATH', str(ROOT / 'fgm_shield.db')))
app = FastAPI(title='FGM Shield', version='0.1.0')

@contextmanager
def database():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS subscriptions (
          id INTEGER PRIMARY KEY AUTOINCREMENT, service TEXT NOT NULL,
          amount REAL NOT NULL, billing_cycle TEXT NOT NULL,
          renewal_date TEXT, category TEXT NOT NULL DEFAULT 'Other',
          status TEXT NOT NULL DEFAULT 'not_sure', source TEXT NOT NULL DEFAULT 'manual',
          confidence REAL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
        db.commit()
        yield db
    finally:
        db.close()

class Subscription(BaseModel):
    service: str = Field(min_length=1, max_length=150)
    amount: float = Field(ge=0, le=1000000)
    billing_cycle: str = 'monthly'
    renewal_date: str | None = None
    category: str = 'Other'
    status: str = 'not_sure'
    source: str = 'manual'
    confidence: float | None = Field(default=None, ge=0, le=1)

VALID_CYCLES = {'weekly', 'monthly', 'quarterly', 'yearly'}
VALID_STATUSES = {'keep', 'end', 'not_sure', 'not_mine'}

def validate(s: Subscription):
    if s.billing_cycle not in VALID_CYCLES or s.status not in VALID_STATUSES:
        raise HTTPException(422, 'Invalid billing cycle or status')
    if s.renewal_date:
        try: date.fromisoformat(s.renewal_date)
        except ValueError: raise HTTPException(422, 'Renewal date must be YYYY-MM-DD')

def serialize(row):
    return dict(row)

@app.get('/')
def home():
    return FileResponse(ROOT / 'static' / 'index.html')

@app.get('/app.js')
def js():
    return FileResponse(ROOT / 'static' / 'app.js', media_type='application/javascript')

@app.get('/styles.css')
def css():
    return FileResponse(ROOT / 'static' / 'styles.css', media_type='text/css')

@app.get('/api/health')
def health():
    return {'ok': True, 'app': 'FGM Shield', 'storage': 'local SQLite'}

@app.get('/api/subscriptions')
def list_subscriptions():
    with database() as db:
        return [serialize(x) for x in db.execute('SELECT * FROM subscriptions ORDER BY id DESC')]

@app.post('/api/subscriptions', status_code=201)
def create_subscription(s: Subscription):
    validate(s)
    with database() as db:
        cur = db.execute('''INSERT INTO subscriptions
          (service, amount, billing_cycle, renewal_date, category, status, source, confidence)
          VALUES (?,?,?,?,?,?,?,?)''', (s.service.strip(), s.amount, s.billing_cycle,
          s.renewal_date, s.category, s.status, s.source, s.confidence))
        db.commit()
        return serialize(db.execute('SELECT * FROM subscriptions WHERE id=?', (cur.lastrowid,)).fetchone())

@app.patch('/api/subscriptions/{item_id}/status')
def change_status(item_id: int, status: str):
    if status not in VALID_STATUSES: raise HTTPException(422, 'Invalid status')
    with database() as db:
        cur = db.execute('UPDATE subscriptions SET status=? WHERE id=?', (status, item_id))
        db.commit()
        if not cur.rowcount: raise HTTPException(404, 'Not found')
    return {'ok': True, 'status': status}

@app.delete('/api/subscriptions/{item_id}')
def delete_subscription(item_id: int):
    with database() as db:
        cur = db.execute('DELETE FROM subscriptions WHERE id=?', (item_id,))
        db.commit()
        if not cur.rowcount: raise HTTPException(404, 'Not found')
    return {'ok': True}

@app.delete('/api/data')
def delete_all():
    with database() as db:
        db.execute('DELETE FROM subscriptions')
        db.commit()
    return {'ok': True}

@app.get('/api/summary')
def summary():
    with database() as db:
        rows = [serialize(x) for x in db.execute('SELECT * FROM subscriptions')]
    active = [r for r in rows if r['status'] not in ('end', 'not_mine')]
    factors = {'weekly': 52/12, 'monthly': 1, 'quarterly': 1/3, 'yearly': 1/12}
    monthly = round(sum(r['amount'] * factors[r['billing_cycle']] for r in active), 2)
    today = date.today()
    soon = [r for r in active if r['renewal_date'] and 0 <= (date.fromisoformat(r['renewal_date']) - today).days <= 30]
    return {'monthly_estimate': monthly, 'yearly_estimate': round(monthly * 12, 2),
            'total': len(rows), 'needs_review': sum(r['status']=='not_sure' for r in rows),
            'upcoming_30_days': sorted(soon, key=lambda r: r['renewal_date'])}

@app.get('/api/export.csv')
def export_csv():
    with database() as db:
        rows = [serialize(x) for x in db.execute('SELECT * FROM subscriptions ORDER BY id')]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=['id','service','amount','billing_cycle','renewal_date','category','status','source','confidence','created_at'])
    writer.writeheader(); writer.writerows(rows)
    return StreamingResponse(iter([out.getvalue()]), media_type='text/csv', headers={'Content-Disposition':'attachment; filename="fgm-shield-subscriptions.csv"'})

# Transparent, deterministic receipt parsing. This is NOT an AI model.
def parse_receipt(text: str):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines: raise HTTPException(422, 'Receipt is empty')
    money = re.search(r'(?:\$|USD\s*)(\d{1,6}(?:\.\d{1,2})?)', text, re.I)
    if not money: raise HTTPException(422, 'No dollar amount found; enter subscription manually')
    cycle = next((c for c in VALID_CYCLES if re.search(r'\b'+c+r'\b', text, re.I)), 'monthly')
    if re.search(r'\bannual(?:ly)?\b|\bper year\b', text, re.I): cycle = 'yearly'
    renewal = re.search(r'(?:renews?|renewal|next billing|next charge)\s*(?:date)?\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})', text, re.I)
    dt = renewal.group(1) if renewal else None
    if dt:
        try: date.fromisoformat(dt)
        except ValueError: dt = None
    service = re.sub(r'[^\w .&\-]', '', lines[0])[:150] or 'Unknown service'
    return {'service': service, 'amount': float(money.group(1)), 'billing_cycle': cycle,
            'renewal_date': dt, 'category': 'Other', 'status': 'not_sure',
            'source': 'receipt review', 'confidence': None,
            'warning': 'Rule-based extraction only. Check every field before saving; this does not verify recurring billing.'}

class ReceiptText(BaseModel):
    text: str = Field(min_length=1, max_length=50000)

@app.post('/api/receipt/preview')
def receipt_preview(payload: ReceiptText):
    return parse_receipt(payload.text)

@app.post('/api/receipt/file')
async def receipt_file(file: UploadFile = File(...)):
    raw = await file.read(50001)
    if len(raw) > 50000: raise HTTPException(413, 'File too large (50KB limit)')
    try: text = raw.decode('utf-8')
    except UnicodeDecodeError: raise HTTPException(415, 'Only UTF-8 text files supported')
    return parse_receipt(text)

@app.post('/api/demo')
def demo():
    examples = [('Example Creative Suite', 19.99, 'monthly'), ('Example Cloud Storage', 49.99, 'yearly'), ('Example Video Editor', 12.00, 'monthly')]
    with database() as db:
        for name, amount, cycle in examples:
            db.execute('INSERT INTO subscriptions(service,amount,billing_cycle,status,source) VALUES (?,?,?,?,?)', (name,amount,cycle,'not_sure','demo'))
        db.commit()
    return {'ok': True, 'added': len(examples)}
