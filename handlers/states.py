from aiogram.fsm.state import State, StatesGroup


class AdminStates(StatesGroup):
    # Giveaway creation flow
    giveaway_title = State()
    giveaway_description = State()
    giveaway_winners = State()
    giveaway_prizes = State()
    giveaway_start_date = State()
    giveaway_end_date = State()
    giveaway_channels_to_post = State()
    giveaway_channels_to_check = State()
    giveaway_photos = State()
    confirming_giveaway = State()

    # Admin management
    add_admin_id = State()

    # Participant management
    manage_participants_select = State()

    # Channel selection
    select_channels_post = State()
    select_channels_check = State()
    add_new_channel_post = State()
    add_new_channel_check = State()

    # Channel management
    manage_channels = State()
    add_channel_request = State()


class GiveawayStates(StatesGroup):
    edit_title = State()
    edit_description = State()
    edit_winners = State()
    edit_prizes = State()
    edit_dates = State()
    edit_channels = State()
