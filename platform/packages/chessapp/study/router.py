from fastapi import APIRouter

from chessapp.study.routers.admin import router as admin_router
from chessapp.study.routers.profile import router as profile_router
from chessapp.study.routers.public import router as public_router

router = APIRouter()
router.include_router(public_router)
router.include_router(admin_router)
router.include_router(profile_router)
