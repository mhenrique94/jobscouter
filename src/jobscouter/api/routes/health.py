from importlib.metadata import PackageNotFoundError, version

from fastapi import APIRouter


router = APIRouter(tags=["health"])

try:
    ver = version("jobscouter")
except PackageNotFoundError:
    ver = "unknown"

@router.get("/health")
def health_get():
    return{
        "status": "ok",
        "version": ver}