from apscheduler.schedulers.asyncio import AsyncIOScheduler
from datetime import datetime
from aiogram import Bot
from aiogram.types import InputMediaPhoto
from aiogram.utils.keyboard import InlineKeyboardBuilder
import asyncio

from bot.database.models import get_engine, get_session_factory, init_db, Giveaway, Participation
from bot.database import db
from bot.handlers.giveaway_execution import execute_giveaway

engine = get_engine()
session_factory = get_session_factory(engine)
init_db(engine)

scheduler = AsyncIOScheduler()
_bot = None


def start_scheduler(bot):
    """Start the scheduler to check for giveaways to execute."""
    global _bot
    _bot = bot
    scheduler.add_job(
        check_giveaways,
        'interval',
        seconds=30,
        id='check_giveaways',
        name='Check for giveaways to execute'
    )
    scheduler.start()
    print("Scheduler started")


async def publish_giveaway(giveaway_id: int, bot: Bot):
    """Publish a scheduled giveaway to channels."""
    from bot.handlers.admin import _format_giveaway_message
    from bot.database.models import Participation

    session = get_session_factory(engine)()
    try:
        giveaway = session.query(Giveaway).filter(Giveaway.id == giveaway_id).first()
        if not giveaway:
            print(f"Giveaway {giveaway_id} not found")
            return

        # Get initial participant count
        participants_count = session.query(Participation).filter(
            Participation.giveaway_id == giveaway_id,
            Participation.removed_by_admin == False
        ).count()

        data = {
            "title": giveaway.title,
            "description": giveaway.description or "",
            "number_of_winners": giveaway.number_of_winners,
            "prizes": giveaway.prizes or [],
            "start_date": giveaway.start_date,
            "end_date": giveaway.end_date,
            "photos": giveaway.photos or [],
        }

        message_ids = []
        for channel_id in giveaway.channels_to_post:
            try:
                text = _format_giveaway_message(data, None)

                # Create keyboard with 2 buttons
                builder = InlineKeyboardBuilder()
                builder.button(
                    text="👇 Участвовать",
                    callback_data=f"participate_{giveaway.id}"
                )
                builder.button(
                    text=f"👥 Участвуют: {participants_count}",
                    callback_data=f"check_count_{giveaway.id}"
                )
                builder.adjust(1, 1)

                if data["photos"]:
                    if len(data["photos"]) == 1:
                        # Single photo - use send_photo
                        msg = await bot.send_photo(
                            chat_id=channel_id,
                            photo=data["photos"][0],
                            caption=text,
                            parse_mode="HTML",
                            reply_markup=builder.as_markup()
                        )
                        message_ids.append(msg.message_id)
                    else:
                        # Multiple photos - use send_media_group
                        media_group = []
                        for i, photo_file_id in enumerate(data["photos"]):
                            media = InputMediaPhoto(media=photo_file_id)
                            if i == 0:
                                media = media.model_copy(update={
                                    "caption": text,
                                    "parse_mode": "HTML",
                                })
                            media_group.append(media)

                        result = await bot.send_media_group(
                            chat_id=channel_id,
                            media=media_group
                        )
                        if result:
                            message_ids.append(result[0].message_id)
                            # Send buttons as a separate message
                            msg = await bot.send_message(
                                chat_id=channel_id,
                                text="👇 Нажмите кнопку для участия!",
                                reply_markup=builder.as_markup()
                            )
                            message_ids.append(msg.message_id)
                else:
                    msg = await bot.send_message(
                        chat_id=channel_id,
                        text=text,
                        reply_markup=builder.as_markup()
                    )
                    message_ids.append(msg.message_id)
            except Exception as e:
                print(f"Error publishing giveaway {giveaway.id} to channel {channel_id}: {e}")
                import traceback
                traceback.print_exc()

        giveaway.message_ids = message_ids
        giveaway.status = "active"
        giveaway.published_at = datetime.now()
        session.commit()
        print(f"Giveaway {giveaway.id} published to {len(message_ids)} channels")
    finally:
        session.close()


async def check_giveaways():
    """Check if any giveaways should be executed now."""
    global _bot
    if not _bot:
        return

    session = get_session_factory(engine)()
    try:
        now = datetime.now()

        # Check scheduled giveaways for publishing
        scheduled = session.query(Giveaway).filter(
            Giveaway.status == "scheduled"
        ).all()

        for giveaway in scheduled:
            start = giveaway.start_date
            end = giveaway.end_date

            if end and end <= now:
                print(f"[{datetime.now()}] Executing giveaway {giveaway.id}: {giveaway.title}")

                asyncio.create_task(
                    execute_giveaway(giveaway.id, _bot)
                )
            elif start and start <= now and not giveaway.message_ids:
                print(f"[{datetime.now()}] Publishing giveaway {giveaway.id}: {giveaway.title} (start={start}, now={now})")
                asyncio.create_task(
                    publish_giveaway(giveaway.id, _bot)
                )

        # Check active giveaways for completion
        active = session.query(Giveaway).filter(
            Giveaway.status == "active"
        ).all()

        for giveaway in active:
            end = giveaway.end_date
            if end and end <= now:
                print(f"[{datetime.now()}] Executing completed giveaway {giveaway.id}: {giveaway.title}")

                asyncio.create_task(
                    execute_giveaway(giveaway.id, _bot)
                )

        # Update status to active
        still_scheduled = session.query(Giveaway).filter(
            Giveaway.status == "scheduled"
        ).all()

        for giveaway in still_scheduled:
            start = giveaway.start_date
            end = giveaway.end_date
            if start and start <= now <= end:
                giveaway.status = "active"
                session.commit()

    except Exception as e:
        print(f"[{datetime.now()}] Error in check_giveaways: {e}")
        import traceback
        traceback.print_exc()
    finally:
        session.close()
