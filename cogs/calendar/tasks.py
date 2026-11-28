from datetime import datetime, timedelta

import discord
from discord.ext import commands

from cogs.calendar.util import DMNotificationButtonsView
from g.classes.calendar import fetch_all_calendars, Calendar, fetch_all_notifications, \
    remove_all_notifications_from_user
from g.classes.event import fetch_outdated_events, fetch_events_from_ids
from g.classes.logger import get_logger, LogType
from g.classes.section import fetch_outdated_sections
from g.datetime_util import is_today, is_tomorrow, is_this_week, is_next_week


async def __update_loop__(bot: commands.Bot):
    calendars = fetch_all_calendars()
    logger = get_logger(LogType.CALENDAR)

    logger.info("Start of update loop")
    cutoff_timestamp = (
        int((datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(weeks=1)).timestamp()))
    outdated_events = fetch_outdated_events(cutoff_timestamp)
    if len(outdated_events) > 0:
        logger.info(f"Deleting {len(outdated_events)} old events")
        logger.debug(outdated_events)
        for event in outdated_events:
            event.delete()
        logger.info("Deleted outdated events")
    else:
        logger.info("No outdated events found")

    outdated_sections = fetch_outdated_sections(int(datetime.now().timestamp()))
    if len(outdated_sections) > 0:
        logger.info(f"Deleting {len(outdated_sections)} old custom sections")
        logger.debug(outdated_sections)
        for section in outdated_sections:
            section.delete()
        logger.info("Deleted outdated custom sections")
    else:
        logger.info("No outdated sections found")

    logger.info("Start of updating all calendars")
    for calendar in calendars:
        logger.info(f"Updating calendar {calendar.id}")
        calendar_message: discord.Message = await (
            (await (await bot.fetch_guild(calendar.guildId)).fetch_channel(calendar.channelId))
            .fetch_message(calendar.messageId))

        await calendar_message.edit(content=str(calendar))
    logger.info("Updated all calendars")


async def __notification_loop__(bot: commands.Bot):
    notifications: dict[int, set[Calendar]] = fetch_all_notifications()
    notification_logger = get_logger(LogType.NOTIFICATION)
    notification_logger.info(f"Start of notification loop. Found {len(notifications)} users with notifications")
    notifications_sent = 0
    users_to_notify: list[tuple[tuple[str, int], bool]] = []

    for user_id in notifications:
        try:
            user = await bot.fetch_user(user_id)
            user_name: str = user.name
        except discord.errors.NotFound:
            notification_logger.warning(f"User {user_id} not found on Discord.")
            continue
        except Exception as e:
            notification_logger.error(f"Error fetching user {user_id}: {e}", exc_info=True)
            continue

        user_logger = get_logger(LogType.USER, user_name)

        user_logger.info(f"Checking notifications")
        calendars = notifications[user_id]
        event_ids = set().union(*(calendar.eventIds for calendar in calendars))
        # Getting all event ids from all calendars user has notifications for

        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        if datetime.now().weekday() == 6:
            delta = timedelta(weeks=2)
            range_text = "2 weeks"
        else:
            delta = timedelta(days=2)
            range_text = "2 days"
        # If today is Sunday, then get the events from the next 2 weeks, otherwise from the next 2 days
        events = list(filter(lambda event: today.timestamp() <= event.timestamp < (today + delta).timestamp(),
                             fetch_events_from_ids(event_ids)))  # Filtering events that are in specified range
        if not events:
            user_logger.info(f"No events to be notified about in the next {range_text}")
            users_to_notify.append(((user_name, user_id), False))
            continue
        users_to_notify.append(((user_name, user_id), True))

        events.sort(key=lambda event: event.timestamp)
        user_logger.info(f"Found {len(events)} events in the next {range_text}")
        user_logger.debug(events)

        calendar_ids = set().union(*(event.calendarIds for event in events))
        calendars = list(filter(lambda c: c.id in calendar_ids, calendars))
        # Filtering calendars that have events in the selected range

        notification_message = ""
        section_number = 0
        for event in events:
            event_date = datetime.fromtimestamp(event.timestamp)
            if section_number <= 1 and is_today(event_date):
                if section_number == 0:
                    notification_message += f"# Wydarzenia dzisiaj\n"
                section_number = 1

            elif section_number <= 2 and is_tomorrow(event_date):
                if section_number < 2:
                    notification_message += f"## Wydarzenia jutro\n"
                section_number = 2

            elif section_number <= 7 and is_this_week(event_date):
                if section_number < 7:
                    notification_message += f"### Wydarzenia w tym tygodniu\n"
                section_number = 7

            elif section_number <= 14 and is_next_week(event_date):
                if section_number < 14:
                    notification_message += f"### Wydarzenia w następnym tygodniu\n"
                section_number = 14

            else:
                break

            notification_message += f"{event}\n"

        notification_message += f"\nZ kalendarz{"a" if len(calendars) == 1 else "y"} {", ".join(
            map(lambda c: f"[#{c.id}](https://discord.com/channels/{c.guildId}/{c.channelId}/{c.messageId})",
                calendars))}\n"
        user_logger.info("Prepared notification message")

        try:
            notification_logger.debug(f"Sending notification to {user_name} ({user_id})")
            await user.send(notification_message, view=DMNotificationButtonsView())
            user_logger.info("Sent notification")
            notifications_sent += 1
        except discord.errors.Forbidden as e:
            notification_logger.warning(f"Can't send notification to {user_name} ({user_id}). Forbidden")
            user_logger.error(
                f"Can't send notification to {user_name} ({user_id}) from calendars: {', '.join(str(c.id) for c in calendars)}. "
                f"Forbidden\n{e}", exc_info=True)
            remove_all_notifications_from_user(user_id)
            user_logger.warning("Removed all notifications from user")
        except Exception as e:
            notification_logger.warning(f"Can't send notification to {user_name} ({user_id}). Other exception occurred")
            user_logger.error(
                f"Other exception occurred with user {user_name} ({user_id}) who had notifications "
                f"from calendars {', '.join(str(c.id) for c in calendars)}\n{e}", exc_info=True)

    found_users: list[tuple[str, int]] = list(map(lambda u: u[0], users_to_notify))
    notification_logger.debug(
        f"Found users: {", ".join(f"{user_name} ({user_id})" for user_name, user_id in found_users)}")

    notified_users: list[str] = list(map(lambda u: u[0][0], filter(lambda u: u[1], users_to_notify)))
    notification_logger.debug(f"Notified users: {', '.join(user_name for user_name in notified_users)}")

    notification_logger.info(f"Finished notification loop. Sent {notifications_sent} notifications")
