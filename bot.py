import discord
from discord.ext import commands
import json
from datetime import datetime
import asyncio
from datetime import datetime, timedelta
# =========================================================
# BOT SETUP
# =========================================================

TOKEN = "MTUwNDU0MTg3MzE3NDM0NzgzNg.G06fG9.6aOqUg_RbYpfZjOul8ctXDZAn5HV0dfR4FWpQo"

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

        is_glazik = slot["category"] == "ÐÐÐÐÐÐ"

        # ÑÐ´Ð°Ð»Ð¸ÑÑ ÑÑÐ°ÑÑÐµ ÑÐ¾Ð»Ð¸
        for s in raid["slots"]:

            if is_glazik:

                if s["category"] != "ÐÐÐÐÐÐ":
                    continue

            else:

                if s["category"] == "ÐÐÐÐÐÐ":
                    continue

            if uid in s["users"]:
                s["users"].remove(uid)

        # ÑÐ´Ð°Ð»Ð¸ÑÑ Ð¸Ð· ÑÐµÐ·ÐµÑÐ²Ð°
        raid["reserve"] = [
            r for r in raid.get("reserve", [])
            if r["user_id"] != uid
        ]

        # Ð´Ð¾Ð±Ð°Ð²Ð¸ÑÑ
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
    # ÑÐ´Ð°Ð»Ð¸ÑÑ Ð¸Ð· Ð²ÑÐµÑ ÑÐ»Ð¾ÑÐ¾Ð²
    for s in raid["slots"]:
        if user_id in s["users"]:
            s["users"].remove(user_id)

    # ÑÐ´Ð°Ð»Ð¸ÑÑ Ð¸Ð· ÑÐµÐ·ÐµÑÐ²Ð°
    raid["reserve"] = [
        r for r in raid.get("reserve", [])
        if r["user_id"] != user_id
    ]

    # Ð½Ð°Ð¹ÑÐ¸ ÑÐ»Ð¾Ñ
    slot = next((s for s in raid["slots"] if s["role"] == role), None)
    if not slot:
        return

    # Ð´Ð¾Ð±Ð°Ð²Ð¸ÑÑ / ÑÐµÐ·ÐµÑÐ²
    if len(slot["users"]) < slot["capacity"]:
        slot["users"].append(user_id)
    else:
        raid.setdefault("reserve", []).append({
            "role": role,
            "user_id": user_id
        })

def simulate_raid_fill(raid, players_count):
    fake_users = generate_fake_user_ids(players_count)

    # Ð¾ÑÐ¸ÑÑÐºÐ° ÑÐµÐ¹Ð´Ð°
    for s in raid["slots"]:
        s["users"] = []
    raid["reserve"] = []

    # ÑÑÑÐ¾Ð¸Ð¼ Ð¿ÑÐ» ÑÐ¾Ð»ÐµÐ¹ Ð¿Ð¾ ÐºÐ°Ð¿Ð°Ð¼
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
        return await interaction.response.send_message("Ð ÐµÐ¹Ð´ Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½", ephemeral=True)

    if raid.get("status") == "closed":
        return await interaction.response.send_message("Ð ÐµÐ¹Ð´ Ð·Ð°ÐºÑÑÑ", ephemeral=True)

    # ÑÐ¸Ð¼ÑÐ»ÑÑÐ¸Ñ
    simulate_raid_fill(raid, players)


    # Ð¾Ð±Ð½Ð¾Ð²Ð»ÑÐµÐ¼ ÑÐ¾Ð¾Ð±ÑÐµÐ½Ð¸Ðµ (ÑÑÐ¾ Ð³Ð»Ð°Ð²Ð½Ð¾Ðµ)
    msg = await interaction.channel.fetch_message(raid["message_id"])
    await msg.edit(embed=build_embed(raid["raid_id"]), view=RaidView(raid["raid_id"]))

    await interaction.response.send_message(
        f"ð§ª Ð¡Ð¸Ð¼ÑÐ»ÑÑÐ¸Ñ Ð²ÑÐ¿Ð¾Ð»Ð½ÐµÐ½Ð°: {players} Ð¸Ð³ÑÐ¾ÐºÐ¾Ð²",
        ephemeral=True
    )


# =========================================================
# ROLES
# =========================================================

ALL_ROLES = [
    "ÐÑÐ»Ð°Ð²Ð°", "Ð¨ÐµÑÑ", "Ð¢Ð°Ð¹Ð¼ ÑÑÐ¾Ð¿", "ÐÑÐ°Ð»Ñ",
    "ÐÐµÐ´Ð²ÐµÐ¶ÑÐ¸ Ð»Ð°Ð¿Ñ", "ÐÐµÑÑÐ½Ð¸ÐºÐ¸", "ÐÐ°ÑÐ½Ð¸ÐºÐ¸",
    "Ð¨ÐµÐ¿ÑÑÑÐ¸Ð¹ Ð»ÑÐº", "ÐÐ°Ð½ÑÐ¾Ñ Ð°ÑÐ±Ð°Ð»Ñ", "ÐÑÑÑÐ°",
    "ÐÑÐ¸Ð·Ð¼Ð°", "Ð¥Ð¾Ð»Ð¸Ðº", "ÐÑÑÐ¸Ð´"
]

raids = {}

# =========================================================
# ROLE PARSER
# =========================================================

ROLE_CATEGORIES = {
    1: "Ð¢ÐÐÐÐ",
    2: "Ð¥ÐÐÐ«",
    3: "ÐÐÐ¡Ð«",
    4: "ÐÐÐÐÐÐ"
}

def parse_roles(text: str):
    """
    Ð¤Ð¾ÑÐ¼Ð°Ñ ÑÑÑÐ¾ÐºÐ¸:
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
        "open": "ð¢ Open",
        "filling": "ð¡ Filling",
        "full": "ð´ Full",
        "closed": "â Closed"
    }

    total, filled, by_category = get_raid_summary(raid)

    embed = discord.Embed(
        title=f"ð¨ {raid['title']} ð¨",
        color=discord.Color.red()
    )

    embed.description = (
        f"ð Raid ID: `{raid_id}`\n"
        f"ð {raid['time']}\n"
        f"ðï¸ {raid['city']}\n"
        f"âï¸ Gear: {raid['gear']}\n"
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
        # ICON LOGIC (Ð¢ÐÐÐ¯ Ð¡Ð¥ÐÐÐ)
        # =========================

        if filled_slot == 0:
            icon = "â"
        elif reserve_count > 0:
            icon = "â ï¸"
        else:
            icon = "â"

        # =========================
        # TEXT LINE
        # =========================

        line = f"`{slot['index']}` {icon} {slot['role']} ({filled_slot}/{cap})"

        if mentions:
            line += f" â {mentions}"

        if reserve_count > 0:
            line += f" +{reserve_count} Ð² ÑÐµÐ·ÐµÑÐ²Ðµ"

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
            name="â³ Ð ÐµÐ·ÐµÑÐ²",
            value=res_text,
            inline=False
        )

    # =========================
    # FOOTER STATUS
    # =========================

    cat_line = []
    for cat, data in by_category.items():
        emoji = {
            "Ð¢ÐÐÐÐ": "ð¡ï¸",
            "Ð¥ÐÐÐ«": "ð",
            "ÐÐÐ¡Ð«": "âï¸",
            "ÐÐÐÐÐÐ": "ðï¸"
        }.get(cat, "âª")
        cat_line.append(f"{emoji} {cat}: {data['filled']}/{data['cap']}")

    status_text = (
        f"ð¥ {filled}/{total} Ð·Ð°Ð¿Ð¾Ð»Ð½ÐµÐ½Ð¾\n"
        f"{' | '.join(cat_line)}\n"
        f"ð {status_icons.get(raid.get('status','open'))}"
    )

    embed.add_field(
        name="ð Ð¡ÑÐ°ÑÑÑ ÑÐµÐ¹Ð´Ð°",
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
                "Ð ÐµÐ¹Ð´ Ð·Ð°ÐºÑÑÑ",
                ephemeral=True
            )

        # ==================================================
        # ÐÐ©ÐÐ Ð¢ÐÐÐ£Ð©ÐÐ Ð¡ÐÐÐ¢
        # ==================================================

        slot = next(
            (s for s in raid["slots"] if s["role"] == self.role),
            None
        )

        if not slot:
            return await interaction.response.send_message(
                "Ð Ð¾Ð»Ñ Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½Ð°",
                ephemeral=True
            )

        is_glazik = slot["category"] == "ÐÐÐÐÐÐ"

        # ==================================================
        # ÐÐ¡ÐÐ Ð­Ð¢Ð ÐÐ ÐÐÐÐÐÐ
        # ÑÐ´Ð°Ð»ÑÐµÐ¼ ÑÐ¾Ð»ÑÐºÐ¾ ÐÐ-Ð³Ð»Ð°Ð·Ð¸Ðº ÑÐ¾Ð»Ð¸
        # ==================================================

        if not is_glazik:

            for s in raid["slots"]:

                # Ð³Ð»Ð°Ð·Ð¸Ðº Ð½Ðµ ÑÑÐ¾Ð³Ð°ÐµÐ¼
                if s["category"] == "ÐÐÐÐÐÐ":
                    continue

                if uid in s["users"]:
                    s["users"].remove(uid)

            # ÑÐ´Ð°Ð»Ð¸ÑÑ Ð¸Ð· ÑÐµÐ·ÐµÑÐ²Ð° ÐÐ-Ð³Ð»Ð°Ð·Ð¸ÐºÐ°
            raid["reserve"] = [
                r for r in raid.get("reserve", [])
                if not (
                    r["user_id"] == uid
                    and next(
                        (
                            s for s in raid["slots"]
                            if s["role"] == r["role"]
                            and s["category"] != "ÐÐÐÐÐÐ"
                        ),
                        None
                    )
                )
            ]

        # ==================================================
        # ÐÐ¡ÐÐ Ð­Ð¢Ð ÐÐÐÐÐÐ
        # ÑÐ´Ð°Ð»ÑÐµÐ¼ ÑÐ¾Ð»ÑÐºÐ¾ Ð¸Ð· Ð´ÑÑÐ³Ð¸Ñ Ð³Ð»Ð°Ð·Ð¸ÐºÐ¾Ð²
        # ==================================================

        else:

            for s in raid["slots"]:

                if s["category"] != "ÐÐÐÐÐÐ":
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
                            and s["category"] == "ÐÐÐÐÐÐ"
                        ),
                        None
                    )
                )
            ]

        # ==================================================
        # ÐÐ ÐÐÐÐ ÐÐ â Ð£ÐÐ Ð Ð­Ð¢ÐÐ Ð ÐÐÐ
        # ==================================================

        if uid in slot["users"]:
            return await interaction.response.send_message(
                "Ð¢Ñ ÑÐ¶Ðµ Ð·Ð°Ð¿Ð¸ÑÐ°Ð½ Ð½Ð° ÑÑÑ ÑÐ¾Ð»Ñ",
                ephemeral=True
            )

        # ==================================================
        # ÐÐÐÐÐÐÐÐÐÐ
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
        super().__init__(label="â ÐÑÐ¹ÑÐ¸", style=discord.ButtonStyle.danger)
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

        text = "Ð¢Ñ Ð²ÑÑÐµÐ» Ð¸Ð· ÑÐµÐ¹Ð´Ð°" if removed else "Ð¢Ñ Ð½Ðµ Ð² ÑÐµÐ¹Ð´Ðµ"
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
            placeholder="ÐÑÐ±ÐµÑÐ¸ ÑÐ°Ð±Ð»Ð¾Ð½ ÑÐµÐ¹Ð´Ð°",
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        template = self.values[0]

        await interaction.response.send_message(
            f"ÐÑÐ±ÑÐ°Ð½ ÑÐ°Ð±Ð»Ð¾Ð½: {template}",
            ephemeral=True
        )

class RaidCreateView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=60)
        self.add_item(TemplateSelect())

import re

def clean_button_label(role_name: str):
    # ÑÐ´Ð°Ð»ÑÐµÐ¼ Ð²ÑÑ Ð² ÐºÐ²Ð°Ð´ÑÐ°ÑÐ½ÑÑ ÑÐºÐ¾Ð±ÐºÐ°Ñ
    cleaned = re.sub(r"\[.*?\]", "", role_name)

    # ÑÐ±Ð¸ÑÐ°ÐµÐ¼ Ð»Ð¸ÑÐ½Ð¸Ðµ Ð¿ÑÐ¾Ð±ÐµÐ»Ñ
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
            placeholder="ÐÑÐ±ÐµÑÐ¸ ÑÐ¾Ð»Ñ Ð´Ð»Ñ Ð¸Ð³ÑÐ¾ÐºÐ°",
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
                "Ð Ð¾Ð»Ñ Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½Ð°",
                ephemeral=True
            )

        is_glazik = slot["category"] == "ÐÐÐÐÐÐ"

        # ==================================================
        # Ð£ÐÐÐÐÐÐÐ Ð¡Ð¢ÐÐ Ð«Ð¥ Ð ÐÐÐÐ
        # ==================================================

        if not is_glazik:

            for s in raid["slots"]:

                if s["category"] == "ÐÐÐÐÐÐ":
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
                            and s["category"] != "ÐÐÐÐÐÐ"
                        ),
                        None
                    )
                )
            ]

        else:

            for s in raid["slots"]:

                if s["category"] != "ÐÐÐÐÐÐ":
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
                            and s["category"] == "ÐÐÐÐÐÐ"
                        ),
                        None
                    )
                )
            ]

        # ==================================================
        # ÐÐÐÐÐÐÐÐÐÐ
        # ==================================================

        if len(slot["users"]) < slot["capacity"]:

            slot["users"].append(uid)

            result_text = f"â <@{uid}> Ð·Ð°Ð¿Ð¸ÑÐ°Ð½ Ð½Ð° {role}"

        else:

            raid.setdefault("reserve", []).append({
                "role": role,
                "user_id": uid
            })

            result_text = f"â³ <@{uid}> Ð´Ð¾Ð±Ð°Ð²Ð»ÐµÐ½ Ð² ÑÐµÐ·ÐµÑÐ² {role}"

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
            ("TANK", "ÐÑÐ»Ð°Ð²Ð°", 1),
            ("TANK", "Ð¨ÐµÑÑ", 1),
            ("TANK", "Ð¢Ð°Ð¹Ð¼ ÑÑÐ¾Ð¿", 1),
            ("TANK", "ÐÑÐ°Ð»Ñ", 1),
            ("HEAL", "Ð¥Ð¾Ð»Ð¸Ðº", 2),
            ("HEAL", "ÐÑÑÐ¸Ð´", 1),
            ("DPS", "ÐÐµÐ´Ð²ÐµÐ¶ÑÐ¸ Ð»Ð°Ð¿Ñ", 2),
            ("DPS", "ÐÐµÑÑÐ½Ð¸ÐºÐ¸", 1),
            ("DPS", "ÐÐ°ÑÐ½Ð¸ÐºÐ¸", 1),
            ("DPS", "Ð¨ÐµÐ¿ÑÑÑÐ¸Ð¹ Ð»ÑÐº", 1),
            ("DPS", "ÐÐ°Ð½ÑÐ¾Ñ Ð°ÑÐ±Ð°Ð»Ñ", 1),
            ("DPS", "ÐÑÑÑÐ°", 1),
            ("DPS", "ÐÑÐ¸Ð·Ð¼Ð°", 1),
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
    # Ð¡ÐÐÐÐÐÐÐ ÐÐÐ¢ÐÐ
    # =========================

    thread = await msg.create_thread(
        name=f"{raid['title']} â¢ Ð·Ð°Ð¿Ð¸ÑÑ"
    )

    raid["thread_id"] = thread.id

    await thread.send(
        "ð ÐÐ°Ð¿Ð¸ÑÑ ÑÐµÑÐµÐ· ÑÐ¸ÑÑÑ:\n"
        "`1` â Ð·Ð°Ð¿Ð¸ÑÐ°ÑÑÑÑ\n"
        "`-1` â Ð²ÑÐ¿Ð¸ÑÐ°ÑÑÑÑ"
    )

    await interaction.response.send_message("Ð ÐµÐ¹Ð´ ÑÐ¾Ð·Ð´Ð°Ð½", ephemeral=True)

# =========================================================
# CUSTOM RAID MODAL
# =========================================================

class CustomRaidModal(discord.ui.Modal, title="Ð¡Ð¾Ð·Ð´Ð°Ð½Ð¸Ðµ ÐºÐ°ÑÑÐ¾Ð¼ ÑÐµÐ¹Ð´Ð°"):

    title_input = discord.ui.TextInput(
        label="ÐÐ°Ð·Ð²Ð°Ð½Ð¸Ðµ ÐºÐ¾Ð½ÑÐµÐ½ÑÐ°",
        placeholder="BZ GANG",
        required=True,
        max_length=100
    )

    time_input = discord.ui.TextInput(
        label="ÐÑÐµÐ¼Ñ ÑÐ±Ð¾ÑÐ°",
        placeholder="21:00 UTC",
        required=True,
        max_length=50
    )

    city_input = discord.ui.TextInput(
        label="ÐÐ¾ÑÐ¾Ð´",
        placeholder="Martlock",
        required=True,
        max_length=50
    )

    gear_input = discord.ui.TextInput(
        label="Ð£ÑÐ¾Ð²ÐµÐ½Ñ Ð³Ð¸ÑÐ°",
        placeholder="8.1+",
        required=True,
        max_length=20
    )

    roles_input = discord.ui.TextInput(
        label="Ð Ð¾Ð»Ð¸",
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
                "ÐÑÐ¸Ð±ÐºÐ° Ð¿Ð°ÑÑÐ¸Ð½Ð³Ð° ÑÐ¾Ð»ÐµÐ¹",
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
        # Ð¡ÐÐÐÐÐÐÐ ÐÐÐ¢ÐÐ
        # =========================

        thread = await msg.create_thread(
            name=f"{raid['title']} â¢ Ð·Ð°Ð¿Ð¸ÑÑ"
        )

        raid["thread_id"] = thread.id

        await thread.send(
            "ð ÐÐ°Ð¿Ð¸ÑÑ ÑÐµÑÐµÐ· ÑÐ¸ÑÑÑ:\n"
            "`1` â Ð·Ð°Ð¿Ð¸ÑÐ°ÑÑÑÑ\n"
            "`-1` â Ð²ÑÐ¿Ð¸ÑÐ°ÑÑÑÑ"
        )


        await interaction.followup.send(
            "ÐÐ°ÑÑÐ¾Ð¼Ð½ÑÐ¹ ÑÐµÐ¹Ð´ ÑÐ¾Ð·Ð´Ð°Ð½ â",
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
    # ÐÐ©ÐÐ Ð ÐÐÐ
    # ==================================================

    raid = None

    # ÐµÑÐ»Ð¸ raid_id ÑÐºÐ°Ð·Ð°Ð½
    if raid_id:

        raid = raids.get(raid_id)

    # ÐµÑÐ»Ð¸ Ð½ÐµÑ â Ð±ÐµÑÐµÐ¼ Ð¿Ð¾ÑÐ»ÐµÐ´Ð½Ð¸Ð¹ ÑÐµÐ¹Ð´ Ð² ÐºÐ°Ð½Ð°Ð»Ðµ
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
            "Ð ÐµÐ¹Ð´ Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½",
            ephemeral=True
        )

    # ==================================================
    # Ð¢ÐÐÐ¬ÐÐ Ð¡ÐÐÐÐÐ¢ÐÐÐ¬
    # ==================================================

    if interaction.user.id != raid["creator_id"]:

        return await interaction.response.send_message(
            "Ð¢Ð¾Ð»ÑÐºÐ¾ ÑÐ¾Ð·Ð´Ð°ÑÐµÐ»Ñ ÑÐµÐ¹Ð´Ð° Ð¼Ð¾Ð¶ÐµÑ Ð´Ð¾Ð±Ð°Ð²Ð»ÑÑÑ Ð¸Ð³ÑÐ¾ÐºÐ¾Ð²",
            ephemeral=True
        )

    # ==================================================
    # VIEW
    # ==================================================

    await interaction.response.send_message(
        f"ÐÑÐ±ÐµÑÐ¸ ÑÐ¾Ð»Ñ Ð´Ð»Ñ {user.mention}",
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
            "Ð ÐµÐ¹Ð´ Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½",
            ephemeral=True
        )

    voice_channel = None

    # ==================================================
    # ÐÐ¡ÐÐ ÐÐÐÐÐ ÐÐ Ð£ÐÐÐÐÐ
    # ÐÐÐ ÐÐ ÐÐÐÐ¡ Ð¡ÐÐÐÐÐ¢ÐÐÐ¯ Ð ÐÐÐÐ
    # ==================================================

    if channel is None:

        creator = interaction.guild.get_member(
            raid["creator_id"]
        )

        if not creator:
            return await interaction.response.send_message(
                "Ð¡Ð¾Ð·Ð´Ð°ÑÐµÐ»Ñ ÑÐµÐ¹Ð´Ð° Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½",
                ephemeral=True
            )

        if not creator.voice:
            return await interaction.response.send_message(
                "Ð¡Ð¾Ð·Ð´Ð°ÑÐµÐ»Ñ ÑÐµÐ¹Ð´Ð° Ð½Ðµ Ð½Ð°ÑÐ¾Ð´Ð¸ÑÑÑ Ð² Ð³Ð¾Ð»Ð¾ÑÐ¾Ð²Ð¾Ð¼ ÐºÐ°Ð½Ð°Ð»Ðµ",
                ephemeral=True
            )

        voice_channel = creator.voice.channel

    # ==================================================
    # ÐÐ¡ÐÐ Ð£ÐÐÐÐÐÐ Ð¡Ð¡Ð«ÐÐÐ ÐÐÐ ID
    # ==================================================

    else:
        try:
            # Ð¿Ð¾Ð´Ð´ÐµÑÐ¶ÐºÐ°:
            # /check 123456789
            # /check https://discord.com/channels/.../.../123456789

            channel_id = int(channel.split("/")[-1])

            voice_channel = interaction.guild.get_channel(
                channel_id
            )

        except:
            return await interaction.response.send_message(
                "ÐÐµÐ²ÐµÑÐ½Ð°Ñ ÑÑÑÐ»ÐºÐ° Ð¸Ð»Ð¸ ID ÐºÐ°Ð½Ð°Ð»Ð°",
                ephemeral=True
            )

        if not voice_channel:
            return await interaction.response.send_message(
                "ÐÐ°Ð½Ð°Ð» Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½",
                ephemeral=True
            )

        if not isinstance(voice_channel, discord.VoiceChannel):
            return await interaction.response.send_message(
                "Ð­ÑÐ¾ Ð½Ðµ Ð³Ð¾Ð»Ð¾ÑÐ¾Ð²Ð¾Ð¹ ÐºÐ°Ð½Ð°Ð»",
                ephemeral=True
            )

    # ==================================================
    # ÐÐ ÐÐÐÐ ÐÐ
    # ==================================================

    data = await check_voice_members(
        interaction.guild,
        raid,
        voice_channel
    )

    missing_text = (
        "\n".join(
            f"â <@{uid}>"
            for uid in data["missing"]
        )
        if data["missing"]
        else "ÐÐ¸ÐºÐ¾Ð³Ð¾ Ð½ÐµÑ ð"
    )

    embed = discord.Embed(
        title="ð¤ ÐÑÐ¾Ð²ÐµÑÐºÐ° Ð³Ð¾Ð»Ð¾ÑÐ¾Ð²Ð¾Ð³Ð¾ ÐºÐ°Ð½Ð°Ð»Ð°",
        color=discord.Color.orange()
    )

    embed.add_field(
        name="ð¢ ÐÐ°Ð½Ð°Ð»",
        value=voice_channel.mention,
        inline=False
    )

    embed.add_field(
        name="ð¥ Ð Ð³Ð¾Ð»Ð¾ÑÐµ",
        value=f"{data['in_voice']} ÑÐµÐ»Ð¾Ð²ÐµÐº",
        inline=True
    )

    embed.add_field(
        name="ð ÐÐ°Ð¿Ð¸ÑÐ°Ð½Ð¾",
        value=f"{data['signed']} ÑÐµÐ»Ð¾Ð²ÐµÐº",
        inline=True
    )

    embed.add_field(
        name="ð« ÐÑÑÑÑÑÑÐ²ÑÑÑ",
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
        "ÐÑÐ±ÐµÑÐ¸ ÑÐ°Ð±Ð»Ð¾Ð½:",
        view=RaidCreateView(),
        ephemeral=True
    )

@bot.tree.command(name="close")
async def close_raid(interaction: discord.Interaction, raid_id: str):
    raid = raids.get(raid_id)

    if not raid:
        return await interaction.response.send_message("Ð ÐµÐ¹Ð´ Ð½Ðµ Ð½Ð°Ð¹Ð´ÐµÐ½", ephemeral=True)

    raid["status"] = "closed"

    msg = await interaction.channel.fetch_message(raid["message_id"])
    await msg.edit(embed=build_embed(raid_id), view=RaidView(raid_id))

    await interaction.response.send_message("Ð ÐµÐ¹Ð´ Ð·Ð°ÐºÑÑÑ â", ephemeral=True)

@bot.event
async def on_message(message):

    if message.author.bot:
        return

    # =========================
    # ÐÐ©ÐÐ Ð ÐÐÐ ÐÐÐÐÐÐ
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
    # ÐÐÐÐÐ¡Ð¬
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
    # ÐÐ«ÐÐÐ¡ÐÐ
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
