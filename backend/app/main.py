from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.attendance import router as attendance_router
from app.api.routes.auth import router as auth_router
from app.api.routes.departments import router as departments_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.designations import router as designations_router
from app.api.routes.employees import router as employees_router
from app.api.routes.health import router as health_router
from app.api.routes.leave_balances import router as leave_balances_router
from app.api.routes.leave_requests import router as leave_requests_router
from app.api.routes.leave_types import router as leave_types_router

app = FastAPI(title="Employee 360° API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_methods=["OPTIONS", "POST", "GET", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(health_router)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(attendance_router, prefix="/api/v1")
app.include_router(departments_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(designations_router, prefix="/api/v1")
app.include_router(employees_router, prefix="/api/v1")
app.include_router(leave_types_router, prefix="/api/v1")
app.include_router(leave_balances_router, prefix="/api/v1")
app.include_router(leave_requests_router, prefix="/api/v1")
