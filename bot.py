import discord
from discord.ext import commands
import json
from datetime import datetime
import asyncio
from datetime import datetime, timedelta
# =========================================================
# BOT SETUP
# =========================================================

TOKEN = "MTUwNDU0MTg3MzE3NDM0NzgzNg.G5KmZM.LaGE-I5teMBaL2u4YI2_92_4sg8ONyOTCzxEhs"

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.reactions = True
intents.voice_states = True

bot = commands.Bot(command_prefix="!", intents=intents)

async def signup_by_number(
    message,
    raid,
    slot_index,
    remove=False
):

    uid = message.author.id

    slot = next(
        (
            s for s in raid["slots"]
            if s["index"] == slot_index
        ),
        None
    )

    if not slot:
        return

    # =========================
    # REMOVE
    # =========================

    if remove:

        if uid in slot["users"]:
            slot["users"].remove(uid)

        raid["reserve"] = [
            r for r in raid.get("reserve", [])
            if not (
                r["user_id"] == uid
                and r["role"] == slot["role"]
            )
        ]

    else:

        is_glazik = slot["category"] == "ГЛАЗИК"

        # удалить старые роли
        for s in raid["slots"]:

            if is_glazik:

                if s["category"] != "ГЛАЗИК":
                    continue

            else:

                if s["category"] == "ГЛАЗИК":
                    continue

            if uid in s["users"]:
                s["users"].remove(uid)

        # удалить из резерва
        raid["reserve"] = [
            r for r in raid.get("reserve", [])
            if r["user_id"] != uid
        ]

        # добавить
        if len(slot["users"]) < slot["capacity"]:

            slot["users"].append(uid)

        else:

            raid.setdefault("reserve", []).append({
                "role": slot["role"],
                "user_id": uid
            })

    update_raid_status(raid)

    main_channel = bot.get_channel(raid["channel_id"])

    msg = await main_channel.fetch_message(
        raid["message_id"]
    )

    await msg.edit(
        embed=build_embed(raid["raid_id"]),
        view=RaidView(raid["raid_id"])
    )

def generate_fake_user_ids(n):
    return [1000000000 + i for i in range(n)]

def simulate_signup(raid, user_id, role):
    # удалить из всех слотов
    for s in raid["slots"]:
        if user_id in s["users"]:
            s["users"].remove(user_id)

    # удалить из резерва
    raid["reserve"] = [
        r for r in raid.get("reserve", [])
        if r["user_id"] != user_id
    ]

    # найти слот
    slot = next((s for s in raid["slots"] if s["role"] == role), None)
    if not slot:
        return

    # добавить / резерв
    if len(slot["users"]) < slot["capacity"]:
        slot["users"].append(user_id)
    else:
        raid.setdefault("reserve", []).append({
            "role": role,
            "user_id": user_id
        })

def simulate_raid_fill(raid, players_count):
    fake_users = generate_fake_user_ids(players_count)

    # очистка рейда
    for s in raid["slots"]:
        s["users"] = []
    raid["reserve"] = []

    # строим пул ролей по капам
    role_pool = []
    for s in raid["slots"]:
        role_pool.extend([s["role"]] * s["capacity"])

    i = 0

    for uid in fake_users:
        role = role_pool[i % len(role_pool)]
        simulate_signup(raid, uid, role)
        i += 1

    update_raid_status(raid)

@bot.tree.command(name="simulate")
async def simulate(interaction: discord.Interaction, players: int):
    raid = next((r for r in raids.values() if r["channel_id"] == interaction.channel.id), None)

    if not raid:
        return await interaction.response.send_message("Рейд не найден", ephemeral=True)

    if raid.get("status") == "closed":
        return await interaction.response.send_message("Рейд закрыт", ephemeral=True)

    # симуляция
    simulate_raid_fill(raid, players)


    # обновляем сообщение (это главное)
    msg = await interaction.channel.fetch_message(raid["message_id"])
    await msg.edit(embed=build_embed(raid["raid_id"]), view=RaidView(raid["raid_id"]))

    await interaction.response.send_message(
        f"🧪 Симуляция выполнена: {players} игроков",
        ephemeral=True
    )


# =========================================================
# ROLES
# =========================================================

ALL_ROLES = [
    "Булава", "Шест", "Тайм стоп", "Граль",
    "Медвежьи лапы", "Вестники", "Парники",
    "Шепчущий лук", "Ваншот арбаль", "Курса",
    "Призма", "Холик", "Друид"
]

raids = {}

# =========================================================
# ROLE PARSER
# =========================================================

ROLE_CATEGORIES = {
    1: "ТАНКИ",
    2: "ХИЛЫ",
    3: "ДПСЫ",
    4: "ГЛАЗИК"
}

def parse_roles(text: str):
    """
    Формат строки:
    1 Tank 2
    2 Heal 1
    3 DPS Fire 5
    4 Curse 2
    """

    slots = []

    lines = text.splitlines()

    for line in lines:
        line = line.strip()

        if not line:
            continue

        parts = line.split()

        if len(parts) < 3:
            continue

        try:
            role_code = int(parts[0])
            capacity = int(parts[-1])

            role_name = " ".join(parts[1:-1])

            category = ROLE_CATEGORIES.get(role_code, "DPS")

            slots.append({
                "index": len(slots) + 1,
                "role": role_name,
                "category": category,
                "capacity": capacity,
                "users": []
            })

        except:
            continue

    return slots

# =========================================================
# STATUS
# =========================================================

def update_raid_status(raid):
    total = sum(s["capacity"] for s in raid["slots"])
    filled = sum(len(s["users"]) for s in raid["slots"])

    if raid.get("status") == "closed":
        return

    if filled == 0:
        raid["status"] = "open"
    elif filled < total:
        raid["status"] = "filling"
    else:
        raid["status"] = "full"

# =========================================================
# EMBED
# =========================================================

def get_raid_summary(raid):
    total = sum(s["capacity"] for s in raid["slots"])
    filled = sum(len(s["users"]) for s in raid["slots"])

    by_category = {}

    for s in raid["slots"]:
        cat = s["category"]

        if cat not in by_category:
            by_category[cat] = {"filled": 0, "cap": 0}

        by_category[cat]["filled"] += len(s["users"])
        by_category[cat]["cap"] += s["capacity"]

    return total, filled, by_category



def build_embed(raid_id):
    raid = raids[raid_id]

    status_icons = {
        "open": "🟢 Open",
        "filling": "🟡 Filling",
        "full": "🔴 Full",
        "closed": "⛔ Closed"
    }

    total, filled, by_category = get_raid_summary(raid)

    embed = discord.Embed(
        title=f"🚨 {raid['title']} 🚨",
        color=discord.Color.red()
    )

    embed.description = (
        f"🆔 Raid ID: `{raid_id}`\n"
        f"🕒 {raid['time']}\n"
        f"🏙️ {raid['city']}\n"
        f"⚔️ Gear: {raid['gear']}\n"
    )

    # =========================
    # ROLES BLOCK
    # =========================
    categories = {}

    for slot in raid["slots"]:
        categories.setdefault(slot["category"], [])

        users = slot["users"]
        cap = slot["capacity"]

        filled_slot = len(users)

        reserve_count = sum(
            1 for r in raid.get("reserve", [])
            if r["role"] == slot["role"]
        )

        mentions = ", ".join(f"<@{u}>" for u in users) if users else ""

        # =========================
        # ICON LOGIC (ТВОЯ СХЕМА)
        # =========================

        if filled_slot == 0:
            icon = "❌"
        elif reserve_count > 0:
            icon = "⚠️"
        else:
            icon = "✅"

        # =========================
        # TEXT LINE
        # =========================

        line = f"`{slot['index']}` {icon} {slot['role']} ({filled_slot}/{cap})"

        if mentions:
            line += f" — {mentions}"

        if reserve_count > 0:
            line += f" +{reserve_count} в резерве"

        categories[slot["category"]].append(line)

    for k, v in categories.items():
        embed.add_field(name=k, value="\n".join(v), inline=False)

    # =========================
    # RESERVE
    # =========================
    reserve = raid.get("reserve", [])

    if reserve:
        res_text = "\n".join(
            f"{i+1}. <@{r['user_id']}> ({r['role']})"
            for i, r in enumerate(reserve[:10])
        )

        embed.add_field(
            name="⏳ Резерв",
            value=res_text,
            inline=False
        )

    # =========================
    # FOOTER STATUS
    # =========================

    cat_line = []
    for cat, data in by_category.items():
        emoji = {
            "ТАНКИ": "🛡️",
            "ХИЛЫ": "💚",
            "ДПСЫ": "⚔️",
            "ГЛАЗИК": "👁️"
        }.get(cat, "⚪")
        cat_line.append(f"{emoji} {cat}: {data['filled']}/{data['cap']}")

    status_text = (
        f"👥 {filled}/{total} заполнено\n"
        f"{' | '.join(cat_line)}\n"
        f"📊 {status_icons.get(raid.get('status','open'))}"
    )

    embed.add_field(
        name="📊 Статус рейда",
        value=status_text,
        inline=False
    )

    return embed

# =========================================================
# VOICE CHECK
# =========================================================

def get_all_signed_users(raid):
    users = set()

    for slot in raid["slots"]:
        for uid in slot["users"]:
            users.add(uid)

    return users


async def check_voice_members(guild, raid, voice_channel):
    signed_users = get_all_signed_users(raid)

    voice_members = set(member.id for member in voice_channel.members)

    missing = signed_users - voice_members

    present = signed_users & voice_members

    return {
        "channel_name": voice_channel.name,
        "in_voice": len(voice_members),
        "signed": len(signed_users),
        "present": present,
        "missing": missing
    }

# =========================================================
# BUTTONS
# =========================================================

class SignupButton(discord.ui.Button):
    def __init__(self, raid_id, role):
        super().__init__(
            label=role,
            style=discord.ButtonStyle.secondary
        )

        self.raid_id = raid_id
        self.role = role

    async def callback(self, interaction: discord.Interaction):

        raid = raids[self.raid_id]
        uid = interaction.user.id

        if raid.get("status") == "closed":
            return await interaction.response.send_message(
                "Рейд закрыт",
                ephemeral=True
            )

        # ==================================================
        # ИЩЕМ ТЕКУЩИЙ СЛОТ
        # ==================================================

        slot = next(
            (s for s in raid["slots"] if s["role"] == self.role),
            None
        )

        if not slot:
            return await interaction.response.send_message(
                "Роль не найдена",
                ephemeral=True
            )

        is_glazik = slot["category"] == "ГЛАЗИК"

        # ==================================================
        # ЕСЛИ ЭТО НЕ ГЛАЗИК
        # удаляем только НЕ-глазик роли
        # ==================================================

        if not is_glazik:

            for s in raid["slots"]:

                # глазик не трогаем
                if s["category"] == "ГЛАЗИК":
                    continue

                if uid in s["users"]:
                    s["users"].remove(uid)

            # удалить из резерва НЕ-глазика
            raid["reserve"] = [
                r for r in raid.get("reserve", [])
                if not (
                    r["user_id"] == uid
                    and next(
                        (
                            s for s in raid["slots"]
                            if s["role"] == r["role"]
                            and s["category"] != "ГЛАЗИК"
                        ),
                        None
                    )
                )
            ]

        # ==================================================
        # ЕСЛИ ЭТО ГЛАЗИК
        # удаляем только из других глазиков
        # ==================================================

        else:

            for s in raid["slots"]:

                if s["category"] != "ГЛАЗИК":
                    continue

                if uid in s["users"]:
                    s["users"].remove(uid)

            raid["reserve"] = [
                r for r in raid.get("reserve", [])
                if not (
                    r["user_id"] == uid
                    and next(
                        (
                            s for s in raid["slots"]
                            if s["role"] == r["role"]
                            and s["category"] == "ГЛАЗИК"
                        ),
                        None
                    )
                )
            ]

        # ==================================================
        # ПРОВЕРКА — УЖЕ В ЭТОЙ РОЛИ
        # ==================================================

        if uid in slot["users"]:
            return await interaction.response.send_message(
                "Ты уже записан на эту роль",
                ephemeral=True
            )

        # ==================================================
        # ДОБАВЛЕНИЕ
        # ==================================================

        if len(slot["users"]) < slot["capacity"]:

            slot["users"].append(uid)

        else:

            raid.setdefault("reserve", []).append({
                "role": self.role,
                "user_id": uid
            })

        # ==================================================
        # UPDATE
        # ==================================================

        update_raid_status(raid)

        await interaction.response.defer()

        msg = await interaction.channel.fetch_message(
            raid["message_id"]
        )

        await msg.edit(
            embed=build_embed(self.raid_id),
            view=RaidView(self.raid_id)
        )


class LeaveButton(discord.ui.Button):
    def __init__(self, raid_id):
        super().__init__(label="❌ Выйти", style=discord.ButtonStyle.danger)
        self.raid_id = raid_id

    async def callback(self, interaction: discord.Interaction):
        raid = raids[self.raid_id]
        uid = interaction.user.id

        removed = False

        for s in raid["slots"]:
            if uid in s["users"]:
                s["users"].remove(uid)
                removed = True

        raid["reserve"] = [
            r for r in raid.get("reserve", [])
            if r["user_id"] != uid
        ]

        update_raid_status(raid)

        msg = await interaction.channel.fetch_message(raid["message_id"])
        await msg.edit(embed=build_embed(self.raid_id), view=RaidView(self.raid_id))

        text = "Ты вышел из рейда" if removed else "Ты не в рейде"
        await interaction.response.send_message(text, ephemeral=True)

# =========================================================
# VIEW
# =========================================================
class TemplateSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="BZ GANG", value="bz"),
        ]

        super().__init__(
            placeholder="Выбери шаблон рейда",
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        template = self.values[0]

        await interaction.response.send_message(
            f"Выбран шаблон: {template}",
            ephemeral=True
        )

class RaidCreateView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)
        self.add_item(TemplateSelect())

import re

def clean_button_label(role_name: str):
    # удаляем всё в квадратных скобках
    cleaned = re.sub(r"\[.*?\]", "", role_name)

    # убираем лишние пробелы
    cleaned = cleaned.strip()

    return cleaned

class RaidView(discord.ui.View):
    def __init__(self, raid_id):
        super().__init__(timeout=None)

        raid = raids[raid_id]

        row = 0
        buttons_in_row = 0

        for s in raid["slots"]:

            if buttons_in_row >= 5:
                row += 1
                buttons_in_row = 0

            btn = SignupButton(
                raid_id,
                s["role"]
            )

            btn.label = clean_button_label(s["role"])[:15]
            btn.row = row

            self.add_item(btn)

            buttons_in_row += 1

        leave_btn = LeaveButton(raid_id)
        leave_btn.row = row + 1

        self.add_item(leave_btn)

# =========================================================
# ADD USER SELECT
# =========================================================

class AddUserRoleSelect(discord.ui.Select):

    def __init__(self, raid_id, target_user_id):

        self.raid_id = raid_id
        self.target_user_id = target_user_id

        raid = raids[raid_id]

        options = []

        for slot in raid["slots"]:

            filled = len(slot["users"])

            options.append(
                discord.SelectOption(
                    label=clean_button_label(slot["role"])[:100],
                    description=f"{filled}/{slot['capacity']}",
                    value=slot["role"]
                )
            )

        super().__init__(
            placeholder="Выбери роль для игрока",
            options=options,
            min_values=1,
            max_values=1
        )

    async def callback(self, interaction: discord.Interaction):

        raid = raids[self.raid_id]

        role = self.values[0]

        uid = self.target_user_id

        slot = next(
            (s for s in raid["slots"] if s["role"] == role),
            None
        )

        if not slot:
            return await interaction.response.send_message(
                "Роль не найдена",
                ephemeral=True
            )

        is_glazik = slot["category"] == "ГЛАЗИК"

        # ==================================================
        # УДАЛЕНИЕ СТАРЫХ РОЛЕЙ
        # ==================================================

        if not is_glazik:

            for s in raid["slots"]:

                if s["category"] == "ГЛАЗИК":
                    continue

                if uid in s["users"]:
                    s["users"].remove(uid)

            raid["reserve"] = [
                r for r in raid.get("reserve", [])
                if not (
                    r["user_id"] == uid
                    and next(
                        (
                            s for s in raid["slots"]
                            if s["role"] == r["role"]
                            and s["category"] != "ГЛАЗИК"
                        ),
                        None
                    )
                )
            ]

        else:

            for s in raid["slots"]:

                if s["category"] != "ГЛАЗИК":
                    continue

                if uid in s["users"]:
                    s["users"].remove(uid)

            raid["reserve"] = [
                r for r in raid.get("reserve", [])
                if not (
                    r["user_id"] == uid
                    and next(
                        (
                            s for s in raid["slots"]
                            if s["role"] == r["role"]
                            and s["category"] == "ГЛАЗИК"
                        ),
                        None
                    )
                )
            ]

        # ==================================================
        # ДОБАВЛЕНИЕ
        # ==================================================

        if len(slot["users"]) < slot["capacity"]:

            slot["users"].append(uid)

            result_text = f"✅ <@{uid}> записан на {role}"

        else:

            raid.setdefault("reserve", []).append({
                "role": role,
                "user_id": uid
            })

            result_text = f"⏳ <@{uid}> добавлен в резерв {role}"

        update_raid_status(raid)

        msg = await interaction.channel.fetch_message(
            raid["message_id"]
        )

        await msg.edit(
            embed=build_embed(self.raid_id),
            view=RaidView(self.raid_id)
        )

        await interaction.response.send_message(
            result_text,
            ephemeral=True
        )


class AddUserView(discord.ui.View):

    def __init__(self, raid_id, target_user_id):

        super().__init__(timeout=60)

        self.add_item(
            AddUserRoleSelect(
                raid_id,
                target_user_id
            )
        )

# =========================================================
# CREATE RAID
# =========================================================

RAID_TEMPLATES = {
    "bz": {
        "title": "BZ GANG",
        "gear": "8.0+",
        "slots": [
            ("TANK", "Булава", 1),
            ("TANK", "Шест", 1),
            ("TANK", "Тайм стоп", 1),
            ("TANK", "Граль", 1),
            ("HEAL", "Холик", 2),
            ("HEAL", "Друид", 1),
            ("DPS", "Медвежьи лапы", 2),
            ("DPS", "Вестники", 1),
            ("DPS", "Парники", 1),
            ("DPS", "Шепчущий лук", 1),
            ("DPS", "Ваншот арбаль", 1),
            ("DPS", "Курса", 1),
            ("DPS", "Призма", 1),
        ]
    }
}

async def create_raid(interaction, template, time, city):
    t = RAID_TEMPLATES[template]
    raid_id = str(interaction.id)
    
    slots = [
        {
            "index": i + 1,
            "role": role,
            "category": cat,
            "capacity": cap,
            "users": []
        }
        for i, (cat, role, cap) in enumerate(t["slots"])
    ]

    raid = {
        "raid_id": raid_id,
        "channel_id": interaction.channel.id,
        "message_id": None,
        "creator_id": interaction.user.id,
        "title": t["title"],
        "time": time,
        "city": city,
        "gear": t["gear"],
        "slots": slots,
        "reserve": [],
        "status": "open",
        "created_at": str(datetime.now())
    }

    raids[raid_id] = raid

    msg = await interaction.channel.send(
        "@everyone",
        embed=build_embed(raid_id),
        view=RaidView(raid_id)
    )

    raid["message_id"] = msg.id

    # =========================
    # СОЗДАНИЕ ВЕТКИ
    # =========================

    thread = await msg.create_thread(
        name=f"{raid['title']} • запись"
    )

    raid["thread_id"] = thread.id

    await thread.send(
        "📌 Запись через цифры:\n"
        "`1` — записаться\n"
        "`-1` — выписаться"
    )

    await interaction.response.send_message("Рейд создан", ephemeral=True)

# =========================================================
# CUSTOM RAID MODAL
# =========================================================

class CustomRaidModal(discord.ui.Modal, title="Создание кастом рейда"):

    title_input = discord.ui.TextInput(
        label="Название контента",
        placeholder="BZ GANG",
        required=True,
        max_length=100
    )

    time_input = discord.ui.TextInput(
        label="Время сбора",
        placeholder="21:00 UTC",
        required=True,
        max_length=50
    )

    city_input = discord.ui.TextInput(
        label="Город",
        placeholder="Martlock",
        required=True,
        max_length=50
    )

    gear_input = discord.ui.TextInput(
        label="Уровень гира",
        placeholder="8.1+",
        required=True,
        max_length=20
    )

    roles_input = discord.ui.TextInput(
        label="Роли",
        style=discord.TextStyle.paragraph,
        placeholder="1 Tank 2\n2 Heal 1\n3 Fire DPS 5",
        required=True,
        max_length=1000
    )

    async def on_submit(self, interaction: discord.Interaction):

        await interaction.response.defer(ephemeral=True)

        slots = parse_roles(self.roles_input.value)

        if not slots:
            await interaction.followup.send(
                "Ошибка парсинга ролей",
                ephemeral=True
            )
            return

        raid_id = str(interaction.id)

        raid = {
            "raid_id": raid_id,
            "channel_id": interaction.channel.id,
            "message_id": None,
            "creator_id": interaction.user.id,
            "title": self.title_input.value,
            "time": self.time_input.value,
            "city": self.city_input.value,
            "gear": self.gear_input.value,
            "slots": slots,
            "reserve": [],
            "status": "open",
            "created_at": str(datetime.now())
        }

        raids[raid_id] = raid

        msg = await interaction.channel.send(
    "@everyone",
        embed=build_embed(raid_id),
        view=RaidView(raid_id)
    )

        raid["message_id"] = msg.id

        # =========================
        # СОЗДАНИЕ ВЕТКИ
        # =========================

        thread = await msg.create_thread(
            name=f"{raid['title']} • запись"
        )

        raid["thread_id"] = thread.id

        await thread.send(
            "📌 Запись через цифры:\n"
            "`1` — записаться\n"
            "`-1` — выписаться"
        )


        await interaction.followup.send(
            "Кастомный рейд создан ✅",
            ephemeral=True
        )

# =========================================================
# COMMANDS
# =========================================================

# =========================================================
# ADD USER
# =========================================================

@bot.tree.command(name="adduser")
async def add_user(
    interaction: discord.Interaction,
    user: discord.Member,
    raid_id: str = None
):

    # ==================================================
    # ИЩЕМ РЕЙД
    # ==================================================

    raid = None

    # если raid_id указан
    if raid_id:

        raid = raids.get(raid_id)

    # если нет — берем последний рейд в канале
    else:

        channel_raids = [
            r for r in raids.values()
            if r["channel_id"] == interaction.channel.id
        ]

        if channel_raids:

            raid = sorted(
                channel_raids,
                key=lambda x: x["created_at"]
            )[-1]

    if not raid:

        return await interaction.response.send_message(
            "Рейд не найден",
            ephemeral=True
        )

    # ==================================================
    # ТОЛЬКО СОЗДАТЕЛЬ
    # ==================================================

    if interaction.user.id != raid["creator_id"]:

        return await interaction.response.send_message(
            "Только создатель рейда может добавлять игроков",
            ephemeral=True
        )

    # ==================================================
    # VIEW
    # ==================================================

    await interaction.response.send_message(
        f"Выбери роль для {user.mention}",
        view=AddUserView(
            raid["raid_id"],
            user.id
        ),
        ephemeral=True
    )

@bot.tree.command(name="check")
async def check_voice(
    interaction: discord.Interaction,
    channel: str = None
):
    raid = next(
        (r for r in raids.values() if r["channel_id"] == interaction.channel.id),
        None
    )

    if not raid:
        return await interaction.response.send_message(
            "Рейд не найден",
            ephemeral=True
        )

    voice_channel = None

    # ==================================================
    # ЕСЛИ КАНАЛ НЕ УКАЗАН
    # БЕРЕМ ВОЙС СОЗДАТЕЛЯ РЕЙДА
    # ==================================================

    if channel is None:

        creator = interaction.guild.get_member(
            raid["creator_id"]
        )

        if not creator:
            return await interaction.response.send_message(
                "Создатель рейда не найден",
                ephemeral=True
            )

        if not creator.voice:
            return await interaction.response.send_message(
                "Создатель рейда не находится в голосовом канале",
                ephemeral=True
            )

        voice_channel = creator.voice.channel

    # ==================================================
    # ЕСЛИ УКАЗАНА ССЫЛКА ИЛИ ID
    # ==================================================

    else:
        try:
            # поддержка:
            # /check 123456789
            # /check https://discord.com/channels/.../.../123456789

            channel_id = int(channel.split("/")[-1])

            voice_channel = interaction.guild.get_channel(
                channel_id
            )

        except:
            return await interaction.response.send_message(
                "Неверная ссылка или ID канала",
                ephemeral=True
            )

        if not voice_channel:
            return await interaction.response.send_message(
                "Канал не найден",
                ephemeral=True
            )

        if not isinstance(voice_channel, discord.VoiceChannel):
            return await interaction.response.send_message(
                "Это не голосовой канал",
                ephemeral=True
            )

    # ==================================================
    # ПРОВЕРКА
    # ==================================================

    data = await check_voice_members(
        interaction.guild,
        raid,
        voice_channel
    )

    missing_text = (
        "\n".join(
            f"❌ <@{uid}>"
            for uid in data["missing"]
        )
        if data["missing"]
        else "Никого нет 🎉"
    )

    embed = discord.Embed(
        title="🎤 Проверка голосового канала",
        color=discord.Color.orange()
    )

    embed.add_field(
        name="📢 Канал",
        value=voice_channel.mention,
        inline=False
    )

    embed.add_field(
        name="👥 В голосе",
        value=f"{data['in_voice']} человек",
        inline=True
    )

    embed.add_field(
        name="📝 Записано",
        value=f"{data['signed']} человек",
        inline=True
    )

    embed.add_field(
        name="🚫 Отсутствуют",
        value=missing_text,
        inline=False
    )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )

@bot.tree.command(name="custom")
async def custom_raid(interaction: discord.Interaction):
    await interaction.response.send_modal(CustomRaidModal())

@bot.tree.command(name="raid")
async def raid_cmd(interaction: discord.Interaction, template: str, time: str, city: str):
    await create_raid(interaction, template, time, city)

@bot.tree.command(name="raid_create")
async def raid_create(interaction: discord.Interaction):
    await interaction.response.send_message(
        "Выбери шаблон:",
        view=RaidCreateView(),
        ephemeral=True
    )

@bot.tree.command(name="close")
async def close_raid(interaction: discord.Interaction, raid_id: str):
    raid = raids.get(raid_id)

    if not raid:
        return await interaction.response.send_message("Рейд не найден", ephemeral=True)

    raid["status"] = "closed"

    msg = await interaction.channel.fetch_message(raid["message_id"])
    await msg.edit(embed=build_embed(raid_id), view=RaidView(raid_id))

    await interaction.response.send_message("Рейд закрыт ⛔", ephemeral=True)

@bot.event
async def on_message(message):

    if message.author.bot:
        return

    # =========================
    # ИЩЕМ РЕЙД КАНАЛА
    # =========================

    raid = next(
        (
            r for r in raids.values()
            if r.get("thread_id") == message.channel.id
        ),
        None
    )

    if not raid:
        return

    content = message.content.strip()

    # =========================
    # ЗАПИСЬ
    # =========================

    if content.isdigit():

        slot_number = int(content)

        await signup_by_number(
            message,
            raid,
            slot_number,
            remove=False
        )

        await message.delete()

    # =========================
    # ВЫПИСКА
    # =========================

    elif content.startswith("-"):

        num = content[1:]

        if num.isdigit():

            slot_number = int(num)

            await signup_by_number(
                message,
                raid,
                slot_number,
                remove=True
            )

            await message.delete()

    await bot.process_commands(message)

# =========================================================
# READY
# =========================================================

@bot.event
async def on_ready():
    await bot.tree.sync()
    print("Bot ready")

bot.run(TOKEN)