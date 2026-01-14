import pdfplumber
from fastapi import UploadFile, File
from fastapi.responses import FileResponse
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
import tempfile
from fastapi import UploadFile, File
import re
from fastapi.responses import RedirectResponse
from starlette.status import HTTP_303_SEE_OTHER
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from db import engine, SessionLocal
import db
from models import Loan, ESGClause, ESGSubmission
from logic import evaluate
import hashlib


Loan.metadata.create_all(bind=engine)
ESGClause.metadata.create_all(bind=engine)
ESGSubmission.metadata.create_all(bind=engine)

app = FastAPI()
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", response_class=HTMLResponse)
def home(request: Request, msg: str = "", status: str = ""):
    db = SessionLocal()

    loans = db.query(Loan).all()
    subs = db.query(ESGSubmission).all()

    green = sum(1 for s in subs if s.status == "GREEN")
    amber = sum(1 for s in subs if s.status == "AMBER")
    red = sum(1 for s in subs if s.status == "RED")

    # ESG trend data (REAL, ordered by time)
    trend_labels = [s.timestamp.strftime("%d-%b") for s in subs]
    trend_values = [
        100 if s.status == "GREEN" else
        60 if s.status == "AMBER" else
        30
        for s in subs
    ]

    return templates.TemplateResponse("index.html", {
        "request": request,
        "loans": loans,
        "subs": subs,
        "green": green,
        "amber": amber,
        "red": red,
        "trend_labels": trend_labels,
        "trend_values": trend_values,
        "msg": msg,
        "status_msg": status
    })



@app.post("/loan")
def create_loan(borrower: str = Form(...), lender: str = Form(...)):
    db = SessionLocal()
    loan = Loan(borrower=borrower, lender=lender)
    db.add(loan)
    db.commit()
    return RedirectResponse(url="/?msg=loan_created", status_code=HTTP_303_SEE_OTHER)


@app.post("/clause")
def add_clause(
    loan_id: int = Form(...),
    kpi: str = Form(...),
    target: int = Form(...),
    deadline: str = Form(...)
):
    db = SessionLocal()
    clause = ESGClause(loan_id=loan_id, kpi=kpi, target=target, deadline=deadline)
    db.add(clause)
    db.commit()
    return RedirectResponse(url="/?msg=clause_added", status_code=HTTP_303_SEE_OTHER)


@app.post("/submit")
def submit_esg(
    loan_id: int = Form(...),
    kpi: str = Form(...),
    value: int = Form(...)
):
    db = SessionLocal()
    clause = db.query(ESGClause).filter_by(loan_id=loan_id, kpi=kpi).first()
    if not clause:
        return RedirectResponse(
            url="/?msg=clause_missing&status=RED",
            status_code=HTTP_303_SEE_OTHER
        )

    status = evaluate(clause.target, value)

    raw = f"{loan_id}{kpi}{value}"
    h = hashlib.sha256(raw.encode()).hexdigest()

    sub = ESGSubmission(
        loan_id=loan_id,
        kpi=kpi,
        value=value,
        status=status,
        hash=h
    )
    db.add(sub)
    db.commit()

    return RedirectResponse(
        url=f"/?msg=submitted&status={status}",
        status_code=HTTP_303_SEE_OTHER
    )

@app.post("/upload-esg")
def upload_esg(file: UploadFile = File(...), loan_id: int = Form(...)):
    db = SessionLocal()
    extracted = 0
    skipped = 0

    with pdfplumber.open(file.file) as pdf:
        full_text = ""
        for page in pdf.pages:
            full_text += page.extract_text() + "\n"

    blocks = full_text.split("\n\n")

    for block in blocks:
        try:
            lines = block.split("\n")
            data = {}

            for line in lines:
                if ":" in line:
                    k, v = line.split(":", 1)
                    data[k.strip().lower()] = v.strip()

            if "kpi" in data and "target" in data and "deadline" in data:
                clause = ESGClause(
                    loan_id=loan_id,
                    kpi=data["kpi"],
                    target=int(data["target"]),
                    deadline=data["deadline"]
                )
                db.add(clause)
                extracted += 1
            else:
                skipped += 1

        except Exception:
            skipped += 1

    db.commit()

    return RedirectResponse(
        url=f"/?msg=bulk_imported&status=GREEN",
        status_code=HTTP_303_SEE_OTHER
    )

@app.post("/upload-esg-data")
def upload_esg_data(file: UploadFile = File(...), loan_id: int = Form(...)):
    db = SessionLocal()
    processed = 0
    breached = 0

    with pdfplumber.open(file.file) as pdf:
        text = ""
        for page in pdf.pages:
            text += page.extract_text() + "\n"

    blocks = text.split("\n\n")

    for block in blocks:
        try:
            lines = block.split("\n")
            data = {}

            for line in lines:
                if ":" in line:
                    k, v = line.split(":", 1)
                    data[k.strip().lower()] = v.strip()

            if "kpi" in data and "value" in data:
                clause = db.query(ESGClause).filter_by(
                    loan_id=loan_id,
                    kpi=data["kpi"]
                ).first()

                if clause:
                    status = evaluate(clause.target, int(data["value"]))
                    if status == "RED":
                        breached += 1

                    h = hashlib.sha256(
                        f"{loan_id}{data['kpi']}{data['value']}".encode()
                    ).hexdigest()

                    sub = ESGSubmission(
                        loan_id=loan_id,
                        kpi=data["kpi"],
                        value=int(data["value"]),
                        status=status,
                        hash=h
                    )
                    db.add(sub)
                    processed += 1

        except Exception:
            continue

    db.commit()

    msg_status = "RED" if breached > 0 else "GREEN"

    return RedirectResponse(
        url=f"/?msg=bulk_esg_submitted&status={msg_status}",
        status_code=HTTP_303_SEE_OTHER
    )


@app.get("/export-pdf")
def export_pdf():
    db = SessionLocal()

    loans = db.query(Loan).all()
    subs = db.query(ESGSubmission).all()
    clauses = db.query(ESGClause).filter_by(loan_id=loan_id).all()
    subs = db.query(ESGSubmission).filter_by(loan_id=loan_id).all()


    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>CovenantLedger – ESG Compliance Report</b>", styles["Title"]))
    elements.append(Spacer(1, 12))
    elements.append(Paragraph("Generated automatically from live compliance data.", styles["Normal"]))
    elements.append(Spacer(1, 20))

    # Loan summary
    elements.append(Paragraph("<b>Loan Summary</b>", styles["Heading2"]))
    loan_data = [["Loan ID", "Borrower", "Lender"]]
    for l in loans:
        loan_data.append([str(l.id), l.borrower, l.lender])

    loan_table = Table(loan_data, hAlign="LEFT")
    loan_table.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 1, colors.grey),
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey)
    ]))
    elements.append(loan_table)
    elements.append(Spacer(1, 20))

    # ESG compliance table
    elements.append(Paragraph("<b>ESG Compliance Status</b>", styles["Heading2"]))
    esg_data = [["Loan ID", "KPI", "Value", "Status", "Audit Hash"]]
    for s in subs:
        esg_data.append([
            str(s.loan_id),
            s.kpi,
            str(s.value),
            s.status,
            s.hash[:12]
        ])

    esg_table = Table(esg_data, hAlign="LEFT")
    esg_table.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-1), 1, colors.grey),
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
        ("TEXTCOLOR", (0,1), (-1,-1), colors.black)
    ]))
    elements.append(esg_table)

    # Create temp file
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    doc = SimpleDocTemplate(tmp.name)
    doc.build(elements)

    return FileResponse(
        tmp.name,
        media_type="application/pdf",
        filename="CovenantLedger_ESG_Compliance_Report.pdf"
    )
