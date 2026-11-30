from fastapi import FastAPI

from app.api.routes.catalog import router

app = FastAPI(title="Workspace Booking")
app.include_router(router, prefix="/api/v1")
