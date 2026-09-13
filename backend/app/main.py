from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import chat, complaints, officer

app = FastAPI(title="CPGRAMS AI Portal")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(complaints.router)
app.include_router(officer.router)


@app.get("/health")
def health():
    return {"status": "ok"}
