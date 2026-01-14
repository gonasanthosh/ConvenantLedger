from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime
from db import Base

class Loan(Base):
    __tablename__ = "loans"
    id = Column(Integer, primary_key=True)
    borrower = Column(String)
    lender = Column(String)

class ESGClause(Base):
    __tablename__ = "esg_clauses"
    id = Column(Integer, primary_key=True)
    loan_id = Column(Integer)
    kpi = Column(String)
    target = Column(Integer)
    deadline = Column(String)

class ESGSubmission(Base):
    __tablename__ = "esg_submissions"
    id = Column(Integer, primary_key=True)
    loan_id = Column(Integer)
    kpi = Column(String)
    value = Column(Integer)
    status = Column(String)
    hash = Column(String)
    timestamp = Column(DateTime, default=datetime.utcnow)
