from fastapi import FastAPI,Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from auth.database import Base,engine,get_db,Tenant

Base.metadata.create_all(bind=engine)

app=FastAPI()

@app.get("/")
def home():
    return {"message":"API is running successfully"}

@app.post("/tenants")
def create_tenants(tenant_name:str,email_domain:str,db:Session=Depends(get_db)):
    new_tenant=Tenant(tenant_name=tenant_name,email_domain=email_domain.strip().lower())
    db.add(new_tenant)
    db.commit()
    db.refresh(new_tenant)
    return new_tenant

@app.get("/tenants")
def get_tenants(db:Session=Depends(get_db)):
    return db.scalars(select(Tenant)).all()