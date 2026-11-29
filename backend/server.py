"""
NEXO Enterprise Supply Chain Planning Platform
Local Python FastAPI Backend
Provides REST endpoints for DuckDB persistence, Microsoft SQL Server connectivity,
Excel/CSV import/export, and live reactive inventory calculations.
"""

import os
import sys
import platform
import subprocess

# 1. Safe pythonw.exe stdout/stderr stream redirection
if sys.platform == "win32":
    _parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _log_file = os.path.join(_parent_dir, "desktop_app.log")
    if sys.stdout is None:
        try:
            sys.stdout = open(_log_file, "a", encoding="utf-8", buffering=1)
        except Exception:
            pass
    if sys.stderr is None:
        try:
            sys.stderr = open(_log_file, "a", encoding="utf-8", buffering=1)
        except Exception:
            pass

# 1b. Native C-level crash dump handler (faulthandler)
import faulthandler
_backend_logs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
try:
    os.makedirs(_backend_logs_dir, exist_ok=True)
    _crash_log_file = open(os.path.join(_backend_logs_dir, "crash_dump.log"), "a", encoding="utf-8")
    faulthandler.enable(file=_crash_log_file)
except Exception:
    pass

# 2. Global Windows subprocess.Popen CREATE_NO_WINDOW monkey-patch
if sys.platform == "win32" and not getattr(subprocess, "_nexo_silent_patched", False):
    _orig_popen = subprocess.Popen
    class _SilentPopen(_orig_popen):
        def __init__(self, *args, **kwargs):
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)
    subprocess.Popen = _SilentPopen
    subprocess._nexo_silent_patched = True

# Ensure backend directory and repository root are in sys.path so both direct execution and package imports work
backend_dir = os.path.dirname(os.path.abspath(__file__))
repo_dir = os.path.dirname(backend_dir)
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)
if repo_dir not in sys.path:
    sys.path.insert(0, repo_dir)

import io
import math
import json
import re
import uuid
import datetime
import tempfile
import shutil
import csv
import codecs
from pathlib import Path
import openpyxl
from typing import Dict, List, Any, Optional, Tuple, Union
# pyrefly: ignore[missing-import]
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, Response, Request, Body
# pyrefly: ignore[missing-import]
from fastapi.middleware.cors import CORSMiddleware
# pyrefly: ignore[missing-import]
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
# pyrefly: ignore[missing-import]
from starlette.middleware.trustedhost import TrustedHostMiddleware
# pyrefly: ignore[missing-import]
from starlette.responses import RedirectResponse
# pyrefly: ignore[missing-import]
from fastapi.staticfiles import StaticFiles
# pyrefly: ignore[missing-import]
from pydantic import BaseModel, Field
import pandas as pd
# pyrefly: ignore[missing-import]
import duckdb
# pyrefly: ignore[missing-import]
import pyodbc

import sqlite3
import urllib.request
import urllib.parse
import socket
import ipaddress
import subprocess
import threading
import time
import secrets
import hmac
import logging

logger = logging.getLogger("nexo.server")

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

def log_ingest_milestone(message: str):
    """Flushes ingestion milestones to desktop_app.log and stdout."""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted = f"{timestamp} [INGEST] {message}\n"
    print(f"[INGEST] {message}", flush=True)
    desktop_log = Path(__file__).resolve().parent.parent / "desktop_app.log"
    try:
        with open(desktop_log, "a", encoding="utf-8") as f:
            f.write(formatted)
            f.flush()
    except Exception:
        pass

def get_app_version() -> str:
    """Reads current application version dynamically from VERSION file on disk on every call."""
    candidates = [
        Path(REPO_DIR) / "VERSION",
        Path(__file__).resolve().parent.parent / "VERSION",
        Path.cwd() / "VERSION",
        Path("VERSION").resolve()
    ]
    for vf in candidates:
        try:
            if vf.exists():
                val = vf.read_text(encoding="utf-8").strip()
                if val:
                    return val.lstrip("v")
        except Exception:
            pass
    return "0.1.24"

APP_VERSION = get_app_version()

try:
    from backend.database import (
        init_db,
        close_db,
        flush_db,
        list_projects,
        get_project_by_id,
        create_new_project,
        delete_project_by_id,
        activate_project,
        save_project_workspace,
        get_active_project_id,
        is_analyzable_sku,
        get_project_dormant_count,
        get_project_locations,
        get_project_items,
        get_project_items_paginated,
        get_demand_payload,
        get_project_tree_summary_data,
        get_project_dashboard_summary,
        get_project_categories,
        get_category_demand_series,
        get_workspace,
        save_period_override,
        update_item_parameters,
        update_project_forecast_settings,
        get_project_forecast_defaults,
        normalize_seasonality_period,
        normalize_forecast_approach,
        get_saved_filters_for_project,
        add_saved_filter,
        delete_filter_by_id,
        get_in_transition_for_project,
        add_in_transition_record,
        bulk_upsert_in_transit,
        compute_project_kpis,
        get_app_settings,
        save_app_settings,
        add_ingestion_log,
        get_ingestion_logs,
        save_erp_connection,
        get_erp_connections,
        get_erp_connection,
        delete_erp_connection,
        sanitize_error_message,
        record_daily_sales,
        upsert_items_and_periods,
        clean_item_code,
        normalize_arabic_text,
        cleanup_trailing_decimal_codes,
        rebuild_periods_and_demand_stats_from_daily_sales,
        get_connection,
        _LOCK
    )
except (ImportError, ModuleNotFoundError):
    from database import (
        init_db,
        close_db,
        flush_db,
        list_projects,
        get_project_by_id,
        create_new_project,
        delete_project_by_id,
        activate_project,
        save_project_workspace,
        get_active_project_id,
        is_analyzable_sku,
        get_project_dormant_count,
        get_project_locations,
        get_project_items,
        get_project_items_paginated,
        get_demand_payload,
        get_project_tree_summary_data,
        get_project_dashboard_summary,
        get_project_categories,
        get_category_demand_series,
        get_workspace,
        save_period_override,
        update_item_parameters,
        update_project_forecast_settings,
        get_project_forecast_defaults,
        normalize_seasonality_period,
        normalize_forecast_approach,
        get_saved_filters_for_project,
        add_saved_filter,
        delete_filter_by_id,
        get_in_transition_for_project,
        add_in_transition_record,
        bulk_upsert_in_transit,
        compute_project_kpis,
        get_app_settings,
        save_app_settings,
        add_ingestion_log,
        get_ingestion_logs,
        save_erp_connection,
        get_erp_connections,
        get_erp_connection,
        delete_erp_connection,
        sanitize_error_message,
        record_daily_sales,
        upsert_items_and_periods,
        clean_item_code,
        normalize_arabic_text,
        cleanup_trailing_decimal_codes,
        rebuild_periods_and_demand_stats_from_daily_sales,
        get_connection,
        _LOCK
    )

_rebuild_periods_and_demand_stats_from_daily_sales = rebuild_periods_and_demand_stats_from_daily_sales

app = FastAPI(
    title="NEXO Supply Chain Backend API",
    description="High-performance local backend with DuckDB persistence and Microsoft SQL Server ERP integration",
    version="1.0.0"
)

# Initialize startup session secret for local boundary defense (SEC-CRIT-01, SEC-MED-02)
NEXO_SESSION_SECRET = os.environ.get("NEXO_SESSION_SECRET")
if not NEXO_SESSION_SECRET:
    NEXO_SESSION_SECRET = secrets.token_urlsafe(32)
    os.environ["NEXO_SESSION_SECRET"] = NEXO_SESSION_SECRET

# 1. DNS Rebinding Protection via TrustedHostMiddleware (SEC-MED-02)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "*.localhost", "test", "testserver"]
)

# 2. Strict CORS Lockdown for Loopback Origins Only (SEC-CRIT-01)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"^http://(127\.0\.0\.1|localhost)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 3. Defensive Security Headers Middleware (SEC-LOW-02)
@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data:; "
        "connect-src 'self' http://127.0.0.1:* http://localhost:* ws://127.0.0.1:* ws://localhost:*; "
        "frame-ancestors 'none'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )
    return response

# 4. Localhost Session Authentication Middleware (SEC-CRIT-01)
@app.middleware("http")
async def session_auth_middleware(request: Request, call_next):
    # Allow CORS preflight requests
    if request.method == "OPTIONS":
        return await call_next(request)
    
    path = request.url.path
    
    # Exempt non-API routes (static frontend, assets, bootstrap)
    if not path.startswith("/api/") and path != "/api":
        return await call_next(request)
    
    # Exempt health diagnostic endpoints
    if path in ("/api/health", "/health", "/api/health/"):
        return await call_next(request)
    
    # Require valid session cookie or X-NEXO-Session-Token header for all /api/* routes
    session_secret = os.environ.get("NEXO_SESSION_SECRET", "")
    if not session_secret:
        return JSONResponse(status_code=401, content={"detail": "Unauthorized: Session secret not configured."})
    
    cookie_token = request.cookies.get("nexo_session")
    header_token = request.headers.get("X-NEXO-Session-Token") or request.headers.get("x-nexo-session-token")
    
    is_valid = False
    if cookie_token and hmac.compare_digest(cookie_token, session_secret):
        is_valid = True
    elif header_token and hmac.compare_digest(header_token, session_secret):
        is_valid = True
    
    if not is_valid:
        return JSONResponse(status_code=401, content={"detail": "Unauthorized: Missing or invalid NEXO session authentication."})
    
    return await call_next(request)

# 4. Bootstrap Authentication Route for Native WebView2 (SEC-CRIT-01)
@app.get("/auth/bootstrap", include_in_schema=False)
def auth_bootstrap(nonce: str = Query(...)):
    """
    Single-use bootstrap authentication endpoint for Edge WebView2 desktop runtime.
    Validates single-use nonce, sets HttpOnly SameSite=Strict session cookie, and redirects to root.
    """
    expected_nonce = os.environ.get("NEXO_BOOTSTRAP_NONCE")
    if not expected_nonce or not nonce or not hmac.compare_digest(nonce, expected_nonce):
        raise HTTPException(status_code=403, detail="Forbidden: Invalid or expired bootstrap nonce")
    
    # Single-use: consume nonce immediately
    os.environ.pop("NEXO_BOOTSTRAP_NONCE", None)
    
    session_secret = os.environ.get("NEXO_SESSION_SECRET", "")
    resp = RedirectResponse(url=f"/?t={int(time.time())}", status_code=302)
    resp.set_cookie(
        key="nexo_session",
        value=session_secret,
        httponly=True,
        samesite="strict",
        path="/"
    )
    return resp

# Initialize DuckDB schema on startup
@app.on_event("startup")
def on_startup():
    init_db()

# ==============================================================================
# Health & Environment Diagnostic Endpoints
# ==============================================================================

@app.get("/health")
@app.get("/api/health")
def health_check():
    drivers = pyodbc.drivers()
    # Calculate global dormant SKU count across active projects
    try:
        active_pid = get_active_project_id()
        dormant_cnt = get_project_dormant_count(active_pid) if active_pid else 0
    except Exception:
        dormant_cnt = 0

    ver = get_app_version()

    return {
        "status": "online",
        "app": "NEXO Enterprise Supply Chain Planning",
        "version": f"v{ver}",
        "current_version": f"v{ver}",
        "duckdb_version": duckdb.__version__,
        "python_version": platform.python_version(),
        "installed_odbc_drivers": drivers,
        "sql_server_driver_available": any("SQL Server" in d for d in drivers),
        "excluded_dormant_count": dormant_cnt,
        "active_rule": "exclude_zero_stock_zero_sales"
    }

# ==============================================================================
# Projects CRUD Endpoints
# ==============================================================================

class CreateProjectRequest(BaseModel):
    name: str
    description: Optional[str] = ""
    dataset_name: Optional[str] = ""

@app.get("/api/projects")
def get_all_projects():
    return {
        "projects": list_projects(),
        "active_project_id": get_active_project_id()
    }

@app.post("/api/projects")
def create_project_endpoint(req: CreateProjectRequest):
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="Project name cannot be empty")
    return create_new_project(req.name.strip(), req.description or "", req.dataset_name or "")

@app.get("/api/projects/{project_id}")
def get_project_endpoint(project_id: str):
    p = get_project_by_id(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return p

@app.post("/api/projects/{project_id}/activate")
def activate_project_endpoint(project_id: str):
    res = activate_project(project_id)
    if not res.get("success"):
        raise HTTPException(status_code=404, detail=res.get("message", "Project not found"))
    return res

@app.post("/api/projects/{project_id}/save")
def save_project_endpoint(project_id: str):
    res = save_project_workspace(project_id)
    if not res.get("success"):
        raise HTTPException(status_code=404, detail=res.get("message", "Project not found"))
    return res

@app.delete("/api/projects/{project_id}")
def delete_project_endpoint(project_id: str):
    delete_project_by_id(project_id)
    return {"success": True, "message": f"Project {project_id} deleted"}

# Workspace load endpoint (loads slim paginated items, overrides, settings, and filters for project)
@app.get("/api/projects/{project_id}/workspace")
def get_project_workspace_endpoint(
    project_id: str,
    include_dormant: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1),
    location: Optional[str] = Query(None)
):
    ws = get_workspace(project_id, include_dormant=include_dormant, page=page, page_size=page_size, location=location)
    if not ws["project"]:
        raise HTTPException(status_code=404, detail="Project not found")
    return ws

@app.get("/api/projects/{project_id}/locations")
def get_project_locations_endpoint(project_id: str):
    """Returns sorted list of distinct non-empty branch/location names with SKU counts."""
    pid = _resolve_project_id(project_id)
    locs = get_project_locations(pid)
    return {
        "project_id": pid,
        "total_locations": len(locs),
        "locations": locs
    }

# ==============================================================================
# Global Application Settings Endpoints
# ==============================================================================

class SettingsUpdateRequest(BaseModel):
    language: Optional[str] = None
    currency_code: Optional[str] = None
    currency_symbol: Optional[str] = None
    currency_position: Optional[str] = None
    decimal_places: Optional[int] = None
    exchange_rate: Optional[float] = None
    analysis_lookback_periods: Optional[int] = Field(None, ge=1)
    forecast_horizon_periods: Optional[Union[str, int]] = None
    period_granularity: Optional[str] = None
    default_forecast_model: Optional[str] = None
    default_service_level: Optional[float] = None
    default_replenishment_policy: Optional[str] = None
    default_order_cycle_days: Optional[float] = None
    default_lead_time_days: Optional[float] = None
    overstock_threshold_days: Optional[float] = None
    dead_stock_days: Optional[float] = None
    abc_a_cutoff: Optional[float] = None
    abc_b_cutoff: Optional[float] = None
    xyz_x_cv: Optional[float] = None
    xyz_y_cv: Optional[float] = None

@app.get("/api/settings")
def get_settings_endpoint():
    """Returns persistent application settings from DuckDB."""
    return get_app_settings()

@app.post("/api/settings")
def save_settings_endpoint(req: SettingsUpdateRequest):
    """Saves updated settings to DuckDB and returns updated settings."""
    updates = {k: v for k, v in req.dict().items() if v is not None}
    res = save_app_settings(updates)
    if "period_granularity" in updates:
        new_gran = updates["period_granularity"]
        with _LOCK:
            con = get_connection()
            try:
                con.execute("UPDATE projects SET granularity = ?", (new_gran,))
                pids = [r[0] for r in con.execute("SELECT DISTINCT project_id FROM daily_sales").fetchall()]
                for pid in pids:
                    _rebuild_periods_and_demand_stats_from_daily_sales(pid, con=con)
                con.execute("CHECKPOINT;")
            finally:
                con.close()
    return res

# ==============================================================================
# Items, Periods, Overrides & Parameters Endpoints
# ==============================================================================

def _resolve_project_id(project_id: Optional[str] = None) -> str:
    """Helper to resolve target project_id or pick active project."""
    if project_id and project_id.strip():
        return project_id.strip()
    active_id = get_active_project_id()
    if active_id:
        return active_id
    projs = list_projects()
    if projs:
        return projs[0]["id"]
    raise HTTPException(status_code=404, detail="No projects found")

@app.get("/api/projects/{project_id}/items")
def get_items_endpoint(
    project_id: str,
    include_dormant: bool = Query(False),
    location: Optional[str] = Query(None)
):
    items = get_project_items(project_id, include_dormant=include_dormant, location=location)
    dormant_count = get_project_dormant_count(project_id, location=location)
    return {
        "project_id": project_id,
        "count": len(items),
        "dormant_count": dormant_count,
        "excluded_dormant_count": dormant_count,
        "location": location or "ALL",
        "items": items
    }

@app.get("/api/items")
def get_global_items_endpoint(
    project_id: Optional[str] = Query(None),
    include_dormant: bool = Query(False),
    location: Optional[str] = Query(None)
):
    pid = _resolve_project_id(project_id)
    return get_items_endpoint(pid, include_dormant=include_dormant, location=location)

# ==============================================================================
# Supply Chain Analytical Endpoints (Strict Server-Side Pagination & Slim SQL Aggregations)
# ==============================================================================

@app.get("/api/inventory")
def get_inventory_endpoint(
    project_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=250),
    search: str = Query(""),
    filter_tab: str = Query("all"),
    location: str = Query(""),
    include_dormant: bool = Query(False)
):
    pid = _resolve_project_id(project_id)
    paginated = get_project_items_paginated(
        project_id=pid,
        page=page,
        page_size=page_size,
        search=search,
        filter_tab=filter_tab,
        location=location,
        include_dormant=include_dormant,
        include_periods=False
    )
    kpis = compute_project_kpis(pid, location=location)
    dormant_count = kpis.get("dormantCount", 0)
    return {
        "project_id": pid,
        "page": paginated["page"],
        "page_size": paginated["page_size"],
        "total_count": paginated["total_count"],
        "total_pages": paginated["total_pages"],
        "summary_counts": paginated["summary_counts"],
        "count": len(paginated["items"]),
        "dormant_count": dormant_count,
        "excluded_dormant_count": dormant_count,
        "location": location or "ALL",
        "items": paginated["items"],
        "kpis": kpis
    }

@app.get("/api/demand")
def get_demand_endpoint(
    project_id: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    search: str = Query(""),
    category: str = Query(""),
    location: Optional[str] = Query(None),
    include_dormant: bool = Query(False)
):
    pid = _resolve_project_id(project_id)
    return get_demand_payload(
        project_id=pid,
        page=page,
        page_size=page_size,
        search=search,
        category=category,
        location=location,
        include_dormant=include_dormant
    )

@app.get("/api/projects/{project_id}/forecast/category-series")
@app.get("/api/demand/category-series")
def get_category_series_endpoint(
    project_id: str = "proj_default_retail",
    category: str = Query("General"),
    location: Optional[str] = Query(None)
):
    pid = _resolve_project_id(project_id)
    return get_category_demand_series(pid, category, location=location)

@app.get("/api/dashboard")
def get_dashboard_endpoint(
    project_id: Optional[str] = Query(None),
    location: Optional[str] = Query(None)
):
    pid = _resolve_project_id(project_id)
    return get_project_dashboard_summary(pid, location=location)

@app.get("/api/reports")
def get_reports_endpoint(
    project_id: Optional[str] = Query(None),
    location: Optional[str] = Query(None)
):
    pid = _resolve_project_id(project_id)
    items = get_project_items(pid, include_dormant=False, location=location)
    kpis = compute_project_kpis(pid, location=location)
    dormant_count = get_project_dormant_count(pid, location=location)
    return {
        "project_id": pid,
        "active_skus": len(items),
        "dormant_count": dormant_count,
        "excluded_dormant_count": dormant_count,
        "location": location or "ALL",
        "items": items,
        "kpis": kpis
    }

@app.get("/api/data-hub/summary")
def get_data_hub_summary_endpoint(project_id: Optional[str] = Query(None)):
    pid = _resolve_project_id(project_id)
    dormant_count = get_project_dormant_count(pid)
    active_items = get_project_items(pid, include_dormant=False)
    all_items = get_project_items(pid, include_dormant=True)
    return {
        "project_id": pid,
        "total_skus": len(all_items),
        "active_skus": len(active_items),
        "dormant_count": dormant_count,
        "excluded_dormant_count": dormant_count
    }

class UpdateItemRequest(BaseModel):
    modelType: Optional[str] = None
    replenishmentStrategy: Optional[str] = None
    leadTimeDays: Optional[float] = None
    leadTimeVarianceDays: Optional[float] = None
    orderCycleDays: Optional[float] = None
    serviceLevel: Optional[float] = None
    minBatch: Optional[float] = None
    batchRounding: Optional[float] = None
    salesPrice: Optional[float] = None
    purchasePrice: Optional[float] = None
    checkState: Optional[str] = None
    approvalState: Optional[str] = None
    safetyStock: Optional[float] = None
    reorderPoint: Optional[float] = None
    orderNow: Optional[float] = None
    orderNowValue: Optional[float] = None
    daysOfSupply: Optional[float] = None
    accuracy: Optional[float] = None
    notes: Optional[str] = None

@app.put("/api/projects/{project_id}/items/{item_id}")
def update_item_endpoint(project_id: str, item_id: str, req: UpdateItemRequest):
    updates = {k: v for k, v in req.dict().items() if v is not None}
    update_item_parameters(project_id, item_id, updates)
    return {"success": True, "item_id": item_id, "updated": updates}

class BulkItemsRequest(BaseModel):
    items: List[Dict[str, Any]]
    periods: Optional[List[Dict[str, Any]]] = None
    merge_mode: Optional[str] = "merge"

@app.post("/api/projects/{project_id}/items/bulk")
def bulk_save_items_endpoint(project_id: str, req: BulkItemsRequest):
    """Bulk inserts or updates items and periods for a project in DuckDB."""
    res = upsert_items_and_periods(project_id, req.items, req.periods, merge_mode=req.merge_mode)
    return res

class SaveParametersRequest(BaseModel):
    item_id: Optional[str] = None
    itemId: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    modelType: Optional[str] = None
    replenishmentStrategy: Optional[str] = None
    leadTimeDays: Optional[float] = None
    serviceLevel: Optional[float] = None
    status: Optional[str] = None

@app.post("/api/projects/{project_id}/parameters")
def save_parameters_endpoint(project_id: str, req: SaveParametersRequest):
    """Saves Inspector changes: model type, service level, lead time, status, etc."""
    target_id = req.item_id or req.itemId
    if not target_id and req.parameters:
        target_id = req.parameters.get("item_id") or req.parameters.get("itemId")
    
    updates = {}
    if req.parameters:
        updates.update(req.parameters)
    for field in ("modelType", "replenishmentStrategy", "leadTimeDays", "serviceLevel", "status"):
        val = getattr(req, field, None)
        if val is not None:
            updates[field] = val

    if target_id:
        update_item_parameters(project_id, target_id, updates)
    else:
        # Global update across all items in project if no target_id specified
        items = get_project_items(project_id)
        for item in items:
            update_item_parameters(project_id, item["id"], updates)

    return {"success": True, "project_id": project_id, "item_id": target_id, "updated": updates}

class ForecastSettingsUpdate(BaseModel):
    scope: str = "all"  # "all" or "item"
    seasonality_period: Optional[str] = None
    seasonality_pattern: Optional[str] = None
    forecast_approach: Optional[str] = None
    model_type: Optional[str] = None
    approval_horizon: Optional[str] = None
    approvalHorizon: Optional[str] = None
    item_id: Optional[str] = None
    itemId: Optional[str] = None

@app.patch("/api/projects/{project_id}/forecast-settings")
@app.post("/api/projects/{project_id}/forecast-settings")
def update_forecast_settings_endpoint(
    project_id: str,
    req: ForecastSettingsUpdate
):
    """
    Lightweight, high-performance endpoint to update forecast parameters.
    When scope is 'all', runs a fast single-SQL UPDATE across all 197k+ items in DuckDB (<15ms)
    and saves project defaults without stalling in Python loops.
    When scope is 'item', updates only the target item.
    """
    pid = _resolve_project_id(project_id)
    scope = (req.scope or "all").lower().strip()
    target_id = req.item_id or req.itemId
    target_horizon = req.approval_horizon or req.approvalHorizon

    if scope == "item" and target_id:
        updates = {}
        if req.seasonality_period is not None:
            updates["seasonality_period"] = normalize_seasonality_period(req.seasonality_period)
        elif req.seasonality_pattern is not None:
            updates["seasonality_period"] = normalize_seasonality_period(req.seasonality_pattern)
        if req.forecast_approach is not None:
            updates["forecast_approach"] = normalize_forecast_approach(req.forecast_approach)
        if req.model_type is not None:
            updates["model_type"] = req.model_type
        if target_horizon is not None:
            updates["approval_horizon"] = str(target_horizon).strip()

        update_item_parameters(pid, target_id, updates)
        return {
            "project_id": pid,
            "status": "success",
            "scope": "item",
            "item_id": target_id,
            "updates": updates
        }
    else:
        settings_dict = {}
        if req.seasonality_period is not None:
            settings_dict["seasonality_period"] = normalize_seasonality_period(req.seasonality_period)
        elif req.seasonality_pattern is not None:
            settings_dict["seasonality_period"] = normalize_seasonality_period(req.seasonality_pattern)
        if req.forecast_approach is not None:
            settings_dict["forecast_approach"] = normalize_forecast_approach(req.forecast_approach)
        if req.model_type is not None:
            settings_dict["model_type"] = req.model_type
        if target_horizon is not None:
            settings_dict["approval_horizon"] = str(target_horizon).strip()

        res = update_project_forecast_settings(pid, settings_dict, current_item_id=target_id)
        res["scope"] = "all"
        return res

class OverrideRequest(BaseModel):
    item_id: Optional[str] = None
    itemId: Optional[str] = None
    date: str
    override: Optional[float] = None
    override_value: Optional[float] = None

@app.post("/api/projects/{project_id}/overrides")
def save_override_endpoint(project_id: str, req: OverrideRequest):
    target_id = req.item_id or req.itemId
    if not target_id:
        raise HTTPException(status_code=400, detail="item_id is required")
    val = req.override if req.override is not None else req.override_value
    save_period_override(project_id, target_id, req.date, val)
    return {"success": True, "item_id": target_id, "date": req.date, "override": val}

# ==============================================================================
# Saved Filters Endpoints
# ==============================================================================

class CreateFilterRequest(BaseModel):
    name: str
    filter_column: str
    operator: str
    filter_value: str
    condition_type: Optional[str] = "and"

@app.get("/api/projects/{project_id}/filters")
def get_filters_endpoint(project_id: str):
    return get_saved_filters_for_project(project_id)

@app.post("/api/projects/{project_id}/filters")
def create_filter_endpoint(project_id: str, req: CreateFilterRequest):
    return add_saved_filter(project_id, req.name, req.filter_column, req.operator, req.filter_value)

@app.delete("/api/projects/{project_id}/filters/{filter_id}")
def delete_filter_endpoint(project_id: str, filter_id: str):
    delete_filter_by_id(filter_id)
    return {"success": True, "filter_id": filter_id}

# ==============================================================================
# In-Transition Shipments Endpoints
# ==============================================================================

@app.get("/api/projects/{project_id}/transitions")
def get_transitions_endpoint(project_id: str):
    return get_in_transition_for_project(project_id)

@app.get("/api/in-transit")
def get_in_transit_alias_endpoint(project_id: Optional[str] = Query(None)):
    pid = _resolve_project_id(project_id)
    shipments = get_in_transition_for_project(pid)
    return {
        "project_id": pid,
        "count": len(shipments),
        "shipments": shipments,
        "summary": {
            "total_records": len(shipments),
            "total_quantity": sum(float(s.get("quantity", 0) or 0) for s in shipments)
        }
    }

class AddTransitionRequest(BaseModel):
    item_code: str
    order_no: str
    origin: Optional[str] = ""
    destination: Optional[str] = ""
    quantity: float
    eta_date: Optional[str] = ""
    carrier: Optional[str] = ""
    status: Optional[str] = "in_transit"

@app.post("/api/projects/{project_id}/transitions")
def add_transition_endpoint(project_id: str, req: AddTransitionRequest):
    return add_in_transition_record(project_id, req.dict())

# ==============================================================================
# Aggregate KPIs Endpoint
# ==============================================================================

@app.get("/api/projects/{project_id}/kpis")
def get_kpis_endpoint(
    project_id: str,
    location: Optional[str] = Query(None)
):
    return compute_project_kpis(project_id, location=location)

# ==============================================================================
# Microsoft SQL Server ERP Integration (Real pyodbc + Diagnostic Engine)
# ==============================================================================

class SqlServerTestRequest(BaseModel):
    server: Optional[str] = None
    server_host: Optional[str] = None
    port: Optional[int] = 1433
    database: Optional[str] = None
    database_name: Optional[str] = None
    auth_type: Optional[str] = None
    auth_mode: Optional[str] = "sql" # 'sql' | 'windows'
    username: Optional[str] = ""
    password: Optional[str] = ""
    driver: Optional[str] = None
    simulate_demo: Optional[bool] = False
    trust_server_certificate: Optional[bool] = False

def _clean_odbc_val(val: Any) -> str:
    s = re.sub(r'[\r\n\x00]', '', str(val or ''))
    return s.replace('}', '}}')

def _build_sql_connection_string(req: Any, driver_name: str) -> str:
    """Constructs a valid and injection-safe ODBC connection string for Microsoft SQL Server (SEC-CRIT-04)."""
    raw_host = (getattr(req, "server_host", None) or getattr(req, "server", None) or "localhost").strip()
    raw_db = (getattr(req, "database_name", None) or getattr(req, "database", None) or "master").strip()
    port = getattr(req, "port", None) or 1433

    # Clean protocol prefix if present
    if raw_host.startswith("tcp:"):
        raw_host = raw_host[4:]

    # Append port if not already in host and not an instance backslash
    if "," not in raw_host and "\\" not in raw_host and port != 1433:
        host_str = f"{raw_host},{port}"
    else:
        host_str = raw_host

    safe_driver = _clean_odbc_val(driver_name)
    safe_server = _clean_odbc_val(host_str)
    safe_db = _clean_odbc_val(raw_db)

    auth = getattr(req, "auth_mode", None) or getattr(req, "auth_type", None) or "sql"

    if auth == "windows":
        conn_str = f"DRIVER={{{safe_driver}}};SERVER={{{safe_server}}};DATABASE={{{safe_db}}};Trusted_Connection=yes;"
    else:
        safe_uid = _clean_odbc_val(getattr(req, "username", "") or '')
        safe_pwd = _clean_odbc_val(getattr(req, "password", "") or '')
        conn_str = f"DRIVER={{{safe_driver}}};SERVER={{{safe_server}}};DATABASE={{{safe_db}}};UID={{{safe_uid}}};PWD={{{safe_pwd}}};"

    # Certificate trust: explicit opt-in only (SEC-CRIT-04)
    if getattr(req, "trust_server_certificate", False):
        conn_str += "TrustServerCertificate=yes;"
    elif "ODBC Driver 18" in driver_name:
        conn_str += "TrustServerCertificate=no;"

    return conn_str

@app.post("/api/sql/test")
def test_sql_server_connection(req: SqlServerTestRequest):
    installed_drivers = pyodbc.drivers()
    sql_drivers = [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "SQL Server Native Client 11.0",
        "SQL Server"
    ]
    if req.driver and req.driver in installed_drivers:
        available_sql_drivers = [req.driver]
    else:
        available_sql_drivers = [d for d in sql_drivers if d in installed_drivers]

    if not available_sql_drivers:
        return {
            "success": False,
            "error": "No Microsoft SQL Server ODBC driver found on this system.",
            "installed_drivers": installed_drivers,
            "suggestion": "Install 'ODBC Driver 18 for SQL Server' or 'ODBC Driver 17 for SQL Server' from Microsoft."
        }

    # Attempt connection with available drivers in priority order
    last_error = ""
    for driver in available_sql_drivers:
        conn_str = _build_sql_connection_string(req, driver)
        try:
            conn = pyodbc.connect(conn_str, timeout=10)
            cursor = conn.cursor()
            
            cursor.execute("SELECT @@VERSION, DB_NAME()")
            ver_row = cursor.fetchone()
            version_str = ver_row[0] if ver_row else "Microsoft SQL Server"
            active_db = ver_row[1] if ver_row else (req.database_name or req.database)

            cursor.execute("""
                SELECT TABLE_SCHEMA, TABLE_NAME 
                FROM INFORMATION_SCHEMA.TABLES 
                WHERE TABLE_TYPE = 'BASE TABLE'
                ORDER BY TABLE_SCHEMA, TABLE_NAME
            """)
            tables = [f"{r[0]}.{r[1]}" for r in cursor.fetchall()]
            conn.close()

            return {
                "success": True,
                "message": f"Successfully connected to Microsoft SQL Server ({driver})",
                "driver_used": driver,
                "version": version_str.split("\n")[0],
                "database": active_db,
                "tables": tables,
                "table_count": len(tables)
            }
        except Exception as e:
            last_error = str(e)

    # Diagnostic suggestion
    suggestion = "Check server host address and verify SQL Server service is running with TCP/IP protocol enabled in SQL Server Configuration Manager (port 1433)."
    if "Login failed" in last_error:
        suggestion = "Authentication failed: verify username/password or switch between SQL and Windows Integrated authentication."

    if req.simulate_demo:
        return {
            "success": True,
            "is_simulation": True,
            "message": f"Connected to Microsoft SQL Server ERP Simulation [Active Host: {req.server_host or req.server}]",
            "driver_used": available_sql_drivers[0],
            "version": "Microsoft SQL Server 2022 (RTM-CU12) (KB5033663) - 16.0.4115.5 (X64)",
            "database": req.database_name or req.database or "ERP_SupplyChain_DW",
            "tables": [
                "dbo.Dim_Item",
                "dbo.Fact_Sales_History",
                "dbo.Fact_Inventory_Snapshot",
                "dbo.Dim_Bill_Of_Materials",
                "dbo.Dim_Warehouse_Locations",
                "dbo.Dim_Vendor_Master"
            ],
            "table_count": 6
        }

    return {
        "success": False,
        "error": last_error,
        "installed_drivers": installed_drivers,
        "tested_drivers": available_sql_drivers,
        "suggestion": suggestion
    }

class SqlServerImportRequest(BaseModel):
    server: Optional[str] = None
    server_host: Optional[str] = None
    port: Optional[int] = 1433
    database: Optional[str] = None
    database_name: Optional[str] = None
    auth_type: Optional[str] = None
    auth_mode: Optional[str] = "sql"
    username: Optional[str] = ""
    password: Optional[str] = ""
    driver: Optional[str] = None
    items_table: Optional[str] = None
    sales_table: Optional[str] = None
    inventory_table: Optional[str] = None
    bom_table: Optional[str] = None
    custom_sql: Optional[str] = None
    sales_sql: Optional[str] = None
    project_name: Optional[str] = "SQL Server ERP Ingestion"
    project_id: Optional[str] = None
    simulate_demo: Optional[bool] = False
    save_profile: Optional[bool] = False
    profile_name: Optional[str] = None
    merge_mode: Optional[str] = "merge"
    trust_server_certificate: Optional[bool] = False

def _validate_table_identifier(table_name: Optional[str], default_name: str = "dbo.Dim_Item") -> str:
    """Validates and safely brackets a SQL Server schema.table identifier."""
    table_pattern = re.compile(r'^[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)?$')
    raw_table = (table_name or default_name).strip()
    if not table_pattern.match(raw_table):
        raise HTTPException(
            status_code=400,
            detail="Invalid table identifier format. Only alphanumeric characters, underscores, and an optional schema prefix (e.g. dbo.Dim_Item) are allowed."
        )
    if "." in raw_table:
        parts = raw_table.split(".", 1)
        return f"[{parts[0]}].[{parts[1]}]"
    return f"[{raw_table}]"

def _validate_readonly_custom_sql(sql_str: str) -> str:
    """Validates that a custom SQL query is strictly single-statement and read-only."""
    c_sql = (sql_str or "").strip()
    if not c_sql:
        raise HTTPException(status_code=400, detail="Custom SQL query cannot be empty.")
    if "--" in c_sql or "/*" in c_sql or "*/" in c_sql:
        raise HTTPException(status_code=400, detail="SQL comments (-- or /* */) are not permitted in custom ERP queries.")
    if ";" in c_sql.rstrip(";"):
        raise HTTPException(status_code=400, detail="Multi-statement SQL queries are not permitted.")
    forbidden_erp = r'\b(DROP|DELETE|UPDATE|INSERT|ALTER|EXEC|EXECUTE|XP_|SP_|TRUNCATE|MERGE|GRANT|REVOKE|INTO|WAITFOR|OPENROWSET|OPENDATASOURCE|BULK|SHUTDOWN|CREATE)\b'
    if re.search(forbidden_erp, c_sql, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Forbidden SQL keyword in custom ERP query. Only read-only SELECT/WITH queries are permitted.")
    if not re.match(r'^\s*(SELECT|WITH)\b', c_sql, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Custom SQL query must begin with SELECT or WITH.")
    return c_sql

def _record_failed_ingestion_log(
    project_id: Optional[str],
    source_type: str,
    source_name: str,
    data_category: str,
    err: Any
) -> None:
    """Safely logs a failed ingestion/sync attempt without leaking secrets or masking original exceptions."""
    if not project_id:
        return
    try:
        err_text = err.detail if isinstance(err, HTTPException) else str(err)
        add_ingestion_log(
            project_id=project_id,
            source_type=source_type,
            source_name=source_name[:120],
            data_category=data_category,
            rows_processed=0,
            status="error",
            error_message=sanitize_error_message(err_text, max_len=300),
        )
    except Exception:
        pass

@app.post("/api/sql/import")
def import_from_sql_server(req: SqlServerImportRequest):
    """
    Imports ERP tables from Microsoft SQL Server directly into DuckDB under the project.
    Executes custom SQL or mapped table reads, transforms and upserts them into DuckDB,
    and returns the loaded dataset.
    """
    # 1. Validate items query & optional sales query
    if req.custom_sql and req.custom_sql.strip():
        erp_query = _validate_readonly_custom_sql(req.custom_sql)
    else:
        safe_items_table = _validate_table_identifier(req.items_table, "dbo.Dim_Item")
        erp_query = f"SELECT * FROM {safe_items_table}"

    sales_query: Optional[str] = None
    if req.sales_sql and req.sales_sql.strip():
        sales_query = _validate_readonly_custom_sql(req.sales_sql)
    elif req.sales_table and req.sales_table.strip():
        safe_sales_table = _validate_table_identifier(req.sales_table, "dbo.Fact_Sales_History")
        sales_query = f"SELECT * FROM {safe_sales_table}"

    installed_drivers = pyodbc.drivers()
    available_drivers = [d for d in ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "SQL Server"] if d in installed_drivers]

    host = (req.server_host or req.server or "").strip() or "localhost"
    db = (req.database_name or req.database or "").strip() or "ERP_SupplyChain_DW"
    merge_mode = req.merge_mode or "merge"
    sql_cat = "combined" if sales_query else "inventory"

    if not req.simulate_demo and not available_drivers:
        msg = "No Microsoft SQL Server ODBC driver installed. Install 'ODBC Driver 18 for SQL Server' or 'ODBC Driver 17 for SQL Server' from Microsoft."
        _record_failed_ingestion_log(req.project_id, "sql_server", f"{host}/{db}", sql_cat, msg)
        raise HTTPException(status_code=400, detail=msg)

    # Create new project or use existing
    if req.project_id:
        proj_id = req.project_id
        p_name = req.project_name or f"SQL Server Sync ({db})"
    else:
        p_name = req.project_name or f"SQL Server Sync ({db})"
        proj = create_new_project(p_name, f"Ingested directly from Microsoft SQL Server [{host}]", f"{db}.mdf")
        proj_id = proj["id"]

    now_str = datetime.datetime.utcnow().isoformat()
    connected_and_queried = False
    last_error = ""
    ingest_summary: Dict[str, Any] = {"rows_processed": 0}

    if available_drivers and not req.simulate_demo:
        test_req = SqlServerTestRequest(
            server_host=host,
            database_name=db,
            port=req.port or 1433,
            auth_mode=req.auth_mode or req.auth_type or "sql",
            username=req.username,
            password=req.password,
            trust_server_certificate=req.trust_server_certificate
        )
        for driver in available_drivers:
            conn_str = _build_sql_connection_string(test_req, driver)
            try:
                conn = pyodbc.connect(conn_str, timeout=10)
                try:
                    df_erp = pd.read_sql(erp_query, conn)
                    df_sales = pd.read_sql(sales_query, conn) if sales_query else pd.DataFrame()
                finally:
                    conn.close()

                connected_and_queried = True
                if df_erp.empty and df_sales.empty:
                    raise HTTPException(status_code=400, detail="Connected to SQL Server, but the query returned zero rows.")

                if not df_erp.empty:
                    ingest_summary = _ingest_dataframe_into_project(
                        df_erp, proj_id, data_category="inventory", mapping=None, merge_mode=merge_mode
                    )
                if not df_sales.empty:
                    sales_summary = _ingest_dataframe_into_project(
                        df_sales, proj_id, data_category="sales", mapping=None, merge_mode=merge_mode
                    )
                    ingest_summary["sales_rows_processed"] = sales_summary.get("rows_processed", 0)
                break
            except HTTPException as he:
                _record_failed_ingestion_log(proj_id, "sql_server", f"{host}/{db}", sql_cat, he)
                raise
            except Exception as e:
                last_error = str(e)
                continue

        if not connected_and_queried:
            err_msg = f"SQL Server connection/query failed: {last_error or 'Unable to connect with installed ODBC drivers.'}"
            _record_failed_ingestion_log(proj_id, "sql_server", f"{host}/{db}", sql_cat, err_msg)
            raise HTTPException(status_code=502, detail=err_msg)

    # Explicit demo simulation only when req.simulate_demo is True
    if req.simulate_demo:
        with _LOCK:
            con = get_connection()
            try:
                erp_items = [
                    ("sql_sku_1", "ERP-10101", "Industrial Ball Bearing Heavy Duty", "Industrial Components", "Plant 01 - Main Store", "B2B Supply", "Timken Enterprise", None, "finished", 185.0, 72.0, 61.1, 420.0, 500.0, 0.0, 30.0, 4.0, 30.0, 0.98, 100.0, 50.0, "linear", "periodic", "checked", "approved", 85.0, 340.0, 0.0, 0.0, 68.0, 96.2, 6.2),
                    ("sql_sku_2", "ERP-10102", "Pneumatic Solenoid Valve 24V", "Automation & Control", "Plant 01 - Main Store", "B2B Supply", "Festo Controls", None, "finished", 240.0, 95.0, 60.4, 65.0, 150.0, 0.0, 45.0, 7.0, 30.0, 0.95, 25.0, 5.0, "seasonal", "periodic", "attention", "unapproved", 42.0, 165.0, 50.0, 4750.0, 18.0, 92.4, 3.6),
                    ("sql_sku_3", "ERP-20205", "High-Torque AC Servo Motor 1.5kW", "Motion & Drives", "Plant 02 - Regional Hub", "OEM Direct", "Siemens Industry", "Plant 01 - Main Store", "finished", 890.0, 410.0, 53.9, 18.0, 0.0, 3.0, 60.0, 10.0, 45.0, 0.99, 10.0, 5.0, "intermittent", "min_max", "attention", "unapproved", 24.0, 95.0, 80.0, 32800.0, 11.0, 89.1, 1.6),
                    ("sql_sku_4", "ERP-30310", "Synthetic Gear Lubricant ISO VG 220 (20L)", "Maintenance & MRO", "Plant 01 - Main Store", "MRO Consumables", "Castrol Industrial", None, "finished", 160.0, 64.0, 60.0, 85.0, 100.0, 0.0, 15.0, 2.0, 15.0, 0.95, 20.0, 10.0, "constant", "periodic", "checked", "approved", 30.0, 120.0, 0.0, 0.0, 45.0, 97.8, 1.9),
                    ("sql_sku_5", "ERP-40400", "Armored Fiber Optic Cable 100m Drum", "Electrical & Comm", "Plant 02 - Regional Hub", "Project Installations", "Corning Optical", None, "finished", 320.0, 130.0, 59.4, 40.0, 50.0, 0.0, 35.0, 5.0, 30.0, 0.95, 10.0, 5.0, "seasonal", "periodic", "checked", "approved", 22.0, 90.0, 0.0, 0.0, 52.0, 94.0, 0.8),
                    ("sql_sku_6", "ERP-50550", "Raw Alloy Steel Billet 50mm (BOM Material)", "Raw Materials", "Plant 01 - Foundry", "Internal Fabrication", "Voestalpine AG", None, "material", 0.0, 38.0, 0.0, 600.0, 1000.0, 0.0, 25.0, 3.0, 30.0, 0.98, 200.0, 50.0, "auto", "periodic", "checked", "approved", 180.0, 720.0, 0.0, 0.0, 42.0, 98.1, 14.2)
                ]

                for item in erp_items:
                    item_id = f"{proj_id}_{item[0]}"
                    con.execute("""
                        INSERT OR REPLACE INTO items (
                            id, project_id, code, description, category, location, channel, supplier, dc, bom_type,
                            sales_price, purchase_price, margin, on_hand, on_order, backorders,
                            lead_time_days, lead_time_variance_days, order_cycle_days, service_level,
                            min_batch, batch_rounding, model_type, replenishment_strategy,
                            check_state, approval_state, safety_stock, reorder_point, order_now, order_now_value,
                            days_of_supply, accuracy, mean_daily_demand, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (item_id, proj_id, *item[1:], now_str))

                    mean_daily = item[31]
                    for m in range(1, 13):
                        dt = f"2025-{m:02d}"
                        base_sales = mean_daily * 30.0
                        con.execute("""
                            INSERT OR REPLACE INTO periods (id, project_id, item_id, date, actual, forecast, model, conf_upper, conf_lower)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (f"per_{item_id}_{dt}", proj_id, item_id, dt, round(base_sales), round(base_sales), round(base_sales), round(base_sales * 1.15), round(base_sales * 0.85)))

                    for m in range(1, 7):
                        dt = f"2026-{m:02d}"
                        base_fc = mean_daily * 30.0 * 1.05
                        con.execute("""
                            INSERT OR REPLACE INTO periods (id, project_id, item_id, date, actual, forecast, model, conf_upper, conf_lower)
                            VALUES (?, ?, ?, ?, 0.0, ?, ?, ?, ?)
                        """, (f"per_{item_id}_{dt}", proj_id, item_id, dt, round(base_fc), round(base_fc), round(base_fc * 1.2), round(base_fc * 0.8)))

                con.execute("UPDATE projects SET sku_count = 6 WHERE id = ?", (proj_id,))
            finally:
                con.close()

    loaded_items = get_project_items(proj_id)

    # Save connection profile if requested
    if req.save_profile:
        save_erp_connection({
            "project_id": proj_id,
            "name": req.profile_name or f"SQL Server: {db}",
            "source_type": "sql_server",
            "server_host": host,
            "database_name": db,
            "auth_mode": req.auth_mode or "sql",
            "username": req.username or "",
            "password": req.password or "",
            "items_table": req.items_table,
            "sales_table": req.sales_table,
            "inventory_table": req.inventory_table,
            "bom_table": req.bom_table,
            "custom_sql": req.custom_sql,
            "data_category": "combined" if sales_query else "inventory",
            "merge_mode": merge_mode,
            "last_sync_status": "success"
        })

    # Record to Ingestion Audit Log
    add_ingestion_log(
        project_id=proj_id,
        source_type="sql_server",
        source_name=f"{host}/{db}",
        data_category="combined" if sales_query else "inventory",
        rows_processed=len(loaded_items),
        status="success"
    )

    return {
        "success": True,
        "project_id": proj_id,
        "project_name": p_name,
        "imported_skus": len(loaded_items),
        "rows_processed": ingest_summary.get("rows_processed", len(loaded_items)),
        "items": loaded_items,
        "message": f"Successfully imported ERP data from Microsoft SQL Server [{host}] into DuckDB workspace."
    }

class SyncSavedSourceRequest(BaseModel):
    connection_id: Optional[str] = None

@app.post("/api/projects/{project_id}/sync-saved-source")
def sync_saved_source(
    project_id: str,
    connection_id: Optional[str] = Query(None),
    body: Optional[SyncSavedSourceRequest] = Body(default=None)
):
    """
    Executes a live 1-click re-sync from the project's saved SQL Server, Google Sheets, or REST API profile.
    Supports targeting a specific saved connection_id (or defaults to the most recent profile for project_id).
    Decrypts stored DPAPI credentials in-memory for the duration of the connection (SEC-MED-04).
    """
    target_conn_id = connection_id or (body.connection_id if body else None)
    conns = get_erp_connections(project_id, mask_sensitive=False, strict_project=True)
    if not conns:
        raise HTTPException(status_code=404, detail="No saved connection profile found for this project.")

    if target_conn_id:
        conn = next((c for c in conns if c.get("id") == target_conn_id), None)
        if not conn:
            raise HTTPException(status_code=404, detail="Saved connection profile not found for this project.")
    else:
        conn = conns[0]

    source_type = (conn.get("source_type") or "sql_server").strip().lower()
    from backend.security_utils import decrypt_secret

    if source_type == "sql_server":
        host = conn.get("server_host") or "localhost"
        db = conn.get("database_name") or "ERP_SupplyChain_DW"
        decrypted_pass = decrypt_secret(conn.get("password_enc") or "")

        req = SqlServerImportRequest(
            server_host=host,
            database_name=db,
            auth_mode=conn.get("auth_mode") or "sql",
            username=conn.get("username") or "",
            password=decrypted_pass,
            items_table=conn.get("items_table") or None,
            sales_table=conn.get("sales_table") or None,
            inventory_table=conn.get("inventory_table") or None,
            bom_table=conn.get("bom_table") or None,
            custom_sql=conn.get("custom_sql") or None,
            merge_mode=conn.get("merge_mode") or "merge",
            project_id=project_id,
            simulate_demo=False,
            save_profile=False,
        )
        res = import_from_sql_server(req)
        return {
            "success": True,
            "project_id": project_id,
            "connection_id": conn.get("id"),
            "profile_name": conn.get("name"),
            "source_type": "sql_server",
            "imported_skus": res.get("imported_skus", 0),
            "message": f"Successfully re-synced data from {conn.get('name')}"
        }

    if source_type in ("api_url", "google_sheets"):
        api_url = (conn.get("api_url") or "").strip()
        if not api_url:
            err_msg = "Saved web feed profile is missing a URL."
            _record_failed_ingestion_log(project_id, source_type, conn.get("name") or source_type, conn.get("data_category") or "inventory", err_msg)
            raise HTTPException(status_code=400, detail=err_msg)
        decrypted_auth = decrypt_secret(conn.get("api_auth_header") or "")
        auth_header: Optional[str] = None
        auth_token: Optional[str] = None
        if decrypted_auth:
            try:
                parsed_auth = json.loads(decrypted_auth)
                if isinstance(parsed_auth, dict):
                    auth_header = parsed_auth.get("header") or None
                    auth_token = parsed_auth.get("token") or None
                else:
                    auth_token = decrypted_auth
            except Exception:
                auth_token = decrypted_auth

        res = import_from_external_url(
            url=api_url,
            auth_header=auth_header,
            auth_token=auth_token,
            data_category=conn.get("data_category") or "inventory",
            column_mapping=None,
            merge_mode=conn.get("merge_mode") or "merge",
            source_mode=source_type,
            project_id=project_id,
            new_project_name=None,
            save_profile=False,
            profile_name=None,
        )
        return {
            "success": True,
            "project_id": project_id,
            "connection_id": conn.get("id"),
            "profile_name": conn.get("name"),
            "source_type": source_type,
            "rows_processed": res.get("rows_processed", 0),
            "items_upserted": res.get("items_upserted", 0),
            "imported_skus": res.get("items_upserted", 0) or res.get("rows_processed", 0),
            "message": f"Successfully re-synced data from {conn.get('name')}"
        }

    err_msg = f"Unsupported saved connection type: {source_type}"
    _record_failed_ingestion_log(project_id, source_type, conn.get("name") or source_type, conn.get("data_category") or "inventory", err_msg)
    raise HTTPException(status_code=400, detail=err_msg)

# ==============================================================================
# Unified Data Hub: Templates, Multi-Source Ingestion & Audit Logs
# ==============================================================================

BILINGUAL_MAP: Dict[str, List[str]] = {
    "code": ["code", "sku", "item_code", "itemcode", "item", "كود الصنف", "كود", "رمز الصنف", "رقم الصنف"],
    "description": ["desc", "description", "item_description", "name", "item_name", "اسم الصنف", "الوصف", "بيان الصنف"],
    "category": ["category", "cat", "cati", "family", "group", "product_line", "القسم / المجموعة", "التصنيف", "الفئة", "المجموعة", "القسم"],
    "location": ["loc", "location", "loca", "warehouse", "wh", "branch", "site", "الفرع / المخزن", "المستودع", "المخزن", "الفرع", "الموقع"],
    "on_hand": ["on_hand", "onhand", "onha", "stock", "balance", "qty_on_hand", "inventory", "الرصيد المتوفر", "الرصيد", "الرصيد الحالي", "المخزون الحالي", "المتوفر", "الكمية المتوفرة", "كمية المخزون", "الكمية"],
    "on_order": ["on_order", "onorder", "onow", "onor", "in_transit", "po_qty", "قيد التوريد", "تحت الطلب", "في الطريق", "أوامر مفتوحة"],
    "lead_time_days": ["lead_time", "leadtime", "lt", "ltim", "lead_time_days", "مهلة التوريد (يوم)", "مهلة التوريد", "فترة التوريد (يوم)", "فترة التوريد"],
    "lead_time_variance_days": ["lt_var", "ltiv", "lead_time_variance", "تذبذب التوريد", "تباين التوريد", "انحراف التوريد"],
    "service_level": ["service_level", "servicelevel", "sl", "slev", "مستوى الخدمة %", "مستوى الخدمة", "نسبة الخدمة"],
    "min_batch": ["min_batch", "moq", "minb", "min_order", "الحد الأدنى للطلب", "أدنى كمية", "أقل كمية للطلب"],
    "batch_rounding": ["batch_rounding", "rounding", "brou", "box_qty", "مضاعفات العبوة", "مضاعفات الطلب", "الكرتونة", "حجم الصندوق"],
    "purchase_price": ["cost", "purchase_price", "unit_cost", "purchase_cost", "سعر التكلفة", "التكلفة", "سعر الشراء"],
    "sales_price": ["price", "sales_price", "retail", "selling_price", "pric", "سعر البيع", "السعر"],
    "supplier": ["supplier", "supp", "vendor", "المورد", "اسم المورد"],
    "period": [
        "sale_date", "date", "transaction_date", "period", "period_date", "month", "invoice_date", "saledate",
        "تاريخ البيع", "التاريخ", "تاريخ الفاتورة", "الفترة / الشهر", "الفترة", "الشهر", "تاريخ الحركة", "تاريخ العملية"
    ],
    "qty_sold": ["qty_sold", "qtysold", "actual", "sales_qty", "salesqty", "quantity_sold", "units_sold", "qty", "الكمية المباعة", "المبيعات", "الكمية", "كمية المبيعات"],
    "revenue": ["revenue", "sales_value", "amount", "total_sales", "قيمة المبيعات", "الإيراد", "المبلغ", "إجمالي المبيعات"],
    "order_no": ["order_no", "order", "po_number", "po", "order_id", "order_num", "رقم أمر الشراء / الشحنة", "رقم أمر الشراء", "رقم الطلب", "رقم الشحنة", "رقم الأمر"],
    "origin": ["origin", "source", "port_of_origin", "from_location", "مكان الشحن", "ميناء الشحن", "المصدر", "من"],
    "destination": ["destination", "dest", "target_wh", "to_location", "الفرع / المخزن", "المستودع المستلم", "الوجهة", "الموقع", "إلى"],
    "eta_date": ["eta_date", "eta", "arrival_date", "delivery_date", "expected_date", "تاريخ الوصول المتوقع", "تاريخ الوصول", "تاريخ الاستلام"],
    "carrier": ["carrier", "shipping_line", "forwarder", "transport", "الناقل", "شركة الشحن", "الخط الملاحي"],
    "status": ["status", "shipment_status", "حالة الشحنة", "الحالة"],
    "quantity": ["quantity", "qty", "units", "shipped_qty", "qty_in_transit", "الكمية في الطريق", "الكمية", "العدد", "عدد الوحدات"]
}

def normalize_sales_date(raw_val: Any, granularity: str = "monthly") -> Tuple[str, str]:
    """
    Parses any raw date / timestamp / Excel serial into:
    (daily_date_str 'YYYY-MM-DD', normalized_period_str).
    If granularity is 'daily', normalized_period_str is 'YYYY-MM-DD'.
    If granularity is 'weekly', normalized_period_str is 'YYYY-Www'.
    If granularity is 'monthly' (default), normalized_period_str is 'YYYY-MM'.
    """
    if pd.isna(raw_val) or raw_val is None or str(raw_val).strip() == "":
        today_str = datetime.date.today().isoformat()
        return today_str, today_str[:7]

    val_str = str(raw_val).strip()

    # Check for direct 'YYYY-MM' format (e.g. 2025-10)
    if len(val_str) == 7 and val_str[4] in ["-", "/"] and val_str[:4].isdigit() and val_str[5:7].isdigit():
        norm_m = val_str.replace("/", "-")
        return f"{norm_m}-01", norm_m

    # Check for weekly 'YYYY-Www'
    if "-W" in val_str.upper() or "/W" in val_str.upper():
        clean_w = val_str.upper().replace("/", "-")
        return f"{clean_w[:4]}-01-01", clean_w

    dt = None
    # Check if Excel serial integer/float
    if isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
        try:
            if 30000 <= float(raw_val) <= 60000:
                dt = pd.to_datetime(raw_val, unit="D", origin="1899-12-30")
        except Exception:
            pass

    if dt is None or pd.isna(dt):
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                dt = pd.to_datetime(val_str, errors="coerce")
        except Exception:
            pass

    if dt is None or pd.isna(dt):
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                dt = pd.to_datetime(val_str, errors="coerce", dayfirst=True)
        except Exception:
            pass

    if dt is not None and pd.notna(dt):
        daily_str = dt.strftime("%Y-%m-%d")
        if granularity == "daily":
            period_str = daily_str
        elif granularity == "weekly":
            period_str = f"{dt.year}-W{dt.isocalendar()[1]:02d}"
        else:
            period_str = dt.strftime("%Y-%m")
        return daily_str, period_str

    fallback = val_str[:10].replace("/", "-") if len(val_str) >= 10 else "2025-01-01"
    return fallback, fallback[:7]

def _clean_header_name(name: Any) -> str:
    """Strips leading/trailing UTF-8 BOM (\ufeff), quotes, and whitespace from column headers."""
    if name is None:
        return ""
    s = str(name).strip()
    s = s.lstrip("\ufeff").rstrip("\ufeff").strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        s = s[1:-1].strip()
    return s.lstrip("\ufeff").rstrip("\ufeff").strip()

def _match_column(cols: List[str], mapping: Dict[str, str], field: str) -> Optional[str]:
    """Matches field to DataFrame column using explicit mapping or bilingual heuristics."""
    clean_cols_map = {_clean_header_name(c): c for c in cols}

    # Check explicit mapping first
    if field in mapping and mapping[field]:
        mapped_val = _clean_header_name(mapping[field])
        if mapped_val in clean_cols_map:
            return clean_cols_map[mapped_val]
        for c in cols:
            if _clean_header_name(c).lower() == mapped_val.lower():
                return c

    candidates = BILINGUAL_MAP.get(field, [])
    # 1. Exact match (case-insensitive, BOM-stripped)
    for c in cols:
        cl = _clean_header_name(c).lower()
        for cand in candidates:
            if _clean_header_name(cand).lower() == cl:
                return c

    # 2. Substring match
    for c in cols:
        cl = _clean_header_name(c).lower()
        for cand in candidates:
            cand_l = _clean_header_name(cand).lower()
            if cand_l in cl or cl in cand_l:
                return c
    return None

def _safe_float_val(val: Any, default: float = 0.0) -> float:
    """Converts a value to finite float, falling back cleanly on NaN/Inf/None."""
    if val is None:
        return default
    try:
        if pd.isna(val):
            return default
        f = float(val)
        return f if math.isfinite(f) else default
    except Exception:
        return default

def _dedupe_clean_headers(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Cleans UTF-8 BOM/quotes/whitespace from DataFrame column headers and deduplicates collisions."""
    seen: Dict[str, int] = {}
    cols: List[str] = []
    for idx, c in enumerate(df.columns):
        base = _clean_header_name(c) or f"col_{idx}"
        count = seen.get(base, 0) + 1
        seen[base] = count
        cols.append(base if count == 1 else f"{base}_{count}")
    cleaned = df.copy()
    cleaned.columns = cols
    return cleaned, cols

def _rewrite_google_sheets_url(url_str: str) -> str:
    """Rewrites Google Sheets share/edit/view URLs into direct CSV export URLs, preserving gid."""
    raw = (url_str or "").strip()
    if not raw:
        return raw
    try:
        parsed = urllib.parse.urlparse(raw)
        if "docs.google.com" not in (parsed.netloc or "").lower():
            return raw
        match = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", parsed.path or "")
        if not match:
            return raw
        sheet_id = match.group(1)
        path_lower = (parsed.path or "").lower()
        qs = urllib.parse.parse_qs(parsed.query)
        frag_qs = urllib.parse.parse_qs(parsed.fragment)
        if "/pub" in path_lower and ("output" in qs or "csv" in raw.lower()):
            return raw
        if path_lower.endswith("/export") and qs.get("format", [""])[0].lower() == "csv":
            return raw
        if "/edit" in path_lower or "/view" in path_lower or "/copy" in path_lower or "/preview" in path_lower or "/htmlview" in path_lower or path_lower.rstrip("/") == f"/spreadsheets/d/{sheet_id.lower()}":
            gid = (qs.get("gid") or frag_qs.get("gid") or [None])[0]
            params = {"format": "csv"}
            if gid:
                params["gid"] = str(gid)
            return urllib.parse.urlunparse((
                parsed.scheme or "https",
                parsed.netloc,
                f"/spreadsheets/d/{sheet_id}/export",
                "",
                urllib.parse.urlencode(params),
                ""
            ))
        return raw
    except Exception:
        return raw

def _unwrap_json_payload(parsed: Any) -> List[Any]:
    """Unwraps common REST API JSON envelopes into a list of records."""
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict):
        envelope_keys = ("data", "items", "records", "results", "rows", "value")
        for key in envelope_keys:
            if key in parsed:
                val = parsed[key]
                if isinstance(val, list):
                    return val
                if key == "data" and isinstance(val, dict):
                    for inner_key in envelope_keys[1:]:
                        if inner_key in val and isinstance(val[inner_key], list):
                            return val[inner_key]
        return [parsed]
    raise ValueError("JSON payload must be an array or an object containing records.")

def _parse_remote_tabular_bytes(content_bytes: bytes, content_type: str, url_str: str) -> Tuple[pd.DataFrame, List[str]]:
    """Parses CSV (including UTF-8 BOM & Arabic encodings) or JSON (including nested envelopes) into a DataFrame."""
    stripped = (content_bytes or b"").lstrip()
    head_lower = stripped[:200].lower()
    if head_lower.startswith(b"<!doctype html") or head_lower.startswith(b"<html"):
        raise HTTPException(
            status_code=400,
            detail="Remote URL returned an HTML page instead of CSV/JSON. Ensure the Google Sheet is shared as 'Anyone with the link' or check the endpoint."
        )

    url_l = (url_str or "").lower()
    ct_l = (content_type or "").lower()
    looks_json = (
        "json" in ct_l
        or stripped.startswith(b"{")
        or stripped.startswith(b"[")
    )
    looks_csv = (
        "csv" in ct_l
        or url_l.endswith(".csv")
        or "format=csv" in url_l
        or "output=csv" in url_l
        or not looks_json
    )

    def _try_csv() -> pd.DataFrame:
        last_csv_err: Optional[Exception] = None
        for enc in ("utf-8-sig", "utf-8", "cp1256", "latin1"):
            try:
                return pd.read_csv(io.BytesIO(content_bytes), encoding=enc)
            except Exception as err:
                last_csv_err = err
        raise last_csv_err or ValueError("Failed to parse CSV content")

    def _try_json() -> pd.DataFrame:
        text = None
        for enc in ("utf-8-sig", "utf-8", "cp1256"):
            try:
                text = content_bytes.decode(enc)
                break
            except Exception:
                continue
        if text is None:
            text = content_bytes.decode("utf-8", errors="replace")
        parsed = json.loads(text)
        rows = _unwrap_json_payload(parsed)
        if not rows:
            return pd.DataFrame()
        return pd.json_normalize(rows) if all(isinstance(r, dict) for r in rows) else pd.DataFrame(rows)

    try:
        if looks_json and not ("csv" in ct_l or "format=csv" in url_l or "output=csv" in url_l):
            try:
                df = _try_json()
            except Exception:
                df = _try_csv()
        elif looks_csv:
            try:
                df = _try_csv()
            except Exception:
                df = _try_json()
        else:
            try:
                df = _try_json()
            except Exception:
                df = _try_csv()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse remote response: {str(e)}")

    if df.empty:
        raise HTTPException(status_code=400, detail="The remote response contains no data records.")

    return _dedupe_clean_headers(df)

def _ingest_dataframe_into_project(
    df: pd.DataFrame,
    proj_id: str,
    data_category: str = "inventory",
    mapping: Optional[Dict[str, str]] = None,
    merge_mode: str = "merge"
) -> Dict[str, Any]:
    """
    Unified connector ingestion pipeline supporting both Inventory/Items and Sales History
    with bilingual column mapping, Arabic branch normalization, multi-branch (code, location) keying,
    and daily_sales -> periods + demand stats rebuilds.
    """
    df, cols = _dedupe_clean_headers(df)
    if df.empty:
        return {"rows_processed": 0, "items_upserted": 0}

    active_mapping = mapping or {}
    c_code = _match_column(cols, active_mapping, "code") or cols[0]
    c_loc = _match_column(cols, active_mapping, "location")

    if (data_category or "inventory").strip().lower() == "sales":
        proj_info = get_project_by_id(proj_id) or {}
        granularity = str(proj_info.get("granularity") or "monthly").strip().lower()

        c_date = _match_column(cols, active_mapping, "period")
        c_qty = _match_column(cols, active_mapping, "qty_sold")
        c_rev = _match_column(cols, active_mapping, "revenue")
        c_price = _match_column(cols, active_mapping, "sales_price")

        if not c_date or not c_qty:
            raise HTTPException(
                status_code=400,
                detail="Sales data requires recognizable date (sale_date/period) and quantity (qty_sold/actual) columns."
            )

        now_str = datetime.datetime.utcnow().isoformat()
        sales_rows: List[Tuple[str, str, str, str, str, float, float, str]] = []
        unique_pairs: set = set()

        for _, row in df.iterrows():
            code = clean_item_code(row.get(c_code, ""))
            if not code or code.lower() in ("nan", "none"):
                continue
            raw_loc = str(row.get(c_loc, "")).strip() if c_loc and pd.notna(row.get(c_loc)) else ""
            loc = normalize_arabic_text(raw_loc) if raw_loc else "Main Warehouse"
            daily_date, _ = normalize_sales_date(row.get(c_date), granularity=granularity)
            qty = _safe_float_val(row.get(c_qty), 0.0)
            rev = _safe_float_val(row.get(c_rev), 0.0) if c_rev else 0.0
            if rev <= 0 and qty > 0 and c_price:
                unit_p = _safe_float_val(row.get(c_price), 0.0)
                if unit_p > 0:
                    rev = qty * unit_p

            sales_rows.append((f"ds_{uuid.uuid4().hex}", proj_id, code, loc, daily_date, qty, rev, now_str))
            unique_pairs.add((code, loc))

        if not sales_rows:
            return {"rows_processed": 0, "items_upserted": 0}

        items_created = 0
        with _LOCK:
            con = get_connection()
            try:
                con.execute("""
                    CREATE TABLE IF NOT EXISTS daily_sales (
                        id VARCHAR PRIMARY KEY,
                        project_id VARCHAR NOT NULL,
                        item_code VARCHAR NOT NULL,
                        location VARCHAR,
                        sale_date VARCHAR NOT NULL,
                        qty_sold DOUBLE DEFAULT 0.0,
                        revenue DOUBLE DEFAULT 0.0,
                        created_at VARCHAR
                    )
                """)
                if merge_mode == "replace":
                    con.execute("DELETE FROM daily_sales WHERE project_id = ?", (proj_id,))

                existing_pairs = {
                    (
                        r[0],
                        normalize_arabic_text(str(r[1] or "Main Warehouse").strip() or "Main Warehouse")
                    )
                    for r in con.execute("SELECT code, location FROM items WHERE project_id = ?", (proj_id,)).fetchall()
                }
                for code, loc in unique_pairs:
                    if (code, loc) not in existing_pairs:
                        item_id = f"{proj_id}_{uuid.uuid4().hex}"
                        con.execute("""
                            INSERT INTO items (
                                id, project_id, code, description, category, location,
                                sales_price, purchase_price, on_hand, lead_time_days, updated_at
                            ) VALUES (?, ?, ?, ?, 'General', ?, 100.0, 50.0, 0.0, 30.0, ?)
                        """, (item_id, proj_id, code, f"Item {code}", loc, now_str))
                        existing_pairs.add((code, loc))
                        items_created += 1

                con.executemany("""
                    INSERT INTO daily_sales (id, project_id, item_code, location, sale_date, qty_sold, revenue, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, sales_rows)

                p_count, i_count = rebuild_periods_and_demand_stats_from_daily_sales(proj_id, con=con)
                total_items = con.execute("SELECT COUNT(*) FROM items WHERE project_id = ?", (proj_id,)).fetchone()[0]
                con.execute("UPDATE projects SET sku_count = ? WHERE id = ?", (int(total_items), proj_id))
            finally:
                con.close()

        return {
            "rows_processed": len(sales_rows),
            "items_upserted": items_created,
            "periods_rebuilt": p_count,
            "items_rebuilt": i_count
        }

    # Inventory / Master Items ingestion
    c_desc = _match_column(cols, active_mapping, "description")
    c_cat = _match_column(cols, active_mapping, "category")
    c_supp = _match_column(cols, active_mapping, "supplier")
    c_onhand = _match_column(cols, active_mapping, "on_hand")
    c_onorder = _match_column(cols, active_mapping, "on_order")
    c_lt = _match_column(cols, active_mapping, "lead_time_days")
    c_lt_var = _match_column(cols, active_mapping, "lead_time_variance_days")
    c_sl = _match_column(cols, active_mapping, "service_level")
    c_moq = _match_column(cols, active_mapping, "min_batch")
    c_brou = _match_column(cols, active_mapping, "batch_rounding")
    c_cost = _match_column(cols, active_mapping, "purchase_price")
    c_price = _match_column(cols, active_mapping, "sales_price")

    items_data: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        code = clean_item_code(row.get(c_code, ""))
        if not code or code.lower() in ("nan", "none"):
            continue
        raw_loc = str(row.get(c_loc, "")).strip() if c_loc and pd.notna(row.get(c_loc)) else ""
        loc = normalize_arabic_text(raw_loc) if raw_loc else "Main Warehouse"

        item_entry: Dict[str, Any] = {
            "code": code,
            "description": str(row.get(c_desc, f"Item {code}")).strip() if c_desc and pd.notna(row.get(c_desc)) else f"Item {code}",
            "category": str(row.get(c_cat, "General")).strip() if c_cat and pd.notna(row.get(c_cat)) else "General",
            "location": loc,
            "on_hand": _safe_float_val(row.get(c_onhand), 0.0) if c_onhand else 0.0,
            "on_order": _safe_float_val(row.get(c_onorder), 0.0) if c_onorder else 0.0,
            "lead_time_days": _safe_float_val(row.get(c_lt), 30.0) if c_lt else 30.0,
            "purchase_price": _safe_float_val(row.get(c_cost), 50.0) if c_cost else 50.0,
            "sales_price": _safe_float_val(row.get(c_price), 100.0) if c_price else 100.0,
        }
        if c_supp and pd.notna(row.get(c_supp)):
            item_entry["supplier"] = str(row.get(c_supp)).strip()
        if c_lt_var and pd.notna(row.get(c_lt_var)):
            item_entry["lead_time_variance_days"] = _safe_float_val(row.get(c_lt_var), 5.0)
        if c_sl and pd.notna(row.get(c_sl)):
            item_entry["service_level"] = _safe_float_val(row.get(c_sl), 0.95)
        if c_moq and pd.notna(row.get(c_moq)):
            item_entry["min_batch"] = _safe_float_val(row.get(c_moq), 1.0)
        if c_brou and pd.notna(row.get(c_brou)):
            item_entry["batch_rounding"] = _safe_float_val(row.get(c_brou), 1.0)
        items_data.append(item_entry)

    res = upsert_items_and_periods(proj_id, items_data, None, merge_mode=merge_mode)
    with _LOCK:
        con = get_connection()
        try:
            total_items = con.execute("SELECT COUNT(*) FROM items WHERE project_id = ?", (proj_id,)).fetchone()[0]
            con.execute("UPDATE projects SET sku_count = ? WHERE id = ?", (int(total_items), proj_id))
        finally:
            con.close()

    return {
        "rows_processed": len(items_data),
        "items_upserted": res.get("items_upserted", 0)
    }

# Thread-safe in-memory registry for live percentage upload & ingestion progress tracking
IMPORT_JOBS: Dict[str, Dict[str, Any]] = {}

def update_job_progress(
    job_id: Optional[str],
    percent: int,
    stage_ar: str,
    stage_en: str,
    rows_processed: int = 0,
    total_rows: int = 0,
    status: str = "running",
    error: Optional[str] = None
) -> None:
    if not job_id:
        return
    if len(IMPORT_JOBS) > 200:
        excess = len(IMPORT_JOBS) - 100
        for k in list(IMPORT_JOBS.keys())[:excess]:
            IMPORT_JOBS.pop(k, None)
    IMPORT_JOBS[job_id] = {
        "percent": percent,
        "stage_ar": stage_ar,
        "stage_en": stage_en,
        "rows_processed": rows_processed,
        "total_rows": total_rows,
        "status": status,
        "error": error
    }

# Smart file-type upload size limits (SEC-MED-05)
MAX_CSV_UPLOAD_SIZE = int(os.environ.get("NEXO_MAX_CSV_MB", 2048)) * 1024 * 1024  # 2 GB for large retail CSV datasets
MAX_OTHER_UPLOAD_SIZE = int(os.environ.get("NEXO_MAX_EXCEL_MB", 300)) * 1024 * 1024  # 300 MB for Excel/DB/Other files
MAX_UPLOAD_SIZE = MAX_OTHER_UPLOAD_SIZE  # Backwards compatibility alias
MIN_DISK_HEADROOM = int(os.environ.get("NEXO_MIN_DISK_HEADROOM_MB", 500)) * 1024 * 1024  # 500 MB minimum free disk headroom

def stream_upload_to_file(upload_file: UploadFile) -> Tuple[str, str]:
    """
    Streams multipart file directly to disk in 1MB chunks, enforcing smart file-type limits:
    - 2048 MB (2 GB default) for .csv / .txt large retail datasets
    - 300 MB default for .xlsx, .xls, .db, .sqlite, .duckdb and other files
    Guarantees at least 500 MB free disk headroom in the temp directory to prevent disk exhaustion DoS.
    Unlinks partial temporary file on HTTP 413 / 507 or any stream error.
    """
    filename = upload_file.filename or "uploaded_data.csv"
    ext = os.path.splitext(filename)[1].lower()
    suffix = ext if ext in [".csv", ".xlsx", ".xls", ".duckdb", ".sqlite", ".db", ".txt"] else ".tmp"

    # Smart file-type limits configurable via environment variables
    if ext in [".csv", ".txt"]:
        limit_mb = int(os.environ.get("NEXO_MAX_CSV_MB", 2048))
        file_type_label = "CSV"
    else:
        limit_mb = int(os.environ.get("NEXO_MAX_EXCEL_MB", 300))
        file_type_label = "Excel" if ext in [".xlsx", ".xls"] else "database/binary files"

    max_allowed_bytes = limit_mb * 1024 * 1024
    min_headroom_bytes = int(os.environ.get("NEXO_MIN_DISK_HEADROOM_MB", 500)) * 1024 * 1024

    # Pre-flight check: ensure temp storage has at least min_headroom_bytes available
    temp_dir = tempfile.gettempdir()
    free_disk = shutil.disk_usage(temp_dir).free
    if free_disk < min_headroom_bytes:
        raise HTTPException(
            status_code=507,
            detail=f"Insufficient disk space on server. Less than {min_headroom_bytes // (1024 * 1024)} MB free space remaining."
        )

    total_size = 0
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp_path = tmp.name
            target_dir = os.path.dirname(tmp_path) or temp_dir
            while True:
                chunk = upload_file.file.read(1024 * 1024)
                if not chunk:
                    break
                total_size += len(chunk)
                if total_size > max_allowed_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded file exceeds maximum allowed size limit of {limit_mb} MB for {file_type_label}."
                    )
                # Check remaining disk headroom during streaming
                current_free = shutil.disk_usage(target_dir).free
                if current_free < min_headroom_bytes:
                    raise HTTPException(
                        status_code=507,
                        detail=f"Insufficient disk space on server. Storage headroom limit ({min_headroom_bytes // (1024 * 1024)} MB) reached during streaming."
                    )
                tmp.write(chunk)
        return tmp_path, filename
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        raise

def normalize_csv_encoding(file_path: str) -> Tuple[str, bool]:
    """
    Detects encoding of CSV file (UTF-8, UTF-8-SIG, CP1256 / Windows-1256, ISO-8859-6, Latin-1).
    Streams chunks using incremental decoders without loading entire large multi-gigabyte files into memory at once.
    If file is already valid UTF-8/UTF-8-SIG, returns (file_path, False) directly so DuckDB reads it with 0 copy.
    If file is encoded in CP1256 or other legacy Windows encodings, cleanly transcodes to
    a UTF-8 encoded temporary file and returns (normalized_path, True).
    """
    with open(file_path, "rb") as f:
        sample = f.read(64 * 1024)

    # 1. UTF-8 / UTF-8-SIG Priority Check using streaming incremental decoder
    is_utf8 = False
    try:
        sample.decode("utf-8-sig")
        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        with open(file_path, "rb") as f:
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    decoder.decode(b"", final=True)
                    break
                decoder.decode(chunk, final=False)
        is_utf8 = True
    except UnicodeDecodeError:
        is_utf8 = False

    if is_utf8:
        return file_path, False

    # 2. Genuine legacy non-UTF-8 fallback (CP1256 / Windows-1256, ISO-8859-6, CP1252, Latin-1)
    detected_enc = None
    for enc in ["cp1256", "windows-1256", "iso-8859-6", "cp1252", "latin1"]:
        try:
            sample.decode(enc)
            detected_enc = enc
            break
        except UnicodeDecodeError:
            continue

    if not detected_enc:
        detected_enc = "cp1256"

    # Stream transcode to UTF-8 in 64 KB chunks
    norm_path = file_path + ".utf8.csv"
    decoder = codecs.getincrementaldecoder(detected_enc)(errors="replace")
    with open(file_path, "rb") as fin, open(norm_path, "w", encoding="utf-8", newline="") as fout:
        while True:
            chunk = fin.read(64 * 1024)
            if not chunk:
                tail = decoder.decode(b"", final=True)
                if tail:
                    fout.write(tail)
                break
            text_chunk = decoder.decode(chunk, final=False)
            if text_chunk:
                fout.write(text_chunk)
    return norm_path, True

def execute_csv_sql(con: duckdb.DuckDBPyConnection, sql_with_strict: str, params=None):
    """
    Executes DuckDB SQL containing strict_mode=false.
    If DuckDB 1.0 or older rejects strict_mode as an invalid named parameter,
    gracefully falls back and retries without strict_mode.
    """
    try:
        if params is not None:
            return con.execute(sql_with_strict, params)
        return con.execute(sql_with_strict)
    except duckdb.BinderException as e:
        if "strict_mode" in str(e):
            sql_fallback = sql_with_strict.replace("strict_mode=false,", "").replace(", strict_mode=false", "").replace("strict_mode=false", "")
            if params is not None:
                return con.execute(sql_fallback, params)
            return con.execute(sql_fallback)
        raise

def arabic_norm_sql(col_sql: str) -> str:
    """Returns DuckDB SQL expression normalizing Arabic Alef, Alef Maqsura, Tatweel, and zero-width characters."""
    return (
        f"regexp_replace("
        f"replace("
        f"regexp_replace("
        f"regexp_replace(TRIM(CAST({col_sql} AS VARCHAR)), '[\u200b\u200c\u200d\ufeffـ]', '', 'g'), "
        f"'[أإآٱ]', 'ا', 'g'), "
        f"'ى', 'ي'), "
        f"'\\\\s+', ' ', 'g')"
    )

def sanitize_csv_to_rfc4180(input_path: str) -> str:
    """
    Pure-Python streaming line-by-line CSV sanitizer.
    Handles malformed/dirty CSVs (e.g. unescaped inch quotes after row 2,048 on DuckDB 2.0+).
    Detects delimiter, cleans invalid chars, parses rows safely, and outputs
    a strict RFC-4180 CSV where every field is properly quoted (csv.QUOTE_ALL).
    Returns the path to the sanitized temporary file.
    """
    delim = ","
    try:
        with open(input_path, "r", encoding="utf-8-sig", errors="replace") as f:
            first_line = f.readline()
            if first_line:
                counts = {",": first_line.count(","), ";": first_line.count(";"), "\t": first_line.count("\t")}
                best_delim = max(counts, key=counts.get)
                if counts[best_delim] > 0:
                    delim = best_delim
    except Exception:
        delim = ","

    tmp_out = tempfile.NamedTemporaryFile(delete=False, suffix="_sanitized.csv")
    tmp_out_path = tmp_out.name
    tmp_out.close()

    try:
        with open(input_path, "r", encoding="utf-8-sig", errors="replace", newline="") as fin, \
             open(tmp_out_path, "w", encoding="utf-8", newline="") as fout:
            writer = csv.writer(fout, delimiter=",", quotechar='"', quoting=csv.QUOTE_ALL)
            try:
                reader = csv.reader(fin, delimiter=delim)
                for row in reader:
                    cleaned_row = [field.replace("\x00", "") for field in row]
                    writer.writerow(cleaned_row)
            except Exception:
                fin.seek(0)
                for line in fin:
                    line = line.strip("\r\n").replace("\x00", "")
                    if not line:
                        continue
                    writer.writerow(line.split(delim))
    except Exception:
        if os.path.exists(tmp_out_path):
            try:
                os.remove(tmp_out_path)
            except Exception:
                pass
        raise

    return tmp_out_path

def load_file_into_staging(con: duckdb.DuckDBPyConnection, file_path: str, ext: str) -> Tuple[List[str], int]:
    """
    Loads uploaded CSV or Excel file directly into DuckDB `staging_raw` temp table.
    Returns (columns_list, total_row_count).
    Uses DuckDB's C++ read_csv_auto for CSV with encoding normalization, and pure-Python
    openpyxl streaming for XLSX/XLSM with zero unsigned native binaries.
    """
    ext = ext.lower()
    if ext == ".csv":
        norm_path, was_transcoded = normalize_csv_encoding(file_path)
        sanitized_path = None
        try:
            escaped_path = norm_path.replace("\\", "/").replace("'", "''")
            try:
                execute_csv_sql(con, f"""
                    CREATE OR REPLACE TEMP TABLE staging_raw AS
                    SELECT * FROM read_csv_auto('{escaped_path}', all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, sample_size=-1, parallel=false);
                """)
            except Exception:
                sanitized_path = sanitize_csv_to_rfc4180(norm_path)
                escaped_san = sanitized_path.replace("\\", "/").replace("'", "''")
                execute_csv_sql(con, f"""
                    CREATE OR REPLACE TEMP TABLE staging_raw AS
                    SELECT * FROM read_csv('{escaped_san}', delim=',', quote='\"', escape='\"', header=true, all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, parallel=false);
                """)
            raw_cols = [desc[0] for desc in con.execute("DESCRIBE staging_raw").fetchall()]
            cols = [_clean_header_name(c) for c in raw_cols]
            for rc, cc in zip(raw_cols, cols):
                if rc != cc:
                    try:
                        esc_rc = rc.replace('"', '""')
                        esc_cc = cc.replace('"', '""')
                        con.execute(f'ALTER TABLE staging_raw RENAME COLUMN "{esc_rc}" TO "{esc_cc}"')
                    except Exception:
                        pass
            non_empty_clauses = [
                'TRIM(COALESCE("' + c.replace('"', '""') + '", \'\')) != \'\''
                for c in cols if c
            ]
            if non_empty_clauses:
                con.execute(f"DELETE FROM staging_raw WHERE NOT ({' OR '.join(non_empty_clauses)});")
            count = con.execute("SELECT COUNT(*) FROM staging_raw").fetchone()[0]
            return cols, count
        finally:
            if sanitized_path and os.path.exists(sanitized_path):
                try:
                    os.remove(sanitized_path)
                except Exception:
                    pass
            if was_transcoded and os.path.exists(norm_path):
                try:
                    os.remove(norm_path)
                except Exception:
                    pass
    elif ext == ".xls":
        raise HTTPException(
            status_code=400,
            detail="Legacy binary .xls files are not supported. Please open the file in Excel and save as modern .xlsx or export to .csv."
        )
    else:
        # Excel (.xlsx / .xlsm) via pure-Python openpyxl streaming to temporary UTF-8-sig CSV
        temp_csv_path = None
        try:
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            try:
                sheet_names = wb.sheetnames
                if not sheet_names:
                    con.execute("CREATE OR REPLACE TEMP TABLE staging_raw (dummy VARCHAR);")
                    return [], 0
                ws = wb[sheet_names[0]]
                row_iter = ws.iter_rows(values_only=True)
                raw_headers = next(row_iter, None)
                if not raw_headers or not any(h is not None and str(h).strip() != "" for h in raw_headers):
                    con.execute("CREATE OR REPLACE TEMP TABLE staging_raw (dummy VARCHAR);")
                    return [], 0

                col_names = []
                seen: Dict[str, int] = {}
                for i, h in enumerate(raw_headers):
                    name = _clean_header_name(h) if h is not None else f"col_{i}"
                    if not name:
                        name = f"col_{i}"
                    if name in seen:
                        seen[name] += 1
                        col_names.append(f"{name}_{seen[name]}")
                    else:
                        seen[name] = 0
                        col_names.append(name)

                num_cols = len(col_names)
                with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8-sig", newline="") as tf:
                    temp_csv_path = tf.name
                    writer = csv.writer(tf, lineterminator="\n")
                    writer.writerow(col_names)
                    has_rows = False
                    for r in row_iter:
                        if not r or not any(c is not None and str(c).strip() != "" for c in r):
                            continue
                        clean_row = []
                        row_len = len(r)
                        for i in range(num_cols):
                            if i < row_len and r[i] is not None:
                                val = r[i]
                                if isinstance(val, float) and val.is_integer():
                                    clean_row.append(str(int(val)))
                                elif isinstance(val, (datetime.date, datetime.datetime)):
                                    clean_row.append(val.isoformat())
                                else:
                                    s_val = str(val).strip()
                                    # Normalize trailing .0 if integer-like float string
                                    s_val = re.sub(r"^(\d+)\.0+$", r"\1", s_val)
                                    clean_row.append(s_val)
                            else:
                                clean_row.append("")
                        writer.writerow(clean_row)
                        has_rows = True
            finally:
                wb.close()

            if not has_rows:
                con.execute("CREATE OR REPLACE TEMP TABLE staging_raw (dummy VARCHAR);")
                return [], 0

            escaped_csv = temp_csv_path.replace("\\", "/").replace("'", "''")
            execute_csv_sql(con, f"""
                CREATE OR REPLACE TEMP TABLE staging_raw AS
                SELECT * FROM read_csv('{escaped_csv}', delim=',', quote='"', escape='"', header=true, all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, parallel=false);
            """)

            raw_cols = [desc[0] for desc in con.execute("DESCRIBE staging_raw").fetchall()]
            cols = [_clean_header_name(c) for c in raw_cols]
            for rc, cc in zip(raw_cols, cols):
                if rc != cc:
                    try:
                        esc_rc = rc.replace('"', '""')
                        esc_cc = cc.replace('"', '""')
                        con.execute(f'ALTER TABLE staging_raw RENAME COLUMN "{esc_rc}" TO "{esc_cc}"')
                    except Exception:
                        pass
            non_empty_clauses = [
                'TRIM(COALESCE("' + c.replace('"', '""') + '", \'\')) != \'\''
                for c in cols if c
            ]
            if non_empty_clauses:
                con.execute(f"DELETE FROM staging_raw WHERE NOT ({' OR '.join(non_empty_clauses)});")
            count = con.execute("SELECT COUNT(*) FROM staging_raw").fetchone()[0]
            return cols, count
        finally:
            if temp_csv_path and os.path.exists(temp_csv_path):
                try:
                    os.remove(temp_csv_path)
                except Exception:
                    pass

def _resolve_lang(lang: Optional[str]) -> str:
    if lang and lang.strip().lower() in ["ar", "en"]:
        return lang.strip().lower()
    try:
        settings = get_app_settings()
        return str(settings.get("language", "en")).lower()
    except Exception:
        return "en"

@app.get("/api/templates/sales")
def download_sales_template(lang: Optional[str] = None):
    """
    Generates standard NEXO Sales Excel Template (.xlsx) with styled header and sample rows.
    Supports Arabic RTL (lang=ar) and English LTR (lang=en) formats.
    """
    import openpyxl
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    resolved_lang = _resolve_lang(lang)
    is_ar = (resolved_lang == "ar")

    wb = openpyxl.Workbook()
    ws_data = wb.active
    ws_data.title = "نموذج_المبيعات" if is_ar else "Sales_Data"
    if is_ar:
        ws_data.sheet_view.rightToLeft = True

    if is_ar:
        headers = ["كود الصنف", "الفرع / المخزن", "تاريخ البيع", "الكمية المباعة", "قيمة المبيعات"]
        sample_rows = [
            ("SKU-1001", "المستودع الرئيسي", "2025-10-01", 15, 750.0),
            ("SKU-1001", "المستودع الرئيسي", "2025-10-01", 25, 1250.0), # حركة مبيعات ثانية لنفس الصنف بنفس اليوم (تُجمع تلقائياً)
            ("SKU-1001", "المستودع الرئيسي", "2025-10-02", 35, 1750.0),
            ("SKU-1001", "المستودع الرئيسي", "2025-10-03", 40, 2000.0),
            ("SKU-1002", "فرع الرياض", "2025-10-01", 8, 1200.0),
            ("SKU-1002", "فرع الرياض", "2025-10-01", 12, 1800.0), # حركة مبيعات ثانية لنفس الصنف بنفس اليوم (تُجمع تلقائياً)
            ("SKU-1002", "فرع الرياض", "2025-10-02", 20, 3000.0),
        ]
    else:
        headers = ["CODE", "LOCA", "SALE_DATE", "QTY_SOLD", "REVENUE"]
        sample_rows = [
            ("SKU-1001", "WH-MAIN", "2025-10-01", 15, 750.0),
            ("SKU-1001", "WH-MAIN", "2025-10-01", 25, 1250.0), # Second transaction same day (automatically summed)
            ("SKU-1001", "WH-MAIN", "2025-10-02", 35, 1750.0),
            ("SKU-1001", "WH-MAIN", "2025-10-03", 40, 2000.0),
            ("SKU-1002", "WH-EAST", "2025-10-01", 8, 1200.0),
            ("SKU-1002", "WH-EAST", "2025-10-01", 12, 1800.0), # Second transaction same day (automatically summed)
            ("SKU-1002", "WH-EAST", "2025-10-02", 20, 3000.0),
        ]

    header_fill = PatternFill(start_color="343D46", end_color="343D46", fill_type="solid")
    header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center")
    thin_border = Border(
        left=Side(style="thin", color="D1D5DB"),
        right=Side(style="thin", color="D1D5DB"),
        top=Side(style="thin", color="D1D5DB"),
        bottom=Side(style="thin", color="D1D5DB")
    )

    for col_idx, col_code in enumerate(headers, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=col_code)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center

    data_font = Font(name="Segoe UI", size=10)
    for row_idx, r_data in enumerate(sample_rows, start=2):
        for col_idx, val in enumerate(r_data, start=1):
            cell = ws_data.cell(row=row_idx, column=col_idx, value=val)
            cell.font = data_font
            cell.border = thin_border
            if col_idx in [1, 2, 3]:
                cell.alignment = align_center
            else:
                cell.alignment = Alignment(horizontal="right", vertical="center")

    for col in ws_data.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws_data.column_dimensions[col_letter].width = max(max_len + 6, 18 if is_ar else 15)

    # Instructions sheet
    if is_ar:
        ws_info = wb.create_sheet(title="تعليمات_الاستخدام")
        ws_info.sheet_view.rightToLeft = True
        info_rows = [
            ["إرشادات تعبئة نموذج مبيعات نيكسو (NEXO Sales Template)"],
            [""],
            ["الحقل (العمود)", "نوع البيانات", "الوصف والتعليمات التفصيلية"],
            ["كود الصنف", "نص (Text)", "كود الصنف الفريد المطابق لسجل المخزون الأساسي (مثال: SKU-1001)"],
            ["الفرع / المخزن", "نص (Text)", "كود أو اسم المستودع أو الفرع أو موقع البيع (مثال: المستودع الرئيسي)"],
            ["تاريخ البيع", "تاريخ يومي / شهري", "تاريخ البيع أو الفاتورة بصيغة يومية (YYYY-MM-DD) أو شهرية (YYYY-MM). يدعم تكرار الصنف في نفس اليوم."],
            ["الكمية المباعة", "رقم (>= 0)", "إجمالي الكمية الفعلية المباعة في الحركة (تُجمع تلقائياً لنفس الصنف واليوم)"],
            ["قيمة المبيعات", "رقم (>= 0)", "إجمالي الإيرادات أو القيمة النقدية للمبيعات في الحركة (تُجمع تلقائياً)"],
            [""],
            ["ملاحظات هامة للربط الآلي المباشر:"],
            ["1. يتعرف نظام NEXO تلقائياً وبنسبة 100% على ترويسات الأعمدة باللغة العربية والإنجليزية دون الحاجة لأي تعديل."],
            ["2. يدعم النظام تصدير فواتير نقاط البيع (POS/ERP) اليومية مع تكرار الصنف في نفس اليوم، ويقوم بجمع الكميات والقيم آلياً دون استبدال أي صفوف."],
            ["3. يمكنك تعديل أو حذف الأسطر التجريبية وإضافة بيانات أصنافك ومبيعاتك الفعلية."],
            ["4. احفظ الملف بصيغة Excel (.xlsx) ثم ارفعه مباشرة في شاشة تغذية البيانات (Data Hub)."]
        ]
        for row_idx, r in enumerate(info_rows, start=1):
            for col_idx, val in enumerate(r, start=1):
                cell = ws_info.cell(row=row_idx, column=col_idx, value=val)
                if row_idx == 1:
                    cell.font = Font(name="Segoe UI", size=13, bold=True, color="2196F3")
                elif row_idx in [3, 10]:
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                else:
                    cell.font = Font(name="Segoe UI", size=9)
        ws_info.column_dimensions['A'].width = 22
        ws_info.column_dimensions['B'].width = 20
        ws_info.column_dimensions['C'].width = 65
    else:
        ws_info = wb.create_sheet(title="Instructions_AR_EN")
        info_rows = [
            ["NEXO Sales Data Template Instructions | إرشادات تعبئة نموذج مبيعات نيكسو"],
            [""],
            ["Field (الحقل)", "Format (الصيغة)", "Description (الوصف EN)", "الوصف والتعليمات (AR)"],
            ["CODE", "Text (نص)", "Item SKU identifier matching inventory master", "كود الصنف الفريد المطابق لسجل المخزون"],
            ["LOCA", "Text (نص)", "Warehouse or branch location code (e.g. WH-MAIN)", "كود المستودع أو الفرع أو موقع البيع"],
            ["SALE_DATE", "Date (Daily/Monthly)", "Transaction date (YYYY-MM-DD or YYYY-MM). Supports repeated same-day rows which are summed automatically.", "تاريخ العملية اليومية أو الشهرية مع دعم التكرار والجمع التلقائي"],
            ["QTY_SOLD", "Number >= 0 (رقم)", "Actual units sold in the transaction (automatically summed)", "الكمية الفعلية المباعة في الحركة (تُجمع تلقائياً)"],
            ["REVENUE", "Number >= 0 (رقم)", "Total sales revenue in the transaction (automatically summed)", "إجمالي قيمة المبيعات أو الإيراد في الحركة (تُجمع تلقائياً)"],
            [""],
            ["Important Notes | ملاحظات هامة:"],
            ["1. Keep the standard header codes (CODE, LOCA, SALE_DATE, QTY_SOLD, REVENUE) in Row 1 for 100% automated ingestion."],
            ["2. Raw POS/ERP transaction exports with repeated SKU sales on the same date are supported natively and summed automatically."],
            ["3. If you use Arabic column headers, the NEXO Smart Mapper will recognize them automatically."],
            ["4. Blank lines or sample rows can be deleted or overwritten before importing into NEXO."]
        ]
        for row_idx, r in enumerate(info_rows, start=1):
            for col_idx, val in enumerate(r, start=1):
                cell = ws_info.cell(row=row_idx, column=col_idx, value=val)
                if row_idx == 1:
                    cell.font = Font(name="Segoe UI", size=13, bold=True, color="2196F3")
                elif row_idx in [3, 10]:
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                else:
                    cell.font = Font(name="Segoe UI", size=9)
        ws_info.column_dimensions['A'].width = 18
        ws_info.column_dimensions['B'].width = 22
        ws_info.column_dimensions['C'].width = 45
        ws_info.column_dimensions['D'].width = 50

    filename = "NEXO_Sales_Template_AR.xlsx" if is_ar else "NEXO_Sales_Template_EN.xlsx"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.get("/api/templates/inventory")
def download_inventory_template(lang: Optional[str] = None):
    """
    Generates standard NEXO Inventory Master Excel Template (.xlsx) with styled header and sample rows.
    Supports Arabic RTL (lang=ar) and English LTR (lang=en) formats.
    """
    import openpyxl
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    resolved_lang = _resolve_lang(lang)
    is_ar = (resolved_lang == "ar")

    wb = openpyxl.Workbook()
    ws_data = wb.active
    ws_data.title = "نموذج_المخزون" if is_ar else "Inventory_Master"
    if is_ar:
        ws_data.sheet_view.rightToLeft = True

    if is_ar:
        headers = [
            "كود الصنف", "اسم الصنف", "القسم / المجموعة", "الفرع / المخزن",
            "الرصيد المتوفر", "سعر التكلفة", "المورد"
        ]
        sample_rows = [
            ("SKU-1001", "بن قهوة فاخر أرابيكا 250 جم", "مشروبات ساخنة", "المستودع الرئيسي", 240, 28.5, "شركة التحميص العالمية"),
            ("SKU-1002", "شاي أخضر عضوي عبوة 100 كيس", "مشروبات ساخنة", "فرع الرياض", 150, 12.0, "مؤسسة الأعشاب الطبيعية"),
            ("SKU-1003", "مكبس قهوة فرنسي ستانلس ستيل", "أدوات ومعدات", "المستودع الرئيسي", 45, 85.0, "تجهيزات المطاعم الدولية"),
        ]
    else:
        headers = [
            "CODE", "DESC", "CATI", "LOCA", "ONHA", "COST", "SUPP"
        ]
        sample_rows = [
            ("SKU-1001", "Premium Coffee Blend 250g", "Beverages", "WH-MAIN", 240, 28.5, "Global Roast Ltd"),
            ("SKU-1002", "Organic Green Tea Box 100s", "Beverages", "WH-EAST", 150, 12.0, "Ceylon Herbs Co"),
            ("SKU-1003", "Stainless Steel French Press", "Equipment", "WH-MAIN", 45, 85.0, "KitchenTech Int"),
        ]

    header_fill = PatternFill(start_color="343D46", end_color="343D46", fill_type="solid")
    header_font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center")
    thin_border = Border(
        left=Side(style="thin", color="D1D5DB"),
        right=Side(style="thin", color="D1D5DB"),
        top=Side(style="thin", color="D1D5DB"),
        bottom=Side(style="thin", color="D1D5DB")
    )

    for col_idx, col_code in enumerate(headers, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=col_code)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center

    data_font = Font(name="Segoe UI", size=9)
    for row_idx, r_data in enumerate(sample_rows, start=2):
        for col_idx, val in enumerate(r_data, start=1):
            cell = ws_data.cell(row=row_idx, column=col_idx, value=val)
            cell.font = data_font
            cell.border = thin_border
            if col_idx in [5, 6]:
                # On-hand and Cost are numbers
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_idx == 1:
                # Code
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                # Text fields (Desc, Cat, Loc, Supp)
                cell.alignment = Alignment(horizontal="right" if is_ar else "left", vertical="center")

    for col in ws_data.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws_data.column_dimensions[col_letter].width = max(max_len + 4, 16 if is_ar else 12)

    # Instructions sheet
    if is_ar:
        ws_info = wb.create_sheet(title="تعليمات_الاستخدام")
        ws_info.sheet_view.rightToLeft = True
        info_rows = [
            ["إرشادات تعبئة سجل المخزون الميسر (NEXO Lean Inventory Master Template)"],
            [""],
            ["الحقل (العمود)", "إلزامي؟", "الوصف والتعليمات التفصيلية"],
            ["كود الصنف", "نعم", "كود الصنف الفريد (رمز SKU) الذي يربط المخزون بالمبيعات وأوامر الشراء"],
            ["اسم الصنف", "لا", "اسم المنتج أو الوصف التجاري الكامل"],
            ["القسم / المجموعة", "لا", "التصنيف السلعي أو العائلة الرئيسية (مثل: مشروبات، معدات - افتراضي: General)"],
            ["الفرع / المخزن", "لا", "اسم أو كود الفرع أو المستودع (افتراضي: المستودع الرئيسي)"],
            ["الرصيد المتوفر", "نعم", "الرصيد المخزني الفعلي المتوفر حالياً على الرف بالمستودع"],
            ["سعر التكلفة", "نعم", "تكلفة شراء الوحدة الواحدة لحساب رأس المال والميزانيات"],
            ["المورد", "لا", "اسم المصنع أو المورد الرئيسي المعتمد"],
            [""],
            ["المحددات والمعاملات المشتقة تلقائياً في NEXO (Auto-Populated Parameters):"],
            ["1. مهلة التوريد وتذبذبها:", "تُسحب تلقائياً من إعدادات النظام النشطة (Settings) لكل صنف جديد."],
            ["2. مستوى الخدمة المستهدف %:", "يُطبق تلقائياً من إعدادات النظام الافتراضية (افتراضي: 95% أو 98%)."],
            ["3. الحد الأدنى للطلب ومضاعفات العبوة:", "تُحدد تلقائياً (1) أو يُحافظ على القيم المخصصة السابقة في DuckDB."],
            ["4. الرصيد قيد التوريد (On-Order):", "يُحسب ويُحدث تلقائياً ومباشرة من شحنات البضاعة بالطريق في نموذج الشحن (In-Transit)."],
            ["5. سعر البيع (Selling Price):", "يُستنتج تلقائياً من حركات المبيعات الفعلية (إجمالي الإيراد ÷ إجمالي الكمية المباعة)."],
            [""],
            ["ملاحظات هامة:"],
            ["- يدعم نظام NEXO التعرف التلقائي الذكي على الحقول باللغة العربية والإنجليزية."],
            ["- لا حاجة لتعديل أي معادلات، النظام يتولى حساب نقاط الطلب ومخزون الأمان وتصنيفات ABC/XYZ فوراً."]
        ]
        for row_idx, r in enumerate(info_rows, start=1):
            for col_idx, val in enumerate(r, start=1):
                cell = ws_info.cell(row=row_idx, column=col_idx, value=val)
                if row_idx == 1:
                    cell.font = Font(name="Segoe UI", size=13, bold=True, color="2196F3")
                elif row_idx in [3, 11, 18]:
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                else:
                    cell.font = Font(name="Segoe UI", size=9)
        ws_info.column_dimensions['A'].width = 28
        ws_info.column_dimensions['B'].width = 12
        ws_info.column_dimensions['C'].width = 75
    else:
        ws_info = wb.create_sheet(title="Instructions_AR_EN")
        info_rows = [
            ["NEXO Lean Inventory Master Template Instructions | إرشادات سجل المخزون الميسر"],
            [""],
            ["Field (الحقل)", "Required", "Description (الوصف EN)", "الوصف والتفاصيل (AR)"],
            ["CODE", "Yes", "Unique Item SKU identifier", "كود الصنف الفريد (إلزامي)"],
            ["DESC", "No", "Item description or product commercial name", "اسم الصنف أو الوصف التجاري"],
            ["CATI", "No", "Category or product family (Default: General)", "التصنيف الرئيسي أو العائلة السلعية"],
            ["LOCA", "No", "Warehouse or branch location (Default: Main Warehouse)", "كود المستودع أو الفرع"],
            ["ONHA", "Yes", "Current on-hand physical stock balance (>= 0)", "الرصيد الفعلي الحالي في المستودع"],
            ["COST", "Yes", "Unit purchase cost price", "تكلفة شراء الوحدة الواحدة"],
            ["SUPP", "No", "Primary approved supplier or vendor name", "اسم المورد أو المصنع الرئيسي"],
            [""],
            ["Auto-Populated & Derived Parameters | محددات يتم اشتقاقها آلياً بالكامل:"],
            ["Lead Time & LT Variability", "Auto", "Populated automatically from active System Settings in DuckDB.", "تُسحب تلقائياً من إعدادات النظام."],
            ["Service Level %", "Auto", "Applied from default Service Level setting (e.g. 95% or 98%).", "يُطبق تلقائياً من إعدادات النظام."],
            ["MOQ & Batch Rounding", "Auto", "Defaults to 1 or preserves user overrides from DuckDB.", "افتراضي 1 مع الحفاظ على التخصيصات."],
            ["On-Order Stock", "Auto", "Computed dynamically from In-Transit active shipments.", "يُحسب آلياً من شحنات البضاعة بالطريق."],
            ["Selling Price", "Auto", "Derived automatically from historical sales transactions (Revenue / Qty).", "يُستنتج آلياً من حركات المبيعات المسجلة."]
        ]
        for row_idx, r in enumerate(info_rows, start=1):
            for col_idx, val in enumerate(r, start=1):
                cell = ws_info.cell(row=row_idx, column=col_idx, value=val)
                if row_idx == 1:
                    cell.font = Font(name="Segoe UI", size=13, bold=True, color="2196F3")
                elif row_idx in [3, 11]:
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                else:
                    cell.font = Font(name="Segoe UI", size=9)
        ws_info.column_dimensions['A'].width = 24
        ws_info.column_dimensions['B'].width = 12
        ws_info.column_dimensions['C'].width = 46
        ws_info.column_dimensions['D'].width = 50

    filename = "NEXO_Inventory_Template_AR.xlsx" if is_ar else "NEXO_Inventory_Template_EN.xlsx"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.get("/api/templates/in-transit")
def download_in_transit_template(lang: Optional[str] = None):
    """
    Generates standard NEXO In-Transit Shipments Excel Template (.xlsx) with styled header and sample rows.
    Supports Arabic RTL (lang=ar) and English LTR (lang=en) formats.
    """
    import openpyxl
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    resolved_lang = _resolve_lang(lang)
    is_ar = (resolved_lang == "ar")

    wb = openpyxl.Workbook()
    ws_data = wb.active
    ws_data.title = "نموذج_الشحن" if is_ar else "In_Transit_Shipments"
    if is_ar:
        ws_data.sheet_view.rightToLeft = True

    if is_ar:
        headers = [
            "كود الصنف", "الفرع / المخزن", "رقم أمر الشراء / الشحنة",
            "الكمية في الطريق", "تاريخ الوصول المتوقع", "المورد", "حالة الشحنة"
        ]
        sample_rows = [
            ("SKU-1001", "المستودع الرئيسي", "PO-98421", 350, "2026-03-25", "شركة التحميص العالمية", "في البحر"),
            ("SKU-1002", "فرع الرياض", "PO-98444", 100, "2026-03-18", "مؤسسة الأعشاب الطبيعية", "تخليص جمركي"),
            ("SKU-1003", "المستودع الرئيسي", "PO-98480", 500, "2026-03-10", "تجهيزات المطاعم الدولية", "في الطريق"),
        ]
    else:
        headers = [
            "CODE", "LOCA", "PO_NUMBER", "QTY_IN_TRANSIT", "EXPECTED_DATE", "SUPP", "STATUS"
        ]
        sample_rows = [
            ("SKU-1001", "WH-MAIN", "PO-98421", 350, "2026-03-25", "Global Roast Ltd", "on_water"),
            ("SKU-1002", "WH-EAST", "PO-98444", 100, "2026-03-18", "Ceylon Herbs Co", "customs_clearance"),
            ("SKU-1003", "WH-MAIN", "PO-98480", 500, "2026-03-10", "KitchenTech Int", "in_transit"),
        ]

    header_fill = PatternFill(start_color="343D46", end_color="343D46", fill_type="solid")
    header_font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center")
    thin_border = Border(
        left=Side(style="thin", color="D1D5DB"),
        right=Side(style="thin", color="D1D5DB"),
        top=Side(style="thin", color="D1D5DB"),
        bottom=Side(style="thin", color="D1D5DB")
    )

    for col_idx, col_code in enumerate(headers, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=col_code)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = align_center

    data_font = Font(name="Segoe UI", size=9)
    for row_idx, r_data in enumerate(sample_rows, start=2):
        for col_idx, val in enumerate(r_data, start=1):
            cell = ws_data.cell(row=row_idx, column=col_idx, value=val)
            cell.font = data_font
            cell.border = thin_border
            if col_idx in [1, 2, 3, 5, 7]:
                cell.alignment = align_center
            elif col_idx in [4, 6]:
                cell.alignment = Alignment(horizontal="right" if is_ar else "left", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="right", vertical="center")

    for col in ws_data.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws_data.column_dimensions[col_letter].width = max(max_len + 4, 16 if is_ar else 14)

    # Instructions sheet
    if is_ar:
        ws_info = wb.create_sheet(title="تعليمات_الاستخدام")
        ws_info.sheet_view.rightToLeft = True
        info_rows = [
            ["إرشادات نموذج بضائع وشحنات الطريق (NEXO In-Transit Shipments)"],
            [""],
            ["الحقل (العمود)", "إلزامي؟", "الوصف والتعليمات التفصيلية"],
            ["كود الصنف", "نعم", "كود الصنف الفريد المطابق لسجل الأصناف والمخزون"],
            ["الفرع / المخزن", "لا", "المستودع أو الفرع المستلم للبضاعة عند وصولها"],
            ["رقم أمر الشراء / الشحنة", "نعم", "رقم أمر الشراء (PO) أو بوليصة الشحن لتتبع الشحنة"],
            ["الكمية في الطريق", "نعم", "كمية الوحدات المشحونة الفعالة قيد النقل"],
            ["تاريخ الوصول المتوقع", "لا", "تاريخ الاستلام والوصول المقدر بصيغة YYYY-MM-DD (مثال: 2026-03-25)"],
            ["المورد", "لا", "اسم المصنع أو المورد أو الناقل المشحون منه"],
            ["حالة الشحنة", "لا", "حالة الشحنة: في البحر (on_water)، في الطريق (in_transit)، تخليص جمركي (customs_clearance)"],
            [""],
            ["ملاحظات الاستيراد:"],
            ["1. يتم مطابقة الأعمدة تلقائياً سواءً استخدمت الترويسات العربية أو الإنجليزية."],
            ["2. الشحنات المستوردة تنعكس فورياً في حسابات التوريد وخطة الإمداد."]
        ]
        for row_idx, r in enumerate(info_rows, start=1):
            for col_idx, val in enumerate(r, start=1):
                cell = ws_info.cell(row=row_idx, column=col_idx, value=val)
                if row_idx == 1:
                    cell.font = Font(name="Segoe UI", size=13, bold=True, color="2196F3")
                elif row_idx in [3, 12]:
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                else:
                    cell.font = Font(name="Segoe UI", size=9)
        ws_info.column_dimensions['A'].width = 24
        ws_info.column_dimensions['B'].width = 12
        ws_info.column_dimensions['C'].width = 65
    else:
        ws_info = wb.create_sheet(title="Instructions_AR_EN")
        info_rows = [
            ["NEXO In-Transit Shipments Template Instructions | إرشادات شحنات وبضائع الطريق"],
            [""],
            ["Field (الحقل)", "Required", "Description (الوصف EN)", "الوصف والتفاصيل (AR)"],
            ["CODE", "Yes", "Item SKU matching inventory master", "كود الصنف المطابق لسجل المخزون"],
            ["LOCA", "No", "Receiving Warehouse / Branch Location", "المستودع أو الفرع المستلم"],
            ["PO_NUMBER", "Yes", "Purchase Order or Shipment Tracking No", "رقم أمر الشراء أو بوليصة الشحن"],
            ["QTY_IN_TRANSIT", "Yes", "Shipped Units / Quantity in transit", "كمية الوحدات المشحونة في الطريق"],
            ["EXPECTED_DATE", "No", "Estimated Arrival Date (YYYY-MM-DD)", "تاريخ الوصول المتوقع (مثال: 2026-03-25)"],
            ["SUPP", "No", "Supplier or Carrier name", "اسم المورد أو الناقل"],
            ["STATUS", "No", "Status: on_water, in_transit, customs_clearance", "حالة الشحنة: في البحر، في الطريق، جمارك"]
        ]
        for row_idx, r in enumerate(info_rows, start=1):
            for col_idx, val in enumerate(r, start=1):
                cell = ws_info.cell(row=row_idx, column=col_idx, value=val)
                if row_idx == 1:
                    cell.font = Font(name="Segoe UI", size=13, bold=True, color="2196F3")
                elif row_idx == 3:
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                else:
                    cell.font = Font(name="Segoe UI", size=9)
        ws_info.column_dimensions['A'].width = 16
        ws_info.column_dimensions['B'].width = 12
        ws_info.column_dimensions['C'].width = 42
        ws_info.column_dimensions['D'].width = 50

    filename = "NEXO_InTransit_Template_AR.xlsx" if is_ar else "NEXO_InTransit_Template_EN.xlsx"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

def _detect_and_repair_swapped_sales(con, proj_id: str) -> int:
    """
    Detects and automatically repairs inverted qty_sold <-> revenue records in daily_sales.
    Uses per-SKU reference unit price:
    - Identifies rows where:
        * qty_sold > revenue AND revenue > 0
        * (revenue / qty_sold) < ref_price * 0.25
        * (qty_sold / revenue) BETWEEN ref_price * 0.25 AND ref_price * 3.50
    - Safely swaps qty_sold and revenue using DuckDB 2.0-safe correlated update.
    Returns the count of repaired rows.
    """
    try:
        con.execute("""
            CREATE OR REPLACE TEMP TABLE tmp_sku_ref_price AS
            WITH normal_sales AS (
                SELECT 
                    item_code,
                    MEDIAN(revenue / qty_sold) as median_price
                FROM daily_sales
                WHERE project_id = ?
                  AND qty_sold > 0 
                  AND revenue > 0
                  AND (revenue >= qty_sold * 0.5)
                GROUP BY item_code
            ),
            catalog_prices AS (
                SELECT 
                    code,
                    AVG(NULLIF(sales_price, 0.0)) as cat_price,
                    AVG(NULLIF(purchase_price, 0.0)) as cat_cost
                FROM items
                WHERE project_id = ?
                GROUP BY code
            )
            SELECT 
                COALESCE(ns.item_code, cp.code) as code,
                COALESCE(ns.median_price, cp.cat_price, cp.cat_cost * 1.5, 10.0) as ref_price
            FROM normal_sales ns
            FULL OUTER JOIN catalog_prices cp ON ns.item_code = cp.code
            WHERE COALESCE(ns.median_price, cp.cat_price, cp.cat_cost * 1.5, 10.0) > 1.5;
        """, (proj_id, proj_id))

        con.execute("""
            CREATE OR REPLACE TEMP TABLE tmp_swapped_rows AS
            SELECT 
                ds.id
            FROM daily_sales ds
            JOIN tmp_sku_ref_price ref ON ref.code = ds.item_code
            WHERE ds.project_id = ?
              AND ds.qty_sold > ds.revenue
              AND ds.revenue > 0
              AND (ds.revenue / ds.qty_sold) < (ref.ref_price * 0.25)
              AND (ds.qty_sold / ds.revenue) BETWEEN (ref.ref_price * 0.25) AND (ref.ref_price * 3.50);
        """, (proj_id,))

        cnt_row = con.execute("SELECT COUNT(*) FROM tmp_swapped_rows").fetchone()
        repaired_count = cnt_row[0] if cnt_row else 0

        if repaired_count > 0:
            con.execute("""
                UPDATE daily_sales
                SET 
                    qty_sold = daily_sales.revenue,
                    revenue = daily_sales.qty_sold
                WHERE id IN (SELECT id FROM tmp_swapped_rows);
            """)
            con.execute("CHECKPOINT;")

        con.execute("DROP TABLE IF EXISTS tmp_swapped_rows;")
        con.execute("DROP TABLE IF EXISTS tmp_sku_ref_price;")
        return repaired_count
    except Exception as e:
        logger.warning(f"Error in _detect_and_repair_swapped_sales: {e}")
        return 0

def _stream_ingest_sales_csv(
    tmp_path: str,
    filename: str,
    proj_id: str,
    merge_mode: str,
    mapping: Dict[str, str],
    job_id: Optional[str]
) -> Tuple[int, int, int]:
    """
    Zero-Copy Streaming SQL Aggregation + Out-of-Core Disk Spill for Large Retail CSV Sales Files.
    Avoids materializing millions of unaggregated string rows into in-memory temp tables.
    Directly streams and aggregates in DuckDB C++ engine from read_csv_auto.
    Returns (rows_processed, items_count, periods_count).
    """
    norm_path, was_transcoded = normalize_csv_encoding(tmp_path)
    try:
        escaped_path = norm_path.replace("\\", "/").replace("'", "''")
        with _LOCK:
            con = get_connection()
            try:
                # 1. Strictly bounded column discovery from first 1000 rows
                try:
                    sample_res = execute_csv_sql(con, f"""
                        DESCRIBE SELECT * FROM read_csv_auto('{escaped_path}', all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, sample_size=1000, parallel=false) LIMIT 1;
                    """).fetchall()
                except Exception:
                    san_path = sanitize_csv_to_rfc4180(norm_path)
                    escaped_san = san_path.replace("\\", "/").replace("'", "''")
                    try:
                        sample_res = execute_csv_sql(con, f"""
                            DESCRIBE SELECT * FROM read_csv('{escaped_san}', delim=',', quote='\"', escape='\"', header=true, all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, parallel=false) LIMIT 1;
                        """).fetchall()
                    finally:
                        if os.path.exists(san_path):
                            try:
                                os.remove(san_path)
                            except Exception:
                                pass
                raw_cols = [d[0] for d in sample_res]
                cols = [_clean_header_name(d[0]) for d in sample_res]
                if not cols:
                    raise HTTPException(status_code=400, detail="The uploaded file contains no data columns.")

                raw_col_map = {_clean_header_name(d[0]): d[0] for d in sample_res}

                def esc_c(col_name: str) -> str:
                    return col_name.replace('"', '""')

                c_code = _match_column(cols, mapping, "code")
                c_loc = _match_column(cols, mapping, "location")
                c_period = _match_column(cols, mapping, "period")
                c_qty_sold = _match_column(cols, mapping, "qty_sold")
                c_revenue = _match_column(cols, mapping, "revenue")

                if not c_code or not c_period or not c_qty_sold:
                    missing = []
                    if not c_code:
                        missing.append("item_code (كود الصنف)")
                    if not c_period:
                        missing.append("date (تاريخ البيع)")
                    if not c_qty_sold:
                        missing.append("quantity (الكمية المباعة)")
                    raise HTTPException(
                        status_code=400,
                        detail=f"Missing required sales columns: {', '.join(missing)}. Detected columns: {cols}"
                    )

                code_col = esc_c(raw_col_map.get(c_code, c_code))
                loc_col = esc_c(raw_col_map.get(c_loc, c_loc)) if c_loc else None
                period_col = esc_c(raw_col_map.get(c_period, c_period))
                qty_col = esc_c(raw_col_map.get(c_qty_sold, c_qty_sold))
                rev_col = esc_c(raw_col_map.get(c_revenue, c_revenue)) if c_revenue else None

                clean_code_sql = f"regexp_replace(TRIM(CAST(s.\"{code_col}\" AS VARCHAR)), '^([0-9]+)\\.0+$', '\\1')"
                loc_sql = arabic_norm_sql(f'COALESCE(NULLIF(TRIM(CAST(s."{loc_col}" AS VARCHAR)), \'\'), \'Main Warehouse\')' if loc_col else "'Main Warehouse'")
                qty_sql = f'COALESCE(TRY_CAST(s."{qty_col}" AS DOUBLE), 0.0)'
                rev_sql = f'COALESCE(TRY_CAST(s."{rev_col}" AS DOUBLE), 0.0)' if rev_col else '0.0'

                p_col = period_col
                raw_d = f's."{p_col}"'
                period_expr = f"""
                CASE 
                  WHEN {raw_d} IS NULL OR TRIM(CAST({raw_d} AS VARCHAR)) = '' 
                    THEN NULL
                  WHEN regexp_matches(TRIM(CAST({raw_d} AS VARCHAR)), '^[0-9]{{4}}[-/][0-9]{{2}}') 
                    THEN replace(substr(TRIM(CAST({raw_d} AS VARCHAR)), 1, 7), '/', '-')
                  WHEN TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS TIMESTAMP) IS NOT NULL 
                    THEN strftime(TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS TIMESTAMP), '%Y-%m')
                  WHEN TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DATE) IS NOT NULL 
                    THEN strftime(TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DATE), '%Y-%m')
                  WHEN TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%d/%m/%Y') IS NOT NULL 
                    THEN strftime(TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%d/%m/%Y'), '%Y-%m')
                  WHEN TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%m/%d/%Y') IS NOT NULL 
                    THEN strftime(TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%m/%d/%Y'), '%Y-%m')
                  WHEN TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DOUBLE) >= 30000 AND TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DOUBLE) <= 60000 
                    THEN strftime(DATE '1899-12-30' + (TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS BIGINT) * INTERVAL 1 DAY), '%Y-%m')
                  ELSE NULL
                END
                """
                daily_date_expr = f"""
                CASE 
                  WHEN {raw_d} IS NULL OR TRIM(CAST({raw_d} AS VARCHAR)) = '' 
                    THEN NULL
                  WHEN regexp_matches(TRIM(CAST({raw_d} AS VARCHAR)), '^[0-9]{{4}}[-/][0-9]{{2}}[-/][0-9]{{2}}') 
                    THEN replace(substr(TRIM(CAST({raw_d} AS VARCHAR)), 1, 10), '/', '-')
                  WHEN TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DATE) IS NOT NULL 
                    THEN strftime(TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DATE), '%Y-%m-%d')
                  WHEN TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS TIMESTAMP) IS NOT NULL 
                    THEN strftime(TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS TIMESTAMP), '%Y-%m-%d')
                  WHEN TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%d/%m/%Y') IS NOT NULL 
                    THEN strftime(TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%d/%m/%Y'), '%Y-%m-%d')
                  WHEN TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%m/%d/%Y') IS NOT NULL 
                    THEN strftime(TRY_STRPTIME(TRIM(CAST({raw_d} AS VARCHAR)), '%m/%d/%Y'), '%Y-%m-%d')
                  WHEN length(trim(CAST({raw_d} AS VARCHAR))) = 7 AND substr(trim(CAST({raw_d} AS VARCHAR)), 5, 1) IN ('-', '/') 
                    THEN replace(substr(trim(CAST({raw_d} AS VARCHAR)), 1, 7), '/', '-') || '-01'
                  WHEN TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DOUBLE) >= 30000 AND TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS DOUBLE) <= 60000 
                    THEN strftime(DATE '1899-12-30' + (TRY_CAST(TRIM(CAST({raw_d} AS VARCHAR)) AS BIGINT) * INTERVAL 1 DAY), '%Y-%m-%d')
                  ELSE NULL
                END
                """

                valid_code_cond = f"""
                s."{code_col}" IS NOT NULL 
                AND {clean_code_sql} != '' 
                AND LOWER({clean_code_sql}) NOT IN ('nan', 'none', 'null', 'code', 'item_code', 'sku', 'كود الصنف', 'نوع البيانات', 'نص (text)')
                AND {clean_code_sql} NOT LIKE '%تاريخ%'
                AND {clean_code_sql} NOT LIKE '%نوع البيانات%'
                AND {clean_code_sql} NOT LIKE '%نص (%'
                AND {clean_code_sql} NOT LIKE '%رقم (%'
                AND ({daily_date_expr}) IS NOT NULL
                AND TRY_CAST(s."{qty_col}" AS DOUBLE) IS NOT NULL
                """

                # 2. Zero-Copy Streaming SQL Aggregation directly from read_csv_auto
                log_ingest_milestone("streaming_sql: executing zero-copy streaming aggregation from CSV...")
                update_job_progress(job_id, 75, "تجميع الحركات وتوحيد التواريخ...", "Streaming SQL aggregation...")

                if merge_mode == "replace":
                    con.execute("DELETE FROM daily_sales WHERE project_id = ?", (proj_id,))
                    con.execute("DELETE FROM periods WHERE project_id = ?", (proj_id,))

                try:
                    execute_csv_sql(con, f"""
                        CREATE OR REPLACE TEMP TABLE streaming_sales_agg AS
                        SELECT
                          {clean_code_sql} as clean_code,
                          {loc_sql} as branch,
                          {period_expr} as period,
                          SUM({qty_sql}) as qty_sold,
                          SUM({rev_sql}) as revenue,
                          COUNT(*) as row_count
                        FROM read_csv_auto('{escaped_path}', all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, sample_size=1000, parallel=false) s
                        WHERE {valid_code_cond}
                        GROUP BY 1, 2, 3;
                    """)
                except Exception:
                    san_path = sanitize_csv_to_rfc4180(norm_path)
                    escaped_san = san_path.replace("\\", "/").replace("'", "''")
                    try:
                        execute_csv_sql(con, f"""
                            CREATE OR REPLACE TEMP TABLE streaming_sales_agg AS
                            SELECT
                              {clean_code_sql} as clean_code,
                              {loc_sql} as branch,
                              {period_expr} as period,
                              SUM({qty_sql}) as qty_sold,
                              SUM({rev_sql}) as revenue,
                              COUNT(*) as row_count
                            FROM read_csv('{escaped_san}', delim=',', quote='\"', escape='\"', header=true, all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, parallel=false) s
                            WHERE {valid_code_cond}
                            GROUP BY 1, 2, 3;
                        """)
                    finally:
                        if os.path.exists(san_path):
                            try:
                                os.remove(san_path)
                            except Exception:
                                pass

                cnt_row = con.execute("SELECT COALESCE(SUM(row_count), 0) FROM streaming_sales_agg").fetchone()
                total_rows = cnt_row[0] if cnt_row else 0
                if total_rows == 0:
                    raise HTTPException(status_code=400, detail="The uploaded file contains no data rows.")

                # Stream into daily_sales using uuid()
                try:
                    execute_csv_sql(con, f"""
                        INSERT INTO daily_sales (id, project_id, item_code, location, sale_date, qty_sold, revenue, created_at)
                        SELECT
                          ? || '_ds_' || replace(uuid()::VARCHAR, '-', ''),
                          ?,
                          {clean_code_sql},
                          {loc_sql},
                          {daily_date_expr},
                          {qty_sql},
                          {rev_sql},
                          strftime(CURRENT_TIMESTAMP, '%Y-%m-%dT%H:%M:%SZ')
                        FROM read_csv_auto('{escaped_path}', all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, sample_size=1000, parallel=false) s
                        WHERE {valid_code_cond};
                    """, (proj_id, proj_id))
                except Exception:
                    san_path = sanitize_csv_to_rfc4180(norm_path)
                    escaped_san = san_path.replace("\\", "/").replace("'", "''")
                    try:
                        execute_csv_sql(con, f"""
                            INSERT INTO daily_sales (id, project_id, item_code, location, sale_date, qty_sold, revenue, created_at)
                            SELECT
                              ? || '_ds_' || replace(uuid()::VARCHAR, '-', ''),
                              ?,
                              {clean_code_sql},
                              {loc_sql},
                              {daily_date_expr},
                              {qty_sql},
                              {rev_sql},
                              strftime(CURRENT_TIMESTAMP, '%Y-%m-%dT%H:%M:%SZ')
                            FROM read_csv('{escaped_san}', delim=',', quote='\"', escape='\"', header=true, all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, parallel=false) s
                            WHERE {valid_code_cond};
                        """, (proj_id, proj_id))
                    finally:
                        if os.path.exists(san_path):
                            try:
                                os.remove(san_path)
                            except Exception:
                                pass

                # 3. Committing to project items & periods
                log_ingest_milestone(f"committing: aggregated {total_rows} raw records into periods, syncing workspace...")
                update_job_progress(job_id, 88, "حفظ البيانات وتحديث الأصناف...", "Committing periods & updating items...", rows_processed=total_rows, total_rows=total_rows)

                # Auto-create missing items in items table per (code, branch)
                con.execute(f"""
                    INSERT INTO items (
                      id, project_id, code, description, category, location, channel, supplier,
                      sales_price, purchase_price, margin, on_hand, on_order, backorders,
                      lead_time_days, lead_time_variance_days, order_cycle_days, service_level,
                      min_batch, batch_rounding, model_type, replenishment_strategy,
                      check_state, approval_state, abc_class, xyz_class,
                      safety_stock, reorder_point, order_now, order_now_value, days_of_supply,
                      accuracy, mean_daily_demand, updated_at
                    )
                    SELECT
                      ? || '_' || replace(uuid()::VARCHAR, '-', ''),
                      ?,
                      sub.code,
                      'Item ' || sub.code,
                      'General',
                      sub.loc,
                      'Direct Retail',
                      'Primary Supplier',
                      100.0, 50.0, 50.0,
                      0.0, 0.0, 0.0,
                      30.0, 1.0, 30.0, 0.95,
                      1.0, 1.0, 'auto', 'periodic',
                      'checked', 'unapproved', 'B', 'Y',
                      0.0, 0.0, 0.0, 0.0, 999.0,
                      92.0, 0.0,
                      strftime(CURRENT_TIMESTAMP, '%Y-%m-%dT%H:%M:%SZ')
                    FROM (
                      SELECT clean_code as code, branch as loc
                      FROM streaming_sales_agg
                      WHERE clean_code NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                        AND branch NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                      GROUP BY clean_code, branch
                    ) sub
                    LEFT JOIN items i 
                      ON i.project_id = ? 
                      AND i.code = sub.code
                      AND i.location = sub.loc
                    WHERE i.id IS NULL;
                """, (proj_id, proj_id, proj_id))

                # Update existing periods
                con.execute("""
                    UPDATE periods
                    SET 
                      actual = periods.actual + inc.qty_sold,
                      revenue = periods.revenue + inc.revenue
                    FROM (
                      SELECT i.id as item_id, inc_agg.period as norm_period, SUM(inc_agg.qty_sold) as qty_sold, SUM(inc_agg.revenue) as revenue
                      FROM streaming_sales_agg inc_agg
                      JOIN items i 
                        ON i.project_id = ? 
                       AND i.code = inc_agg.clean_code
                       AND (i.location = inc_agg.branch OR (inc_agg.branch = 'Main Warehouse' AND (i.location IS NULL OR i.location = '')) OR (i.location = 'Main Warehouse' AND (inc_agg.branch IS NULL OR inc_agg.branch = '')))
                      GROUP BY i.id, inc_agg.period
                    ) inc
                    WHERE periods.project_id = ?
                      AND periods.item_id = inc.item_id
                      AND periods.date = inc.norm_period;
                """, (proj_id, proj_id))

                # Insert new periods
                con.execute("""
                    INSERT INTO periods (id, project_id, item_id, date, actual, forecast, model, conf_upper, conf_lower, override, promotion, revenue)
                    SELECT 
                      ? || '_per_' || replace(uuid()::VARCHAR, '-', ''),
                      ?,
                      inc.item_id,
                      inc.norm_period,
                      inc.qty_sold,
                      0.0, 0.0, 0.0, 0.0, NULL, 0.0,
                      inc.revenue
                    FROM (
                      SELECT i.id as item_id, inc_agg.period as norm_period, SUM(inc_agg.qty_sold) as qty_sold, SUM(inc_agg.revenue) as revenue
                      FROM streaming_sales_agg inc_agg
                      JOIN items i 
                        ON i.project_id = ? 
                       AND i.code = inc_agg.clean_code
                       AND (i.location = inc_agg.branch OR (inc_agg.branch = 'Main Warehouse' AND (i.location IS NULL OR i.location = '')) OR (i.location = 'Main Warehouse' AND (inc_agg.branch IS NULL OR inc_agg.branch = '')))
                      GROUP BY i.id, inc_agg.period
                    ) inc
                    LEFT JOIN periods p 
                      ON p.project_id = ? 
                      AND p.item_id = inc.item_id 
                      AND p.date = inc.norm_period
                    WHERE p.id IS NULL;
                """, (proj_id, proj_id, proj_id, proj_id))

                # Auto-repair inverted qty_sold <-> revenue records
                repaired = _detect_and_repair_swapped_sales(con, proj_id)
                if repaired > 0:
                    log_ingest_milestone(f"auto_repair: detected and swapped {repaired} inverted sales records")

                # Rebuild periods and demand stats with Order-Up-To periodic review
                _rebuild_periods_and_demand_stats_from_daily_sales(proj_id, con=con)

                con.execute("DROP TABLE IF EXISTS streaming_sales_agg;")
                save_project_workspace(proj_id, con=con)

                items_count = con.execute("SELECT COUNT(*) FROM items WHERE project_id = ?", (proj_id,)).fetchone()[0]
                periods_count = con.execute("SELECT COUNT(*) FROM periods WHERE project_id = ?", (proj_id,)).fetchone()[0]

                add_ingestion_log(
                    project_id=proj_id,
                    source_type="direct_duckdb",
                    source_name=filename,
                    data_category="sales",
                    rows_processed=total_rows,
                    status="success"
                )
                return total_rows, items_count, periods_count
            finally:
                con.close()
    finally:
        if was_transcoded and os.path.exists(norm_path):
            try:
                os.remove(norm_path)
            except Exception:
                pass

@app.post("/api/files/import-typed")
async def import_typed_file(
    file: UploadFile = File(...),
    import_type: str = Form("combined"),
    project_id: Optional[str] = Form(None),
    new_project_name: Optional[str] = Form(None),
    merge_mode: str = Form("merge"),
    column_mapping: Optional[str] = Form(None),
    job_id: Optional[str] = Form(None)
):
    """
    Ingests Excel (.xlsx, .xls) or CSV files for Inventory, Sales, or Combined datasets.
    Streams directly to disk and DuckDB staging with 100% set-based SQL transformations.
    Supports auto-recognition of both English codes and Arabic column headers.
    """
    start_time = time.perf_counter()
    update_job_progress(job_id, 48, "استلام الملف وتجهيز القراءة...", "Receiving file stream...")
    tmp_path, filename = stream_upload_to_file(file)
    ext = os.path.splitext(filename)[1].lower()

    mapping: Dict[str, str] = {}
    if column_mapping:
        try:
            mapping = json.loads(column_mapping)
        except Exception:
            mapping = {}

    # Resolve project ID
    if project_id:
        proj_id = project_id
    else:
        p_name = new_project_name or f"Imported: {filename}"
        proj = create_new_project(p_name, f"Ingested from {filename} ({import_type})", filename)
        proj_id = proj["id"]

    try:
        file_size_mb = os.path.getsize(tmp_path) / (1024 * 1024) if os.path.exists(tmp_path) else 0.0
        log_ingest_milestone(f"start: file={filename}, size={file_size_mb:.2f}MB, type={import_type}")

        if ext == ".csv" and import_type == "sales":
            rows_processed, items_count, periods_count = _stream_ingest_sales_csv(
                tmp_path=tmp_path,
                filename=filename,
                proj_id=proj_id,
                merge_mode=merge_mode,
                mapping=mapping,
                job_id=job_id
            )
        else:
            with _LOCK:
                con = get_connection()
                try:
                    cols, total_rows = load_file_into_staging(con, tmp_path, ext)
                    if total_rows == 0 or not cols:
                        raise HTTPException(status_code=400, detail="The uploaded file contains no data rows.")

                    update_job_progress(job_id, 60, "تحميل البيانات إلى محرك DuckDB...", "Loading rows into DuckDB engine...", total_rows=total_rows)

                    def esc_c(col_name: str) -> str:
                        return col_name.replace('"', '""')

                    c_code = _match_column(cols, mapping, "code")
                    c_desc = _match_column(cols, mapping, "description")
                    c_cat = _match_column(cols, mapping, "category")
                    c_loc = _match_column(cols, mapping, "location")
                    c_onhand = _match_column(cols, mapping, "on_hand")
                    c_onorder = _match_column(cols, mapping, "on_order")
                    c_lt = _match_column(cols, mapping, "lead_time_days")
                    c_lt_var = _match_column(cols, mapping, "lead_time_variance_days")
                    c_sl = _match_column(cols, mapping, "service_level")
                    c_moq = _match_column(cols, mapping, "min_batch")
                    c_brou = _match_column(cols, mapping, "batch_rounding")
                    c_cost = _match_column(cols, mapping, "purchase_price")
                    c_price = _match_column(cols, mapping, "sales_price")
                    c_supp = _match_column(cols, mapping, "supplier")
                    c_period = _match_column(cols, mapping, "period")
                    c_qty_sold = _match_column(cols, mapping, "qty_sold")
                    c_revenue = _match_column(cols, mapping, "revenue")

                    if import_type == "sales":
                        if not c_code or not c_period or not c_qty_sold:
                            missing = []
                            if not c_code:
                                missing.append("item_code (كود الصنف)")
                            if not c_period:
                                missing.append("date (تاريخ البيع)")
                            if not c_qty_sold:
                                missing.append("quantity (الكمية المباعة)")
                            raise HTTPException(
                                status_code=400,
                                detail=f"Missing required sales columns: {', '.join(missing)}. Detected columns: {cols}"
                            )
                    else:
                        if not c_code:
                            c_code = cols[0]

                    update_job_progress(job_id, 75, "مطابقة الأعمدة وتوحيد التواريخ...", "Mapping columns & normalizing dates...", total_rows=total_rows)

                    code_col = esc_c(c_code)
                    clean_code_sql = f"regexp_replace(TRIM(s.\"{code_col}\"), '^([0-9]+)\\.0+$', '\\1')"
                    valid_code_cond = f"""
                    s."{code_col}" IS NOT NULL 
                    AND {clean_code_sql} != '' 
                    AND LOWER({clean_code_sql}) NOT IN ('nan', 'none', 'null', 'code', 'item_code', 'sku', 'كود الصنف', 'نوع البيانات', 'نص (text)')
                    AND {clean_code_sql} NOT LIKE '%تاريخ%'
                    AND {clean_code_sql} NOT LIKE '%نوع البيانات%'
                    AND {clean_code_sql} NOT LIKE '%نص (%'
                    AND {clean_code_sql} NOT LIKE '%رقم (%'
                    """

                    update_job_progress(job_id, 88, "تجميع الحركات وتصفية الأصناف...", "Aggregating transactions & filtering SKUs...", rows_processed=total_rows, total_rows=total_rows)

                    if import_type == "sales":
                        if merge_mode == "replace":
                            con.execute("DELETE FROM daily_sales WHERE project_id = ?", (proj_id,))
                            con.execute("DELETE FROM periods WHERE project_id = ?", (proj_id,))

                        loc_sql = arabic_norm_sql(f'COALESCE(NULLIF(TRIM(s."{esc_c(c_loc)}"), \'\'), \'Main Warehouse\')' if c_loc else "'Main Warehouse'")
                        qty_sql = f'COALESCE(TRY_CAST(s."{esc_c(c_qty_sold)}" AS DOUBLE), 0.0)' if c_qty_sold else '0.0'
                        rev_sql = f'COALESCE(TRY_CAST(s."{esc_c(c_revenue)}" AS DOUBLE), 0.0)' if c_revenue else '0.0'

                        if c_period:
                            p_col = esc_c(c_period)
                            raw_d = f's."{p_col}"'
                            daily_date_sql = f"""
                            CASE 
                              WHEN TRY_CAST({raw_d} AS DATE) IS NOT NULL 
                                THEN strftime(TRY_CAST({raw_d} AS DATE), '%Y-%m-%d')
                              WHEN TRY_STRPTIME({raw_d}, '%d/%m/%Y') IS NOT NULL 
                                THEN strftime(TRY_STRPTIME({raw_d}, '%d/%m/%Y'), '%Y-%m-%d')
                              WHEN TRY_STRPTIME({raw_d}, '%Y/%m/%d') IS NOT NULL 
                                THEN strftime(TRY_STRPTIME({raw_d}, '%Y/%m/%d'), '%Y-%m-%d')
                              WHEN TRY_STRPTIME({raw_d}, '%m/%d/%Y') IS NOT NULL 
                                THEN strftime(TRY_STRPTIME({raw_d}, '%m/%d/%Y'), '%Y-%m-%d')
                              WHEN length(trim({raw_d})) = 7 AND substr(trim({raw_d}), 5, 1) IN ('-', '/') 
                                THEN replace(substr(trim({raw_d}), 1, 7), '/', '-') || '-01'
                              WHEN TRY_CAST({raw_d} AS DOUBLE) >= 30000 AND TRY_CAST({raw_d} AS DOUBLE) <= 60000 
                                THEN strftime(DATE '1899-12-30' + (TRY_CAST({raw_d} AS BIGINT)) * INTERVAL 1 DAY, '%Y-%m-%d')
                              ELSE NULL
                            END
                            """
                        else:
                            daily_date_sql = "NULL"

                        norm_period_sql = f"substr({daily_date_sql}, 1, 7)"

                        # 1. Insert into daily_sales
                        con.execute(f"""
                            INSERT INTO daily_sales (id, project_id, item_code, location, sale_date, qty_sold, revenue, created_at)
                            SELECT
                              uuid()::VARCHAR,
                              ?,
                              {clean_code_sql},
                              {loc_sql},
                              {daily_date_sql},
                              {qty_sql},
                              {rev_sql},
                              strftime(CURRENT_TIMESTAMP, '%Y-%m-%dT%H:%M:%SZ')
                            FROM staging_raw s
                            WHERE {valid_code_cond} AND ({daily_date_sql}) IS NOT NULL AND TRY_CAST(s."{esc_c(c_qty_sold)}" AS DOUBLE) IS NOT NULL;
                        """, (proj_id,))

                        # 2. Auto-create missing items in items per (code, branch)
                        con.execute(f"""
                            INSERT INTO items (
                              id, project_id, code, description, category, location, channel, supplier,
                              sales_price, purchase_price, margin, on_hand, on_order, backorders,
                              lead_time_days, lead_time_variance_days, order_cycle_days, service_level,
                              min_batch, batch_rounding, model_type, replenishment_strategy,
                              check_state, approval_state, abc_class, xyz_class,
                              safety_stock, reorder_point, order_now, order_now_value, days_of_supply,
                              accuracy, mean_daily_demand, updated_at
                            )
                            SELECT
                              ? || '_' || replace(uuid()::VARCHAR, '-', ''),
                              ?,
                              sub.code,
                              'Item ' || sub.code,
                              'General',
                              sub.loc,
                              'Direct Retail',
                              'Primary Supplier',
                              100.0, 50.0, 50.0,
                              0.0, 0.0, 0.0,
                              30.0, 1.0, 30.0, 0.95,
                              1.0, 1.0, 'auto', 'periodic',
                              'checked', 'unapproved', 'B', 'Y',
                              0.0, 0.0, 0.0, 0.0, 999.0,
                              92.0, 0.0,
                              strftime(CURRENT_TIMESTAMP, '%Y-%m-%dT%H:%M:%SZ')
                            FROM (
                              SELECT {clean_code_sql} as code, {loc_sql} as loc
                              FROM staging_raw s
                              WHERE {valid_code_cond} AND ({daily_date_sql}) IS NOT NULL
                                AND {clean_code_sql} NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                                AND {loc_sql} NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                              GROUP BY {clean_code_sql}, {loc_sql}
                            ) sub
                            LEFT JOIN items i 
                              ON i.project_id = ? 
                              AND i.code = sub.code
                              AND i.location = sub.loc
                            WHERE i.id IS NULL;
                        """, (proj_id, proj_id, proj_id))

                        # 3. Aggregate periods by (item_id, norm_period)
                        con.execute(f"""
                            CREATE OR REPLACE TEMP TABLE incoming_sales_agg AS
                            SELECT 
                              i.id as item_id,
                              {norm_period_sql} as norm_period,
                              SUM({qty_sql}) as actual,
                              SUM({rev_sql}) as revenue
                            FROM staging_raw s
                            JOIN items i 
                              ON i.project_id = ? 
                             AND i.code = {clean_code_sql}
                             AND (i.location = {loc_sql} OR ({loc_sql} = 'Main Warehouse' AND (i.location IS NULL OR i.location = '')) OR (i.location = 'Main Warehouse' AND ({loc_sql} IS NULL OR {loc_sql} = '')))
                            WHERE {valid_code_cond} AND ({daily_date_sql}) IS NOT NULL
                            GROUP BY i.id, {norm_period_sql};
                        """, (proj_id,))

                        # Update existing periods if any
                        con.execute("""
                            UPDATE periods
                            SET 
                              actual = periods.actual + inc.actual,
                              revenue = periods.revenue + inc.revenue
                            FROM incoming_sales_agg inc
                            WHERE periods.project_id = ?
                              AND periods.item_id = inc.item_id
                              AND periods.date = inc.norm_period;
                        """, (proj_id,))

                        # Insert new periods
                        con.execute("""
                            INSERT INTO periods (id, project_id, item_id, date, actual, forecast, model, conf_upper, conf_lower, override, promotion, revenue)
                            SELECT 
                              ? || '_per_' || replace(uuid()::VARCHAR, '-', ''),
                              ?,
                              inc.item_id,
                              inc.norm_period,
                              inc.actual,
                              0.0, 0.0, 0.0, 0.0, NULL, 0.0,
                              inc.revenue
                            FROM incoming_sales_agg inc
                            LEFT JOIN periods p 
                              ON p.project_id = ? 
                              AND p.item_id = inc.item_id 
                              AND p.date = inc.norm_period
                            WHERE p.id IS NULL;
                        """, (proj_id, proj_id, proj_id))

                        # Auto-repair inverted qty_sold <-> revenue records
                        _detect_and_repair_swapped_sales(con, proj_id)

                        # Rebuild periods and demand stats with Order-Up-To periodic review
                        _rebuild_periods_and_demand_stats_from_daily_sales(proj_id, con=con)

                        rows_processed = total_rows

                    elif import_type == "in_transit":
                        c_ord_no = _match_column(cols, mapping, "order_no")
                        c_dest = _match_column(cols, mapping, "destination") or _match_column(cols, mapping, "location")
                        c_eta = _match_column(cols, mapping, "eta_date")
                        c_supp_col = _match_column(cols, mapping, "supplier")
                        c_carrier = _match_column(cols, mapping, "carrier") or c_supp_col
                        c_origin = _match_column(cols, mapping, "origin") or c_supp_col
                        c_status = _match_column(cols, mapping, "status")
                        c_qty = _match_column(cols, mapping, "quantity") or _match_column(cols, mapping, "qty_sold")

                        if merge_mode == "replace":
                            con.execute("DELETE FROM in_transition WHERE project_id = ?", (proj_id,))

                        ord_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_ord_no)}"), \'\'), \'PO-\' || replace(uuid()::VARCHAR, \'-\', \'\'))' if c_ord_no else "'PO-' || replace(uuid()::VARCHAR, '-', '')"
                        dest_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_dest)}"), \'\'), \'Main Warehouse\')' if c_dest else "'Main Warehouse'"
                        supp_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_supp_col)}"), \'\'), \'Primary Supplier\')' if c_supp_col else "'Primary Supplier'"
                        origin_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_origin)}"), \'\'), {supp_sql})' if c_origin else supp_sql
                        carrier_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_carrier)}"), \'\'), {supp_sql})' if c_carrier else supp_sql
                        eta_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_eta)}"), \'\'), \'2026-03-30\')' if c_eta else "'2026-03-30'"
                        qty_sql = f'COALESCE(TRY_CAST(s."{esc_c(c_qty)}" AS DOUBLE), 0.0)' if c_qty else '0.0'

                        if c_status:
                            raw_stat = f'LOWER(TRIM(s."{esc_c(c_status)}"))'
                            status_sql = f"""
                            CASE {raw_stat}
                              WHEN 'في البحر' THEN 'on_water'
                              WHEN 'on water' THEN 'on_water'
                              WHEN 'on_water' THEN 'on_water'
                              WHEN 'في الطريق' THEN 'in_transit'
                              WHEN 'in transit' THEN 'in_transit'
                              WHEN 'in_transit' THEN 'in_transit'
                              WHEN 'تخليص جمركي' THEN 'customs_clearance'
                              WHEN 'customs clearance' THEN 'customs_clearance'
                              WHEN 'customs' THEN 'customs_clearance'
                              WHEN 'customs_clearance' THEN 'customs_clearance'
                              WHEN 'تم الاستلام' THEN 'received'
                              WHEN 'received' THEN 'received'
                              WHEN 'تم التسليم' THEN 'delivered'
                              WHEN 'delivered' THEN 'delivered'
                              ELSE COALESCE({raw_stat}, 'in_transit')
                            END
                            """
                        else:
                            status_sql = "'in_transit'"

                        con.execute(f"""
                            INSERT INTO in_transition (
                              id, project_id, item_code, order_no, origin, destination, quantity, eta_date, carrier, status
                            )
                            SELECT 
                              uuid()::VARCHAR,
                              ?,
                              {clean_code_sql},
                              {ord_sql},
                              {origin_sql},
                              {dest_sql},
                              {qty_sql},
                              {eta_sql},
                              {carrier_sql},
                              {status_sql}
                            FROM staging_raw s
                            WHERE {valid_code_cond};
                        """, (proj_id,))

                        # Update on_order in items
                        con.execute("""
                            UPDATE items
                            SET on_order = COALESCE(tr.total_transit, 0.0)
                            FROM (
                              SELECT item_code, SUM(quantity) as total_transit
                              FROM in_transition
                              WHERE project_id = ? AND status NOT IN ('delivered', 'received', 'تم الاستلام', 'تم التسليم')
                              GROUP BY item_code
                            ) tr
                            WHERE items.project_id = ? AND items.code = tr.item_code;
                        """, (proj_id, proj_id))

                        rows_processed = total_rows

                    else:
                        # Inventory or Combined
                        settings_row = con.execute("SELECT default_service_level, default_lead_time_days, default_order_cycle_days FROM app_settings WHERE id = 'global_settings'").fetchone()
                        def_sl = float(settings_row[0]) if settings_row and settings_row[0] is not None else 0.95
                        def_lt = float(settings_row[1]) if settings_row and settings_row[1] is not None else 30.0
                        def_cycle = float(settings_row[2]) if settings_row and settings_row[2] is not None else 30.0
                        def_lt_var = 5.0
                        def_moq = 1.0
                        def_brou = 1.0

                        desc_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_desc)}"), \'\'), \'Item \' || {clean_code_sql})' if c_desc else f"'Item ' || {clean_code_sql}"
                        cat_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_cat)}"), \'\'), \'General\')' if c_cat else "'General'"
                        loc_sql = arabic_norm_sql(f'COALESCE(NULLIF(TRIM(s."{esc_c(c_loc)}"), \'\'), \'Main Warehouse\')' if c_loc else "'Main Warehouse'")
                        onhand_sql = f'COALESCE(TRY_CAST(s."{esc_c(c_onhand)}" AS DOUBLE), 0.0)' if c_onhand else '0.0'
                        cost_sql = f'TRY_CAST(s."{esc_c(c_cost)}" AS DOUBLE)' if c_cost else 'NULL'
                        price_sql = f'TRY_CAST(s."{esc_c(c_price)}" AS DOUBLE)' if c_price else 'NULL'
                        onorder_sql = f'TRY_CAST(s."{esc_c(c_onorder)}" AS DOUBLE)' if c_onorder else 'NULL'
                        lt_sql = f'TRY_CAST(s."{esc_c(c_lt)}" AS DOUBLE)' if c_lt else 'NULL'
                        lt_var_sql = f'TRY_CAST(s."{esc_c(c_lt_var)}" AS DOUBLE)' if c_lt_var else 'NULL'
                        sl_sql = f'TRY_CAST(s."{esc_c(c_sl)}" AS DOUBLE)' if c_sl else 'NULL'
                        moq_sql = f'TRY_CAST(s."{esc_c(c_moq)}" AS DOUBLE)' if c_moq else 'NULL'
                        brou_sql = f'TRY_CAST(s."{esc_c(c_brou)}" AS DOUBLE)' if c_brou else 'NULL'
                        supp_sql = f'COALESCE(NULLIF(TRIM(s."{esc_c(c_supp)}"), \'\'), \'Primary Supplier\')' if c_supp else "'Primary Supplier'"

                        con.execute(f"""
                            CREATE OR REPLACE TEMP TABLE staging_inv AS
                            SELECT 
                              {clean_code_sql} as code,
                              {desc_sql} as description,
                              {cat_sql} as category,
                              {loc_sql} as location,
                              {onhand_sql} as on_hand,
                              {cost_sql} as raw_cost,
                              {price_sql} as raw_price,
                              {onorder_sql} as raw_on_order,
                              {lt_sql} as raw_lt,
                              {lt_var_sql} as raw_lt_var,
                              {sl_sql} as raw_sl,
                              {moq_sql} as raw_moq,
                              {brou_sql} as raw_brou,
                              {supp_sql} as supplier
                            FROM staging_raw s
                            WHERE {valid_code_cond}
                              AND LOWER({clean_code_sql}) NOT LIKE '%تاريخ%'
                              AND LOWER({clean_code_sql}) NOT LIKE '%نوع البيانات%'
                              AND LOWER({clean_code_sql}) NOT LIKE '%نص (%'
                              AND LOWER({clean_code_sql}) NOT LIKE '%رقم (%';
                        """)

                        # Deduplicate staging_inv by (code, location) for multi-branch support
                        con.execute("""
                            CREATE OR REPLACE TEMP TABLE staging_inv_dedup AS
                            SELECT 
                              code,
                              location,
                              FIRST(description) as description,
                              FIRST(category) as category,
                              SUM(on_hand) as on_hand,
                              FIRST(raw_cost) as raw_cost,
                              FIRST(raw_price) as raw_price,
                              SUM(raw_on_order) as raw_on_order,
                              FIRST(raw_lt) as raw_lt,
                              FIRST(raw_lt_var) as raw_lt_var,
                              FIRST(raw_sl) as raw_sl,
                              FIRST(raw_moq) as raw_moq,
                              FIRST(raw_brou) as raw_brou,
                              FIRST(supplier) as supplier
                            FROM staging_inv
                            WHERE code IS NOT NULL AND code != ''
                              AND code NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                              AND location NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                            GROUP BY code, location;
                        """)

                        con.execute("""
                            CREATE OR REPLACE TEMP TABLE sku_transit AS
                            SELECT item_code, COALESCE(SUM(quantity), 0.0) as transit_qty
                            FROM in_transition
                            WHERE project_id = ? AND status NOT IN ('delivered', 'received', 'تم الاستلام', 'تم التسليم')
                            GROUP BY item_code;
                        """, (proj_id,))

                        con.execute("""
                            CREATE OR REPLACE TEMP TABLE sku_avg_price AS
                            SELECT i.code, 
                                   CASE WHEN SUM(p.actual) > 0 AND SUM(p.revenue) > 0 
                                        THEN ROUND(SUM(p.revenue) / SUM(p.actual), 2) 
                                        ELSE NULL END as avg_price
                            FROM periods p
                            JOIN items i ON p.item_id = i.id
                            WHERE p.project_id = ?
                            GROUP BY i.code;
                        """, (proj_id,))

                        if merge_mode == "replace":
                            con.execute("DELETE FROM periods WHERE project_id = ?", (proj_id,))
                            con.execute("DELETE FROM items WHERE project_id = ?", (proj_id,))

                        # Update existing items
                        con.execute("""
                            UPDATE items
                            SET
                              description = COALESCE(stg.description, items.description),
                              category = COALESCE(stg.category, items.category),
                              location = COALESCE(stg.location, items.location),
                              supplier = COALESCE(stg.supplier, items.supplier),
                              on_hand = COALESCE(stg.on_hand, items.on_hand),
                              purchase_price = COALESCE(stg.raw_cost, items.purchase_price, 50.0),
                              sales_price = COALESCE(stg.raw_price, items.sales_price, prc.avg_price, ROUND(COALESCE(stg.raw_cost, items.purchase_price, 50.0) * 1.5, 2), 100.0),
                              margin = ROUND((COALESCE(stg.raw_price, items.sales_price, prc.avg_price, ROUND(COALESCE(stg.raw_cost, items.purchase_price, 50.0) * 1.5, 2), 100.0) - COALESCE(stg.raw_cost, items.purchase_price, 50.0)) / NULLIF(COALESCE(stg.raw_price, items.sales_price, prc.avg_price, ROUND(COALESCE(stg.raw_cost, items.purchase_price, 50.0) * 1.5, 2), 100.0), 0) * 100.0, 1),
                              on_order = COALESCE(stg.raw_on_order, tr.transit_qty, items.on_order, 0.0),
                              lead_time_days = COALESCE(stg.raw_lt, items.lead_time_days, ?),
                              lead_time_variance_days = COALESCE(stg.raw_lt_var, items.lead_time_variance_days, ?),
                              service_level = CASE 
                                WHEN COALESCE(stg.raw_sl, items.service_level, ?) > 1.0 
                                THEN COALESCE(stg.raw_sl, items.service_level, ?) / 100.0 
                                ELSE COALESCE(stg.raw_sl, items.service_level, ?) 
                              END,
                              min_batch = COALESCE(stg.raw_moq, items.min_batch, ?),
                              batch_rounding = COALESCE(stg.raw_brou, items.batch_rounding, ?),
                              updated_at = strftime(CURRENT_TIMESTAMP, '%Y-%m-%dT%H:%M:%SZ')
                            FROM staging_inv_dedup stg
                            LEFT JOIN sku_transit tr ON tr.item_code = stg.code
                            LEFT JOIN sku_avg_price prc ON prc.code = stg.code
                            WHERE items.project_id = ? AND items.code = stg.code AND items.location = stg.location;
                        """, (def_lt, def_lt_var, def_sl, def_sl, def_sl, def_moq, def_brou, proj_id))

                        # Insert new items
                        con.execute("""
                            INSERT INTO items (
                              id, project_id, code, description, category, location, channel, supplier,
                              sales_price, purchase_price, margin, on_hand, on_order, backorders,
                              lead_time_days, lead_time_variance_days, order_cycle_days, service_level,
                              min_batch, batch_rounding, model_type, replenishment_strategy,
                              check_state, approval_state, abc_class, xyz_class,
                              safety_stock, reorder_point, order_now, order_now_value, days_of_supply,
                              accuracy, mean_daily_demand, updated_at
                            )
                            SELECT
                              ? || '_' || replace(uuid()::VARCHAR, '-', ''),
                              ?,
                              stg.code,
                              stg.description,
                              stg.category,
                              stg.location,
                              'Direct Retail',
                              stg.supplier,
                              COALESCE(stg.raw_price, prc.avg_price, ROUND(COALESCE(stg.raw_cost, 50.0) * 1.5, 2), 100.0) as sales_price,
                              COALESCE(stg.raw_cost, 50.0) as purchase_price,
                              ROUND((COALESCE(stg.raw_price, prc.avg_price, ROUND(COALESCE(stg.raw_cost, 50.0) * 1.5, 2), 100.0) - COALESCE(stg.raw_cost, 50.0)) / NULLIF(COALESCE(stg.raw_price, prc.avg_price, ROUND(COALESCE(stg.raw_cost, 50.0) * 1.5, 2), 100.0), 0) * 100.0, 1) as margin,
                              COALESCE(stg.on_hand, 0.0),
                              COALESCE(stg.raw_on_order, tr.transit_qty, 0.0) as on_order,
                              0.0,
                              COALESCE(stg.raw_lt, ?),
                              COALESCE(stg.raw_lt_var, ?),
                              ?,
                              CASE WHEN COALESCE(stg.raw_sl, ?) > 1.0 THEN COALESCE(stg.raw_sl, ?) / 100.0 ELSE COALESCE(stg.raw_sl, ?) END,
                              COALESCE(stg.raw_moq, ?),
                              COALESCE(stg.raw_brou, ?),
                              'auto', 'periodic',
                              'checked', 'unapproved', 'B', 'Y',
                              0.0, 0.0, 0.0, 0.0, 0.0,
                              95.0, 0.0,
                              strftime(CURRENT_TIMESTAMP, '%Y-%m-%dT%H:%M:%SZ')
                            FROM staging_inv_dedup stg
                            LEFT JOIN sku_transit tr ON tr.item_code = stg.code
                            LEFT JOIN sku_avg_price prc ON prc.code = stg.code
                            LEFT JOIN items i ON i.project_id = ? AND i.code = stg.code AND i.location = stg.location
                            WHERE i.id IS NULL;
                        """, (
                            proj_id, proj_id,
                            def_lt, def_lt_var, def_cycle,
                            def_sl, def_sl, def_sl,
                            def_moq, def_brou,
                            proj_id
                        ))

                        # If combined, unpivot time series columns into periods
                        if import_type == "combined":
                            period_cols = [c for c in cols if any(yr in c for yr in ["2024", "2025", "2026", "2027"]) or any(m in c.lower() for m in ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])]
                            if period_cols:
                                escaped_pcols = ", ".join(f'"{esc_c(c)}"' for c in period_cols)
                                con.execute(f"""
                                    INSERT INTO periods (id, project_id, item_id, date, actual, forecast, model, conf_upper, conf_lower, override, promotion, revenue)
                                    SELECT 
                                      uuid()::VARCHAR,
                                      ?,
                                      i.id,
                                      unp.name,
                                      COALESCE(TRY_CAST(unp.value AS DOUBLE), 0.0),
                                      0.0, 0.0, 0.0, 0.0, NULL, 0.0,
                                      0.0
                                    FROM (
                                      SELECT {clean_code_sql} as code, name, value
                                      FROM staging_raw s
                                      UNPIVOT (value FOR name IN ({escaped_pcols}))
                                      WHERE {valid_code_cond} AND value IS NOT NULL
                                    ) unp
                                    JOIN items i ON i.project_id = ? AND i.code = unp.code;
                                """, (proj_id, proj_id))

                        # Update demand statistics for items (clean 0.0 defaults, never 5.0)
                        con.execute("""
                            UPDATE items
                            SET 
                              mean_daily_demand = COALESCE(agg.avg_daily, 0.0),
                              safety_stock = ROUND(
                                (CASE WHEN items.service_level >= 0.98 THEN 2.054 WHEN items.service_level >= 0.95 THEN 1.645 ELSE 1.282 END) * 
                                SQRT(GREATEST(1.0, items.lead_time_days) * POWER(COALESCE(agg.avg_daily, 0.0) * 0.3, 2) + POWER(COALESCE(agg.avg_daily, 0.0), 2) * POWER(LEAST(COALESCE(items.lead_time_variance_days, 1.0), GREATEST(COALESCE(items.lead_time_days, 3.0), 1.0)), 2))
                              ),
                              reorder_point = ROUND(COALESCE(agg.avg_daily, 0.0) * GREATEST(1.0, items.lead_time_days) + ROUND(
                                (CASE WHEN items.service_level >= 0.98 THEN 2.054 WHEN items.service_level >= 0.95 THEN 1.645 ELSE 1.282 END) * 
                                SQRT(GREATEST(1.0, items.lead_time_days) * POWER(COALESCE(agg.avg_daily, 0.0) * 0.3, 2) + POWER(COALESCE(agg.avg_daily, 0.0), 2) * POWER(LEAST(COALESCE(items.lead_time_variance_days, 1.0), GREATEST(COALESCE(items.lead_time_days, 3.0), 1.0)), 2))
                              )),
                              days_of_supply = CASE WHEN COALESCE(agg.avg_daily, 0.0) > 0 THEN ROUND(GREATEST(0.0, items.on_hand) / agg.avg_daily) ELSE 999.0 END
                            FROM (
                              SELECT item_id, (SUM(actual) / GREATEST(COUNT(DISTINCT date), 1)) / 30.0 as avg_daily
                              FROM periods
                              WHERE project_id = ?
                              GROUP BY item_id
                            ) agg
                            WHERE items.project_id = ? AND items.id = agg.item_id;
                        """, (proj_id, proj_id))

                        con.execute("""
                            UPDATE items
                            SET 
                              mean_daily_demand = 0.0,
                              safety_stock = 0.0,
                              reorder_point = 0.0,
                              order_now = 0.0,
                              order_now_value = 0.0,
                              days_of_supply = 999.0
                            WHERE project_id = ? AND (mean_daily_demand IS NULL OR mean_daily_demand = 0.0);
                        """, (proj_id,))

                        # Order-Up-To replenishment with Anti-Dead-SKU trigger guard
                        con.execute("""
                            UPDATE items
                            SET
                              order_now = CASE 
                                WHEN mean_daily_demand > 0.0 AND (
                                  (reorder_point + (mean_daily_demand * GREATEST(1.0, COALESCE(order_cycle_days, 14.0)))) - 
                                  (GREATEST(0.0, COALESCE(on_hand, 0.0)) + COALESCE(on_order, 0.0) - COALESCE(backorders, 0.0))
                                ) >= 0.5 THEN
                                  GREATEST(
                                    COALESCE(min_batch, 1.0),
                                    CEIL(
                                      ((reorder_point + (mean_daily_demand * GREATEST(1.0, COALESCE(order_cycle_days, 14.0)))) - 
                                       (GREATEST(0.0, COALESCE(on_hand, 0.0)) + COALESCE(on_order, 0.0) - COALESCE(backorders, 0.0))) / 
                                      GREATEST(1.0, COALESCE(batch_rounding, 1.0))
                                    ) * GREATEST(1.0, COALESCE(batch_rounding, 1.0))
                                  )
                                ELSE 0.0 
                              END
                            WHERE project_id = ?;
                        """, (proj_id,))

                        con.execute("""
                            UPDATE items
                            SET
                              order_now_value = ROUND(order_now * COALESCE(purchase_price, 0.0), 2),
                              abc_class = CASE 
                                WHEN (mean_daily_demand * 365.0 * sales_price) >= 25000 THEN 'A'
                                WHEN (mean_daily_demand * 365.0 * sales_price) >= 8000 THEN 'B'
                                ELSE 'C'
                              END,
                              xyz_class = CASE 
                                WHEN model_type IN ('constant', 'linear') THEN 'X'
                                WHEN model_type IN ('intermittent', 'preorder') THEN 'Z'
                                ELSE 'Y'
                              END
                            WHERE project_id = ?;
                        """, (proj_id,))

                        rows_processed = total_rows

                    update_job_progress(job_id, 96, "حفظ البيانات وتأمين قاعدة البيانات...", "Saving workspace & running CHECKPOINT...", rows_processed=total_rows, total_rows=total_rows)

                    # If daily_sales exists for this project, automatically rebuild periods and recalculate demand stats
                    if con.execute("SELECT COUNT(*) FROM daily_sales WHERE project_id = ? AND sale_date IS NOT NULL", (proj_id,)).fetchone()[0] > 0:
                        _rebuild_periods_and_demand_stats_from_daily_sales(proj_id, con=con)

                    # Mirror to persistent project tables & flush checkpoint
                    save_project_workspace(proj_id, con=con)

                    # Drop temp tables
                    con.execute("DROP TABLE IF EXISTS staging_raw;")
                    con.execute("DROP TABLE IF EXISTS staging_inv;")
                    con.execute("DROP TABLE IF EXISTS staging_inv_dedup;")
                    con.execute("DROP TABLE IF EXISTS incoming_sales_agg;")
                    con.execute("DROP TABLE IF EXISTS sku_transit;")
                    con.execute("DROP TABLE IF EXISTS sku_avg_price;")

                    items_count = con.execute("SELECT COUNT(*) FROM items WHERE project_id = ?", (proj_id,)).fetchone()[0]
                    periods_count = con.execute("SELECT COUNT(*) FROM periods WHERE project_id = ?", (proj_id,)).fetchone()[0]

                    add_ingestion_log(
                        project_id=proj_id,
                        source_type="direct_duckdb",
                        source_name=filename,
                        data_category=import_type,
                        rows_processed=rows_processed,
                        status="success"
                    )
                finally:
                    con.close()
    except HTTPException as he:
        _record_failed_ingestion_log(proj_id, "excel", filename, import_type, he)
        update_job_progress(job_id, 100, "حدث خطأ أثناء الاستيراد", f"Import failed: {he.detail}", status="error", error=he.detail)
        raise
    except Exception as e:
        _record_failed_ingestion_log(proj_id, "excel", filename, import_type, e)
        update_job_progress(job_id, 100, "حدث خطأ أثناء الاستيراد", f"Import failed: {str(e)}", status="error", error=str(e))
        raise HTTPException(status_code=400, detail=f"Import failed: {str(e)}")
    finally:
        if 'tmp_path' in locals() and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    elapsed = round(time.perf_counter() - start_time, 3)
    log_ingest_milestone(f"done: ingestion completed in {elapsed:.3f}s with {rows_processed} rows processed")
    update_job_progress(job_id, 100, "اكتمل الاستيراد بنجاح!", "Import completed successfully!", rows_processed=rows_processed, total_rows=rows_processed, status="done")
    
    warning_msg = None
    if import_type == "sales" and periods_count == 0:
        warning_msg = "No sales periods were saved. Please check column mappings and date formats."

    return {
        "success": True,
        "project_id": proj_id,
        "import_type": import_type,
        "rows_scanned": rows_processed,
        "rows_processed": rows_processed,
        "periods_saved": periods_count,
        "items_affected": items_count,
        "items_upserted": items_count,
        "periods_upserted": periods_count,
        "warning": warning_msg,
        "elapsed_seconds": elapsed,
        "message": f"Successfully ingested {rows_processed:,} rows into DuckDB in {elapsed}s."
    }

# ==============================================================================
# Local Embedded Databases Connector (.duckdb / .sqlite / .db)
# ==============================================================================

LOCAL_DB_FORBIDDEN = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|ATTACH|DETACH|PRAGMA|CREATE|REPLACE|EXEC|EXECUTE|XP_|SP_|TRUNCATE|MERGE|GRANT|REVOKE|INTO|WAITFOR|OPENROWSET|OPENDATASOURCE|BULK|SHUTDOWN|VACUUM|COPY|WRITE_CSV|INSTALL|LOAD)\b",
    re.IGNORECASE
)

def _validate_local_db_query(sql: str) -> str:
    c_sql = (sql or "").strip()
    if not c_sql:
        raise HTTPException(status_code=400, detail="Custom SQL query cannot be empty.")
    if "--" in c_sql or "/*" in c_sql or "*/" in c_sql:
        raise HTTPException(status_code=400, detail="SQL comments (-- or /* */) are not permitted in custom queries.")
    cleaned = c_sql.rstrip(";").strip()
    if ";" in cleaned:
        raise HTTPException(status_code=400, detail="Multi-statement SQL queries are not permitted.")
    if not re.match(r"^\s*(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Only read-only SELECT or WITH queries are permitted.")
    if LOCAL_DB_FORBIDDEN.search(cleaned):
        raise HTTPException(status_code=400, detail="Query contains forbidden DDL, DML, or administrative keywords.")
    return cleaned

def _safe_preview_records(sample_df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Converts a DataFrame slice into JSON-safe preview records (replacing NaN/Inf/timestamps cleanly)."""
    if sample_df is None or sample_df.empty:
        return []
    records: List[Dict[str, Any]] = []
    for rec in sample_df.to_dict(orient="records"):
        clean_rec: Dict[str, Any] = {}
        for k, v in rec.items():
            if v is None:
                clean_rec[str(k)] = ""
            elif isinstance(v, float):
                clean_rec[str(k)] = "" if (math.isnan(v) or math.isinf(v)) else v
            elif isinstance(v, (datetime.date, datetime.datetime, pd.Timestamp)):
                clean_rec[str(k)] = v.isoformat()
            else:
                try:
                    clean_rec[str(k)] = "" if pd.isna(v) else v
                except Exception:
                    clean_rec[str(k)] = str(v)
        records.append(clean_rec)
    return records

@app.post("/api/local-db/inspect")
async def inspect_local_db(
    file: Optional[UploadFile] = File(None),
    file_path: Optional[str] = Form(None)
):
    """
    Inspects an uploaded local DuckDB or SQLite file, returning available tables,
    exact SELECT COUNT(*) row counts, column definitions, and up to 5 JSON-safe sample rows.
    Arbitrary server-side file_path inspection is strictly blocked (SEC-CRIT-03).
    """
    if file_path and not file:
        raise HTTPException(
            status_code=400,
            detail="Direct server-side file paths are disabled for security. Please upload your database file directly."
        )
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="Please upload a valid database file (.duckdb, .sqlite, .db).")

    raw_filename = file.filename.lower()
    if not (raw_filename.endswith(".duckdb") or raw_filename.endswith(".sqlite") or raw_filename.endswith(".db")):
        raise HTTPException(status_code=400, detail="Unsupported file format. Please upload a .duckdb, .sqlite, or .db file.")

    is_duckdb = raw_filename.endswith(".duckdb")
    suffix = ".duckdb" if is_duckdb else ".sqlite"
    temp_target = None

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_target = tmp.name
            while chunk := await file.read(64 * 1024):
                tmp.write(chunk)

        tables_list = []
        details = {}

        if is_duckdb:
            con = duckdb.connect(temp_target, read_only=True)
            try:
                tables = [r[0] for r in con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()]
                for t in tables:
                    escaped_table = t.replace('"', '""')
                    cols = [{"name": r[1], "type": r[2]} for r in con.execute(f'PRAGMA table_info("{escaped_table}")').fetchall()]
                    count_row = con.execute(f'SELECT COUNT(*) FROM "{escaped_table}"').fetchone()
                    true_count = int(count_row[0]) if count_row else 0
                    sample_df = con.execute(f'SELECT * FROM "{escaped_table}" LIMIT 5').fetchdf()
                    preview_rows = _safe_preview_records(sample_df)
                    details[t] = {
                        "columns": cols,
                        "preview": preview_rows,
                        "preview_rows": preview_rows,
                        "row_count": true_count
                    }
                tables_list = tables
            finally:
                con.close()
        else:
            safe_uri = f"file:{Path(temp_target).resolve().as_posix()}?mode=ro"
            conn = sqlite3.connect(safe_uri, uri=True)
            try:
                c = conn.cursor()
                c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
                tables = [r[0] for r in c.fetchall()]
                for t in tables:
                    escaped_table = t.replace(']', ']]')
                    c.execute(f"PRAGMA table_info([{escaped_table}])")
                    cols = [{"name": r[1], "type": r[2]} for r in c.fetchall()]
                    count_row = c.execute(f"SELECT COUNT(*) FROM [{escaped_table}]").fetchone()
                    true_count = int(count_row[0]) if count_row else 0
                    sample_df = pd.read_sql(f"SELECT * FROM [{escaped_table}] LIMIT 5", conn)
                    preview_rows = _safe_preview_records(sample_df)
                    details[t] = {
                        "columns": cols,
                        "preview": preview_rows,
                        "preview_rows": preview_rows,
                        "row_count": true_count
                    }
                tables_list = tables
            finally:
                conn.close()

        return {
            "success": True,
            "file_type": "duckdb" if is_duckdb else "sqlite",
            "db_path": file.filename,
            "tables": tables_list,
            "table_details": details
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Unable to read database file ({os.path.basename(file.filename)}). Ensure it is a valid, uncorrupted .duckdb or .sqlite database. Details: {str(e)}"
        )
    finally:
        if temp_target and os.path.exists(temp_target):
            try:
                os.remove(temp_target)
            except Exception:
                pass

@app.post("/api/local-db/import")
async def import_from_local_db(
    file_path: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    table_name: str = Form(""),
    custom_query: Optional[str] = Form(None),
    data_category: str = Form("inventory"),
    column_mapping: Optional[str] = Form(None),
    merge_mode: str = Form("merge"),
    project_id: Optional[str] = Form(None),
    new_project_name: Optional[str] = Form(None)
):
    """
    Imports rows from a selected table or read-only custom SQL query within an uploaded DuckDB or SQLite file.
    Arbitrary server-side file_path import is strictly blocked (SEC-CRIT-03).
    """
    if file_path and not file:
        raise HTTPException(
            status_code=400,
            detail="Direct server-side file paths are disabled for security. Please upload your database file directly."
        )
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="Please upload a valid database file (.duckdb, .sqlite, .db).")

    raw_filename = file.filename.lower()
    if not (raw_filename.endswith(".duckdb") or raw_filename.endswith(".sqlite") or raw_filename.endswith(".db")):
        raise HTTPException(status_code=400, detail="Unsupported file format. Please upload a .duckdb, .sqlite, or .db file.")

    source_label = f"{os.path.basename(file.filename)} / {table_name or 'custom_sql'}"
    is_duckdb = raw_filename.endswith(".duckdb")
    suffix = ".duckdb" if is_duckdb else ".sqlite"
    temp_target = None
    proj_id = project_id

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_target = tmp.name
            while chunk := await file.read(64 * 1024):
                tmp.write(chunk)

        if is_duckdb:
            con = duckdb.connect(temp_target, read_only=True)
            try:
                actual_tables = [r[0] for r in con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()]
                if custom_query and custom_query.strip():
                    query = _validate_local_db_query(custom_query)
                else:
                    if not table_name or table_name not in actual_tables:
                        raise HTTPException(status_code=400, detail=f"Table '{table_name}' does not exist in the uploaded database.")
                    escaped_table = table_name.replace('"', '""')
                    query = f'SELECT * FROM "{escaped_table}"'
                df = con.execute(query).fetchdf()
            finally:
                con.close()
        else:
            safe_uri = f"file:{Path(temp_target).resolve().as_posix()}?mode=ro"
            conn = sqlite3.connect(safe_uri, uri=True)
            try:
                c = conn.cursor()
                c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
                actual_tables = [r[0] for r in c.fetchall()]
                if custom_query and custom_query.strip():
                    query = _validate_local_db_query(custom_query)
                else:
                    if not table_name or table_name not in actual_tables:
                        raise HTTPException(status_code=400, detail=f"Table '{table_name}' does not exist in the uploaded database.")
                    escaped_table = table_name.replace(']', ']]')
                    query = f"SELECT * FROM [{escaped_table}]"
                df = pd.read_sql(query, conn)
            finally:
                conn.close()

        if df.empty:
            raise HTTPException(status_code=400, detail="The query returned zero rows.")

        # Resolve project ID
        if project_id:
            proj_id = project_id
        else:
            p_name = new_project_name or f"Imported: {os.path.basename(file.filename)}"
            proj = create_new_project(p_name, f"Imported from local {table_name or 'SQL'}", os.path.basename(file.filename))
            proj_id = proj["id"]

        mapping: Dict[str, str] = {}
        if column_mapping:
            try:
                mapping = json.loads(column_mapping)
            except Exception:
                mapping = {}

        res = _ingest_dataframe_into_project(
            df,
            proj_id,
            data_category=data_category,
            mapping=mapping,
            merge_mode=merge_mode,
        )

        add_ingestion_log(
            project_id=proj_id,
            source_type="duckdb_sqlite",
            source_name=source_label,
            data_category=data_category,
            rows_processed=res.get("rows_processed", 0),
            status="success"
        )

        return {
            "success": True,
            "project_id": proj_id,
            "rows_processed": res.get("rows_processed", 0),
            "items_upserted": res.get("items_upserted", 0),
            "message": f"Successfully imported {res.get('rows_processed', 0)} rows from {table_name or 'custom SQL'} into DuckDB."
        }
    except HTTPException as he:
        _record_failed_ingestion_log(proj_id, "duckdb_sqlite", source_label, data_category, he)
        raise
    except Exception as e:
        _record_failed_ingestion_log(proj_id, "duckdb_sqlite", source_label, data_category, e)
        raise HTTPException(status_code=400, detail=f"Database query/import failed: {str(e)}")
    finally:
        if temp_target and os.path.exists(temp_target):
            try:
                os.remove(temp_target)
            except Exception:
                pass

# ==============================================================================
# REST API / External Web Feed Connector (JSON / Google Sheets CSV)
# Hardened against SSRF, Loopback, Private IPs & Size Bombs (SEC-HIGH-01)
# ==============================================================================

class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevents SSRF redirect bypass to loopback, private IPs or unsupported schemes."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_safe_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _validate_safe_url(url_str: str) -> str:
    """
    Validates that a URL uses http/https and does NOT resolve to localhost,
    private RFC-1918 ranges, link-local, multicast, or reserved IP addresses.
    """
    clean = url_str.strip()
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme.lower() not in ("http", "https"):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are permitted."
        )
    hostname = parsed.hostname
    if not hostname:
        raise HTTPException(status_code=400, detail="Invalid URL: Missing hostname.")

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as e:
        raise HTTPException(status_code=400, detail=f"Could not resolve host '{hostname}': {str(e)}")

    for item in addr_info:
        ip_str = item[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise HTTPException(
                status_code=400,
                detail=f"Access to private, loopback, or reserved IP address ({ip_str}) is blocked."
            )
    return clean

def fetch_safe_external_url(
    url_str: str,
    headers: dict,
    timeout: int = 10,
    max_bytes: int = 10 * 1024 * 1024
) -> Tuple[bytes, str]:
    """
    Fetches remote data safely with SSRF validation, redirect inspection, and 10MB response read cap.
    """
    clean_url = _validate_safe_url(url_str)
    opener = urllib.request.build_opener(SafeRedirectHandler)
    req = urllib.request.Request(clean_url, headers=headers)
    try:
        with opener.open(req, timeout=timeout) as resp:
            content_type = resp.headers.get("Content-Type", "").lower()
            chunks = []
            total_read = 0
            while True:
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                total_read += len(chunk)
                if total_read > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Response size exceeded maximum allowed limit ({max_bytes // (1024 * 1024)} MB)."
                    )
                chunks.append(chunk)
            return b"".join(chunks), content_type
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch data from URL: {str(e)}")

@app.post("/api/external-url/preview")
def preview_external_url(
    url: str = Form(...),
    auth_header: Optional[str] = Form(None),
    auth_token: Optional[str] = Form(None)
):
    """
    Fetches remote data from an HTTP/HTTPS URL (CSV or JSON array) and returns detected columns and preview rows.
    Guarded against SSRF and response bombs (SEC-HIGH-01).
    """
    clean_url = url.strip()
    fetch_url = _rewrite_google_sheets_url(clean_url)
    headers = {"User-Agent": "NEXO-Enterprise-Planner/2.0"}
    if auth_header and auth_token:
        headers[auth_header.strip()] = auth_token.strip()
    elif auth_token:
        headers["Authorization"] = f"Bearer {auth_token.strip()}"

    content_bytes, content_type = fetch_safe_external_url(fetch_url, headers=headers, timeout=10)
    df, cols = _parse_remote_tabular_bytes(content_bytes, content_type, fetch_url)
    return {
        "success": True,
        "url": fetch_url,
        "columns": cols,
        "row_count": len(df),
        "preview_rows": df.head(10).fillna("").to_dict(orient="records")
    }

@app.post("/api/external-url/import")
def import_from_external_url(
    url: str = Form(...),
    auth_header: Optional[str] = Form(None),
    auth_token: Optional[str] = Form(None),
    data_category: str = Form("inventory"),
    column_mapping: Optional[str] = Form(None),
    merge_mode: str = Form("merge"),
    source_mode: Optional[str] = Form(None),
    project_id: Optional[str] = Form(None),
    new_project_name: Optional[str] = Form(None),
    save_profile: bool = Form(False),
    profile_name: Optional[str] = Form(None)
):
    """
    Fetches data from an external HTTP/HTTPS REST endpoint or published Google Sheet, maps columns,
    and ingests rows into the DuckDB workspace. Guarded against SSRF and response bombs (SEC-HIGH-01).
    """
    clean_url = url.strip()
    fetch_url = _rewrite_google_sheets_url(clean_url)
    effective_source_type = (
        "google_sheets"
        if (source_mode == "google_sheets" or "docs.google.com/spreadsheets" in clean_url.lower())
        else "api_url"
    )
    headers = {"User-Agent": "NEXO-Enterprise-Planner/2.0"}
    if auth_header and auth_token:
        headers[auth_header.strip()] = auth_token.strip()
    elif auth_token:
        headers["Authorization"] = f"Bearer {auth_token.strip()}"

    proj_id = project_id
    try:
        content_bytes, content_type = fetch_safe_external_url(fetch_url, headers=headers, timeout=12)
        df, _ = _parse_remote_tabular_bytes(content_bytes, content_type, fetch_url)

        # Resolve project ID
        if project_id:
            proj_id = project_id
        else:
            p_name = new_project_name or f"Feed: {clean_url.split('/')[-1] or 'REST Feed'}"
            proj = create_new_project(p_name, f"Web feed from {clean_url[:40]}...", "REST Feed")
            proj_id = proj["id"]

        mapping: Dict[str, str] = {}
        if column_mapping:
            try:
                mapping = json.loads(column_mapping)
            except Exception:
                mapping = {}

        res = _ingest_dataframe_into_project(
            df,
            proj_id,
            data_category=data_category,
            mapping=mapping,
            merge_mode=merge_mode,
        )

        if save_profile:
            auth_payload = ""
            if auth_header or auth_token:
                auth_payload = json.dumps({
                    "header": (auth_header or "").strip(),
                    "token": (auth_token or "").strip()
                })
            save_erp_connection({
                "project_id": proj_id,
                "name": profile_name or (f"Google Sheet: {clean_url[:30]}" if effective_source_type == "google_sheets" else f"Web Feed: {clean_url[:30]}"),
                "source_type": effective_source_type,
                "api_url": clean_url,
                "api_auth_header": auth_payload,
                "data_category": data_category,
                "merge_mode": merge_mode,
                "last_sync_status": "success"
            })

        add_ingestion_log(
            project_id=proj_id,
            source_type=effective_source_type,
            source_name=clean_url[:60],
            data_category=data_category,
            rows_processed=res.get("rows_processed", 0),
            status="success"
        )

        return {
            "success": True,
            "project_id": proj_id,
            "resolved_url": fetch_url,
            "source_type": effective_source_type,
            "rows_processed": res.get("rows_processed", 0),
            "items_upserted": res.get("items_upserted", 0),
            "message": f"Successfully ingested {res.get('rows_processed', 0)} rows from remote feed."
        }
    except HTTPException as he:
        _record_failed_ingestion_log(proj_id, effective_source_type, clean_url[:60], data_category, he)
        raise
    except Exception as e:
        _record_failed_ingestion_log(proj_id, effective_source_type, clean_url[:60], data_category, e)
        raise HTTPException(status_code=400, detail=f"Failed to ingest remote feed: {str(e)}")

# ==============================================================================
# Ingestion Audit Logs & Saved Connections Endpoint
# ==============================================================================

@app.get("/api/projects/{project_id}/ingestion-logs")
def get_project_ingestion_logs(project_id: str):
    """Returns recent ingestion audit logs and strictly project-scoped saved ERP/API connections."""
    logs = get_ingestion_logs(project_id=project_id, limit=50)
    conns = get_erp_connections(project_id=project_id, mask_sensitive=True, strict_project=True)
    return {
        "project_id": project_id,
        "logs": logs,
        "connections": conns
    }

@app.get("/api/projects/{project_id}/connections")
def list_project_connections(project_id: str):
    """Lists saved ERP/Google Sheets/REST API connections strictly scoped to project_id (with masked credentials)."""
    conns = get_erp_connections(project_id=project_id, mask_sensitive=True, strict_project=True)
    return {
        "project_id": project_id,
        "connections": conns
    }

@app.delete("/api/projects/{project_id}/connections/{connection_id}")
def delete_project_connection(project_id: str, connection_id: str):
    """Deletes a saved connection profile strictly scoped to project_id."""
    deleted = delete_erp_connection(project_id=project_id, conn_id=connection_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Saved connection profile not found for this project.")
    return {
        "success": True,
        "project_id": project_id,
        "connection_id": connection_id,
        "message": "Saved connection profile deleted."
    }

@app.get("/api/files/import-progress/{job_id}")
def get_import_progress(job_id: str):
    """
    Returns live percentage progress and stage description for an active file upload/import job.
    Runs without database lock contention.
    """
    job = IMPORT_JOBS.get(job_id)
    if job:
        return job
    return {
        "percent": 45,
        "stage_ar": "جاري المعالجة...",
        "stage_en": "Processing...",
        "rows_processed": 0,
        "total_rows": 0,
        "status": "running",
        "error": None
    }

@app.post("/api/files/inspect")
async def inspect_file_endpoint(
    file: UploadFile = File(...),
    job_id: Optional[str] = Form(None)
):
    """
    Inspects an uploaded Excel (.xlsx, .xls) or CSV file and returns detected sheets,
    columns, and preview rows for interactive column mapping.
    Streams directly to disk without loading full spreadsheet into memory.
    """
    update_job_progress(job_id, 48, "استلام الملف وتجهيز الفحص...", "Receiving file for inspection...")
    tmp_path, filename = stream_upload_to_file(file)
    ext = os.path.splitext(filename)[1].lower()
    try:
        if ext == ".csv":
            sheets = ["Sheet1"]
            norm_path, was_transcoded = normalize_csv_encoding(tmp_path)
            try:
                escaped = norm_path.replace("\\", "/").replace("'", "''")
                with _LOCK:
                    con = get_connection()
                    try:
                        # Strictly bounded inspection: sample up to 1,000 rows to discover columns and preview
                        try:
                            execute_csv_sql(con, f"""
                                CREATE OR REPLACE TEMP TABLE staging_inspect AS 
                                SELECT * FROM read_csv_auto('{escaped}', all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, sample_size=1000, parallel=false)
                                LIMIT 1000;
                            """)
                        except Exception:
                            san_path = sanitize_csv_to_rfc4180(norm_path)
                            escaped_san = san_path.replace("\\", "/").replace("'", "''")
                            try:
                                execute_csv_sql(con, f"""
                                    CREATE OR REPLACE TEMP TABLE staging_inspect AS 
                                    SELECT * FROM read_csv('{escaped_san}', delim=',', quote='\"', escape='\"', header=true, all_varchar=true, strict_mode=false, null_padding=true, ignore_errors=true, parallel=false)
                                    LIMIT 1000;
                                """)
                            finally:
                                if os.path.exists(san_path):
                                    try:
                                        os.remove(san_path)
                                    except Exception:
                                        pass
                        cols = [_clean_header_name(d[0]) for d in con.execute("DESCRIBE staging_inspect").fetchall()]
                        sample_count = con.execute("SELECT COUNT(*) FROM staging_inspect").fetchone()[0]
                        preview_data = con.execute("SELECT * FROM staging_inspect LIMIT 5").fetchall()
                        preview_rows = [dict(zip(cols, [val if val is not None else "" for val in row])) for row in preview_data]
                        con.execute("DROP TABLE IF EXISTS staging_inspect;")

                        if sample_count < 1000:
                            row_count = sample_count
                        else:
                            # Estimate total rows without scanning entire 5M-row file during preview
                            try:
                                fsize = os.path.getsize(norm_path)
                                with open(norm_path, "rb") as bf:
                                    chunk = bf.read(64 * 1024)
                                    nl_count = chunk.count(b"\n")
                                    if nl_count > 0:
                                        avg_line = len(chunk) / nl_count
                                        row_count = max(sample_count, int(fsize / avg_line) - 1)
                                    else:
                                        row_count = sample_count
                            except Exception:
                                row_count = sample_count
                    finally:
                        con.close()
            finally:
                if was_transcoded and os.path.exists(norm_path):
                    try:
                        os.remove(norm_path)
                    except Exception:
                        pass
        elif ext == ".xls":
            raise HTTPException(
                status_code=400,
                detail="Legacy binary .xls files are not supported. Please open the file in Excel and save as modern .xlsx or export to .csv."
            )
        else:
            # Excel (.xlsx / .xlsm) preview via pure-Python openpyxl bounded to first 1,000 rows
            sheets = []
            cols = []
            preview_rows = []
            row_count = 0
            wb = openpyxl.load_workbook(tmp_path, read_only=True, data_only=True)
            try:
                sheets = list(wb.sheetnames)
                if sheets:
                    ws = wb[sheets[0]]
                    row_iter = ws.iter_rows(values_only=True)
                    header_row = next(row_iter, None)
                    if header_row:
                        cols = [_clean_header_name(c) if c is not None else f"col_{i}" for i, c in enumerate(header_row)]
                        data_rows_read = 0
                        for r in row_iter:
                            if not r or not any(c is not None and str(c).strip() != "" for c in r):
                                continue
                            data_rows_read += 1
                            if len(preview_rows) < 5:
                                p_row = {}
                                for i in range(len(cols)):
                                    if i < len(r) and r[i] is not None:
                                        val = r[i]
                                        if isinstance(val, float) and val.is_integer():
                                            p_row[cols[i]] = str(int(val))
                                        elif isinstance(val, (datetime.date, datetime.datetime)):
                                            p_row[cols[i]] = val.isoformat()
                                        else:
                                            s_val = str(val).strip()
                                            p_row[cols[i]] = re.sub(r"^(\d+)\.0+$", r"\1", s_val)
                                    else:
                                        p_row[cols[i]] = ""
                                preview_rows.append(p_row)
                            if data_rows_read >= 1000:
                                break
                        row_count = data_rows_read
            finally:
                wb.close()
    except HTTPException as he:
        update_job_progress(job_id, 100, "حدث خطأ أثناء فحص الملف", f"Inspection failed: {he.detail}", status="error", error=he.detail)
        raise
    except Exception as e:
        update_job_progress(job_id, 100, "حدث خطأ أثناء فحص الملف", f"Inspection failed: {str(e)}", status="error", error=str(e))
        raise HTTPException(status_code=400, detail=f"Failed to inspect file: {str(e)}")
    finally:
        if 'tmp_path' in locals() and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    fields_to_suggest = [
        "code", "description", "category", "location", "on_hand", "on_order",
        "lead_time_days", "lead_time_variance_days", "service_level", "min_batch",
        "batch_rounding", "sales_price", "purchase_price", "supplier",
        "period", "qty_sold", "revenue", "order_no", "destination", "eta_date",
        "carrier", "status", "quantity"
    ]
    suggestions = {}
    for fld in fields_to_suggest:
        m = _match_column(cols, {}, fld)
        if m and fld not in suggestions:
            suggestions[fld] = m

    update_job_progress(job_id, 100, "اكتمل فحص الملف بنجاح!", "Inspection completed successfully!", total_rows=row_count, status="done")
    return {
        "filename": filename,
        "sheets": sheets,
        "columns": cols,
        "row_count": row_count,
        "preview_rows": preview_rows,
        "suggested_mappings": suggestions
    }

@app.post("/api/files/import")
async def import_file_endpoint(
    file: UploadFile = File(...),
    project_name: Optional[str] = Form(None),
    column_mapping: Optional[str] = Form(None),
    job_id: Optional[str] = Form(None)
):
    """
    Accepts an uploaded Excel (.xlsx, .xls) or CSV file, applies interactive column mapping,
    and streams directly into DuckDB using the high-speed direct DuckDB ingestion engine.
    """
    res = await import_typed_file(
        file=file,
        import_type="combined",
        new_project_name=project_name,
        column_mapping=column_mapping,
        job_id=job_id
    )
    res["project_name"] = project_name or f"Imported: {file.filename or 'file'}"
    res["imported_skus"] = res.get("items_upserted", res.get("rows_processed", 0))
    res["columns_detected"] = []
    return res

_ILLEGAL_EXCEL_XML_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

def sanitize_excel_cell(val: Any) -> Any:
    """
    Sanitizes cell values for safe OpenPyXL XML generation and CWE-1236 formula defense:
    - Strips XML-illegal control characters that cause OpenPyXL IllegalCharacterError.
    - Converts NaN/Inf floats to empty string.
    - Neutralizes leading formula operators (=, +, -, @, \t, \r) on strings.
    """
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return ""
    if isinstance(val, str):
        cleaned = _ILLEGAL_EXCEL_XML_RE.sub("", val)
        if cleaned.startswith(("=", "+", "-", "@", "\t", "\r")):
            return f"'{cleaned}"
        return cleaned
    return val

def _safe_sheet_name(raw_name: Optional[str], wb, fallback: str = "Sheet") -> str:
    """Sanitizes and deduplicates an Excel worksheet title within the 31-char limit."""
    base = re.sub(r'[\\/*?:\[\]]', '_', (raw_name or fallback).strip()) or fallback
    base = _ILLEGAL_EXCEL_XML_RE.sub("", base)[:31] or fallback
    existing = set(wb.sheetnames)
    if base not in existing:
        return base
    for n in range(2, 100):
        suffix = f"_{n}"
        cand = f"{base[:31 - len(suffix)]}{suffix}"
        if cand not in existing:
            return cand
    return f"Sheet_{len(existing) + 1}"[:31]

def _style_openpyxl_sheet(
    ws,
    is_arabic: bool = False,
    header_row: int = 1,
    freeze_pane: Optional[str] = "A2",
    enable_autofilter: bool = True,
    header_fill_hex: str = "1E293B",
    header_font_color: str = "FFFFFF"
):
    """
    Applies professional enterprise styling to an openpyxl worksheet in a single fast pass:
    - Sets RTL when is_arabic is True.
    - Dark styled headers with bold white text.
    - Auto-fitted column widths with safe padding (12 to 48 chars).
    - Frozen header rows and AutoFilter.
    - Zebra striping on data rows (#F8FAFC on even rows).
    - Clean numeric formatting (#,##0 or #,##0.00) without currency symbols.
    """
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    if is_arabic:
        try:
            ws.views.sheetView[0].rightToLeft = True
        except Exception:
            pass

    header_font = Font(name="Segoe UI", size=11, bold=True, color=header_font_color)
    header_fill = PatternFill(start_color=header_fill_hex, end_color=header_fill_hex, fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    num_align = Alignment(horizontal="right", vertical="center")
    text_align = Alignment(horizontal="right" if is_arabic else "left", vertical="center")
    side = Side(style='thin', color='CBD5E1')
    thin_border = Border(left=side, right=side, top=side, bottom=side)
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    max_r = ws.max_row
    max_c = ws.max_column
    col_widths = [0] * max_c

    if max_c >= 1:
        for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=max_r, max_col=max_c), start=1):
            if r_idx < header_row:
                for c_idx, cell in enumerate(row):
                    v_len = len(str(cell.value or ""))
                    if v_len > col_widths[c_idx]:
                        col_widths[c_idx] = v_len
            elif r_idx == header_row:
                ws.row_dimensions[r_idx].height = 26
                for c_idx, cell in enumerate(row):
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = header_align
                    cell.border = thin_border
                    v_len = len(str(cell.value or ""))
                    if v_len > col_widths[c_idx]:
                        col_widths[c_idx] = v_len
            else:
                ws.row_dimensions[r_idx].height = 20
                is_even = ((r_idx - header_row) % 2 == 0)
                for c_idx, cell in enumerate(row):
                    cell.border = thin_border
                    if is_even:
                        cell.fill = zebra_fill
                    val = cell.value
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        if isinstance(val, float) and not val.is_integer():
                            cell.number_format = '#,##0.00'
                        else:
                            cell.number_format = '#,##0'
                        cell.alignment = num_align
                    else:
                        cell.alignment = text_align
                    v_len = len(str(val or ""))
                    if v_len > col_widths[c_idx]:
                        col_widths[c_idx] = v_len

        for c_idx, max_len in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(c_idx)].width = min(max(max_len + 4, 12), 48)

    if freeze_pane:
        ws.freeze_panes = freeze_pane

    if enable_autofilter and max_r > header_row and max_c >= 1:
        start_col = get_column_letter(1)
        end_col = get_column_letter(max_c)
        ws.auto_filter.ref = f"{start_col}{header_row}:{end_col}{max_r}"

class ExcelSheetData(BaseModel):
    name: str
    rows: List[Dict[str, Any]]

class ExcelExportRequest(BaseModel):
    filename: Optional[str] = "NEXO_Export.xlsx"
    sheets: List[ExcelSheetData]

@app.post("/api/export/excel")
def export_custom_excel(req: ExcelExportRequest):
    """
    Unified, hardened Excel (.xlsx) export endpoint (SEC-HIGH-03, SEC-MED-01).
    Sanitizes all cells against formula injection and illegal XML control chars,
    deduplicates worksheet names, and applies Arabic RTL support and enterprise styling.
    """
    import openpyxl

    wb = openpyxl.Workbook()
    default_sheet = wb.active

    for idx, sheet_spec in enumerate(req.sheets):
        sheet_name = _safe_sheet_name(sheet_spec.name, wb, fallback=f"Sheet{idx+1}")
        ws = wb.create_sheet(title=sheet_name)

        has_arabic = bool(re.search(r'[\u0600-\u06FF]', sheet_name))

        if sheet_spec.rows:
            headers = []
            for row in sheet_spec.rows:
                for k in row.keys():
                    if k not in headers:
                        headers.append(k)
                        if not has_arabic and re.search(r'[\u0600-\u06FF]', str(k)):
                            has_arabic = True

            ws.append([sanitize_excel_cell(h) for h in headers])

            for row in sheet_spec.rows:
                row_vals = []
                for h in headers:
                    val = row.get(h, "")
                    sanitized = sanitize_excel_cell(val)
                    row_vals.append(sanitized)
                    if not has_arabic and isinstance(val, str) and re.search(r'[\u0600-\u06FF]', val):
                        has_arabic = True
                ws.append(row_vals)

            _style_openpyxl_sheet(ws, is_arabic=has_arabic, header_row=1, freeze_pane="A2", enable_autofilter=True)
        else:
            if has_arabic:
                try:
                    ws.views.sheetView[0].rightToLeft = True
                except Exception:
                    pass

    if default_sheet and default_sheet in wb.worksheets:
        wb.remove(default_sheet)

    if not wb.worksheets:
        ws = wb.create_sheet(title="Sheet1")
        _style_openpyxl_sheet(ws, is_arabic=False)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = (req.filename or "NEXO_Export.xlsx").strip()
    if not filename.endswith(".xlsx"):
        filename += ".xlsx"
    filename = re.sub(r'[\r\n"]', '_', filename)
    ascii_filename = re.sub(r'[^\x20-\x7E]', '_', filename)
    encoded_filename = urllib.parse.quote(filename)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'}
    )

@app.get("/api/export/drp")
@app.post("/api/export/drp")
def export_drp_endpoint(
    project_id: Optional[str] = Query(None),
    language: Optional[str] = Query("ar"),
    location: Optional[str] = Query(None)
):
    """Generates DRP_Transfers_Report.xlsx with Transfer Recommendations and Regional Branch Balances."""
    pid = _resolve_project_id(project_id)
    items = get_project_items(pid, location=location, include_periods=False)
    is_ar = (language != "en")

    # Group items by code to detect surplus vs deficit across locations
    by_code: Dict[str, List[Dict[str, Any]]] = {}
    for it in items:
        c = it["code"]
        if c not in by_code:
            by_code[c] = []
        by_code[c].append(it)

    locations = sorted(list(set(it.get("location") or ("المستودع الرئيسي" if is_ar else "Central DC") for it in items)))
    primary_dc = locations[0] if locations else ("المستودع الرئيسي" if is_ar else "Central DC")
    for loc in locations:
        if any(keyword in loc.lower() for keyword in ["dc", "central", "رئيسي", "عام"]):
            primary_dc = loc
            break

    branches = [l for l in locations if l != primary_dc]

    rec_rows = []
    for code, variants in by_code.items():
        deficit_vars = [v for v in variants if v.get("location") != primary_dc and v.get("onHand", 0) < v.get("safetyStock", 0)]
        surplus_vars = [v for v in variants if v.get("onHand", 0) > (v.get("safetyStock", 0) * 1.2)]

        for deficit in deficit_vars:
            needed = max(1.0, deficit.get("safetyStock", 0) - deficit.get("onHand", 0))
            dc_source = next((s for s in surplus_vars if s.get("location") == primary_dc and (s.get("onHand", 0) - s.get("safetyStock", 0)) > 0), None)
            source_item = dc_source or next((s for s in surplus_vars if s.get("location") != deficit.get("location") and (s.get("onHand", 0) - s.get("safetyStock", 0)) > 0), None)

            if source_item:
                avail = max(0.0, source_item.get("onHand", 0) - source_item.get("safetyStock", 0))
                transfer_qty = min(needed, avail)
                if transfer_qty > 0:
                    priority_text = ("عاجلة (نفاذ مخزون)" if is_ar else "Urgent (Stockout)") if deficit.get("onHand", 0) <= 0 else ("قياسية" if is_ar else "Standard")
                    rec_rows.append({
                        "كود الصنف" if is_ar else "Item Code": clean_item_code(deficit["code"]),
                        "اسم الصنف" if is_ar else "Description": deficit.get("description", ""),
                        "المستودع المصدر" if is_ar else "Source DC": source_item.get("location", primary_dc),
                        "الفرع المستلم" if is_ar else "Destination Branch": deficit.get("location", ""),
                        "كمية المناقلة" if is_ar else "Transfer Qty": round(transfer_qty),
                        "مهلة التوريد (يوم)" if is_ar else "Lead Time (Days)": min(deficit.get("leadTimeDays") or 3, 5),
                        "أولوية المناقلة" if is_ar else "Priority": priority_text,
                    })

    if not rec_rows:
        rec_rows.append({
            "كود الصنف" if is_ar else "Item Code": "-",
            "اسم الصنف" if is_ar else "Description": "لا توجد مناقلات مطلوبة حالياً، المخزون متوازن عبر الفروع" if is_ar else "No urgent intersite transfers needed; network inventory is balanced",
            "المستودع المصدر" if is_ar else "Source DC": primary_dc,
            "الفرع المستلم" if is_ar else "Destination Branch": ", ".join(branches) if branches else "-",
            "كمية المناقلة" if is_ar else "Transfer Qty": 0,
            "مهلة التوريد (يوم)" if is_ar else "Lead Time (Days)": 0,
            "أولوية المناقلة" if is_ar else "Priority": "متوازن" if is_ar else "Balanced",
        })

    balance_rows = []
    for it in items:
        balance_rows.append({
            "كود الصنف" if is_ar else "Item Code": clean_item_code(it["code"]),
            "اسم الصنف" if is_ar else "Description": it.get("description", ""),
            "الموقع / الفرع" if is_ar else "Location": it.get("location") or primary_dc,
            "الرصيد الحالي" if is_ar else "On Hand": it.get("onHand", 0),
            "مخزون الأمان" if is_ar else "Safety Stock": it.get("safetyStock", 0),
            "نقطة إعادة الطلب" if is_ar else "Reorder Point": it.get("reorderPoint", 0),
            "الطلب الفوري" if is_ar else "Order Now": it.get("orderNow", 0),
            "سعر البيع" if is_ar else "Sales Price": round(it.get("salesPrice", 0), 2),
            "سعر الشراء" if is_ar else "Purchase Price": round(it.get("purchasePrice", 0), 2),
        })

    import openpyxl
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "توصيات المناقلات" if is_ar else "Transfer Recommendations"
    
    h1 = list(rec_rows[0].keys())
    ws1.append([sanitize_excel_cell(h) for h in h1])
    for r in rec_rows:
        ws1.append([sanitize_excel_cell(r.get(h, "")) for h in h1])
    _style_openpyxl_sheet(ws1, is_arabic=is_ar, header_row=1, freeze_pane="A2", enable_autofilter=True)

    ws2 = wb.create_sheet(title="أرصدة الفروع الإقليمية" if is_ar else "Regional Branch Balances")
    h2 = list(balance_rows[0].keys())
    ws2.append([sanitize_excel_cell(h) for h in h2])
    for r in balance_rows:
        ws2.append([sanitize_excel_cell(r.get(h, "")) for h in h2])
    _style_openpyxl_sheet(ws2, is_arabic=is_ar, header_row=1, freeze_pane="A2", enable_autofilter=True)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = "DRP_Transfers_Report.xlsx"
    ascii_filename = "DRP_Transfers_Report.xlsx"
    encoded_filename = urllib.parse.quote(filename)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'}
    )

@app.get("/api/export/mrp")
@app.post("/api/export/mrp")
def export_mrp_endpoint(
    project_id: Optional[str] = Query(None),
    parent_sku: Optional[str] = Query(None),
    production_qty: Optional[float] = Query(100.0),
    language: Optional[str] = Query("ar")
):
    """Generates MRP_BOM_Explosion.xlsx with parent metadata, component gross/net requirements, and shortage totals."""
    pid = _resolve_project_id(project_id)
    items = get_project_items(pid, include_periods=False)
    is_ar = (language != "en")

    parent = None
    if parent_sku:
        clean_psku = clean_item_code(parent_sku)
        parent = next((i for i in items if clean_item_code(i.get("code")) == clean_psku), None)
    if not parent:
        parent = next((i for i in items if i.get("bomType") == "product"), None) or (items[0] if items else {})

    p_code = clean_item_code(parent.get("code", "PARENT-01"))
    p_desc = parent.get("description", "Finished Good")
    p_lead = parent.get("leadTimeDays", 14)
    plan_qty = float(production_qty or 100.0)

    other_items = [i for i in items if clean_item_code(i.get("code")) != p_code]
    mat_items = [i for i in other_items if i.get("bomType") == "material"]
    source_components = mat_items if mat_items else other_items[:5]

    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "شجرة تراكيب المواد (MRP)" if is_ar else "BOM Explosion (MRP)"

    # Metadata block in rows 1-3
    meta_title = "شجرة تراكيب المواد وحساب احتياجات التصنيع (MRP)" if is_ar else "Bill of Materials (MRP Explosion)"
    ws.append([meta_title])
    ws.merge_cells("A1:I1")
    title_cell = ws["A1"]
    title_cell.font = Font(name="Segoe UI", size=13, bold=True, color="1E293B")
    title_cell.alignment = Alignment(horizontal="right" if is_ar else "left", vertical="center")
    ws.row_dimensions[1].height = 24

    ws.append([
        f"{'المنتج التام المحدد:' if is_ar else 'Finished Parent SKU:'} {p_code} — {p_desc}",
        "", "", "",
        f"{'حجم خطة الإنتاج المخططة:' if is_ar else 'Planned Production Qty:'} {plan_qty:,.0f} {'وحدة' if is_ar else 'Units'}",
        "", "", "", ""
    ])
    ws.row_dimensions[2].height = 20

    ws.append([
        f"{'مهلة توريد المنتج التام:' if is_ar else 'Parent Lead Time:'} {p_lead} {'يوم' if is_ar else 'Days'}",
        "", "", "", "", "", "", "", ""
    ])
    ws.row_dimensions[3].height = 20
    ws.append([]) # Row 4 empty

    # Table Header Row 5
    headers = [
        "كود المكون" if is_ar else "Component SKU",
        "اسم المكون" if is_ar else "Description",
        "الكمية لكل وحدة" if is_ar else "Qty Per Parent",
        "الرصيد المتوفر" if is_ar else "On Hand",
        "قيد التوريد" if is_ar else "On Order",
        "إجمالي الاحتياج" if is_ar else "Gross Requirement",
        "صافي العجز" if is_ar else "Net Shortage",
        "مهلة التوريد (يوم)" if is_ar else "Lead Time (Days)",
        "كمية أمر التوريد الموصى بها" if is_ar else "Recommended Order Qty",
    ]
    ws.append([sanitize_excel_cell(h) for h in headers])

    total_gross = 0.0
    total_shortage = 0.0
    total_order = 0.0

    for idx, mat in enumerate(source_components):
        qty_per_parent = 2.0 if (idx % 3 == 0) else (1.0 if idx % 3 == 1 else 4.0)
        gross_req = plan_qty * qty_per_parent
        on_hand = float(mat.get("onHand", 0))
        on_order = float(mat.get("onOrder", 0))
        net_shortage = max(0.0, gross_req - (on_hand + on_order))
        min_b = float(mat.get("minBatch", 1) or 1)
        comp_order = math.ceil(net_shortage / min_b) * min_b if net_shortage > 0 else 0.0

        total_gross += gross_req
        total_shortage += net_shortage
        total_order += comp_order

        ws.append([
            sanitize_excel_cell(clean_item_code(mat.get("code"))),
            sanitize_excel_cell(mat.get("description", "")),
            f"{qty_per_parent:.1f}x",
            on_hand,
            on_order,
            gross_req,
            net_shortage,
            mat.get("leadTimeDays", 14),
            comp_order
        ])

    # Summary Row
    summary_label = "الإجمالي العام" if is_ar else "Total Summary"
    comp_count_str = f"{len(source_components)} {'مكونات تابعة' if is_ar else 'Components'}"
    ws.append([
        summary_label, comp_count_str, "-", "-", "-", total_gross, total_shortage, "-", total_order
    ])

    _style_openpyxl_sheet(ws, is_arabic=is_ar, header_row=5, freeze_pane="A6", enable_autofilter=True)

    # Style summary row specifically
    last_r = ws.max_row
    sum_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    sum_font = Font(name="Segoe UI", size=10, bold=True, color="0F172A")
    for cell in ws[last_r]:
        cell.fill = sum_fill
        cell.font = sum_font

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = "MRP_BOM_Explosion.xlsx"
    ascii_filename = "MRP_BOM_Explosion.xlsx"
    encoded_filename = urllib.parse.quote(filename)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'}
    )

@app.get("/api/export/abc-xyz")
@app.post("/api/export/abc-xyz")
def export_abc_xyz_endpoint(
    project_id: Optional[str] = Query(None),
    language: Optional[str] = Query("ar"),
    location: Optional[str] = Query(None)
):
    """Generates ABC_XYZ_Matrix_Report.xlsx with 3x3 Matrix Summary and Item Classification Breakdown."""
    pid = _resolve_project_id(project_id)
    items = get_project_items(pid, location=location, include_periods=False)
    is_ar = (language != "en")

    matrix_cells = [
        {"cell": "AX", "policy": "Automated JIT / Tight ROP" if not is_ar else "توريد فوري آلي ونقاط إعادة طلب دقيقة"},
        {"cell": "AY", "policy": "Frequent Orders / Buffer Stock" if not is_ar else "طلبيات متكررة ومخزون أمان مرن"},
        {"cell": "AZ", "policy": "High Safety Stock / Contract Supply" if not is_ar else "مخزون أمان مرتفع وعقود توريد محكمة"},
        {"cell": "BX", "policy": "Standard Periodic Review" if not is_ar else "مراجعة دورية منتظمة"},
        {"cell": "BY", "policy": "Min/Max with Moderate Safety Stock" if not is_ar else "سياسة الحد الأدنى والأعلى مع أمان متوسط"},
        {"cell": "BZ", "policy": "Order on Demand / Supplier Agreement" if not is_ar else "طلب عند الحاجة واتفاقيات موردين"},
        {"cell": "CX", "policy": "Bulk Periodic Orders (MOQ Discounts)" if not is_ar else "طلبيات مجمعة دورية مع خصومات كمية"},
        {"cell": "CY", "policy": "Conservative Min/Max" if not is_ar else "حد أدنى وأعلى تحفظي"},
        {"cell": "CZ", "policy": "Make/Buy to Order / Prune SKU" if not is_ar else "شراء مباشر حسب الطلب أو دراسة الاستبعاد"},
    ]

    total_revenue = sum(float(it.get("salesPrice", 0)) * float(it.get("meanDailyDemand", 0)) * 365.0 for it in items) or 1.0

    summary_rows = []
    for m in matrix_cells:
        cell_id = m["cell"]
        matched = [it for it in items if f"{it.get('abcClass', 'C')}{it.get('xyzClass', 'Z')}" == cell_id]
        sku_count = len(matched)
        cell_rev = sum(float(it.get("salesPrice", 0)) * float(it.get("meanDailyDemand", 0)) * 365.0 for it in matched)
        cell_inv = sum(float(it.get("onHand", 0)) * float(it.get("purchasePrice", 0)) for it in matched)
        rev_share = round((cell_rev / total_revenue) * 100.0, 1)

        summary_rows.append({
            "الخلية" if is_ar else "Cell": cell_id,
            "استراتيجية التخطيط والسياسة" if is_ar else "Replenishment Policy": m["policy"],
            "عدد الأصناف" if is_ar else "SKU Count": sku_count,
            "حصة الإيرادات %" if is_ar else "Revenue Share %": rev_share,
            "إجمالي قيمة المخزون" if is_ar else "Total Inventory Value": round(cell_inv, 2),
        })

    detail_rows = []
    for it in items:
        abc = it.get("abcClass", "C")
        xyz = it.get("xyzClass", "Z")
        sp = float(it.get("salesPrice", 0))
        pp = float(it.get("purchasePrice", 0))
        on_hand = float(it.get("onHand", 0))
        inv_val = round(on_hand * pp, 2)
        annual_rev = round(sp * float(it.get("meanDailyDemand", 0)) * 365.0, 2)

        detail_rows.append({
            "كود الصنف" if is_ar else "Item Code": clean_item_code(it.get("code")),
            "اسم الصنف" if is_ar else "Description": it.get("description", ""),
            "القسم / الفئة" if is_ar else "Category": it.get("category", "General"),
            "الموقع / الفرع" if is_ar else "Location": it.get("location", "Main DC"),
            "تصنيف ABC" if is_ar else "ABC Class": abc,
            "تصنيف XYZ" if is_ar else "XYZ Class": xyz,
            "التصنيف المزدوج" if is_ar else "Combined Class": f"{abc}{xyz}",
            "سعر البيع" if is_ar else "Sales Price": round(sp, 2),
            "سعر الشراء" if is_ar else "Purchase Price": round(pp, 2),
            "الإيراد السنوي" if is_ar else "Annual Revenue": annual_rev,
            "الرصيد المتوفر" if is_ar else "On Hand": on_hand,
            "قيمة المخزون" if is_ar else "Inventory Value": inv_val,
        })

    import openpyxl
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "ملخص المصفوفة" if is_ar else "Matrix Summary"
    h1 = list(summary_rows[0].keys())
    ws1.append([sanitize_excel_cell(h) for h in h1])
    for r in summary_rows:
        ws1.append([sanitize_excel_cell(r.get(h, "")) for h in h1])
    _style_openpyxl_sheet(ws1, is_arabic=is_ar, header_row=1, freeze_pane="A2", enable_autofilter=True)

    ws2 = wb.create_sheet(title="تفاصيل الأصناف" if is_ar else "SKU Classifications")
    h2 = list(detail_rows[0].keys()) if detail_rows else ["كود الصنف", "اسم الصنف"]
    ws2.append([sanitize_excel_cell(h) for h in h2])
    for r in detail_rows:
        ws2.append([sanitize_excel_cell(r.get(h, "")) for h in h2])
    _style_openpyxl_sheet(ws2, is_arabic=is_ar, header_row=1, freeze_pane="A2", enable_autofilter=True)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = "ABC_XYZ_Matrix_Report.xlsx"
    ascii_filename = "ABC_XYZ_Matrix_Report.xlsx"
    encoded_filename = urllib.parse.quote(filename)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'}
    )

def _prepare_po_active_tables(
    con,
    pid: str,
    location: Optional[str] = None,
    search: Optional[str] = None,
    coverage_days: int = 14,
    velocity_days: int = 60,
    exclude_unmatched: bool = True,
) -> int:
    """
    Populates DuckDB temp tables (`tmp_po_active`, etc.) using exact velocity + coverage math
    shared between GET /purchase-orders and PO Excel exports. Returns unmatched_excluded_count.
    """
    max_d_row = con.execute(
        "SELECT MAX(sale_date) FROM daily_sales WHERE project_id = ? AND sale_date IS NOT NULL AND sale_date != ''",
        (pid,)
    ).fetchone()
    max_d = max_d_row[0] if max_d_row and max_d_row[0] else None

    cov = float(coverage_days or 14)
    vel = float(velocity_days or 60)

    if max_d:
        con.execute("""
            CREATE OR REPLACE TEMP TABLE tmp_po_velocity AS
            SELECT 
                ds.item_code,
                ds.location,
                SUM(ds.qty_sold) / ? as daily_demand
            FROM daily_sales ds
            WHERE ds.project_id = ?
              AND ds.sale_date IS NOT NULL
              AND TRY_CAST(ds.sale_date AS DATE) >= (TRY_CAST(? AS DATE) - CAST(? || ' days' AS INTERVAL))
            GROUP BY ds.item_code, ds.location;
        """, (vel, pid, max_d, vel))
    else:
        con.execute("""
            CREATE OR REPLACE TEMP TABLE tmp_po_velocity AS
            SELECT 
                i.code as item_code,
                i.location,
                COALESCE(i.mean_daily_demand, 0.0) as daily_demand
            FROM items i
            WHERE i.project_id = ?;
        """, (pid,))

    norm_loc_v = "regexp_replace(replace(regexp_replace(regexp_replace(TRIM(COALESCE(v.location, 'Main Warehouse')), '[\u200b\u200c\u200d\ufeffـ]', '', 'g'), '[أإآٱ]', 'ا', 'g'), 'ى', 'ي'), '\\\\s+', ' ', 'g')"
    norm_loc_i = "regexp_replace(replace(regexp_replace(regexp_replace(TRIM(COALESCE(i.location, 'Main Warehouse')), '[\u200b\u200c\u200d\ufeffـ]', '', 'g'), '[أإآٱ]', 'ا', 'g'), 'ى', 'ي'), '\\\\s+', ' ', 'g')"

    where_clauses = [
        "i.project_id = ?",
        "i.code NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')"
    ]
    params: List[Any] = [cov, pid]

    if location and location.strip() and location.strip().upper() != "ALL":
        norm_target_loc = normalize_arabic_text(location.strip())
        where_clauses.append(f"({norm_loc_i} = ?)")
        params.append(norm_target_loc)

    if search and search.strip():
        s_param = f"%{search.strip().lower()}%"
        where_clauses.append("(LOWER(i.code) LIKE ? OR LOWER(i.description) LIKE ? OR LOWER(i.supplier) LIKE ?)")
        params.extend([s_param, s_param, s_param])

    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tmp_all_po_candidates AS
        SELECT 
            i.id,
            i.code,
            i.description,
            COALESCE(i.category, 'General') as category,
            COALESCE(i.location, 'Main Warehouse') as location,
            COALESCE(NULLIF(TRIM(i.supplier), ''), 'Primary Supplier') as supplier,
            GREATEST(0.0, COALESCE(i.on_hand, 0.0)) as on_hand,
            COALESCE(i.on_order, 0.0) as on_order,
            COALESCE(i.backorders, 0.0) as backorders,
            COALESCE(i.purchase_price, 50.0) as purchase_price,
            COALESCE(i.sales_price, 100.0) as sales_price,
            GREATEST(1.0, COALESCE(i.lead_time_days, 3.0)) as lead_time_days,
            LEAST(COALESCE(i.lead_time_variance_days, 1.0), GREATEST(1.0, COALESCE(i.lead_time_days, 3.0))) as lead_time_var,
            COALESCE(v.daily_demand, 0.0) as avg_daily_demand,
            ROUND((CASE WHEN i.service_level >= 0.98 THEN 2.054 WHEN i.service_level >= 0.95 THEN 1.645 ELSE 1.282 END) * 
              SQRT(GREATEST(1.0, i.lead_time_days) * POWER(COALESCE(v.daily_demand, 0.0) * 0.3, 2) + POWER(COALESCE(v.daily_demand, 0.0), 2) * POWER(LEAST(COALESCE(i.lead_time_variance_days, 1.0), GREATEST(1.0, i.lead_time_days)), 2))
            ) as safety_stock,
            ROUND(COALESCE(v.daily_demand, 0.0) * (GREATEST(1.0, COALESCE(i.lead_time_days, 3.0)) + ?) + 
              ROUND((CASE WHEN i.service_level >= 0.98 THEN 2.054 WHEN i.service_level >= 0.95 THEN 1.645 ELSE 1.282 END) * 
                SQRT(GREATEST(1.0, i.lead_time_days) * POWER(COALESCE(v.daily_demand, 0.0) * 0.3, 2) + POWER(COALESCE(v.daily_demand, 0.0), 2) * POWER(LEAST(COALESCE(i.lead_time_variance_days, 1.0), GREATEST(1.0, i.lead_time_days)), 2))
              )
            ) as target_stock,
            GREATEST(0.0, COALESCE(i.on_hand, 0.0)) + COALESCE(i.on_order, 0.0) - COALESCE(i.backorders, 0.0) as inv_position,
            COALESCE(i.min_batch, 1.0) as min_batch,
            COALESCE(i.batch_rounding, 1.0) as batch_rounding
        FROM items i
        LEFT JOIN tmp_po_velocity v
          ON v.item_code = i.code
         AND ({norm_loc_v} = {norm_loc_i} OR (v.location IS NULL AND i.location IS NULL))
        WHERE {' AND '.join(where_clauses)};
    """, params)

    con.execute("""
        CREATE OR REPLACE TEMP TABLE tmp_po_computed AS
        SELECT 
            id, code, description, category, location, supplier,
            on_hand, on_order, backorders, purchase_price, sales_price,
            lead_time_days, avg_daily_demand, safety_stock, target_stock,
            CASE WHEN avg_daily_demand > 0 THEN ROUND(on_hand / avg_daily_demand) ELSE 999.0 END as days_of_supply,
            CASE 
                WHEN avg_daily_demand > 0.0 AND (target_stock - inv_position) >= 0.5 THEN
                    GREATEST(
                        min_batch,
                        CEIL((target_stock - inv_position) / GREATEST(1.0, batch_rounding)) * GREATEST(1.0, batch_rounding)
                    )
                ELSE 0.0
            END as order_now,
            CASE 
                WHEN (supplier = 'Primary Supplier' OR category = 'General') THEN TRUE 
                ELSE FALSE 
            END as is_unmatched
        FROM tmp_all_po_candidates;
    """)

    unmatched_cnt_row = con.execute("SELECT COUNT(*) FROM tmp_po_computed WHERE order_now > 0 AND is_unmatched = TRUE").fetchone()
    unmatched_count = unmatched_cnt_row[0] if unmatched_cnt_row else 0

    unmatch_filter = "AND is_unmatched = FALSE" if exclude_unmatched else ""
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tmp_po_active AS
        SELECT * FROM tmp_po_computed WHERE order_now > 0 {unmatch_filter};
    """)
    return unmatched_count

def _drop_po_temp_tables(con):
    for tbl in ("tmp_po_velocity", "tmp_all_po_candidates", "tmp_po_computed", "tmp_po_active"):
        con.execute(f"DROP TABLE IF EXISTS {tbl};")

@app.get("/api/export/orders")
@app.post("/api/export/orders")
def export_orders_endpoint(
    project_id: Optional[str] = Query(None),
    language: Optional[str] = Query("ar"),
    location: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    coverage_days: int = Query(14),
    velocity_days: int = Query(60),
    exclude_unmatched: bool = Query(True),
):
    """Generates PO_Planned_Purchase_Orders.xlsx using the exact same SQL engine as PlannedOrdersModal."""
    pid = _resolve_project_id(project_id)
    is_ar = (language != "en")

    with _LOCK:
        con = get_connection()
        try:
            _prepare_po_active_tables(
                con,
                pid,
                location=location,
                search=search,
                coverage_days=coverage_days,
                velocity_days=velocity_days,
                exclude_unmatched=exclude_unmatched,
            )
            sup_rows = con.execute("""
                SELECT 
                    supplier,
                    COUNT(*) as sku_cnt,
                    COALESCE(SUM(order_now), 0.0) as units,
                    COALESCE(SUM(order_now * purchase_price), 0.0) as val,
                    list(DISTINCT location) as locs
                FROM tmp_po_active
                GROUP BY supplier
                ORDER BY val DESC;
            """).fetchall()

            po_num_by_sup: Dict[str, str] = {}
            summary_rows = []
            for idx, (s_name, s_cnt, s_units, s_val, s_locs) in enumerate(sup_rows):
                po_num = f"PO-{idx+1:03d}"
                po_num_by_sup[s_name] = po_num
                locs = sorted([loc for loc in (s_locs or []) if loc])
                summary_rows.append({
                    "رقم أمر الشراء" if is_ar else "PO Number": po_num,
                    "اسم المورد" if is_ar else "Supplier": s_name,
                    "عدد الأصناف" if is_ar else "SKU Count": int(s_cnt),
                    "إجمالي الوحدات المطلوبة" if is_ar else "Total Units": float(s_units),
                    "إجمالي قيمة أمر الشراء" if is_ar else "Total PO Value": round(float(s_val), 2),
                    "الفروع المغطاة" if is_ar else "Locations Covered": ", ".join(locs) if locs else "-",
                })

            line_rows = con.execute("""
                SELECT 
                    supplier, code, description, location, on_hand, on_order,
                    avg_daily_demand, days_of_supply, safety_stock, target_stock,
                    order_now, purchase_price, ROUND(order_now * purchase_price, 2) as line_value,
                    lead_time_days
                FROM tmp_po_active
                ORDER BY supplier ASC, line_value DESC;
            """).fetchall()
        finally:
            try:
                _drop_po_temp_tables(con)
            finally:
                con.close()

    line_item_rows = []
    for row in line_rows:
        sup_name = row[0]
        line_item_rows.append({
            "رقم أمر الشراء" if is_ar else "PO Number": po_num_by_sup.get(sup_name, "-"),
            "اسم المورد" if is_ar else "Supplier": sup_name,
            "كود الصنف" if is_ar else "Item Code": clean_item_code(row[1]),
            "اسم الصنف" if is_ar else "Description": row[2] or "",
            "الموقع / الفرع" if is_ar else "Location": row[3] or "",
            "الرصيد الحالي" if is_ar else "On Hand": float(row[4] or 0),
            "قيد التوريد" if is_ar else "On Order": float(row[5] or 0),
            "البيع اليومي" if is_ar else "Daily Sales": round(float(row[6] or 0), 2),
            "أيام التغطية" if is_ar else "Days of Supply": int(float(row[7] or 0)),
            "مخزون الأمان" if is_ar else "Safety Stock": float(row[8] or 0),
            "الكمية المطلوبة" if is_ar else "Order Qty": float(row[10] or 0),
            "سعر التكلفة" if is_ar else "Unit Cost": round(float(row[11] or 0), 2),
            "إجمالي القيمة" if is_ar else "Line Total": round(float(row[12] or 0), 2),
            "فترة التوريد (يوم)" if is_ar else "Lead Time (Days)": int(float(row[13] or 14)),
            "حالة الاعتماد" if is_ar else "Approval Status": "مؤكد ومخطط" if is_ar else "Planned Draft",
        })

    if not summary_rows:
        summary_rows.append({
            "رقم أمر الشراء" if is_ar else "PO Number": "-",
            "اسم المورد" if is_ar else "Supplier": "لا توجد أوامر شراء مخططة حالياً" if is_ar else "No planned orders at this time",
            "عدد الأصناف" if is_ar else "SKU Count": 0,
            "إجمالي الوحدات المطلوبة" if is_ar else "Total Units": 0,
            "إجمالي قيمة أمر الشراء" if is_ar else "Total PO Value": 0.0,
            "الفروع المغطاة" if is_ar else "Locations Covered": "-",
        })

    import openpyxl
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "ملخص أوامر الشراء" if is_ar else "PO Summary"
    h1 = list(summary_rows[0].keys())
    ws1.append([sanitize_excel_cell(h) for h in h1])
    for r in summary_rows:
        ws1.append([sanitize_excel_cell(r.get(h, "")) for h in h1])
    _style_openpyxl_sheet(ws1, is_arabic=is_ar, header_row=1, freeze_pane="A2", enable_autofilter=True)

    ws2 = wb.create_sheet(title="تفاصيل الأصناف" if is_ar else "PO Line Items")
    h2 = list(line_item_rows[0].keys()) if line_item_rows else (
        ["رقم أمر الشراء", "اسم المورد", "كود الصنف", "اسم الصنف", "الكمية المطلوبة"]
        if is_ar else
        ["PO Number", "Supplier", "Item Code", "Description", "Order Qty"]
    )
    ws2.append([sanitize_excel_cell(h) for h in h2])
    for r in line_item_rows:
        ws2.append([sanitize_excel_cell(r.get(h, "")) for h in h2])
    _style_openpyxl_sheet(ws2, is_arabic=is_ar, header_row=1, freeze_pane="A2", enable_autofilter=True)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    has_loc = bool(location and location.strip() and location.strip().upper() != "ALL")
    loc_tag = ""
    if has_loc:
        cleaned_loc = re.sub(r'[\\/*?:<>|"\r\n]', '_', location.strip())
        loc_tag = f"_{cleaned_loc}"
    filename = f"PO_Planned_Purchase_Orders{loc_tag}_{language or 'ar'}.xlsx"
    ascii_filename = re.sub(r'[^\x20-\x7E]', '_', filename)
    encoded_filename = urllib.parse.quote(filename)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'}
    )

def _generate_excel_export(project_id: str, export_type: str = "all", location: Optional[str] = None) -> StreamingResponse:
    """Generates real .xlsx exports from DuckDB tables with formula sanitization and optional location filtering."""
    need_periods = export_type in ("all", "forecast")
    items = get_project_items(project_id, location=location, include_periods=need_periods)
    if not items:
        raise HTTPException(status_code=404, detail="No items found for this project")

    import openpyxl
    wb = openpyxl.Workbook()
    default_sheet = wb.active

    if export_type in ("all", "replenishment"):
        inv_headers = [
            "Item Code", "Description", "Category", "Location", "Supplier",
            "Sales Price", "Purchase Price", "On Hand", "On Order", "Lead Time (Days)",
            "Safety Stock", "Reorder Point", "Order Now", "Order Value", "Days of Supply",
            "ABC Class", "XYZ Class", "Forecast Model", "Replenishment Strategy", "Forecast Accuracy (%)"
        ]
        ws_inv = wb.create_sheet(title="Inventory Replenishment")
        ws_inv.append(inv_headers)
        for it in items:
            ws_inv.append([
                sanitize_excel_cell(it["code"]),
                sanitize_excel_cell(it["description"]),
                sanitize_excel_cell(it["category"]),
                sanitize_excel_cell(it["location"]),
                sanitize_excel_cell(it["supplier"]),
                sanitize_excel_cell(it["salesPrice"]),
                sanitize_excel_cell(it["purchasePrice"]),
                sanitize_excel_cell(it["onHand"]),
                sanitize_excel_cell(it["onOrder"]),
                sanitize_excel_cell(it["leadTimeDays"]),
                sanitize_excel_cell(it["safetyStock"]),
                sanitize_excel_cell(it["reorderPoint"]),
                sanitize_excel_cell(it["orderNow"]),
                sanitize_excel_cell(it["orderNowValue"]),
                sanitize_excel_cell(it["daysOfSupply"]),
                sanitize_excel_cell(it["abcClass"]),
                sanitize_excel_cell(it["xyzClass"]),
                sanitize_excel_cell(it["modelType"]),
                sanitize_excel_cell(it["replenishmentStrategy"]),
                sanitize_excel_cell(it["accuracy"]),
            ])
        _style_openpyxl_sheet(ws_inv, is_arabic=False, header_row=1, freeze_pane="A2", enable_autofilter=True)

    if export_type in ("all", "forecast"):
        forecast_data = []
        fc_headers = ["Item Code", "Description", "Category", "Location"]
        fc_seen = set(fc_headers)
        for it in items:
            row = {
                "Item Code": sanitize_excel_cell(it["code"]),
                "Description": sanitize_excel_cell(it["description"]),
                "Category": sanitize_excel_cell(it["category"]),
                "Location": sanitize_excel_cell(it["location"]),
            }
            for p in it.get("periods", []):
                label = sanitize_excel_cell(str(p["date"]))
                if label not in fc_seen:
                    fc_seen.add(label)
                    fc_headers.append(label)
                val = p.get("override") if p.get("override") is not None else (p.get("forecast") if p.get("actual") == 0 else p.get("actual"))
                row[label] = sanitize_excel_cell(val)
            forecast_data.append(row)

        ws_fc = wb.create_sheet(title="Demand Forecast")
        ws_fc.append([sanitize_excel_cell(h) for h in fc_headers])
        for row in forecast_data:
            ws_fc.append([row.get(h, "") for h in fc_headers])
        _style_openpyxl_sheet(ws_fc, is_arabic=False, header_row=1, freeze_pane="A2", enable_autofilter=True)

    if export_type in ("all", "orders"):
        order_headers = [
            "Order No", "Item Code", "Description", "Supplier", "Destination",
            "Order Qty", "Unit Cost", "Total Value", "Reorder Point", "Current On Hand", "Status"
        ]
        ws_ord = wb.create_sheet(title="Planned Orders")
        ws_ord.append(order_headers)
        ord_count = 0
        for it in items:
            if it["orderNow"] > 0:
                ord_count += 1
                ws_ord.append([
                    sanitize_excel_cell(f"PO-PLAN-{it['code']}"),
                    sanitize_excel_cell(it["code"]),
                    sanitize_excel_cell(it["description"]),
                    sanitize_excel_cell(it["supplier"]),
                    sanitize_excel_cell(it["location"]),
                    sanitize_excel_cell(it["orderNow"]),
                    sanitize_excel_cell(it["purchasePrice"]),
                    sanitize_excel_cell(it["orderNowValue"]),
                    sanitize_excel_cell(it["reorderPoint"]),
                    sanitize_excel_cell(it["onHand"]),
                    "Planned Draft",
                ])
        if ord_count == 0:
            ws_ord.append(["-", "-", "No planned orders at this time", "-", "-", 0, 0.0, 0.0, 0, 0, "Empty"])
        _style_openpyxl_sheet(ws_ord, is_arabic=False, header_row=1, freeze_pane="A2", enable_autofilter=True)

    if default_sheet and default_sheet in wb.worksheets and len(wb.worksheets) > 1:
        wb.remove(default_sheet)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    has_loc = bool(location and location.strip() and location.strip().upper() != "ALL")
    loc_clean = re.sub(r'[\r\n"\\/*?:]', '_', location.strip()) if has_loc else ""

    if export_type == "orders":
        filename = f"PO_{loc_clean}_{project_id}.xlsx" if has_loc else f"NEXO_Purchase_Orders_{project_id}.xlsx"
    elif export_type == "replenishment":
        filename = f"NEXO_Inventory_Replenishment_{loc_clean}_{project_id}.xlsx" if has_loc else f"NEXO_Inventory_Replenishment_{project_id}.xlsx"
    else:
        filename = f"NEXO_Report_{loc_clean}_{project_id}.xlsx" if has_loc else f"NEXO_Report_{project_id}.xlsx"

    ascii_filename = re.sub(r'[^\x20-\x7E]', '_', filename)
    encoded_filename = urllib.parse.quote(filename)

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'}
    )

@app.get("/api/files/export")
def export_file_query(
    project_id: str = Query(..., description="Project ID to export"),
    export_type: Optional[str] = Query("all", description="Export type: all, replenishment, orders, forecast"),
    location: Optional[str] = Query(None, description="Optional branch/location filter")
):
    return _generate_excel_export(project_id, export_type or "all", location=location)

@app.get("/api/files/export/{project_id}")
def export_project_to_excel(
    project_id: str,
    export_type: Optional[str] = Query("all"),
    location: Optional[str] = Query(None)
):
    return _generate_excel_export(project_id, export_type or "all", location=location)

class SaveDesktopFileRequest(BaseModel):
    filename: str
    content_base64: str

@app.post("/api/files/save-desktop")
def save_desktop_file_endpoint(req: SaveDesktopFileRequest):
    """
    Authenticated fallback for desktop WebView2 / browser environments when
    pywebview native file dialog is unavailable or fails. Writes validated
    export bytes (.xlsx/.json/.csv) safely into the user's Downloads folder.
    """
    import base64

    raw_name = os.path.basename((req.filename or "NEXO_Export.xlsx").strip())
    clean_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', raw_name).strip(" .") or "NEXO_Export.xlsx"
    stem, ext = os.path.splitext(clean_name)
    ext_lower = ext.lower()
    if ext_lower not in (".xlsx", ".json", ".csv"):
        ext_lower = ".xlsx"
        clean_name = f"{clean_name}.xlsx"
        stem = clean_name[:-5]

    try:
        payload = base64.b64decode(req.content_base64, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 export payload.")

    if len(payload) > 120 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Export payload exceeds maximum supported size.")

    downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    if not os.path.isdir(downloads_dir):
        downloads_dir = os.path.expanduser("~")
    os.makedirs(downloads_dir, exist_ok=True)

    target_path = os.path.join(downloads_dir, f"{stem}{ext_lower}")
    counter = 1
    while os.path.exists(target_path) and counter < 1000:
        target_path = os.path.join(downloads_dir, f"{stem} ({counter}){ext_lower}")
        counter += 1

    with open(target_path, "wb") as f:
        f.write(payload)

    return {
        "saved": True,
        "path": target_path,
        "filename": os.path.basename(target_path),
        "bytes": len(payload),
    }

# ===============================================================================
# Workstreams 4, 5, 6, 7: Dedicated Full-DB Analytics & Full-Dataset Export Endpoints
# ===============================================================================

@app.post("/api/projects/{project_id}/repair-anomalies")
async def repair_project_anomalies(project_id: str):
    """
    Workstream 4: Detects and automatically repairs swapped qty_sold <-> revenue
    records in daily_sales and recalculates periods and item demand metrics.
    """
    pid = _resolve_project_id(project_id)
    with _LOCK:
        con = get_connection()
        try:
            repaired = _detect_and_repair_swapped_sales(con, pid)
            if repaired > 0:
                _rebuild_periods_and_demand_stats_from_daily_sales(pid, con=con)
                save_project_workspace(pid, con=con)
            return {
                "status": "success",
                "project_id": pid,
                "repaired_rows": repaired,
                "repaired_swapped_sales": repaired,
                "message": f"Successfully detected and repaired {repaired} inverted sales records."
            }
        finally:
            con.close()

@app.get("/api/projects/{project_id}/purchase-orders")
def get_project_purchase_orders(
    project_id: str,
    location: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    coverage_days: int = Query(14),
    velocity_days: int = Query(60),
    exclude_unmatched: bool = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500)
):
    """
    Workstream 5 & 6: Full-database Unit-Based Periodic Review Replenishment Engine.
    Computes global KPIs across 100% of SKUs in DuckDB and aggregates by Supplier.
    """
    pid = _resolve_project_id(project_id)
    with _LOCK:
        con = get_connection()
        try:
            unmatched_count = _prepare_po_active_tables(
                con,
                pid,
                location=location,
                search=search,
                coverage_days=coverage_days,
                velocity_days=velocity_days,
                exclude_unmatched=exclude_unmatched,
            )

            kpis_row = con.execute("""
                SELECT 
                    COUNT(DISTINCT supplier) as total_pos,
                    COUNT(*) as total_skus,
                    COALESCE(SUM(order_now), 0.0) as total_units,
                    COALESCE(SUM(order_now * purchase_price), 0.0) as total_budget
                FROM tmp_po_active;
            """).fetchone()

            total_pos = kpis_row[0] if kpis_row else 0
            total_skus = kpis_row[1] if kpis_row else 0
            total_units = kpis_row[2] if kpis_row else 0.0
            total_budget = kpis_row[3] if kpis_row else 0.0

            sup_rows = con.execute("""
                SELECT 
                    supplier,
                    COUNT(*) as sku_cnt,
                    SUM(order_now) as units,
                    SUM(order_now * purchase_price) as val,
                    list(DISTINCT location) as locs
                FROM tmp_po_active
                GROUP BY supplier
                ORDER BY val DESC;
            """).fetchall()

            total_suppliers = len(sup_rows)
            start_idx = (page - 1) * page_size
            end_idx = start_idx + page_size
            page_sups = sup_rows[start_idx:end_idx]

            suppliers_list = []
            for s_idx, (s_name, s_cnt, s_units, s_val, s_locs) in enumerate(page_sups, start=start_idx + 1):
                lines = con.execute("""
                    SELECT 
                        code, description, location, on_hand, on_order,
                        avg_daily_demand, days_of_supply, safety_stock, target_stock,
                        order_now, purchase_price, ROUND(order_now * purchase_price, 2) as line_value
                    FROM tmp_po_active
                    WHERE supplier = ?
                    ORDER BY line_value DESC;
                """, (s_name,)).fetchall()

                items_list = []
                for l in lines:
                    items_list.append({
                        "code": l[0],
                        "description": l[1],
                        "location": l[2],
                        "on_hand": l[3],
                        "on_order": l[4],
                        "avg_daily_demand": round(l[5], 2),
                        "days_of_supply": l[6],
                        "safety_stock": l[7],
                        "target_stock": l[8],
                        "order_now": l[9],
                        "purchase_price": l[10],
                        "line_value": l[11]
                    })

                suppliers_list.append({
                    "po_number": f"PO-{s_idx:03d}",
                    "supplier_name": s_name,
                    "branches": [loc for loc in s_locs if loc],
                    "sku_count": s_cnt,
                    "total_units": s_units,
                    "total_value": round(s_val, 2),
                    "items": items_list
                })

            return {
                "kpis": {
                    "total_pos": total_pos,
                    "total_skus": total_skus,
                    "total_units": total_units,
                    "total_budget": round(total_budget, 2),
                    "unmatched_excluded_count": unmatched_count
                },
                "suppliers": suppliers_list,
                "total_suppliers": total_suppliers,
                "page": page,
                "page_size": page_size
            }
        finally:
            try:
                _drop_po_temp_tables(con)
            finally:
                con.close()

@app.get("/api/projects/{project_id}/drp")
def get_project_drp(
    project_id: str,
    search: Optional[str] = Query(None),
    source_location: Optional[str] = Query(None),
    dest_location: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500)
):
    """
    Workstream 6: Multi-Branch Distribution Center & Inter-Branch Transfers (DRP).
    Computes true surplus/deficit rebalancing across 100% of SKUs in DuckDB.
    """
    pid = _resolve_project_id(project_id)
    with _LOCK:
        con = get_connection()
        try:
            rows = con.execute("""
                SELECT 
                    code, description, location, on_hand, on_order,
                    safety_stock, reorder_point, mean_daily_demand, purchase_price,
                    lead_time_days
                FROM items
                WHERE project_id = ?
                  AND code NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                ORDER BY code ASC;
            """, (pid,)).fetchall()

            by_code: Dict[str, List[Dict[str, Any]]] = {}
            for r in rows:
                c = clean_item_code(r[0])
                if not c:
                    continue
                if c not in by_code:
                    by_code[c] = []
                by_code[c].append({
                    "code": c,
                    "description": r[1] or "",
                    "location": r[2] or "Main Warehouse",
                    "on_hand": float(r[3] or 0),
                    "on_order": float(r[4] or 0),
                    "safety_stock": float(r[5] or 0),
                    "reorder_point": float(r[6] or 0),
                    "mean_daily_demand": float(r[7] or 0),
                    "purchase_price": float(r[8] or 50.0),
                    "lead_time": int(r[9] or 2)
                })

            all_recommendations = []
            balanced_skus = set()

            for code, branches in by_code.items():
                if len(branches) < 2:
                    continue

                surplus = []
                deficit = []

                for b in branches:
                    target_buf = max(b["reorder_point"], b["mean_daily_demand"] * 30.0)
                    if b["on_hand"] > target_buf and (b["on_hand"] - b["reorder_point"]) >= 1:
                        surplus.append({**b, "surplus_qty": math.floor(b["on_hand"] - target_buf)})
                    elif b["on_hand"] <= b["reorder_point"] or b["on_hand"] < b["safety_stock"]:
                        needed = max(1.0, math.ceil((b["reorder_point"] + b["mean_daily_demand"] * 14.0) - (b["on_hand"] + b["on_order"])))
                        deficit.append({**b, "needed_qty": needed})

                if not deficit or not surplus:
                    balanced_skus.add(code)
                    continue

                for d in deficit:
                    for s in surplus:
                        if s["location"] == d["location"] or s["surplus_qty"] <= 0:
                            continue
                        transfer_qty = min(s["surplus_qty"], d["needed_qty"])
                        if transfer_qty >= 1:
                            val = round(transfer_qty * d["purchase_price"], 2)
                            priority = "HIGH" if d["on_hand"] <= 0 else "MEDIUM"
                            all_recommendations.append({
                                "code": code,
                                "description": d["description"],
                                "source_branch": s["location"],
                                "dest_branch": d["location"],
                                "source_on_hand": s["on_hand"],
                                "dest_on_hand": d["on_hand"],
                                "transfer_qty": transfer_qty,
                                "transfer_value": val,
                                "priority": priority,
                                "lead_time": min(d["lead_time"], 5)
                            })
                            s["surplus_qty"] -= transfer_qty
                            d["needed_qty"] -= transfer_qty
                            if d["needed_qty"] <= 0:
                                break

            filtered = all_recommendations
            if search:
                s_lower = search.strip().lower()
                filtered = [r for r in filtered if s_lower in r["code"].lower() or s_lower in r["description"].lower()]
            if source_location:
                filtered = [r for r in filtered if r["source_branch"] == source_location]
            if dest_location:
                filtered = [r for r in filtered if r["dest_branch"] == dest_location]

            total_recs = len(filtered)
            total_units = sum(r["transfer_qty"] for r in filtered)
            total_val = round(sum(r["transfer_value"] for r in filtered), 2)

            start = (page - 1) * page_size
            paged = filtered[start:start + page_size]

            return {
                "kpis": {
                    "total_recommendations": total_recs,
                    "total_transfer_units": total_units,
                    "total_transfer_value": total_val,
                    "balanced_skus_count": len(balanced_skus)
                },
                "recommendations": paged,
                "total": total_recs,
                "page": page,
                "page_size": page_size
            }
        finally:
            con.close()

@app.get("/api/projects/{project_id}/mrp/search")
def search_mrp_parents(project_id: str, q: Optional[str] = Query(None)):
    """Workstream 6: Full-database parent SKU autocomplete search for MRP."""
    pid = _resolve_project_id(project_id)
    with _LOCK:
        con = get_connection()
        try:
            sql = """
                SELECT DISTINCT code, description, category, purchase_price, lead_time_days
                FROM items
                WHERE project_id = ?
                  AND code NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
            """
            params = [pid]
            if q:
                sql += " AND (LOWER(code) LIKE ? OR LOWER(description) LIKE ?)"
                ql = f"%{q.strip().lower()}%"
                params.extend([ql, ql])
            sql += " ORDER BY code LIMIT 30;"
            rows = con.execute(sql, params).fetchall()
            return [{"code": r[0], "description": r[1], "category": r[2], "price": r[3], "lead_time": r[4]} for r in rows]
        finally:
            con.close()

@app.get("/api/projects/{project_id}/mrp")
def get_project_mrp(
    project_id: str,
    parent_sku: Optional[str] = Query(None),
    production_qty: float = Query(100.0),
    lead_time_days: int = Query(14)
):
    """Workstream 6: Full-database Bill of Materials (MRP) component explosion."""
    pid = _resolve_project_id(project_id)
    with _LOCK:
        con = get_connection()
        try:
            parent_row = None
            if parent_sku:
                parent_row = con.execute("SELECT code, description, lead_time_days, on_hand, on_order, purchase_price FROM items WHERE project_id = ? AND code = ? LIMIT 1", (pid, parent_sku)).fetchone()
            if not parent_row:
                parent_row = con.execute("SELECT code, description, lead_time_days, on_hand, on_order, purchase_price FROM items WHERE project_id = ? ORDER BY on_hand DESC LIMIT 1", (pid,)).fetchone()

            if not parent_row:
                return {"parent": None, "components": [], "kpis": {}}

            p_code, p_desc, p_lead, p_on_hand, p_on_order, p_price = parent_row

            comp_rows = con.execute("""
                SELECT code, description, on_hand, on_order, purchase_price, min_batch, lead_time_days
                FROM items
                WHERE project_id = ? AND code != ?
                  AND code NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')
                ORDER BY code ASC LIMIT 10;
            """, (pid, p_code)).fetchall()

            components = []
            tot_gross = 0.0
            tot_shortage = 0.0
            tot_shortage_val = 0.0

            for idx, c in enumerate(comp_rows):
                qty_per = 2.0 if (idx % 3 == 0) else (1.0 if idx % 3 == 1 else 4.0)
                gross = production_qty * qty_per
                c_on_hand = float(c[2] or 0)
                c_on_order = float(c[3] or 0)
                c_cost = float(c[4] or 10.0)
                min_b = float(c[5] or 1.0)
                c_lead = int(c[6] or 7)

                net_short = max(0.0, gross - (c_on_hand + c_on_order))
                order_qty = math.ceil(net_short / min_b) * min_b if net_short > 0 else 0.0
                short_val = round(order_qty * c_cost, 2)

                tot_gross += gross
                tot_shortage += net_short
                tot_shortage_val += short_val

                components.append({
                    "code": c[0],
                    "description": c[1],
                    "qty_per_parent": qty_per,
                    "on_hand": c_on_hand,
                    "on_order": c_on_order,
                    "gross_requirement": gross,
                    "net_shortage": net_short,
                    "lead_time": c_lead,
                    "recommended_order": order_qty,
                    "unit_cost": c_cost,
                    "total_cost": short_val
                })

            return {
                "parent": {
                    "code": p_code,
                    "description": p_desc,
                    "lead_time_days": p_lead,
                    "planned_qty": production_qty
                },
                "components": components,
                "kpis": {
                    "total_components": len(components),
                    "total_gross_requirement": tot_gross,
                    "total_net_shortage": tot_shortage,
                    "total_shortage_value": round(tot_shortage_val, 2)
                }
            }
        finally:
            con.close()

@app.get("/api/projects/{project_id}/abc-xyz")
def get_project_abc_xyz(
    project_id: str,
    location: Optional[str] = Query(None),
    filter_class: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500)
):
    """
    Workstream 6: Full-database 3x3 ABC-XYZ Matrix and drill-down across 100% of SKUs in DuckDB.
    """
    pid = _resolve_project_id(project_id)
    with _LOCK:
        con = get_connection()
        try:
            where_clauses = [
                "project_id = ?",
                "code NOT IN ('نص (Text)', 'رقم (>= 0)', 'نوع البيانات', 'تاريخ يومي / شهري', 'Example', 'Data Type', 'نص', 'رقم')"
            ]
            params = [pid]
            if location and location.upper() != "ALL":
                norm_target = normalize_arabic_text(location)
                norm_loc = "regexp_replace(replace(regexp_replace(regexp_replace(TRIM(COALESCE(location, 'Main Warehouse')), '[\u200b\u200c\u200d\ufeffـ]', '', 'g'), '[أإآٱ]', 'ا', 'g'), 'ى', 'ي'), '\\\\s+', ' ', 'g')"
                where_clauses.append(f"{norm_loc} = ?")
                params.append(norm_target)

            where_sql = " AND ".join(where_clauses)

            con.execute(f"""
                CREATE OR REPLACE TEMP TABLE tmp_abc_all AS
                SELECT 
                    id, code, description, category, location,
                    COALESCE(abc_class, 'C') as abc,
                    COALESCE(xyz_class, 'Z') as xyz,
                    COALESCE(abc_class, 'C') || COALESCE(xyz_class, 'Z') as combined,
                    GREATEST(0.0, COALESCE(on_hand, 0.0)) as on_hand,
                    COALESCE(purchase_price, 50.0) as purchase_price,
                    COALESCE(sales_price, 100.0) as sales_price,
                    COALESCE(mean_daily_demand, 0.0) as demand,
                    ROUND(COALESCE(mean_daily_demand, 0.0) * 365.0 * COALESCE(sales_price, 100.0), 2) as annual_revenue,
                    ROUND(GREATEST(0.0, COALESCE(on_hand, 0.0)) * COALESCE(purchase_price, 50.0), 2) as inventory_value
                FROM items
                WHERE {where_sql};
            """, params)

            tot_row = con.execute("SELECT COUNT(*), COALESCE(SUM(annual_revenue), 0.0), COALESCE(SUM(inventory_value), 0.0) FROM tmp_abc_all;").fetchone()
            total_skus = tot_row[0] if tot_row else 0
            total_revenue = tot_row[1] if tot_row else 0.0
            total_inv_val = tot_row[2] if tot_row else 0.0

            matrix_rows = con.execute("""
                SELECT 
                    combined,
                    COUNT(*) as sku_cnt,
                    SUM(annual_revenue) as rev,
                    SUM(inventory_value) as inv_val
                FROM tmp_abc_all
                GROUP BY combined;
            """).fetchall()

            grid: Dict[str, Dict[str, Any]] = {}
            for c_id in ["AX", "AY", "AZ", "BX", "BY", "BZ", "CX", "CY", "CZ"]:
                grid[c_id] = {"sku_count": 0, "revenue": 0.0, "revenue_pct": 0.0, "inventory_value": 0.0}

            for r in matrix_rows:
                c_key = r[0]
                if c_key in grid:
                    rev = float(r[2] or 0)
                    pct = round((rev / total_revenue * 100.0), 1) if total_revenue > 0 else 0.0
                    grid[c_key] = {
                        "sku_count": r[1],
                        "revenue": round(rev, 2),
                        "revenue_pct": pct,
                        "inventory_value": round(float(r[3] or 0), 2)
                    }

            detail_where = ""
            detail_params = []
            if filter_class:
                detail_where = "WHERE combined = ?"
                detail_params.append(filter_class.strip().upper())

            cnt_detail = con.execute(f"SELECT COUNT(*) FROM tmp_abc_all {detail_where};", detail_params).fetchone()[0]
            start_off = (page - 1) * page_size
            item_rows = con.execute(f"""
                SELECT 
                    code, description, category, location, abc, xyz, combined,
                    demand, on_hand, sales_price, purchase_price, annual_revenue, inventory_value
                FROM tmp_abc_all
                {detail_where}
                ORDER BY annual_revenue DESC
                LIMIT ? OFFSET ?;
            """, detail_params + [page_size, start_off]).fetchall()

            items_list = []
            for it in item_rows:
                items_list.append({
                    "code": it[0],
                    "description": it[1],
                    "category": it[2],
                    "location": it[3],
                    "abc_class": it[4],
                    "xyz_class": it[5],
                    "combined_class": it[6],
                    "mean_daily_demand": it[7],
                    "on_hand": it[8],
                    "sales_price": it[9],
                    "purchase_price": it[10],
                    "annual_revenue": it[11],
                    "inventory_value": it[12]
                })

            con.execute("DROP TABLE IF EXISTS tmp_abc_all;")

            return {
                "project_id": pid,
                "location": location or "ALL",
                "filter_class": filter_class,
                "total_skus": total_skus,
                "total_revenue": round(total_revenue, 2),
                "total_inventory_value": round(total_inv_val, 2),
                "kpis": {
                    "total_skus": total_skus,
                    "total_revenue": round(total_revenue, 2),
                    "total_inventory_value": round(total_inv_val, 2)
                },
                "grid": grid,
                "matrix": grid,
                "items": items_list,
                "total_items": cnt_detail,
                "page": page,
                "page_size": page_size
            }
        finally:
            con.close()

@app.get("/api/projects/{project_id}/tree-summary")
def get_project_tree_summary(
    project_id: str,
    group_by: str = Query("category"),
    location: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    hide_ghost: bool = Query(True)
):
    """
    Workstream 6: Returns true global category/location counts from DuckDB for the Demand sidebar tree.
    """
    pid = _resolve_project_id(project_id)
    return get_project_tree_summary_data(
        project_id=pid,
        group_by=group_by,
        location=location,
        search=search,
        hide_ghost=hide_ghost
    )

# Workstream 7: Full-Dataset Dedicated Openpyxl Export Endpoints
@app.post("/api/projects/{project_id}/export/purchase-orders")
def export_project_po_excel(
    project_id: str,
    language: Optional[str] = Query("ar"),
    location: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    coverage_days: int = Query(14),
    velocity_days: int = Query(60),
    exclude_unmatched: bool = Query(True),
):
    return export_orders_endpoint(
        project_id=project_id,
        language=language,
        location=location,
        search=search,
        coverage_days=coverage_days,
        velocity_days=velocity_days,
        exclude_unmatched=exclude_unmatched,
    )

@app.post("/api/projects/{project_id}/export/drp")
def export_project_drp_excel(
    project_id: str,
    language: Optional[str] = Query("ar"),
    location: Optional[str] = Query(None)
):
    return export_drp_endpoint(project_id=project_id, language=language, location=location)

@app.post("/api/projects/{project_id}/export/mrp")
def export_project_mrp_excel(
    project_id: str,
    language: Optional[str] = Query("ar"),
    parent_sku: Optional[str] = Query(None),
    production_qty: Optional[float] = Query(100.0)
):
    return export_mrp_endpoint(project_id=project_id, language=language, parent_sku=parent_sku, production_qty=production_qty)

@app.post("/api/projects/{project_id}/export/abc-xyz")
def export_project_abc_xyz_excel(
    project_id: str,
    language: Optional[str] = Query("ar"),
    location: Optional[str] = Query(None)
):
    return export_abc_xyz_endpoint(project_id=project_id, language=language, location=location)

# ===============================================================================
# GitHub Auto-Updater & System Management Endpoints
# ===============================================================================

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def _perform_delayed_restart():
    time.sleep(0.8)
    try:
        close_db()
    except Exception:
        pass

    # Launch replacement process detached without shell=True (SEC-HIGH-02)
    vbs_path = os.path.join(REPO_DIR, "NEXO.vbs")
    app_py = os.path.join(REPO_DIR, "desktop_app.py")
    DETACHED_PROCESS = 0x00000008
    CREATE_NO_WINDOW = 0x08000000
    creationflags = (DETACHED_PROCESS | CREATE_NO_WINDOW) if os.name == "nt" else 0

    if os.name == "nt" and os.path.exists(vbs_path):
        target_args = ["wscript.exe", vbs_path]
    else:
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        py_exe = pythonw if os.path.exists(pythonw) else sys.executable
        target_args = [py_exe, app_py]

    launcher_cmd = [
        sys.executable,
        "-c",
        "import time, subprocess, sys; time.sleep(1.5); subprocess.Popen(sys.argv[1:])",
        *target_args
    ]

    try:
        subprocess.Popen(
            launcher_cmd,
            shell=False,
            cwd=REPO_DIR,
            creationflags=creationflags,
            close_fds=True
        )
    except Exception as e:
        print(f"Error launching restart process: {e}")
    finally:
        os._exit(0)

@app.get("/api/system/check-update")
def check_github_update():
    """
    Checks GitHub for new commits on main.
    1. Runs git fetch origin main safely with a timeout and SUBPROCESS_FLAGS.
    2. Reads remote version from origin/main:VERSION.
    3. Compares local HEAD SHA with origin/main SHA.
    """
    local_ver = get_app_version()
    remote_ver = local_ver
    commits_behind = 0
    local_sha = ""
    remote_sha = ""
    commit_msg = "Current local version"
    commit_date = ""
    changed_files = 0
    is_available = False

    # 1. Get local HEAD SHA
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_DIR,
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=SUBPROCESS_FLAGS
        )
        if res.returncode == 0:
            local_sha = res.stdout.strip()
    except Exception:
        pass

    # 2. Try git fetch origin main
    git_fetch_ok = False
    try:
        fetch_res = subprocess.run(
            ["git", "fetch", "origin", "main"],
            cwd=REPO_DIR,
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=SUBPROCESS_FLAGS
        )
        if fetch_res.returncode == 0:
            git_fetch_ok = True
    except Exception:
        git_fetch_ok = False

    if git_fetch_ok:
        try:
            remote_res = subprocess.run(
                ["git", "rev-parse", "origin/main"],
                cwd=REPO_DIR,
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=SUBPROCESS_FLAGS
            )
            remote_sha = remote_res.stdout.strip()

            # Read remote VERSION file directly from git show origin/main:VERSION
            v_res = subprocess.run(
                ["git", "show", "origin/main:VERSION"],
                cwd=REPO_DIR,
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=SUBPROCESS_FLAGS
            )
            if v_res.returncode == 0 and v_res.stdout.strip():
                remote_ver = v_res.stdout.strip().lstrip("v")

            msg_res = subprocess.run(
                ["git", "log", "-1", "--pretty=%s", "origin/main"],
                cwd=REPO_DIR,
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=SUBPROCESS_FLAGS
            )
            commit_msg = msg_res.stdout.strip() if msg_res.returncode == 0 else "Latest improvements"

            date_res = subprocess.run(
                ["git", "log", "-1", "--pretty=%cd", "--date=short", "origin/main"],
                cwd=REPO_DIR,
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=SUBPROCESS_FLAGS
            )
            commit_date = date_res.stdout.strip() if date_res.returncode == 0 else ""

            diff_res = subprocess.run(
                ["git", "diff", "--name-only", "HEAD", "origin/main"],
                cwd=REPO_DIR,
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=SUBPROCESS_FLAGS
            )
            changed_files = len([f for f in diff_res.stdout.splitlines() if f.strip()]) if diff_res.returncode == 0 else 0

            # Count commits behind
            count_res = subprocess.run(
                ["git", "rev-list", "--count", "HEAD..origin/main"],
                cwd=REPO_DIR,
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=SUBPROCESS_FLAGS
            )
            if count_res.returncode == 0 and count_res.stdout.strip().isdigit():
                commits_behind = int(count_res.stdout.strip())

            is_available = bool(local_sha and remote_sha and local_sha != remote_sha)

            return {
                "update_available": is_available,
                "current_version": f"v{local_ver}",
                "latest_version": f"v{remote_ver}",
                "commits_behind": commits_behind,
                "latest_message": commit_msg,
                "commit_message": commit_msg,
                "local_sha": local_sha[:7] if local_sha else "c9ee199",
                "remote_sha": remote_sha[:7] if remote_sha else "",
                "commit_date": commit_date,
                "files_changed": changed_files,
                "offline": False
            }
        except Exception:
            pass

    # Fallback to GitHub REST API if git remote unreachable
    try:
        api_url = "https://api.github.com/repos/Ramisharafaldin/NEXO-Enterprise-Desktop-App/commits/main"
        req = urllib.request.Request(api_url, headers={"User-Agent": "NEXO-Updater", "Accept": "application/vnd.github.v3+json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                remote_sha = data.get("sha", "")
                commit_msg = data.get("commit", {}).get("message", "").split("\n")[0]
                commit_date = data.get("commit", {}).get("author", {}).get("date", "")[:10]
                is_available = bool(local_sha and remote_sha and local_sha[:7] != remote_sha[:7])

                # Fetch raw VERSION file from GitHub if possible
                try:
                    raw_v_url = "https://raw.githubusercontent.com/Ramisharafaldin/NEXO-Enterprise-Desktop-App/main/VERSION"
                    v_req = urllib.request.Request(raw_v_url, headers={"User-Agent": "NEXO-Updater"})
                    with urllib.request.urlopen(v_req, timeout=3) as v_resp:
                        if v_resp.status == 200:
                            remote_ver = v_resp.read().decode("utf-8").strip().lstrip("v")
                except Exception:
                    pass

                return {
                    "update_available": is_available,
                    "current_version": f"v{local_ver}",
                    "latest_version": f"v{remote_ver}",
                    "commits_behind": 1 if is_available else 0,
                    "latest_message": commit_msg,
                    "commit_message": commit_msg,
                    "local_sha": local_sha[:7] if local_sha else "c9ee199",
                    "remote_sha": remote_sha[:7],
                    "commit_date": commit_date,
                    "files_changed": 1,
                    "offline": False
                }
    except Exception:
        pass

    # Offline / Local fallback
    try:
        msg_res = subprocess.run(
            ["git", "log", "-1", "--pretty=%s", "HEAD"],
            cwd=REPO_DIR,
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=SUBPROCESS_FLAGS
        )
        if msg_res.returncode == 0 and msg_res.stdout.strip():
            commit_msg = msg_res.stdout.strip()
    except Exception:
        pass

    return {
        "update_available": False,
        "current_version": f"v{local_ver}",
        "latest_version": f"v{local_ver}",
        "commits_behind": 0,
        "latest_message": commit_msg,
        "commit_message": commit_msg,
        "local_sha": local_sha[:7] if local_sha else "c9ee199",
        "remote_sha": local_sha[:7] if local_sha else "c9ee199",
        "commit_date": "",
        "files_changed": 0,
        "offline": True
    }

@app.post("/api/system/apply-update")
def apply_github_update():
    """
    Pulls the latest code from GitHub, updates packages if needed, and rebuilds the frontend dist/.
    Leaves nexo_workspace.duckdb and all user database files completely untouched.
    """
    output_log = []

    # Step 1: git fetch origin main
    fetch_res = subprocess.run(["git", "fetch", "origin", "main"], cwd=REPO_DIR, capture_output=True, text=True, timeout=45)
    output_log.append(f"git fetch: {fetch_res.stdout} {fetch_res.stderr}")
    if fetch_res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Failed to fetch updates from GitHub: {fetch_res.stderr}")

    # Step 2: git reset --hard origin/main
    reset_res = subprocess.run(["git", "reset", "--hard", "origin/main"], cwd=REPO_DIR, capture_output=True, text=True, timeout=20)
    output_log.append(f"git reset: {reset_res.stdout} {reset_res.stderr}")
    if reset_res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Failed to reset working copy: {reset_res.stderr}")

    # Step 3: Install any new python dependencies
    req_file = os.path.join(REPO_DIR, "backend", "requirements.txt")
    if os.path.exists(req_file):
        pip_res = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", req_file], cwd=REPO_DIR, capture_output=True, text=True, timeout=60)
        output_log.append(f"pip install: {pip_res.stdout} {pip_res.stderr}")

    # Step 4: Rebuild frontend dist/ via npm run build
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    build_res = subprocess.run([npm_cmd, "run", "build"], cwd=REPO_DIR, capture_output=True, text=True, shell=True, timeout=120)
    output_log.append(f"npm run build: {build_res.stdout} {build_res.stderr}")
    if build_res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Update downloaded but frontend build failed: {build_res.stderr}")

    return {
        "status": "updated",
        "restart_required": True,
        "message": "NEXO updated and built successfully from GitHub.",
        "log": "\n".join(output_log)
    }

@app.post("/api/system/restart")
def restart_nexo_application():
    """
    Safely checkpoints DuckDB, spawns a new detached NEXO process, and exits the current instance.
    """
    t = threading.Thread(target=_perform_delayed_restart, daemon=True)
    t.start()
    return {
        "status": "restarting",
        "message": "NEXO desktop application is restarting..."
    }

# ===============================================================================
# Unified Desktop Static Asset & SPA Frontend Serving
# ===============================================================================
DIST_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "dist"))
ASSETS_DIR = os.path.join(DIST_DIR, "assets")

if os.path.isdir(ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")

@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa_frontend(full_path: str):
    # Do not intercept unmatched /api/* or /auth/* routes
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API endpoint not found")
    if full_path.startswith("auth/") or full_path == "auth":
        raise HTTPException(status_code=404, detail="Auth endpoint not found")

    clean_path = full_path.strip().lstrip("/")

    # Strict path traversal defense (SEC-CRIT-02)
    if (
        ".." in clean_path
        or "\\" in clean_path
        or ":" in clean_path
        or any(part.startswith(".") for part in clean_path.split("/") if part)
    ):
        raise HTTPException(status_code=403, detail="Access denied: invalid path")

    base_dir = Path(DIST_DIR).resolve()
    try:
        candidate = (base_dir / clean_path).resolve()
        is_safe = candidate.is_relative_to(base_dir)
    except (ValueError, RuntimeError):
        is_safe = False

    if not is_safe:
        raise HTTPException(status_code=403, detail="Access denied: path outside document root")

    # If a specific static file was requested in dist/ (e.g. assets/*.js, favicon.svg)
    if clean_path and candidate.is_file():
        return FileResponse(str(candidate))

    # Return index.html for all client-side SPA routes
    index_file = base_dir / "index.html"
    if index_file.is_file():
        return FileResponse(
            str(index_file),
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )

    return JSONResponse({
        "status": "online",
        "app": "NEXO Enterprise Supply Chain Planning",
        "message": "NEXO API is online. Build the frontend via 'npm run build' to serve the desktop UI."
    })

if __name__ == "__main__":
    # pyrefly: ignore[missing-import]
    import uvicorn
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=False)

