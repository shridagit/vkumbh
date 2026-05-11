from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import Base, engine
from models.user import User
from models.volunteer_registration import VolunteerRegistration
from routers.auth import router as auth_router
from routers.volunteer import router as volunteer_router

load_dotenv()

Base.metadata.create_all(bind=engine)
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router, prefix="/auth")
app.include_router(volunteer_router, prefix="/volunteer")
@app.get("/")

def home():
    return {"message": "Volunteer ERP Backend Running"}
