from aiogram import Router
from .admin import admin_router
from .users import users_router
from .giveaways import giveaways_router
from .giveaways_manage import giveaways_manage_router

main_router = Router()

main_router.include_routers(
    admin_router,
    users_router,
    giveaways_router,
    giveaways_manage_router,
)
