"""Assemble the smaller dossier controllers in their original URL order."""

from fastapi import APIRouter
from .catalog import router as catalog
from .offline import router as offline
from .cases import router as cases

router = APIRouter()
router.include_router(catalog)
router.include_router(offline)
router.include_router(cases)
