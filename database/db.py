from sqlalchemy.orm import Session

from bot.database.models import (
    User, Admin, Channel, Giveaway, Participation,
    Winner, GiveawayStats, UserStats, get_engine,
    get_session_factory, init_db
)
from datetime import datetime


def create_tables(engine):
    init_db(engine)


def get_or_create_user(session: Session, telegram_id: int, username: str = None,
                       first_name: str = None, last_name: str = None) -> User:
    user = session.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name
        )
        session.add(user)
        session.commit()
        session.refresh(user)
    return user


def add_admin(session: Session, telegram_id: int, username: str = None,
              first_name: str = None, last_name: str = None, added_by: int = None) -> Admin:
    admin = Admin(
        telegram_id=telegram_id,
        username=username,
        first_name=first_name,
        last_name=last_name,
        added_by=added_by
    )
    session.add(admin)
    session.commit()
    session.refresh(admin)
    return admin


def remove_admin(session: Session, telegram_id: int) -> bool:
    admin = session.query(Admin).filter(Admin.telegram_id == telegram_id).first()
    if admin:
        session.delete(admin)
        session.commit()
        return True
    return False


def get_admins(session: Session) -> list:
    return session.query(Admin).all()


def is_admin(session: Session, telegram_id: int) -> bool:
    admin = session.query(Admin).filter(Admin.telegram_id == telegram_id).first()
    return admin is not None


def create_giveaway(session: Session, title: str, description: str,
                    number_of_winners: int, prizes: list, winner_prizes: list,
                    start_date: datetime, end_date: datetime,
                    channels_to_post: list, channels_to_check: list,
                    photos: list, created_by: int) -> Giveaway:
    giveaway = Giveaway(
        title=title,
        description=description,
        number_of_winners=number_of_winners,
        prizes=prizes,
        winner_prizes=winner_prizes,
        start_date=start_date,
        end_date=end_date,
        channels_to_post=channels_to_post,
        channels_to_check=channels_to_check,
        photos=photos,
        created_by=created_by,
        message_ids=[]
    )
    session.add(giveaway)
    session.commit()
    session.refresh(giveaway)
    return giveaway


def get_giveaway(session: Session, giveaway_id: int) -> Giveaway:
    return session.query(Giveaway).filter(Giveaway.id == giveaway_id).first()


def get_active_giveaways(session: Session) -> list:
    return session.query(Giveaway).filter(
        Giveaway.status.in_(["scheduled", "active"])
    ).all()


def update_giveaway_status(session: Session, giveaway_id: int, status: str):
    giveaway = session.query(Giveaway).filter(Giveaway.id == giveaway_id).first()
    if giveaway:
        giveaway.status = status
        session.commit()


def add_participant(session: Session, giveaway_id: int, user_id: int,
                    subscribed: bool = True) -> Participation:
    existing = session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.user_id == user_id
    ).first()
    if existing:
        return existing
    participation = Participation(
        giveaway_id=giveaway_id,
        user_id=user_id,
        subscribed=subscribed
    )
    session.add(participation)
    session.commit()
    session.refresh(participation)
    return participation


def remove_participant(session: Session, giveaway_id: int, user_id: int):
    participation = session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.user_id == user_id
    ).first()
    if participation:
        participation.removed_by_admin = True
        participation.removed_at = datetime.now()
        session.commit()


def get_participants(session: Session, giveaway_id: int) -> list:
    return session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.removed_by_admin == False
    ).all()


def get_valid_participants(session: Session, giveaway_id: int,
                           channels_to_check: list) -> list:
    participants = session.query(Participation).filter(
        Participation.giveaway_id == giveaway_id,
        Participation.removed_by_admin == False
    ).all()

    valid_participants = []
    for participation in participants:
        # Check subscription (will be implemented in bot logic)
        if check_subscriptions(participation.user_id, channels_to_check):
            valid_participants.append(participation)
    return valid_participants


def check_subscriptions(user_id: int, channels_to_check: list) -> bool:
    """Check if user is subscribed to all required channels.
    This will be implemented in the bot logic with actual Telegram API calls."""
    # Placeholder - will be replaced with actual subscription checks
    return True


def create_winner(session: Session, giveaway_id: int, user_id: int,
                  place: int, prize: str = None) -> Winner:
    winner = Winner(
        giveaway_id=giveaway_id,
        user_id=user_id,
        place=place,
        prize=prize
    )
    session.add(winner)
    session.commit()
    session.refresh(winner)
    return winner


def create_giveaway_stats(session: Session, giveaway_id: int,
                          total_participants: int = 0,
                          valid_participants: int = 0,
                          winners_count: int = 0) -> GiveawayStats:
    stats = GiveawayStats(
        giveaway_id=giveaway_id,
        total_participants=total_participants,
        valid_participants=valid_participants,
        winners_count=winners_count
    )
    session.add(stats)
    session.commit()
    session.refresh(stats)
    return stats


def create_user_stats(session: Session, user_id: int) -> UserStats:
    stats = UserStats(user_id=user_id)
    session.add(stats)
    session.commit()
    session.refresh(stats)
    return stats


def update_user_stats(session: Session, user_id: int, participated: bool = False,
                      won: bool = False, last_participation: datetime = None):
    stats = session.query(UserStats).filter(UserStats.user_id == user_id).first()
    if not stats:
        stats = create_user_stats(session, user_id)

    if participated:
        stats.total_giveaways_participated += 1
        stats.last_participation = last_participation or datetime.now()
    if won:
        stats.total_wins += 1
    session.commit()
