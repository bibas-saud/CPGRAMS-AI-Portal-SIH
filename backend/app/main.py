from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import chat, complaints, officer

app = FastAPI(title="CPGRAMS AI Portal")

_default_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
_extra_origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_default_origins + _extra_origins,
    # Local dev on any port + any Render static-site subdomain.
    allow_origin_regex=r"^(http://(localhost|127\.0\.0\.1):\d+|https://[a-z0-9-]+\.onrender\.com)$",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(complaints.router)
app.include_router(officer.router)


@app.get("/health")
def health():
    return {"status": "ok"}
