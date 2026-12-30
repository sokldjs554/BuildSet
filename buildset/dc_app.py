"""Isolated local demo, same router as the Workstation."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from .dc_review import router

app = FastAPI(title="BuildSet DC")
app.include_router(router)


@app.get("/")
@app.get("/dc.html")
def page():
    return FileResponse(Path(__file__).resolve().parents[1] / "web/dc.html")


@app.get("/dc.js")
def script():
    return FileResponse(
        Path(__file__).resolve().parents[1] / "web/dc.js", media_type="text/javascript"
    )


@app.get("/dc.css")
def style():
    return FileResponse(
        Path(__file__).resolve().parents[1] / "web/dc.css", media_type="text/css"
    )
