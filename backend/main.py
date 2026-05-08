from fastapi import FastAPI
from database import Base, engine
from models.user import User

Base.metadata.create_all(bind=engine)
app = FastAPI()

@app.get("/")
def home():
    return {"message": "Volunteer ERP Backend Running"}
