from fastapi import FastAPI
from auth.database import Base,engine
from auth.routes import router

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.include_router(router)

@app.get("/")
def home():
    return {"message":"API is running successfully"}