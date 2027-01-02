from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool
from app.api.detection import router as detection_router
from app.api.camera_layouts import router as camera_layouts_router
from app.api.parking_spaces import router as parking_spaces_router
from app.api.recordings import router as recordings_router
from app.api.analytics import router as analytics_router
from app.api.recommendations import router as recommendations_router
from app.services.ai.manager import manager
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from app.api.my_parking import router as my_parking_router
from app.api.health import router
from app.api.v1 import router as v1_router
from app.core.config import settings

@asynccontextmanager
async def lifespan(app):
    yield
    await run_in_threadpool(manager.shutdown)


app = FastAPI(title=settings.project_name, version="0.3.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
app.include_router(v1_router)
app.include_router(my_parking_router)
app.include_router(detection_router)
app.include_router(camera_layouts_router)
app.include_router(parking_spaces_router)
app.include_router(recordings_router)
app.include_router(analytics_router)
app.include_router(recommendations_router)


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError):
    # Database exceptions may contain connection details. Never return them.
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.get("/")
def root() -> dict[str, str]:
    return {"service": settings.project_name, "message": "SmartPark AI API"}
