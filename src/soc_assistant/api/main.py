"""FastAPI application for SOC Assistant."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from soc_assistant.api.routes import router

app = FastAPI(
    title="SOC Assistant API",
    description="API untuk triase alert Suricata berbasis LLM lokal",
    version="0.1.0",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routes
app.include_router(router, prefix="/api/v1")

# Root endpoint
@app.get("/")
async def root():
    return {"message": "SOC Assistant API", "version": "0.1.0"}
