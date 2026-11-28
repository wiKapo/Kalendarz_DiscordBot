from datetime import time
from zoneinfo import ZoneInfo

import discord
from discord.ext import tasks, commands

from cogs.calendar.create import calendar_create
from cogs.calendar.delete import calendar_delete
from cogs.calendar.edit import calendar_edit
from cogs.calendar.tasks import __update_loop__, __notification_loop__
from cogs.calendar.update import calendar_update
from g.util import check_not_dm, check_admin, check_user, send_error_message, check_calendar_admin

TIMEZONE = ZoneInfo("Europe/Warsaw")
UPDATE_TIME = time(tzinfo=TIMEZONE)
NOTIFICATION_TIME = time(hour=7, tzinfo=TIMEZONE)


class CalendarCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.update_loop.start()
        self.notification_loop.start()

    def cog_unload(self):
        self.update_loop.cancel()
        self.notification_loop.cancel()

    @tasks.loop(time=UPDATE_TIME)
    async def update_loop(self):
        await __update_loop__(self.bot)

    @tasks.loop(time=NOTIFICATION_TIME)
    async def notification_loop(self):
        await __notification_loop__(self.bot)

    cal_group = discord.app_commands.Group(name="calendar", description="Polecenia kalendarza")

    @cal_group.command(name="create", description="Tworzy nowy kalendarz")
    @discord.app_commands.describe(title="Tytuł kalendarza")
    @discord.app_commands.check(check_admin)
    @discord.app_commands.check(check_not_dm)
    async def create(self, interaction: discord.Interaction, title: str | None):
        await calendar_create(interaction, title)

    @create.error
    async def create_error(self, interaction: discord.Interaction, error):
        await send_error_message(interaction, error)

    @cal_group.command(name="update", description="Aktualizuje kalendarz")
    @discord.app_commands.choices(quiet=[discord.app_commands.Choice(name="Yes (default)", value=True),
                                         discord.app_commands.Choice(name="No", value=False)])
    @discord.app_commands.describe(
        calendar_id="Numer kalendarza do aktualizacji (domyślnie kalendarz, który znajduje się na kanale)")
    @discord.app_commands.check(check_user)
    @discord.app_commands.check(check_not_dm)
    async def update(self, interaction: discord.Interaction, calendar_id: int | None,
                     quiet: discord.app_commands.Choice[int] | None):
        await calendar_update(interaction, calendar_id, bool(not quiet or quiet.value))

    @update.error
    async def update_error(self, interaction: discord.Interaction, error):
        await send_error_message(interaction, error)

    @cal_group.command(name="delete", description="Usuwa kalendarz")
    @discord.app_commands.check(check_admin)
    @discord.app_commands.check(check_not_dm)
    async def delete(self, interaction: discord.Interaction):
        await calendar_delete(interaction)

    @delete.error
    async def delete_error(self, interaction: discord.Interaction, error):
        await send_error_message(interaction, error)

    @cal_group.command(name="edit", description="Edytuje kalendarz")
    @discord.app_commands.describe(
        calendar_id="Numer kalendarza do edycji (domyślnie kalendarz, który znajduje się na kanale)")
    @discord.app_commands.check(check_user)
    @discord.app_commands.check(check_not_dm)
    async def edit(self, interaction: discord.Interaction, calendar_id: int | None):
        await calendar_edit(interaction, calendar_id)

    @edit.error
    async def edit_error(self, interaction: discord.Interaction, error):
        await send_error_message(interaction, error)


async def setup(bot):
    await bot.add_cog(CalendarCog(bot))
