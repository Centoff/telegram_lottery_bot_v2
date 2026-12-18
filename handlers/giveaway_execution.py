from datetime import datetime
from aiogram import Bot
from aiogram.types import InputMediaPhoto
from aiogram.exceptions import TelegramForbiddenError
import random
import asyncio

from bot.database.models import get_engine, get_session_factory, init_db, User, Participation, Winner, Giveaway, GiveawayStats
from bot.database import db

engine = get_engine()
session_factory = get_session_factory(engine)
init_db(engine)


async def execute_giveaway(giveaway_id: int, bot: Bot):
    """Execute a giveaway - check subscriptions and select winners."""
    session = get_session_factory(engine)()

    try:
        giveaway = db.get_giveaway(session, giveaway_id)
        if not giveaway:
            print(f"Giveaway {giveaway_id} not found")
            return

        if giveaway.status not in ["scheduled", "active"]:
            print(f"Giveaway {giveaway_id} is not scheduled or active (status={giveaway.status})")
            return

        # Update status to active if it was scheduled
        if giveaway.status == "scheduled":
            giveaway.status = "active"
            session.commit()

        # Check subscriptions one more time
        channels_to_check = giveaway.channels_to_check or []
        valid_participants = []

        participants = db.get_participants(session, giveaway_id)
        print(f"Found {len(participants)} participants for giveaway {giveaway_id}")

        for participation in participants:
            # Check if user is still subscribed
            is_subscribed = await check_user_subscriptions(
                bot, participation.user_id, channels_to_check
            )

            if is_subscribed:
                valid_participants.append(participation)
            else:
                print(f"User {participation.user_id} is no longer subscribed")

        print(f"Found {len(valid_participants)} valid participants")

        if not valid_participants:
            first_channel = giveaway.channels_to_post[0] if giveaway.channels_to_post else None
            if first_channel:
                await bot.send_message(
                    chat_id=first_channel,
                    text="❌ Нет валидных участников для проведения розыгрыша"
                )
            giveaway.status = "completed"
            giveaway.completed_at = datetime.now()
            session.commit()
            return

        # Select winners
        num_winners = min(giveaway.number_of_winners, len(valid_participants))
        selected_participants = random.sample(valid_participants, num_winners)

        # Prepare prizes list and shuffle them for random distribution
        prizes_list = []
        if giveaway.prizes:
            for p in giveaway.prizes:
                prize_name = p["prize"]
                # Each expanded prize is stored separately with quantity=1
                prizes_list.append(prize_name)
        random.shuffle(prizes_list)

        # Create winners and send results
        winners_text = "🏆 <b>РЕЗУЛЬТАТЫ РОЗЫГРЫША!</b>\n\n"
        winners_text += f"🏷 {giveaway.title}\n\n"

        for i, participation in enumerate(selected_participants, 1):
            user = session.query(User).filter(User.telegram_id == participation.user_id).first()
            if not user:
                print(f"[{datetime.now()}] User not found for telegram_id={participation.user_id}, creating...")
                # Fetch user info from Telegram
                try:
                    telegram_user = await bot.get_chat(participation.user_id)
                    user = User(
                        telegram_id=participation.user_id,
                        first_name=telegram_user.first_name,
                        username=telegram_user.username
                    )
                except Exception as e:
                    print(f"[{datetime.now()}] Failed to fetch Telegram user info: {e}")
                    user = User(telegram_id=participation.user_id)
                session.add(user)
                session.commit()
                session.refresh(user)
            elif not user.first_name and not user.username:
                # User exists but has no name — try to fetch from Telegram
                try:
                    telegram_user = await bot.get_chat(participation.user_id)
                    if telegram_user.first_name:
                        user.first_name = telegram_user.first_name
                    if telegram_user.username:
                        user.username = telegram_user.username
                    session.commit()
                    session.refresh(user)
                except Exception as e:
                    print(f"[{datetime.now()}] Failed to fetch Telegram user info: {e}")

            # Get prize from shuffled list (random distribution)
            prize = prizes_list[i - 1] if i <= len(prizes_list) else None

            prize_display = prize or "Не указан"

            if user.username:
                name = f"@{user.username}"
            elif user.first_name:
                name = user.first_name
            else:
                name = f"ID:{user.telegram_id}"

            print(f"[{datetime.now()}] Winner #{i}: {name} (telegram_id={user.telegram_id}, prize={prize})")

            winner = db.create_winner(
                session=session,
                giveaway_id=giveaway_id,
                user_id=user.telegram_id,
                place=i,
                prize=prize
            )

            # Update user stats
            db.update_user_stats(
                session=session,
                user_id=user.telegram_id,
                won=True,
                last_participation=datetime.now()
            )

            winners_text += f"🥇 {i} место: {name}"
            if prize:
                winners_text += f" - {prize_display}"
            winners_text += "\n"

            # Notify winner
            try:
                print(f"[{datetime.now()}] Notifying winner {user.telegram_id}: prize={prize_display}")
                await bot.send_message(
                    chat_id=user.telegram_id,
                    text=f"🎉 Поздравляем! Вы выиграли в розыгрыше '{giveaway.title}'!\n\n"
                         f"🏆 Место: {i}\n"
                         f"🎁 Приз: {prize_display}"
                )
                print(f"[{datetime.now()}] Winner {user.telegram_id} notified successfully")
            except TelegramForbiddenError:
                print(f"[{datetime.now()}] Winner {user.telegram_id} never started the bot - skipping notification")
            except Exception as e:
                print(f"[{datetime.now()}] Error notifying winner {user.telegram_id}: {e}")

        winners_text += "\n"
        winners_text += "🎊 Поздравляем!"

        # Limit text length to avoid Telegram caption limit
        if len(winners_text) > 1000:
            winners_text = winners_text[:997] + "..."

        print(f"[{datetime.now()}] Winners text:\n{winners_text}")

        # Update giveaway status
        giveaway.status = "completed"
        giveaway.completed_at = datetime.now()

        # Create stats
        stats = db.create_giveaway_stats(
            session=session,
            giveaway_id=giveaway_id,
            total_participants=len(participants),
            valid_participants=len(valid_participants),
            winners_count=num_winners
        )

        session.commit()
        print(f"[{datetime.now()}] Giveaway {giveaway_id} completed with {num_winners} winners")

        # Send results to channels
        print(f"[{datetime.now()}] Sending results to {len(giveaway.channels_to_post)} channels")
        for channel_id in giveaway.channels_to_post:
            try:
                print(f"[{datetime.now()}] Sending to channel {channel_id}")
                if giveaway.photos:
                    # Send with photos
                    media_group = []
                    for i, photo_file_id in enumerate(giveaway.photos):
                        media = InputMediaPhoto(media=photo_file_id)
                        if i == 0:
                            media = media.model_copy(update={"caption": winners_text, "parse_mode": "HTML"})
                        media_group.append(media)

                    result = await bot.send_media_group(
                        chat_id=channel_id,
                        media=media_group
                    )
                    if result:
                        print(f"[{datetime.now()}] Results sent to channel {channel_id} (message_id={result[0].message_id})")
                else:
                    msg = await bot.send_message(
                        chat_id=channel_id,
                        text=winners_text
                    )
                    print(f"[{datetime.now()}] Results sent to channel {channel_id} (message_id={msg.message_id})")
            except Exception as e:
                print(f"[{datetime.now()}] Error sending results to channel {channel_id}: {e}")
                import traceback
                traceback.print_exc()

    except Exception as e:
        print(f"Error executing giveaway {giveaway_id}: {e}")
        import traceback
        traceback.print_exc()
    finally:
        session.close()


async def check_user_subscriptions(bot: Bot, user_id: int,
                                    channels_to_check: list) -> bool:
    """Check if user is subscribed to all required channels."""
    if not channels_to_check:
        return True

    for channel in channels_to_check:
        try:
            result = await bot.get_chat_member(
                chat_id=channel,
                user_id=user_id
            )
            if result.status in ["left", "kicked"]:
                return False
        except Exception as e:
            print(f"Error checking subscription for channel {channel}: {e}")
    return True
