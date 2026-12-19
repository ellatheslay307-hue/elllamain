import asyncio
import base64
import copy
import hashlib
import json
import os
import random
import re
import secrets
import string
import time
import traceback
from pathlib import Path
from typing import Any, Dict

import discord
from discord import app_commands
from fastapi import FastAPI, HTTPException, Request
import uvicorn

# ---------------- CONFIG ----------------
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "YOUR_BOT_TOKEN_HERE")
ADMIN_ROLE_NAME = os.getenv("ADMIN_ROLE_NAME", "Admin")
OWNER_IDS = {
    x.strip() for x in os.getenv("OWNER_IDS", "").split(",") if x.strip()
}
PANEL_ROLE_IDS = {
    x.strip() for x in os.getenv("PANEL_ROLE_IDS", "").split(",") if x.strip()
}
MOBILE_ROLE_IDS = {
    x.strip() for x in os.getenv("MOBILE_ROLE_IDS", "").split(",") if x.strip()
}
SKIN_CHANGER_ROLE_IDS = {
    x.strip() for x in os.getenv("SKIN_CHANGER_ROLE_IDS", "").split(",") if x.strip()
}
MOBILE_SKIN_CHANGER_ROLE_IDS = {
    x.strip() for x in os.getenv("MOBILE_SKIN_CHANGER_ROLE_IDS", "").split(",") if x.strip()
}
HOOD_CUSTOMS_ROLE_IDS = {
    x.strip() for x in os.getenv("HOOD_CUSTOMS_ROLE_IDS", "").split(",") if x.strip()
}
OWNER_ROLE_IDS = {
    x.strip() for x in os.getenv("OWNER_ROLE_IDS", "").split(",") if x.strip()
}
API_SECRET = os.getenv("API_SECRET", "change_this_secret_key")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
LOG_WEBHOOK_URL = os.getenv("LOG_WEBHOOK_URL", "").strip()
LOG_CHANNEL_ID = os.getenv("LOG_CHANNEL_ID", "1582744792507621487").strip()
PORT = int(os.getenv("PORT", "8000"))

DATA_FILE = Path("data.json")
PAYLOAD_MAIN_FILE = Path("payload.lua")
PAYLOAD_MOBILE_FILE = Path("payload_mobile.lua")
PAYLOAD_SKIN_CHANGER_FILE = Path("payload_skin_changer.lua")
PAYLOAD_MOBILE_SKIN_CHANGER_FILE = Path("payload_mobile_skin_changer.lua")
PAYLOAD_HOOD_CUSTOMS_FILE = Path("payload_hood_customs.lua")

GREEN_PINK_GIF_URL = (
    "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExN2tldng3d3E3ZzljZnZnNzI1MXRmdWgzemhoMzAwbWRtdWg0d3NnMiZlcD12MV9naWZzX3JlbGF0ZWQmY3Q9Zw/LKPKf7kxekg3Wflogg/giphy.gif"
)
# panel (main panel + category menus) gif
PANEL_CUTE_GIF_URL = "https://i.pinimg.com/originals/27/37/23/2737235fbb3640ab39cfeb67a2fa493c.gif"
TICKET_GIF_URL = (
    "https://media.giphy.com/media/v1.Y2lkPWVjZjA1ZTQ3dnd6dHBjaW5xMjkycHBxNGxiMWliOXE3aXB2OTB1bGg4enFyanFudSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/lOHtcYgw3aYmfrgSo4/giphy.gif"
)

GREEN_PINK_COLOR = discord.Color.from_rgb(255, 110, 199)
GREEN_ACCENT_COLOR = discord.Color.from_rgb(80, 235, 155)
PINK_COLOR = discord.Color.from_rgb(255, 110, 199)       # hot pink
PINK_SOFT_COLOR = discord.Color.from_rgb(255, 165, 222)  # soft pink
WHITE_COLOR = discord.Color.from_rgb(255, 255, 255)
PURPLE_COLOR = GREEN_PINK_COLOR
SWAN_COLOR = GREEN_PINK_COLOR

# custom emojis for the panel buttons (the id is what matters, the name can be anything)
# if any of these are animated emojis, add animated=True
EMOJI_MAIN = discord.PartialEmoji(name="ella_main", id=1583474612182978630)
EMOJI_SKIN = discord.PartialEmoji(name="ella_skin", id=1583474597716561921)
EMOJI_HOOD = discord.PartialEmoji(name="ella_hood", id=1583474567559778405)


def _hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    use_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), use_salt.encode("utf-8"), 100_000).hex()
    return digest, use_salt


def _verify_password(password: str, stored_hash: str, salt: str) -> bool:
    computed, _ = _hash_password(password, salt)
    return secrets.compare_digest(computed, stored_hash)


# ---------------- STORAGE ----------------
def load_db() -> Dict[str, Any]:
    default_db = {"keys": {}, "configs": {}, "users": {}, "giveaways": {}, "logs": {}}
    if not DATA_FILE.exists():
        return default_db
    try:
        loaded = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            return default_db
        loaded.setdefault("keys", {})
        loaded.setdefault("configs", {})
        loaded.setdefault("users", {})
        loaded.setdefault("giveaways", {})
        loaded.setdefault("logs", {})
        return loaded
    except Exception:
        return default_db


def save_db(db: Dict[str, Any]) -> None:
    DATA_FILE.write_text(json.dumps(db, indent=2), encoding="utf-8")


db = load_db()


# ---------------- DYNAMIC LUAU WRAPPER / OBFUSCATOR ----------------
def wrap_luau_payload(raw_lua: str, key: str) -> str:
    xor_key = [random.randint(17, 240) for _ in range(16)]
    raw_bytes = raw_lua.encode("utf-8")
    encoded_bytes = bytes(b ^ xor_key[i % len(xor_key)] for i, b in enumerate(raw_bytes))
    b64_str = base64.b64encode(encoded_bytes).decode("ascii")

    def rand_var(n=8):
        return "_" + "".join(random.choices(string.ascii_letters, k=n))

    v_b64, v_key, v_out, v_dec, v_fn = rand_var(), rand_var(), rand_var(), rand_var(), rand_var()
    key_table = ",".join(str(k) for k in xor_key)

    return f"""-- Protected Loader ({key[:6]}...)
local {v_b64} = "{b64_str}"
local {v_key} = {{{key_table}}}
local {v_dec} = game:GetService("HttpService"):JSONDecode('"' .. {v_b64} .. '"')
local function {v_fn}(s)
    local b = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
    s = string.gsub(s, '[^'..b..'=]', '')
    return (s:gsub('.', function(x)
        if (x == '=') then return '' end
        local r, f = '', (b:find(x) - 1)
        for i = 6, 1, -1 do r = r .. (f % 2^i - f % 2^(i - 1) > 0 and '1' or '0') end
        return r
    end):gsub('%d%d%d?%d?%d?%d?%d?%d?', function(x)
        if (#x ~= 8) then return '' end
        local c = 0
        for i = 1, 8 do c = c + (x:sub(i, i) == '1' and 2^(8 - i) or 0) end
        return string.char(c)
    end))
end
local raw = {v_fn}({v_dec})
local {v_out} = table.create(#raw)
for i = 1, #raw do
    local kb = {v_key}[((i - 1) % #{v_key}) + 1]
    {v_out}[i] = string.char(bit32.bxor(string.byte(raw, i), kb))
end
local fn, err = loadstring(table.concat({v_out}))
if fn then return fn() else warn("Loader error:", err) end
"""


def _kick_watcher(key: str, hwid: str) -> str:
    body = json.dumps(json.dumps({"key": key, "hwid": hwid}))
    return f"""task.spawn(function()
    local hs = game:GetService("HttpService")
    local req = request or (syn and syn.request) or (http and http.request) or (fluxus and fluxus.request) or http_request
    local player = game:GetService("Players").LocalPlayer
    while req and task.wait(3) do
        local ok, data = pcall(function()
            local res = req({{ Url = "{PUBLIC_BASE_URL}/heartbeat", Method = "POST", Headers = {{ ["Content-Type"] = "application/json" }}, Body = {body} }})
            return hs:JSONDecode(res.Body)
        end)
        if ok and type(data) == "table" and data.kick then
            local reason = data.reason or "You have been kicked by snow.hub staff."
            pcall(function() player:Kick(reason) end)
            task.wait(2)
            if player.Parent then
                pcall(function() game:Shutdown() end)
            end
            break
        end
    end
end)
"""


async def _fetch_roblox_profile(roblox_id: str) -> dict[str, str]:
    rid = (roblox_id or "").strip()
    if not rid or not rid.isdigit():
        return {}
    try:
        import urllib.request

        def _req_user():
            u = urllib.request.Request(
                f"https://users.roblox.com/v1/users/{rid}",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(u, timeout=4) as r:
                return json.loads(r.read().decode("utf-8"))

        def _req_thumb():
            t = urllib.request.Request(
                f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={rid}&size=150x150&format=Png&isCircular=false",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(t, timeout=4) as r:
                return json.loads(r.read().decode("utf-8"))

        udata, tdata = await asyncio.gather(
            asyncio.to_thread(_req_user),
            asyncio.to_thread(_req_thumb),
        )
        thumb_url = ""
        rows = tdata.get("data") or []
        if rows and isinstance(rows, list):
            thumb_url = str(rows[0].get("imageUrl") or "")
        return {
            "id": rid,
            "name": str(udata.get("name") or ""),
            "display_name": str(udata.get("displayName") or ""),
            "profile_url": f"https://www.roblox.com/users/{rid}/profile",
            "avatar_url": thumb_url,
        }
    except Exception:
        return {"id": rid, "profile_url": f"https://www.roblox.com/users/{rid}/profile"}


async def _fetch_discord_profile(discord_id: str) -> dict[str, str]:
    did = (discord_id or "").strip()
    if not did or not did.isdigit():
        return {}
    try:
        user_obj = bot.get_user(int(did))
        if user_obj is None:
            user_obj = await bot.fetch_user(int(did))
        if user_obj:
            return {
                "id": did,
                "username": str(user_obj.name),
                "display_name": str(getattr(user_obj, "global_name", None) or user_obj.name),
                "mention": user_obj.mention,
                "profile_url": f"https://discord.com/users/{did}",
                "avatar_url": str(user_obj.display_avatar.url) if user_obj.display_avatar else "",
            }
    except Exception:
        pass
    return {"id": did, "mention": f"<@{did}>", "profile_url": f"https://discord.com/users/{did}"}


LAST_SEEN: Dict[str, float] = {}
PLAYER_ONLINE_SECONDS = 20


def _is_online(key: str) -> bool:
    return time.time() - LAST_SEEN.get(key, 0) <= PLAYER_ONLINE_SECONDS


class LogActionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _target(self, interaction: discord.Interaction) -> tuple[str, dict] | None:
        if not is_staff(interaction):
            await interaction.response.send_message("you do not have permission to use this.", ephemeral=True)
            return None
        info = db.get("logs", {}).get(str(interaction.message.id), {})
        key = info.get("key", "")
        entry = db["keys"].get(key)
        if not entry:
            await interaction.response.send_message("no valid key is attached to this log.", ephemeral=True)
            return None
        return key, entry

    @discord.ui.button(label="💚 open acc", style=discord.ButtonStyle.primary, custom_id="snow_log_open_acc")
    async def open_acc_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_staff(interaction):
            await interaction.response.send_message("you do not have permission to use this.", ephemeral=True)
            return

        info = db.get("logs", {}).get(str(interaction.message.id), {})
        key = info.get("key", "")
        entry = db["keys"].get(key, {}) if key else {}
        roblox_id = str(info.get("roblox_id") or entry.get("roblox_id") or "").strip()
        discord_id = str(info.get("discord_id") or entry.get("discord_id") or "").strip()
        username = str(entry.get("username") or "").strip()
        hwid = str(entry.get("hwid") or "").strip()

        await interaction.response.defer(ephemeral=True)
        rbx_prof, dc_prof = await asyncio.gather(
            _fetch_roblox_profile(roblox_id),
            _fetch_discord_profile(discord_id),
        )

        lines = []
        if rbx_prof:
            label = rbx_prof.get("display_name") or rbx_prof.get("name") or roblox_id
            handle = f" (@{rbx_prof['name']})" if rbx_prof.get("name") and rbx_prof.get("name") != label else ""
            lines.append(f"**roblox:** [{label}{handle}]({rbx_prof['profile_url']}) (`{roblox_id}`)")
        elif roblox_id.isdigit():
            lines.append(f"**roblox:** [open profile](https://www.roblox.com/users/{roblox_id}/profile) (`{roblox_id}`)")
        else:
            lines.append("**roblox:** none")

        if dc_prof:
            dc_name = dc_prof.get("display_name") or dc_prof.get("username") or discord_id
            lines.append(f"**discord:** [{dc_name}]({dc_prof['profile_url']}) ({dc_prof.get('mention', f'<@{discord_id}>')})")
        elif discord_id.isdigit():
            lines.append(f"**discord:** [open profile](https://discord.com/users/{discord_id}) (<@{discord_id}>)")
        else:
            lines.append("**discord:** none")

        if username:
            lines.append(f"**script account:** `{username}`")
        if key:
            status = "revoked" if entry.get("revoked") else ("online" if _is_online(key) else "offline")
            lines.append(f"**key:** `{key}` ({status})")
        if hwid:
            lines.append(f"**hwid:** `{hwid}`")

        emb = discord.Embed(
            title="💚 account details",
            description="\n".join(lines),
            color=GREEN_PINK_COLOR,
        )
        thumb = rbx_prof.get("avatar_url") or dc_prof.get("avatar_url") or ""
        if thumb:
            emb.set_thumbnail(url=thumb)

        link_view = discord.ui.View()
        if roblox_id.isdigit():
            link_view.add_item(
                discord.ui.Button(
                    label="💚 open roblox acc",
                    style=discord.ButtonStyle.link,
                    url=f"https://www.roblox.com/users/{roblox_id}/profile",
                )
            )
        if discord_id.isdigit():
            link_view.add_item(
                discord.ui.Button(
                    label="open discord",
                    style=discord.ButtonStyle.link,
                    url=f"https://discord.com/users/{discord_id}",
                )
            )

        await interaction.followup.send(embed=emb, view=link_view if link_view.children else None, ephemeral=True)

    @discord.ui.button(label="🩷 revoke key", style=discord.ButtonStyle.danger, custom_id="snow_log_revoke_key")
    async def revoke_key_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        target = await self._target(interaction)
        if not target:
            return
        key, entry = target
        entry["revoked"] = True
        save_db(db)
        note = " the player is online right now and will be kicked within a few seconds." if _is_online(key) else ""
        await interaction.response.send_message(f"revoked key `{key}`.{note}", ephemeral=True)

    @discord.ui.button(label="💚 kick player", style=discord.ButtonStyle.secondary, custom_id="snow_log_kick_player")
    async def kick_player_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        target = await self._target(interaction)
        if not target:
            return
        key, entry = target
        if not _is_online(key):
            await interaction.response.send_message(
                "that player isn't connected right now (no heartbeat from their script), so there's nothing to kick.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        entry["kick_now"] = True
        save_db(db)
        for _ in range(24):
            await asyncio.sleep(0.5)
            if not entry.get("kick_now"):
                await interaction.followup.send(f"kicked the player using key `{key}`.", ephemeral=True)
                return
        entry.pop("kick_now", None)
        save_db(db)
        await interaction.followup.send("no response from the player's script. they may have just left.", ephemeral=True)


def _build_log_view(roblox_id: str = "") -> discord.ui.View:
    view = LogActionView()
    rid = (roblox_id or "").strip()
    if rid.isdigit():
        view.add_item(
            discord.ui.Button(
                label="💚 open roblox acc",
                style=discord.ButtonStyle.link,
                url=f"https://www.roblox.com/users/{rid}/profile",
            )
        )
    return view


def _clip(value: Any, limit: int = 1000) -> str:
    return str(value)[:limit]


def _clean(value: Any, limit: int = 64) -> str:
    return str(value or "").replace("`", "'").replace("\n", " ").replace("\r", " ").strip()[:limit]


_BG_TASKS: set = set()


def _spawn(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _BG_TASKS.add(task)
    task.add_done_callback(_BG_TASKS.discard)
    return task


def _log_channel_id() -> str:
    saved = str(db.get("log_channel_id") or "").strip()
    if saved.isdigit():
        return saved
    return LOG_CHANNEL_ID if LOG_CHANNEL_ID.isdigit() else ""


async def _build_log_embed(
    event_title: str,
    description: str,
    username: str | None = None,
    key: str | None = None,
    hwid: str | None = None,
    roblox_id: str | None = None,
    discord_id: str | None = None,
    color_rgb: tuple[int, int, int] = (255, 110, 199),
    player_name: str = "",
    display_name: str = "",
    place_id: str = "",
    job_id: str = "",
) -> Dict[str, Any]:
    rid = _clean(roblox_id, 20)
    rbx_prof, dc_prof = await asyncio.gather(
        _fetch_roblox_profile(rid),
        _fetch_discord_profile(discord_id or ""),
    )

    rbx_name = rbx_prof.get("name") or _clean(player_name, 40)
    rbx_display = rbx_prof.get("display_name") or _clean(display_name, 40)
    if rid.isdigit():
        label = rbx_display or rbx_name or rid
        handle = f" (@{rbx_name})" if rbx_name and rbx_name != label else ""
        rbx_text = f"[{label}{handle}](https://www.roblox.com/users/{rid}/profile)"
    elif rbx_name:
        rbx_text = f"`{rbx_name}`"
    else:
        rbx_text = "none (the script didn't send a roblox user)"

    dc_text = "none"
    if dc_prof:
        dc_name = dc_prof.get("display_name") or dc_prof.get("username") or dc_prof["id"]
        dc_text = f"[{dc_name}]({dc_prof['profile_url']}) ({dc_prof.get('mention', dc_prof['id'])})"

    fields = [{"name": "player", "value": _clip(rbx_text), "inline": False}]
    if rid.isdigit():
        fields.append({"name": "roblox id", "value": f"`{rid}`", "inline": True})
    if username:
        fields.append({"name": "script account", "value": f"`{_clean(username, 60)}`", "inline": True})
    if key:
        fields.append({"name": "key", "value": f"`{_clean(key, 60)}`", "inline": True})
    fields.append({"name": "discord", "value": _clip(dc_text), "inline": False})
    pid = _clean(place_id, 20)
    if pid.isdigit():
        fields.append({"name": "game", "value": f"[{pid}](https://www.roblox.com/games/{pid})", "inline": True})
    jid = _clean(job_id, 60)
    if jid:
        fields.append({"name": "server id", "value": f"`{jid}`", "inline": True})
    if hwid:
        fields.append({"name": "hwid", "value": f"`{_clean(hwid, 200)}`", "inline": False})

    embed_dict: Dict[str, Any] = {
        "title": event_title,
        "description": description,
        "color": (color_rgb[0] << 16) + (color_rgb[1] << 8) + color_rgb[2],
        "fields": fields,
    }
    thumb_url = rbx_prof.get("avatar_url") or dc_prof.get("avatar_url") or ""
    if thumb_url:
        embed_dict["thumbnail"] = {"url": thumb_url}
    return embed_dict


async def _deliver_log_embed(
    embed_dict: Dict[str, Any],
    key: str = "",
    roblox_id: str = "",
    discord_id: str = "",
) -> tuple[bool, str]:
    errors: list[str] = []
    chan_id = _log_channel_id()
    if chan_id:
        try:
            ch = bot.get_channel(int(chan_id))
            if ch is None:
                ch = await bot.fetch_channel(int(chan_id))
            msg = await ch.send(
                embed=discord.Embed.from_dict(embed_dict),
                view=_build_log_view(roblox_id),
            )
            db.setdefault("logs", {})[str(msg.id)] = {
                "key": key or "",
                "roblox_id": roblox_id or "",
                "discord_id": discord_id or "",
            }
            save_db(db)
            return True, f"sent to <#{chan_id}>"
        except discord.Forbidden:
            errors.append(f"i'm missing permissions in <#{chan_id}> (needs View Channel, Send Messages and Embed Links)")
        except discord.NotFound:
            errors.append(f"channel `{chan_id}` was not found (wrong id, or i'm not in that server)")
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
    else:
        errors.append("no log channel is set (run /setlogchannel)")

    if LOG_WEBHOOK_URL:
        try:
            import urllib.request

            data_bytes = json.dumps({"embeds": [embed_dict]}).encode("utf-8")

            def _post():
                req_obj = urllib.request.Request(
                    LOG_WEBHOOK_URL,
                    data=data_bytes,
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req_obj, timeout=6) as resp:
                    resp.read()

            await asyncio.to_thread(_post)
            return True, "sent through the webhook (webhook logs can't have kick/revoke buttons)"
        except Exception as exc:
            errors.append(f"webhook failed: {type(exc).__name__}: {exc}")

    return False, "; ".join(errors)


async def send_loader_log(
    event_title: str,
    description: str,
    username: str | None = None,
    key: str | None = None,
    hwid: str | None = None,
    roblox_id: str | None = None,
    discord_id: str | None = None,
    color_rgb: tuple[int, int, int] = (255, 110, 199),
    player_name: str = "",
    display_name: str = "",
    place_id: str = "",
    job_id: str = "",
) -> None:
    try:
        embed_dict = await _build_log_embed(
            event_title,
            description,
            username=username,
            key=key,
            hwid=hwid,
            roblox_id=roblox_id,
            discord_id=discord_id,
            color_rgb=color_rgb,
            player_name=player_name,
            display_name=display_name,
            place_id=place_id,
            job_id=job_id,
        )
        ok, detail = await _deliver_log_embed(
            embed_dict,
            key or "",
            roblox_id or "",
            discord_id or "",
        )
        if not ok:
            print(f"[snow.hub] log NOT delivered: {detail}")
    except Exception:
        traceback.print_exc()


def log_event(*args, **kwargs) -> None:
    _spawn(send_loader_log(*args, **kwargs))


# ---------------- FASTAPI APP ----------------
app = FastAPI(title="Script Delivery & Cloud Config API")


@app.get("/")
@app.head("/")
async def health():
    return {"status": "online", "users": len(db["keys"])}


@app.post("/loader")
async def get_loader(request: Request):
    body = await request.json()
    username = str(body.get("username", "")).strip()
    key = str(body.get("key", "")).strip()
    hwid = str(body.get("hwid", "")).strip()
    roblox_id = str(body.get("user_id", "")).strip()
    variant = _normalize_variant(str(body.get("variant", "main")))
    client_info = {
        "player_name": _clean(body.get("player_name"), 40),
        "display_name": _clean(body.get("display_name"), 40),
        "place_id": _clean(body.get("place_id"), 20),
        "job_id": _clean(body.get("job_id"), 60),
    }

    if not key or key not in db["keys"]:
        log_event(
            "snow.hub // invalid key attempt",
            "someone tried to run the loader with an unknown key.",
            username=username or "unknown",
            key=key or "missing",
            hwid=hwid or "none",
            roblox_id=roblox_id or "none",
            color_rgb=(255, 70, 165),
            **client_info,
        )
        return {"success": False, "reason": "Invalid key"}

    entry = db["keys"][key]
    resolved_user = username or str(entry.get("username") or entry.get("discord_tag") or "unknown")
    discord_uid = str(entry.get("discord_id") or "")

    if entry.get("revoked"):
        log_event(
            "snow.hub // revoked key attempt",
            "a revoked key was used in the loader.",
            username=resolved_user,
            key=key,
            hwid=hwid or "none",
            roblox_id=roblox_id or "none",
            discord_id=discord_uid or None,
            color_rgb=(255, 70, 165),
            **client_info,
        )
        return {"success": False, "reason": "Key revoked"}

    bound_hwid = entry.get("hwid")
    if not bound_hwid:
        entry["hwid"] = hwid
        if roblox_id and not entry.get("roblox_id"):
            entry["roblox_id"] = roblox_id
        if username:
            entry["username"] = username
        save_db(db)
    elif bound_hwid != hwid:
        log_event(
            "snow.hub // hwid mismatch alert",
            "script was executed on a different device/hwid than the bound device.",
            username=resolved_user,
            key=key,
            hwid=f"got: {hwid} | bound: {bound_hwid}",
            roblox_id=roblox_id or "none",
            discord_id=discord_uid or None,
            color_rgb=(80, 235, 155),
            **client_info,
        )
        return {"success": False, "reason": "HWID mismatch"}

    if variant == "mobile":
        target_payload = PAYLOAD_MOBILE_FILE
    elif variant == "skin_changer":
        target_payload = PAYLOAD_SKIN_CHANGER_FILE
    elif variant == "mobile_skin":
        target_payload = PAYLOAD_MOBILE_SKIN_CHANGER_FILE
    elif variant == "hood_customs":
        target_payload = PAYLOAD_HOOD_CUSTOMS_FILE
    else:
        target_payload = PAYLOAD_MAIN_FILE
    if not target_payload.exists():
        return {"success": False, "reason": f"{target_payload.name} missing on server"}

    entry.pop("force_kick", None)
    entry.pop("kick_now", None)
    save_db(db)
    LAST_SEEN[key] = time.time()

    raw_script = _kick_watcher(key, hwid) + target_payload.read_text(encoding="utf-8")
    wrapped = wrap_luau_payload(raw_script, key)

    log_event(
        f"snow.hub // {variant} script executed",
        f"user verified and loaded snow.hub ({variant}) payload.",
        username=resolved_user,
        key=key,
        hwid=hwid or "none",
        roblox_id=roblox_id or "none",
        discord_id=discord_uid or None,
        color_rgb=(80, 235, 155),
        **client_info,
    )

    return {
        "success": True,
        "reason": "OK",
        "chunk": wrapped,
    }


@app.post("/heartbeat")
async def heartbeat(request: Request):
    try:
        body = await request.json()
    except Exception:
        return {"kick": False}
    key = str(body.get("key", ""))
    entry = db["keys"].get(key)
    if not entry or str(body.get("hwid", "")) != str(entry.get("hwid")):
        return {"kick": False}
    LAST_SEEN[key] = time.time()
    if entry.get("revoked"):
        return {"kick": True, "reason": "Your key was revoked by snow.hub staff."}
    if entry.pop("kick_now", None):
        save_db(db)
        return {"kick": True, "reason": "You have been kicked by snow.hub staff."}
    return {"kick": False}


@app.get("/config/{key}")
async def fetch_config(key: str):
    if key not in db["keys"] or db["keys"][key].get("revoked"):
        raise HTTPException(status_code=403, detail="Unauthorized key.")
    discord_id = str(db["keys"][key]["discord_id"])
    return {"ok": True, "config": db["configs"].get(discord_id, {})}


@app.post("/config/{key}")
async def update_config(key: str, request: Request):
    if key not in db["keys"] or db["keys"][key].get("revoked"):
        raise HTTPException(status_code=403, detail="Unauthorized key.")
    body = await request.json()
    config_data = body.get("config")
    if not isinstance(config_data, dict):
        raise HTTPException(status_code=400, detail="Invalid config format.")
    discord_id = str(db["keys"][key]["discord_id"])
    db["configs"][discord_id] = config_data
    save_db(db)
    return {"ok": True, "saved_for": discord_id}


# ---------------- DISCORD BOT ----------------
# ---------------- FONTS ----------------
_SMALL_CAPS = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ")
_FULLWIDTH = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ",
)
_MATH_ITALIC = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆ＴＵＶＷＸＹＺ",
)
_MATH_BOLD = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋ＭＮＯＰ𝐐ＲＳＴＵＶＷＸＹ𝐙",
)
_KEEP = re.compile(r"(```.*?```|`[^`]*`|<[^>]*>|https?://[^\s)]+|\{\w+\}|(?<!\S)/\w+|@\w+|\S*\d\S*)", re.S)


def apply_font(text: str, style: str = "smallcaps") -> str:
    if not isinstance(text, str) or not text:
        return text
    s = (style or "smallcaps").strip().lower()
    if s == "plain":
        return text
    if s == "vaporwave":
        return text.translate(_FULLWIDTH)
    if s == "italic":
        return text.translate(_MATH_ITALIC)
    if s == "bold":
        return text.translate(_MATH_BOLD)
    return text.translate(_SMALL_CAPS)


def fancy(text, style: str = "smallcaps"):
    if not isinstance(text, str):
        return text
    parts = _KEEP.split(text)
    return "".join(part if i % 2 else apply_font(part, style) for i, part in enumerate(parts))


def _cute_font(text: str) -> str:
    return apply_font(text, "vaporwave")


_embed_to_dict = discord.Embed.to_dict


def _fancy_embed_to_dict(self):
    data = copy.deepcopy(_embed_to_dict(self))
    for k in ("title", "description"):
        if k in data:
            data[k] = fancy(data[k])
    for field in data.get("fields", []):
        field["name"] = fancy(field["name"])
    if "footer" in data:
        data["footer"]["text"] = fancy(data["footer"].get("text"))
    return data


discord.Embed.to_dict = _fancy_embed_to_dict

_button_to_dict = discord.ui.Button.to_component_dict


def _fancy_button_to_dict(self):
    data = dict(_button_to_dict(self))
    if data.get("label"):
        data["label"] = fancy(data["label"])
    return data


discord.ui.Button.to_component_dict = _fancy_button_to_dict


def _fancy_sender(original):
    async def send(self, content=None, *args, **kwargs):
        return await original(self, fancy(content), *args, **kwargs)
    return send


discord.abc.Messageable.send = _fancy_sender(discord.abc.Messageable.send)
discord.InteractionResponse.send_message = _fancy_sender(discord.InteractionResponse.send_message)
discord.Webhook.send = _fancy_sender(discord.Webhook.send)


class ScriptBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        intents.members = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.invite_cache: Dict[str, Dict[str, int]] = {}

    async def refresh_guild_invites(self, guild: discord.Guild) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        try:
            invites = await guild.invites()
            for inv in invites:
                if inv.inviter:
                    uid = str(inv.inviter.id)
                    counts[uid] = counts.get(uid, 0) + int(inv.uses or 0)
            self.invite_cache[str(guild.id)] = counts
        except Exception:
            counts = dict(self.invite_cache.get(str(guild.id), {}))
        return counts

    async def on_ready(self):
        for g in self.guilds:
            await self.refresh_guild_invites(g)

    async def on_member_join(self, member: discord.Member):
        gid = str(member.guild.id)
        prev = dict(self.invite_cache.get(gid, {}))
        curr = await self.refresh_guild_invites(member.guild)
        inviter_id: str | None = None
        best_delta = 0
        for uid, cnt in curr.items():
            delta = cnt - prev.get(uid, 0)
            if delta > best_delta:
                best_delta = delta
                inviter_id = uid
        if inviter_id:
            invites_db = db.setdefault("invites", {}).setdefault(gid, {})
            invites_db[inviter_id] = int(invites_db.get(inviter_id, 0)) + 1
            save_db(db)

    async def setup_hook(self):
        self.add_view(SnowPanelView())
        self.add_view(SnowCategoryMenuView(variant="main"))
        self.add_view(SnowCategoryMenuView(variant="mobile"))
        self.add_view(SnowCategoryMenuView(variant="skin_changer"))
        self.add_view(SnowCategoryMenuView(variant="mobile_skin"))
        self.add_view(SnowCategoryMenuView(variant="hood_customs"))
        self.add_view(LogActionView())
        self.add_view(TicketPanelView())
        self.add_view(TicketControlView())
        await self.tree.sync()


bot = ScriptBot()


def _sync_access_from_db() -> None:
    global OWNER_IDS, OWNER_ROLE_IDS, PANEL_ROLE_IDS, MOBILE_ROLE_IDS, SKIN_CHANGER_ROLE_IDS, MOBILE_SKIN_CHANGER_ROLE_IDS, HOOD_CUSTOMS_ROLE_IDS
    saved = db.get("access")
    if not isinstance(saved, dict):
        return
    if "owner_ids" in saved:
        OWNER_IDS = {str(x).strip() for x in saved.get("owner_ids", []) if str(x).strip()}
    if "owner_role_ids" in saved:
        OWNER_ROLE_IDS = {str(x).strip() for x in saved.get("owner_role_ids", []) if str(x).strip()}
    if "panel_role_ids" in saved:
        PANEL_ROLE_IDS = {str(x).strip() for x in saved.get("panel_role_ids", []) if str(x).strip()}
    if "mobile_role_ids" in saved:
        MOBILE_ROLE_IDS = {str(x).strip() for x in saved.get("mobile_role_ids", []) if str(x).strip()}
    if "skin_changer_role_ids" in saved:
        SKIN_CHANGER_ROLE_IDS = {str(x).strip() for x in saved.get("skin_changer_role_ids", []) if str(x).strip()}
    if "mobile_skin_role_ids" in saved:
        MOBILE_SKIN_CHANGER_ROLE_IDS = {str(x).strip() for x in saved.get("mobile_skin_role_ids", []) if str(x).strip()}
    if "hood_customs_role_ids" in saved:
        HOOD_CUSTOMS_ROLE_IDS = {str(x).strip() for x in saved.get("hood_customs_role_ids", []) if str(x).strip()}


def _save_access_to_db() -> None:
    db["access"] = {
        "owner_ids": sorted(OWNER_IDS),
        "owner_role_ids": sorted(OWNER_ROLE_IDS),
        "panel_role_ids": sorted(PANEL_ROLE_IDS),
        "mobile_role_ids": sorted(MOBILE_ROLE_IDS),
        "skin_changer_role_ids": sorted(SKIN_CHANGER_ROLE_IDS),
        "mobile_skin_role_ids": sorted(MOBILE_SKIN_CHANGER_ROLE_IDS),
        "hood_customs_role_ids": sorted(HOOD_CUSTOMS_ROLE_IDS),
    }
    save_db(db)


_sync_access_from_db()


def has_owner_access(user: discord.abc.User) -> bool:
    if str(user.id) in OWNER_IDS:
        return True
    if isinstance(user, discord.Member):
        if user.guild and user.guild.owner_id == user.id:
            return True
        return any(str(r.id) in OWNER_ROLE_IDS for r in user.roles)
    return False


def _user_has_any_role(user: discord.abc.User, role_ids: set[str]) -> bool:
    if not role_ids or not isinstance(user, discord.Member):
        return False
    return any(str(r.id) in role_ids for r in user.roles)


def _normalize_variant(variant: str | None) -> str:
    v = (variant or "main").strip().lower().replace(" ", "_").replace("-", "_")
    if v in ("mobile", "mobile_main"):
        return "mobile"
    if v in ("skin_changer", "skin"):
        return "skin_changer"
    if v in ("mobile_skin", "mobile_skin_changer", "mobileskin"):
        return "mobile_skin"
    if v in ("hood_customs", "hood_custom", "hc", "hood"):
        return "hood_customs"
    return "main"


def has_variant_access(user: discord.abc.User, variant: str = "main") -> bool:
    if has_owner_access(user):
        return True
    v = _normalize_variant(variant)
    if v == "main":
        target_roles = PANEL_ROLE_IDS
    elif v == "mobile":
        target_roles = MOBILE_ROLE_IDS
    elif v == "skin_changer":
        target_roles = SKIN_CHANGER_ROLE_IDS
    elif v == "mobile_skin":
        target_roles = MOBILE_SKIN_CHANGER_ROLE_IDS
    elif v == "hood_customs":
        target_roles = HOOD_CUSTOMS_ROLE_IDS
    else:
        target_roles = PANEL_ROLE_IDS

    if not target_roles:
        return False
    return _user_has_any_role(user, target_roles)


def is_staff(interaction: discord.Interaction) -> bool:
    if has_owner_access(interaction.user):
        return True
    perms = getattr(interaction.user, "guild_permissions", None)
    if perms and perms.administrator:
        return True
    return False


@bot.tree.command(name="genkey", description="Generate a single-use HWID/UserId key for a Discord user")
@app_commands.describe(user="Discord user to assign the key to")
async def genkey_cmd(interaction: discord.Interaction, user: discord.User):
    if not is_staff(interaction):
        await interaction.response.send_message("You don't have permission to use this.", ephemeral=True)
        return

    new_key = "ELLA-" + secrets.token_hex(8).upper()
    db["keys"][new_key] = {
        "discord_id": str(user.id),
        "discord_tag": str(user),
        "hwid": None,
        "roblox_id": None,
        "revoked": False,
    }
    save_db(db)
    await interaction.response.send_message(
        f"Generated key for {user.mention}:\n`{new_key}`\n*(Locks to their HWID + Roblox UserId on first execution)*",
        ephemeral=True,
    )


@bot.tree.command(name="whitelist", description="Whitelist a user directly with a pre-bound Roblox UserId")
@app_commands.describe(user="Discord user", roblox_userid="Roblox UserId to bind")
async def whitelist_cmd(interaction: discord.Interaction, user: discord.User, roblox_userid: str):
    if not is_staff(interaction):
        await interaction.response.send_message("You don't have permission to use this.", ephemeral=True)
        return

    new_key = "ELLA-" + secrets.token_hex(8).upper()
    db["keys"][new_key] = {
        "discord_id": str(user.id),
        "discord_tag": str(user),
        "hwid": None,
        "roblox_id": roblox_userid.strip(),
        "revoked": False,
    }
    save_db(db)
    await interaction.response.send_message(
        f"Whitelisted {user.mention} (Roblox ID `{roblox_userid}`):\nKey: `{new_key}`",
        ephemeral=True,
    )


@bot.tree.command(name="revoke", description="Revoke a user's key or reset their HWID")
@app_commands.describe(user="Discord user to revoke", reset_hwid_only="Only reset HWID instead of revoking")
async def revoke_cmd(interaction: discord.Interaction, user: discord.User, reset_hwid_only: bool = False):
    if not is_staff(interaction):
        await interaction.response.send_message("You don't have permission to use this.", ephemeral=True)
        return

    changed = 0
    for _, v in db["keys"].items():
        if v.get("discord_id") == str(user.id):
            if reset_hwid_only:
                v["hwid"] = None
            else:
                v["revoked"] = True
            changed += 1

    save_db(db)
    if changed == 0:
        await interaction.response.send_message("No keys found for that user.", ephemeral=True)
    elif reset_hwid_only:
        await interaction.response.send_message(f"Reset HWID for {user.mention} ({changed} key(s)).", ephemeral=True)
    else:
        await interaction.response.send_message(f"Revoked {changed} key(s) for {user.mention}.", ephemeral=True)


@bot.tree.command(name="setlogchannel", description="set the channel where script execution logs are posted")
@app_commands.describe(channel="text channel for the logs")
async def setlogchannel_cmd(interaction: discord.Interaction, channel: discord.TextChannel):
    if not is_staff(interaction):
        await interaction.response.send_message("you do not have permission to use this.", ephemeral=True)
        return
    perms = channel.permissions_for(channel.guild.me)
    missing = [
        name
        for name, has in (
            ("view channel", perms.view_channel),
            ("send messages", perms.send_messages),
            ("embed links", perms.embed_links),
        )
        if not has
    ]
    db["log_channel_id"] = str(channel.id)
    save_db(db)
    if missing:
        text = f"saved {channel.mention} as the log channel, but i'm missing **{', '.join(missing)}** there. logs won't send until that's fixed."
    else:
        text = f"logs will now be posted in {channel.mention}. run `/testlog` to check it."
    await interaction.response.send_message(text, ephemeral=True)


@bot.tree.command(name="testlog", description="send a test log to the log channel and show the exact error if it fails")
async def testlog_cmd(interaction: discord.Interaction):
    if not is_staff(interaction):
        await interaction.response.send_message("you do not have permission to use this.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    embed_dict = await _build_log_embed(
        "snow.hub // test log",
        "if you can see this, logging works.",
        username="test",
        hwid="test-hwid",
        discord_id=str(interaction.user.id),
        player_name="test_player",
    )
    ok, detail = await _deliver_log_embed(embed_dict, discord_id=str(interaction.user.id))
    await interaction.followup.send(("test log sent: " if ok else "test log FAILED: ") + detail, ephemeral=True)


# ---------------- MODERATION COMMANDS ----------------
def _parse_duration_seconds(raw: str) -> int | None:
    s = (raw or "").strip().lower()
    if not s:
        return None
    if s.isdigit():
        val = int(s)
        return val if val > 0 else None
    unit = s[-1]
    num_part = s[:-1].strip()
    if not num_part.isdigit():
        return None
    val = int(num_part)
    if val <= 0:
        return None
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}.get(unit)
    return val * mult if mult else None


def _can_ban(interaction: discord.Interaction) -> bool:
    if is_staff(interaction):
        return True
    perms = getattr(interaction.user, "guild_permissions", None)
    return bool(perms and perms.ban_members)


def _can_kick(interaction: discord.Interaction) -> bool:
    if is_staff(interaction):
        return True
    perms = getattr(interaction.user, "guild_permissions", None)
    return bool(perms and perms.kick_members)


def _can_manage_messages(interaction: discord.Interaction) -> bool:
    if is_staff(interaction):
        return True
    perms = getattr(interaction.user, "guild_permissions", None)
    return bool(perms and perms.manage_messages)


@bot.tree.command(name="ban", description="Ban a member from the server")
@app_commands.describe(member="Member to ban", reason="Reason for the ban", delete_message_days="Days of messages to delete (0-7)")
async def ban_cmd(interaction: discord.Interaction, member: discord.Member, reason: str = "Banned by staff", delete_message_days: int = 0):
    if not _can_ban(interaction):
        await interaction.response.send_message("You don't have permission to ban members.", ephemeral=True)
        return
    if interaction.guild is None:
        await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
        return
    if member.id in (interaction.user.id, bot.user.id):
        await interaction.response.send_message("You can't ban that user.", ephemeral=True)
        return
    if interaction.guild.me and member.top_role >= interaction.guild.me.top_role and interaction.guild.owner_id != bot.user.id:
        await interaction.response.send_message("That member has a higher or equal role to me.", ephemeral=True)
        return
    days_clamped = max(0, min(7, delete_message_days))
    await member.ban(reason=reason, delete_message_seconds=days_clamped * 86400)
    await interaction.response.send_message(f"Banned {member.mention} (`{member.id}`) — {reason}")


@bot.tree.command(name="kick", description="Kick a member from the server")
@app_commands.describe(member="Member to kick", reason="Reason for the kick")
async def kick_cmd(interaction: discord.Interaction, member: discord.Member, reason: str = "Kicked by staff"):
    if not _can_kick(interaction):
        await interaction.response.send_message("You don't have permission to kick members.", ephemeral=True)
        return
    if interaction.guild is None:
        await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
        return
    if member.id in (interaction.user.id, bot.user.id):
        await interaction.response.send_message("You can't kick that user.", ephemeral=True)
        return
    if interaction.guild.me and member.top_role >= interaction.guild.me.top_role and interaction.guild.owner_id != bot.user.id:
        await interaction.response.send_message("That member has a higher or equal role to me.", ephemeral=True)
        return
    await member.kick(reason=reason)
    await interaction.response.send_message(f"Kicked {member.mention} (`{member.id}`) — {reason}")


@bot.tree.command(name="purge", description="Delete recent messages in the current channel")
@app_commands.describe(amount="Number of messages to delete (1-100)", member="Optional: only delete messages from this member")
async def purge_cmd(interaction: discord.Interaction, amount: int, member: discord.Member | None = None):
    if not _can_manage_messages(interaction):
        await interaction.response.send_message("You don't have permission to delete messages.", ephemeral=True)
        return
    if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
        await interaction.response.send_message("Messages can't be bulk-deleted here.", ephemeral=True)
        return
    count = max(1, min(100, amount))
    await interaction.response.defer(ephemeral=True)
    check_fn = (lambda m: m.author.id == member.id) if member else None
    deleted = await interaction.channel.purge(limit=count, check=check_fn)
    await interaction.followup.send(f"Deleted **{len(deleted)}** message(s).", ephemeral=True)


# ---------------- PANEL UI (BUTTONS + MODAL) ----------------
def _fmt_bracket_ids(raw_or_set: set[str] | str | None, mention_role: bool = False) -> str:
    if isinstance(raw_or_set, str):
        items = [x.strip() for x in raw_or_set.split(",") if x.strip()]
    elif isinstance(raw_or_set, set):
        items = sorted(x.strip() for x in raw_or_set if x.strip())
    else:
        items = []
    if not items:
        return "[                               ]"
    if mention_role:
        return "[ " + ", ".join(f"<@&{rid}> (`{rid}`)" for rid in items) + " ]"
    return "[ " + ", ".join(f"<@{uid}> (`{uid}`)" for uid in items) + " ]"


def build_panel_embed(
    owner_id: str | None = None,
    customer_role_id: str | None = None,
    owner_role: str | None = None,
) -> discord.Embed:
    embed = discord.Embed(
        description=(
            "꧁⎝ 𓆩༺✧༻𓆪 ⎠꧂\n"
            "- ꒰১ ໒꒱ 𝐰𝐞𝐥𝐜𝐨𝐦𝐞 𝐭𝐨 𝐞𝐥𝐥𝐚 𝐩𝐚𝐧𝐞𝐥\n"
            "-   ⋆˚࿔  pick a build button below to open your main script ! 🩷\n"
            "- 🩷 register  ˖  🎀 get key ˖ 🌸 get script ˖ 💗 reset hwid\n\n"
            "⊹₊˚‧︵‿₊୨୧₊‿︵‧˚₊⊹"
        ),
        color=WHITE_COLOR,
    )
    embed.set_image(url=PANEL_CUTE_GIF_URL)
    return embed


def build_category_menu_embed(variant: str = "main") -> discord.Embed:
    v = _normalize_variant(variant)
    label_map = {
        "mobile": "mobile main",
        "skin_changer": "skin changer",
        "mobile_skin": "mobile skin",
        "hood_customs": "hood customs",
        "main": "main",
    }
    label = label_map[v]

    embed = discord.Embed(
        title=f"₊˚ʚ 🩷 {_cute_font('ella')} // {_cute_font(label)} 🎀 ɞ˚₊",
        description=(
            f"🌸 *{_cute_font(label + ' menu')}* 🩷 ‧₊˚ ⋅\n"
            "╭─────────── ⋆ 🩷 ⋆ ───────────╮\n"
            "│ 🎀 use the buttons below to manage your account, key, script, or hwid \n"
            "╰─────────── ⋆ 🩷 ⋆ ───────────╯"
        ),
        color=PINK_SOFT_COLOR,
    )
    embed.set_thumbnail(url=PANEL_CUTE_GIF_URL)
    embed.add_field(name=f"🩷 ₊˚ {_cute_font('register')} ˚₊", value="╰─ pick a username and password to create your account and get your `ELLA-...` key.", inline=False)
    embed.add_field(name=f"🎀 ₊˚ {_cute_font('get key')} ˚₊", value="╰─ verify your username and password to view your key.", inline=False)
    embed.add_field(name=f"🌸 ₊˚ {_cute_font('get script')} ˚₊", value=f"╰─ verify your login & key to get your **{label}** loader script.", inline=False)
    embed.add_field(name=f"💗 ₊˚ {_cute_font('reset hwid')} ˚₊", value="╰─ reset your bound hwid so you can use your key on a new device.", inline=False)
    embed.set_footer(text=f"🩷 {_cute_font('ella')} ~ {label} 🎀")
    return embed


def _find_user_by_username(username: str) -> tuple[str | None, dict | None]:
    target = username.strip().lower()
    for uid, udata in db.get("users", {}).items():
        if str(udata.get("username", "")).strip().lower() == target:
            return str(uid), udata
    return None, None


def _issue_key_for_user(discord_user: discord.abc.User, username: str) -> str:
    uid = str(discord_user.id)
    for k, entry in db["keys"].items():
        if entry.get("discord_id") == uid and not entry.get("revoked"):
            entry["username"] = username
            save_db(db)
            return k
    new_key = "ELLA-" + secrets.token_hex(8).upper()
    db["keys"][new_key] = {
        "discord_id": uid,
        "discord_tag": str(discord_user),
        "username": username,
        "hwid": None,
        "roblox_id": None,
        "revoked": False,
    }
    save_db(db)
    return new_key


def _build_loader_snippet(key: str, username: str = "user", variant: str = "main") -> str:
    v_clean = _normalize_variant(variant)
    return (
        f'-- snow.hub ({v_clean}) loader\n'
        f'local USERNAME = "{username}"\n'
        f'local KEY = "{key}"\n'
        f'local VARIANT = "{v_clean}"\n'
        'local HWID = (gethwid and tostring(gethwid())) or tostring(game:GetService("RbxAnalyticsService"):GetClientId())\n'
        'local HttpService = game:GetService("HttpService")\n'
        'local LP = game:GetService("Players").LocalPlayer\n\n'
        'local ok, response = pcall(function()\n'
        '    local request = request or (syn and syn.request) or (http and http.request) or (fluxus and fluxus.request) or http_request\n'
        '    if not request then error("Executor does not support HTTP requests.") end\n'
        '    return request({\n'
        f'        Url = "{PUBLIC_BASE_URL}/loader",\n'
        '        Method = "POST",\n'
        '        Headers = { ["Content-Type"] = "application/json" },\n'
        '        Body = HttpService:JSONEncode({ username = USERNAME, key = KEY, hwid = HWID, variant = VARIANT, user_id = tostring(LP.UserId), player_name = LP.Name, display_name = LP.DisplayName, place_id = tostring(game.PlaceId), job_id = tostring(game.JobId) })\n'
        '    })\n'
        'end)\n\n'
        'if not ok then error("[snow.hub] Could not reach server: " .. tostring(response)) end\n\n'
        'local data = HttpService:JSONDecode(response.Body)\n'
        'if not data.success then\n'
        '    if data.reason == "HWID mismatch" then\n'
        '        game:GetService("Players").LocalPlayer:Kick("Wrong device detected. Join https://discord.gg/EYS66HK3M to reset your HWID in the panel.")\n'
        '    elseif data.reason == "Kicked by staff" then\n'
        '        game:GetService("Players").LocalPlayer:Kick("You have been kicked by snow.hub staff.")\n'
        '    end\n'
        '    error("[snow.hub] " .. (data.reason or "Unknown error"))\n'
        'end\n\n'
        'loadstring(data.chunk)()\n'
    )


class RegisterModal(discord.ui.Modal, title="register account"):
    username_input = discord.ui.TextInput(label="username", placeholder="pick a username", required=True, min_length=2, max_length=40)
    password_input = discord.ui.TextInput(label="password", placeholder="pick a password", required=True, min_length=3, max_length=80)

    async def on_submit(self, interaction: discord.Interaction):
        uname = self.username_input.value.strip()
        pwd = self.password_input.value
        existing_uid, _ = _find_user_by_username(uname)
        if existing_uid and existing_uid != str(interaction.user.id):
            await interaction.response.send_message(f"username `{uname}` is already taken.", ephemeral=True)
            return
        pw_hash, salt = _hash_password(pwd)
        uid = str(interaction.user.id)
        key = _issue_key_for_user(interaction.user, uname)
        db["users"][uid] = {"username": uname, "password_hash": pw_hash, "salt": salt, "key": key}
        save_db(db)
        await interaction.response.send_message(f"registered `{uname}` ~ here is your key:\n`{key}`", ephemeral=True)


class GetKeyAuthModal(discord.ui.Modal, title="get key // verify login"):
    username_input = discord.ui.TextInput(label="username", placeholder="enter your username", required=True, max_length=40)
    password_input = discord.ui.TextInput(label="password", placeholder="enter your password", required=True, max_length=80)

    async def on_submit(self, interaction: discord.Interaction):
        uname = self.username_input.value.strip()
        pwd = self.password_input.value
        uid, udata = _find_user_by_username(uname)
        if not udata or not _verify_password(pwd, udata.get("password_hash", ""), udata.get("salt", "")):
            await interaction.response.send_message("invalid username or password.", ephemeral=True)
            return
        key = _issue_key_for_user(interaction.user, uname)
        udata["key"] = key
        db["users"][uid] = udata
        save_db(db)
        await interaction.response.send_message(f"verified `{uname}` ~ your key:\n`{key}`", ephemeral=True)


class GetScriptAuthModal(discord.ui.Modal):
    username_input = discord.ui.TextInput(label="username", placeholder="enter your username", required=True, max_length=40)
    password_input = discord.ui.TextInput(label="password", placeholder="enter your password", required=True, max_length=80)
    key_input = discord.ui.TextInput(label="key", placeholder="enter your ELLA-... key", required=True, max_length=64)

    def __init__(self, variant: str = "main"):
        self.variant = _normalize_variant(variant)
        title_map = {
            "mobile": "get mobile script // verify",
            "skin_changer": "get skin changer script // verify",
            "mobile_skin": "get mobile skin script // verify",
            "hood_customs": "get hood customs script // verify",
            "main": "get script // verify",
        }
        super().__init__(title=title_map[self.variant])

    async def on_submit(self, interaction: discord.Interaction):
        uname = self.username_input.value.strip()
        pwd = self.password_input.value
        submitted_key = self.key_input.value.strip()
        uid, udata = _find_user_by_username(uname)
        if not udata or not _verify_password(pwd, udata.get("password_hash", ""), udata.get("salt", "")):
            await interaction.response.send_message("invalid username or password.", ephemeral=True)
            return
        key_entry = db["keys"].get(submitted_key)
        if not key_entry or key_entry.get("revoked"):
            await interaction.response.send_message("invalid or revoked key.", ephemeral=True)
            return
        if str(key_entry.get("discord_id")) != str(uid):
            await interaction.response.send_message("this key does not belong to that account.", ephemeral=True)
            return
        if not PUBLIC_BASE_URL:
            await interaction.response.send_message("server `PUBLIC_BASE_URL` is not set yet.", ephemeral=True)
            return
        label_map = {
            "mobile": "mobile main",
            "skin_changer": "skin changer",
            "mobile_skin": "mobile skin",
            "hood_customs": "hood customs",
            "main": "main",
        }
        snippet = _build_loader_snippet(submitted_key, uname, variant=self.variant)
        await interaction.response.send_message(
            f"verified `{uname}` and key `{submitted_key}` ~ your **{label_map[self.variant]}** loader script:\n```lua\n{snippet}\n```",
            ephemeral=True,
        )


HWID_RESET_COOLDOWN_SECONDS = 7 * 24 * 60 * 60


def _format_cooldown_remaining(seconds_left: float) -> str:
    rem = max(1, int(seconds_left))
    days, rem = divmod(rem, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if not parts:
        parts.append(f"{seconds}s")
    return " ".join(parts)


class ResetHwidAuthModal(discord.ui.Modal, title="reset hwid // verify login"):
    username_input = discord.ui.TextInput(label="username", placeholder="enter your username", required=True, max_length=40)
    password_input = discord.ui.TextInput(label="password", placeholder="enter your password", required=True, max_length=80)

    async def on_submit(self, interaction: discord.Interaction):
        uname = self.username_input.value.strip()
        pwd = self.password_input.value
        uid, udata = _find_user_by_username(uname)
        if not udata or not _verify_password(pwd, udata.get("password_hash", ""), udata.get("salt", "")):
            await interaction.response.send_message("invalid username or password.", ephemeral=True)
            return

        requester_is_owner_or_staff = has_owner_access(interaction.user) or is_staff(interaction)
        if str(uid) != str(interaction.user.id) and not requester_is_owner_or_staff:
            await interaction.response.send_message("this account belongs to a different discord user.", ephemeral=True)
            return

        now_ts = time.time()
        last_reset_ts = float(udata.get("last_hwid_reset_at") or 0)
        if not requester_is_owner_or_staff and last_reset_ts > 0:
            elapsed = now_ts - last_reset_ts
            if elapsed < HWID_RESET_COOLDOWN_SECONDS:
                remaining_str = _format_cooldown_remaining(HWID_RESET_COOLDOWN_SECONDS - elapsed)
                await interaction.response.send_message(
                    f"buyers can only reset hwid once every 1 week. try again in **{remaining_str}**.",
                    ephemeral=True,
                )
                return

        updated = 0
        for _, entry in db["keys"].items():
            if str(entry.get("discord_id")) == str(uid) and not entry.get("revoked"):
                entry["hwid"] = None
                updated += 1
        if updated == 0:
            await interaction.response.send_message("no active key found yet.", ephemeral=True)
            return
        if not requester_is_owner_or_staff:
            udata["last_hwid_reset_at"] = now_ts
            db["users"][uid] = udata
        save_db(db)
        await interaction.response.send_message(
            f"reset hwid for `{uname}` across **{updated}** active key(s).",
            ephemeral=True,
        )


class SnowCategoryMenuView(discord.ui.View):
    def __init__(self, variant: str = "main"):
        super().__init__(timeout=None)
        self.variant = _normalize_variant(variant)
        prefix_map = {
            "mobile": "snow_menu_mobile",
            "skin_changer": "snow_menu_skin_changer",
            "mobile_skin": "snow_menu_mobile_skin",
            "hood_customs": "snow_menu_hood_customs",
            "main": "snow_menu_main",
        }
        prefix = prefix_map[self.variant]

        for label, suffix, cb in (
            ("🩷 register", "register", self._on_register),
            ("🎀 get key", "get_key", self._on_get_key),
            ("🌸 get script", "get_script", self._on_get_script),
            ("💗 reset hwid", "reset_hwid", self._on_reset_hwid),
        ):
            btn = discord.ui.Button(label=label, style=discord.ButtonStyle.secondary, custom_id=f"{prefix}_{suffix}")
            btn.callback = cb
            self.add_item(btn)

    async def _ensure_allowed(self, interaction: discord.Interaction) -> bool:
        if not has_variant_access(interaction.user, self.variant):
            await interaction.response.send_message("you do not have permission to use this.", ephemeral=True)
            return False
        return True

    async def _on_register(self, interaction: discord.Interaction):
        if await self._ensure_allowed(interaction):
            await interaction.response.send_modal(RegisterModal())

    async def _on_get_key(self, interaction: discord.Interaction):
        if await self._ensure_allowed(interaction):
            await interaction.response.send_modal(GetKeyAuthModal())

    async def _on_get_script(self, interaction: discord.Interaction):
        if await self._ensure_allowed(interaction):
            await interaction.response.send_modal(GetScriptAuthModal(variant=self.variant))

    async def _on_reset_hwid(self, interaction: discord.Interaction):
        if await self._ensure_allowed(interaction):
            await interaction.response.send_modal(ResetHwidAuthModal())


class SnowPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _ensure_variant_allowed(self, interaction: discord.Interaction, variant: str) -> bool:
        if not has_variant_access(interaction.user, variant):
            await interaction.response.send_message("you do not have permission to use this.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="main script", emoji=EMOJI_MAIN, style=discord.ButtonStyle.secondary, custom_id="snow_panel_cat_main")
    async def main_cat_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._ensure_variant_allowed(interaction, "main"):
            await interaction.response.send_message(embed=build_category_menu_embed("main"), view=SnowCategoryMenuView("main"), ephemeral=True)

    @discord.ui.button(label="skin changer", emoji=EMOJI_SKIN, style=discord.ButtonStyle.secondary, custom_id="snow_panel_cat_skin_changer")
    async def skin_changer_cat_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._ensure_variant_allowed(interaction, "skin_changer"):
            await interaction.response.send_message(embed=build_category_menu_embed("skin_changer"), view=SnowCategoryMenuView("skin_changer"), ephemeral=True)

    @discord.ui.button(label="hood customs", emoji=EMOJI_HOOD, style=discord.ButtonStyle.secondary, custom_id="snow_panel_cat_hood_customs")
    async def hood_customs_cat_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if await self._ensure_variant_allowed(interaction, "hood_customs"):
            await interaction.response.send_message(embed=build_category_menu_embed("hood_customs"), view=SnowCategoryMenuView("hood_customs"), ephemeral=True)


VIDEO_EXTS = (".mp4", ".mov", ".webm", ".mkv", ".m4v")


def _check_video(video: discord.Attachment, guild: discord.Guild | None) -> str | None:
    name = (video.filename or "").lower()
    ctype = (video.content_type or "").lower()
    if not (ctype.startswith("video/") or name.endswith(VIDEO_EXTS)):
        return "that file isn't a video. use .mp4, .mov, .webm, .mkv, or .m4v."
    limit = getattr(guild, "filesize_limit", None) or 10 * 1024 * 1024
    if video.size > limit:
        return (
            f"that video is **{video.size / 1048576:.1f} MB** but this server only allows "
            f"**{limit / 1048576:.0f} MB** uploads."
        )
    return None


async def _post_with_video(
    interaction: discord.Interaction,
    video: discord.Attachment,
    embed: discord.Embed,
    view: discord.ui.View | None = None,
    content: str | None = None,
    target_channel: discord.abc.Messageable | None = None,
    defer_interaction: bool = True,
) -> discord.Message:
    if defer_interaction and not interaction.response.is_done():
        await interaction.response.defer(ephemeral=True)

    channel = target_channel or interaction.channel
    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        raise RuntimeError("target channel is not a text channel")

    if interaction.guild and interaction.guild.me:
        perms = channel.permissions_for(interaction.guild.me)
        if not (perms.send_messages and perms.attach_files and perms.embed_links):
            raise RuntimeError("missing Send Messages, Attach Files, or Embed Links in target channel")

    file = await video.to_file(use_cached=True)
    kwargs: Dict[str, Any] = {"content": content, "embed": embed, "file": file}
    if view is not None:
        kwargs["view"] = view
    return await channel.send(**kwargs)


def _parse_id_tokens(raw: str | None) -> set[str]:
    if not raw:
        return set()
    cleaned = raw.replace("<@&", "").replace("<@", "").replace(">", "").replace(",", " ")
    return {tok.strip() for tok in cleaned.split() if tok.strip().isdigit()}


def _resolve_role_ids(raw: str | None, guild: discord.Guild | None) -> set[str]:
    parsed = _parse_id_tokens(raw)
    if parsed or not raw or not guild:
        return parsed
    for token in raw.replace(",", " ").split():
        t = token.strip().lower()
        if not t:
            continue
        for r in guild.roles:
            if r.name.lower() == t:
                parsed.add(str(r.id))
    return parsed


@bot.tree.command(name="panel", description="post the ella panel and configure access roles/owners")
@app_commands.describe(
    main_script_access="role id(s), mention(s), or role name(s) for main script",
    mobile_access="role id(s), mention(s), or role name(s) for mobile main script",
    skin_access="role id(s), mention(s), or role name(s) for skin changer",
    mobile_skin_access="role id(s), mention(s), or role name(s) for mobile skin changer",
    hood_customs_access="role id(s), mention(s), or role name(s) for hood customs",
    owner_id="owner user id(s) or mention(s)",
    owner_role="owner role id(s), mention(s), or role name(s)",
    video="optional video file to post with the panel (pick it from your files)",
)
async def panel_cmd(
    interaction: discord.Interaction,
    main_script_access: str | None = None,
    mobile_access: str | None = None,
    skin_access: str | None = None,
    mobile_skin_access: str | None = None,
    hood_customs_access: str | None = None,
    owner_id: str | None = None,
    owner_role: str | None = None,
    video: discord.Attachment | None = None,
):
    if not is_staff(interaction):
        await interaction.response.send_message("you do not have permission to use this.", ephemeral=True)
        return
    if video is not None:
        video_err = _check_video(video, interaction.guild)
        if video_err:
            await interaction.response.send_message(video_err, ephemeral=True)
            return

    global OWNER_IDS, OWNER_ROLE_IDS, PANEL_ROLE_IDS, MOBILE_ROLE_IDS, SKIN_CHANGER_ROLE_IDS, MOBILE_SKIN_CHANGER_ROLE_IDS, HOOD_CUSTOMS_ROLE_IDS
    if owner_id is not None:
        OWNER_IDS = _parse_id_tokens(owner_id)
    if owner_role is not None:
        OWNER_ROLE_IDS = _resolve_role_ids(owner_role, interaction.guild)
    if main_script_access is not None:
        PANEL_ROLE_IDS = _resolve_role_ids(main_script_access, interaction.guild)
    if mobile_access is not None:
        MOBILE_ROLE_IDS = _resolve_role_ids(mobile_access, interaction.guild)
    if skin_access is not None:
        SKIN_CHANGER_ROLE_IDS = _resolve_role_ids(skin_access, interaction.guild)
    if mobile_skin_access is not None:
        MOBILE_SKIN_CHANGER_ROLE_IDS = _resolve_role_ids(mobile_skin_access, interaction.guild)
    if hood_customs_access is not None:
        HOOD_CUSTOMS_ROLE_IDS = _resolve_role_ids(hood_customs_access, interaction.guild)
    _save_access_to_db()

    if video is not None:
        try:
            await _post_with_video(interaction, video, build_panel_embed(), SnowPanelView())
        except Exception as exc:
            traceback.print_exc()
            await interaction.followup.send(f"couldn't post the panel with the video: `{type(exc).__name__}: {exc}`", ephemeral=True)
            return
        await interaction.followup.send("panel posted with your video.", ephemeral=True)
        return

    await interaction.response.send_message(embed=build_panel_embed(), view=SnowPanelView())


@bot.tree.command(name="setpanelaccess", description="configure owner id, main role id, mobile role id, skin changer roles, hood customs role, and owner role")
async def setpanelaccess_cmd(
    interaction: discord.Interaction,
    owner_ids: str | None = None,
    allowed_role_ids: str | None = None,
    mobile_role_ids: str | None = None,
    skin_changer_role_ids: str | None = None,
    mobile_skin_role_ids: str | None = None,
    hood_customs_role_ids: str | None = None,
    owner_role_ids: str | None = None,
):
    if not is_staff(interaction):
        await interaction.response.send_message("only an owner or server administrator can change panel access.", ephemeral=True)
        return
    global OWNER_IDS, PANEL_ROLE_IDS, MOBILE_ROLE_IDS, SKIN_CHANGER_ROLE_IDS, MOBILE_SKIN_CHANGER_ROLE_IDS, HOOD_CUSTOMS_ROLE_IDS, OWNER_ROLE_IDS
    if owner_ids is not None:
        OWNER_IDS = _parse_id_tokens(owner_ids)
    if allowed_role_ids is not None:
        PANEL_ROLE_IDS = _parse_id_tokens(allowed_role_ids)
    if mobile_role_ids is not None:
        MOBILE_ROLE_IDS = _parse_id_tokens(mobile_role_ids)
    if skin_changer_role_ids is not None:
        SKIN_CHANGER_ROLE_IDS = _parse_id_tokens(skin_changer_role_ids)
    if mobile_skin_role_ids is not None:
        MOBILE_SKIN_CHANGER_ROLE_IDS = _parse_id_tokens(mobile_skin_role_ids)
    if hood_customs_role_ids is not None:
        HOOD_CUSTOMS_ROLE_IDS = _parse_id_tokens(hood_customs_role_ids)
    if owner_role_ids is not None:
        OWNER_ROLE_IDS = _parse_id_tokens(owner_role_ids)
    _save_access_to_db()
    await interaction.response.send_message(
        (
            "updated panel slots ~\n"
            f"owner id {_fmt_bracket_ids(OWNER_IDS, mention_role=False)}\n"
            f"main role id {_fmt_bracket_ids(PANEL_ROLE_IDS, mention_role=True)}\n"
            f"mobile role id {_fmt_bracket_ids(MOBILE_ROLE_IDS, mention_role=True)}\n"
            f"skin changer role id {_fmt_bracket_ids(SKIN_CHANGER_ROLE_IDS, mention_role=True)}\n"
            f"mobile skin role id {_fmt_bracket_ids(MOBILE_SKIN_CHANGER_ROLE_IDS, mention_role=True)}\n"
            f"hood customs role id {_fmt_bracket_ids(HOOD_CUSTOMS_ROLE_IDS, mention_role=True)}\n"
            f"owner role {_fmt_bracket_ids(OWNER_ROLE_IDS, mention_role=True)}"
        ),
        ephemeral=True,
    )


# ---------------- TICKET SYSTEM (pink theme) ----------------
def _build_ticket_panel_embed(panel_title: str = "ella // support tickets") -> discord.Embed:
    emb = discord.Embed(
        title=f"₊˚ʚ 🩷 {_cute_font(panel_title)} 🎀 ɞ˚₊",
        description=(
            f"🌸 *{_cute_font('need help or want to talk directly?')}* 🩷 ‧₊˚ ⋅\n"
            "╭─────────── ⋆ 🩷 ⋆ ───────────╮\n"
            "│ 🎀 click **create ticket** below to open a private chat \n"
            "│ 💗 staff / owner will join your ticket right away \n"
            "╰─────────── ⋆ 🩷 ⋆ ───────────╯"
        ),
        color=PINK_COLOR,
    )
    emb.set_image(url=TICKET_GIF_URL)
    emb.set_footer(text=f"🩷 {_cute_font('ella')} ~ private ticket support 🎀")
    return emb


class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🎀 claim ticket", style=discord.ButtonStyle.secondary, custom_id="snow_ticket_claim_btn")
    async def claim_ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_staff(interaction):
            await interaction.response.send_message("only staff or owner can claim tickets.", ephemeral=True)
            return
        ch = interaction.channel
        if isinstance(ch, discord.TextChannel):
            tickets_db = db.setdefault("tickets", {})
            t_info = tickets_db.get(str(ch.id), {})
            t_info["claimed_by"] = str(interaction.user.id)
            tickets_db[str(ch.id)] = t_info
            save_db(db)
        await interaction.response.send_message(f"🎀 {interaction.user.mention} claimed this ticket.")

    @discord.ui.button(label="💗 close ticket", style=discord.ButtonStyle.danger, custom_id="snow_ticket_close_btn")
    async def close_ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        ch = interaction.channel
        if not isinstance(ch, discord.TextChannel):
            await interaction.response.send_message("this button only works inside a ticket channel.", ephemeral=True)
            return
        tickets_db = db.setdefault("tickets", {})
        t_info = tickets_db.get(str(ch.id), {})
        opener_id = str(t_info.get("opener_id") or "")
        if not is_staff(interaction) and str(interaction.user.id) != opener_id:
            await interaction.response.send_message("only the ticket creator or staff can close this ticket.", ephemeral=True)
            return
        t_info["status"] = "closed"
        t_info["closed_by"] = str(interaction.user.id)
        tickets_db[str(ch.id)] = t_info
        save_db(db)
        await interaction.response.send_message("closing ticket in 3 seconds...")
        await asyncio.sleep(3)
        try:
            await ch.delete(reason=f"Ticket closed by {interaction.user}")
        except Exception:
            pass


class CreateTicketModal(discord.ui.Modal, title="create a ticket"):
    subject_input = discord.ui.TextInput(label="topic / subject", placeholder="what do you need help with?", required=True, min_length=2, max_length=100)
    details_input = discord.ui.TextInput(label="message / details", style=discord.TextStyle.paragraph, placeholder="write your message so staff / owner can reply directly", required=True, min_length=3, max_length=1000)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("tickets can only be created inside a server.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        opener = interaction.user
        subject = self.subject_input.value.strip()
        details = self.details_input.value.strip()
        clean_name = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in opener.name.lower()).strip("-") or "user"
        ticket_num = len(db.get("tickets", {})) + 1
        channel_name = f"ticket-{ticket_num:03d}-{clean_name[:16]}"

        overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            opener: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True),
        }
        if guild.me:
            overwrites[guild.me] = discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, manage_messages=True, read_message_history=True)

        staff_role_pool = PANEL_ROLE_IDS | MOBILE_ROLE_IDS | SKIN_CHANGER_ROLE_IDS | MOBILE_SKIN_CHANGER_ROLE_IDS | HOOD_CUSTOMS_ROLE_IDS | OWNER_ROLE_IDS
        for rid in staff_role_pool:
            if rid.isdigit():
                role = guild.get_role(int(rid))
                if role:
                    overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True)
        for uid in OWNER_IDS:
            if uid.isdigit():
                member = guild.get_member(int(uid))
                if member:
                    overwrites[member] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True)

        category = None
        panel_meta = db.get("ticket_panels", {}).get(str(interaction.message.id)) if interaction.message else None
        if panel_meta and str(panel_meta.get("category_id", "")).isdigit():
            cat_obj = guild.get_channel(int(panel_meta["category_id"]))
            if isinstance(cat_obj, discord.CategoryChannel):
                category = cat_obj

        try:
            ticket_ch = await guild.create_text_channel(name=channel_name, category=category, overwrites=overwrites, reason=f"Ticket opened by {opener} ({opener.id})")
        except Exception as exc:
            await interaction.followup.send(f"could not create ticket channel: `{exc}`", ephemeral=True)
            return

        db.setdefault("tickets", {})[str(ticket_ch.id)] = {
            "ticket_id": ticket_num,
            "channel_id": str(ticket_ch.id),
            "guild_id": str(guild.id),
            "opener_id": str(opener.id),
            "subject": subject,
            "details": details,
            "status": "open",
        }
        save_db(db)

        owner_mentions = " ".join(f"<@{uid}>" for uid in sorted(OWNER_IDS) if uid.isdigit())
        role_mentions = " ".join(f"<@&{rid}>" for rid in sorted(OWNER_ROLE_IDS) if rid.isdigit())
        ping_text = " ".join(x for x in [opener.mention, owner_mentions, role_mentions] if x).strip()

        ticket_emb = discord.Embed(
            title=f"₊˚ʚ 🩷 {_cute_font(f'ticket #{ticket_num:03d}')} 🎀 ɞ˚₊",
            description=f"**opened by:** {opener.mention} (`{opener.id}`)\n**topic:** {subject}\n\n**message:**\n{details}",
            color=PINK_SOFT_COLOR,
        )
        ticket_emb.set_thumbnail(url=TICKET_GIF_URL)
        ticket_emb.set_footer(text=f"🩷 {_cute_font('ella')} ~ reply in this channel to chat directly 🎀")

        await ticket_ch.send(content=ping_text or opener.mention, embed=ticket_emb, view=TicketControlView())
        await interaction.followup.send(f"🩷 your ticket is open in {ticket_ch.mention}!", ephemeral=True)


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🩷 create ticket 🎀", style=discord.ButtonStyle.secondary, custom_id="snow_ticket_create_btn")
    async def create_ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CreateTicketModal())


@bot.tree.command(name="ticket", description="post a ticket panel where users can open a ticket to talk to you")
async def ticket_cmd(interaction: discord.Interaction, title: str | None = None, category: discord.CategoryChannel | None = None):
    if not is_staff(interaction):
        await interaction.response.send_message("you do not have permission to post a ticket panel.", ephemeral=True)
        return
    panel_title = (title or "ella // support tickets").strip()
    await interaction.response.send_message(embed=_build_ticket_panel_embed(panel_title), view=TicketPanelView())
    sent_msg = await interaction.original_response()
    db.setdefault("ticket_panels", {})[str(sent_msg.id)] = {
        "title": panel_title,
        "category_id": str(category.id) if category else "",
        "channel_id": str(interaction.channel.id) if interaction.channel else "",
    }
    save_db(db)


# ---------------- ROLE CREATOR & SERVER DESIGNER ----------------
def _parse_hex_color(raw: str | None) -> discord.Color:
    if not raw:
        return GREEN_PINK_COLOR
    cleaned = raw.strip().lstrip("#")
    if len(cleaned) == 6 and all(c in "0123456789abcdefABCDEF" for c in cleaned):
        return discord.Color(int(cleaned, 16))
    return GREEN_PINK_COLOR


@bot.tree.command(name="makerole", description="create a new role in the server with a custom color")
async def makerole_cmd(
    interaction: discord.Interaction,
    name: str,
    color: str | None = None,
    hoist: bool = False,
    assign_to: discord.Member | None = None,
):
    if not is_staff(interaction):
        await interaction.response.send_message("you do not have permission to create roles.", ephemeral=True)
        return
    if interaction.guild is None:
        await interaction.response.send_message("this command can only be used inside a server.", ephemeral=True)
        return
    role_name = name.strip()
    if not role_name:
        await interaction.response.send_message("role name cannot be empty.", ephemeral=True)
        return
    parsed_color = _parse_hex_color(color)
    new_role = await interaction.guild.create_role(name=role_name[:100], color=parsed_color, hoist=hoist, reason=f"Created via /makerole by {interaction.user}")
    assigned_note = ""
    if assign_to is not None:
        try:
            await assign_to.add_roles(new_role, reason=f"Assigned via /makerole by {interaction.user}")
            assigned_note = f" and assigned it to {assign_to.mention}"
        except discord.Forbidden:
            assigned_note = f", but couldn't assign it to {assign_to.mention}"
    await interaction.response.send_message(f"💚 created role {new_role.mention} (`#{parsed_color.value:06x}`){assigned_note}.", ephemeral=True)


async def _get_or_create_role(guild: discord.Guild, name: str, color: discord.Color, hoist: bool = False) -> tuple[discord.Role | None, str | None]:
    existing = discord.utils.get(guild.roles, name=name)
    if existing is not None:
        return existing, None
    try:
        return await guild.create_role(name=name, color=color, hoist=hoist, reason="snow.hub server design setup"), None
    except discord.Forbidden:
        return None, "missing **Manage Roles** permission (or role hierarchy conflict)."
    except Exception as exc:
        return None, f"`{exc}`"


async def _get_or_create_category(guild: discord.Guild, name: str, overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite] | None = None) -> discord.CategoryChannel | None:
    existing = discord.utils.get(guild.categories, name=name)
    if existing is not None:
        return existing
    try:
        return await guild.create_category(name=name, overwrites=overwrites, reason="snow.hub server design setup")
    except Exception:
        return None


async def _get_or_create_text_channel(
    guild: discord.Guild,
    name: str,
    category: discord.CategoryChannel | None = None,
    topic: str | None = None,
    overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite] | None = None,
) -> discord.TextChannel | None:
    if category is not None:
        for ch in category.text_channels:
            if ch.name == name:
                return ch
    existing = discord.utils.get(guild.text_channels, name=name)
    if existing is not None:
        return existing
    try:
        return await guild.create_text_channel(name=name, category=category, topic=topic, overwrites=overwrites, reason="snow.hub server design setup")
    except Exception:
        return None


def _build_theme_layout(
    theme: str,
    font_style: str,
    welcome_overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite],
    member_overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite],
):
    is_green_pink = theme in ("green_pink", "purple")
    is_xmas = theme == "christmas"
    w_em = "💚" if is_green_pink else ("🎅" if is_xmas else "♡")
    info_em = "🩷" if is_green_pink else ("🎁" if is_xmas else "✦")
    annc_em = "💚" if is_green_pink else ("🤶" if is_xmas else "✿")
    gen_em = "🩷" if is_green_pink else ("🦌" if is_xmas else "♡")

    top_chans = [(apply_font("wlc", font_style) + w_em, "welcome to the server")]
    cat_info_chans = [
        (f"{apply_font('info', font_style)}{info_em}", "server info and overview"),
        (f"{apply_font('annc', font_style)}{annc_em}", "announcements and updates"),
        (f"{apply_font('general', font_style)}{gen_em}", "main chat"),
        (f"{apply_font('rules', font_style)}✧", "server rules"),
        (f"{apply_font('giveaways', font_style)}🩷", "giveaways and drops"),
        (f"{apply_font('trading', font_style)}💚", "trading and deals"),
        (f"{apply_font('suggest', font_style)}🩷", "suggestions"),
        (f"{apply_font('media', font_style)}🎬", "clips, media, and screenshots"),
    ]
    cat_games_chans = [
        (f"{apply_font('da-hood', font_style)}💚", "da hood channels & info"),
        (f"{apply_font('hood-customs', font_style)}🩷", "hood customs channels & info"),
    ]
    cat_purchase_chans = [
        (f"{apply_font('vouch', font_style)}💚", "vouches"),
        (f"{apply_font('proofs', font_style)}🩷", "payment and delivery proofs"),
        (f"{apply_font('tickets', font_style)}💚", "open a support ticket"),
    ]
    cat_panels_chans = [
        (apply_font("main", font_style), "main script panel"),
        (apply_font("skin-changer", font_style), "skin changer panel"),
        (apply_font("hc-panel", font_style), "hood customs panel"),
    ]
    cat_extra_chans = [
        (apply_font("payments", font_style), "payment methods"),
        (apply_font("discounts", font_style), "discounts and promos"),
        (apply_font("executors", font_style), "supported executors"),
        (apply_font("tutorials", font_style), "guides and tutorials"),
    ]
    cat_showcase_chans = [
        (f"{apply_font('main-showcase', font_style)}💚", "main showcase"),
        (f"{apply_font('skin-showcase', font_style)}🩷", "skin changer showcase"),
    ]

    return {
        "top_channels": (top_chans, welcome_overwrites),
        "categories": [
            (f"💚 {apply_font('information', font_style)} 🩷", member_overwrites, cat_info_chans),
            (f"🩷 {apply_font('modes', font_style)} 💚", member_overwrites, cat_games_chans),
            (f"💚 {apply_font('purchase here', font_style)} 🩷", member_overwrites, cat_purchase_chans),
            (f"🩷 {apply_font('the panels', font_style)} 💚", member_overwrites, cat_panels_chans),
            (f"💚 {apply_font('extra', font_style)} ˚₊", member_overwrites, cat_extra_chans),
            (f"🩷 {apply_font('showcase', font_style)} ˚₊", member_overwrites, cat_showcase_chans),
        ],
    }


@bot.tree.command(name="designserver", description="create green & pink roles, categories, channels, and optional video showcase")
@app_commands.describe(
    theme="visual style preset: green_pink (default), pastel, christmas, dark, or minimal",
    font="channel/category font style: smallcaps, vaporwave, italic, bold, or plain",
    video="optional video file from your device to post with the server design showcase",
    wipe_existing="delete existing channels/categories first before building (default: false)",
)
@app_commands.choices(
    theme=[
        app_commands.Choice(name="green & pink", value="green_pink"),
        app_commands.Choice(name="pastel", value="pastel"),
        app_commands.Choice(name="christmas", value="christmas"),
        app_commands.Choice(name="dark", value="dark"),
        app_commands.Choice(name="minimal", value="minimal"),
    ],
    font=[
        app_commands.Choice(name="smallcaps", value="smallcaps"),
        app_commands.Choice(name="vaporwave", value="vaporwave"),
        app_commands.Choice(name="italic", value="italic"),
        app_commands.Choice(name="bold", value="bold"),
        app_commands.Choice(name="plain", value="plain"),
    ],
)
async def designserver_cmd(
    interaction: discord.Interaction,
    theme: str = "green_pink",
    font: str = "smallcaps",
    video: discord.Attachment | None = None,
    wipe_existing: bool = False,
):
    if not is_staff(interaction):
        await interaction.response.send_message("you do not have permission to design the server.", ephemeral=True)
        return
    if interaction.guild is None:
        await interaction.response.send_message("this command can only be used inside a server.", ephemeral=True)
        return
    if video is not None:
        video_err = _check_video(video, interaction.guild)
        if video_err:
            await interaction.response.send_message(video_err, ephemeral=True)
            return

    guild = interaction.guild
    await interaction.response.defer(ephemeral=True)

    palette_map: Dict[str, Dict[str, discord.Color]] = {
        "green_pink": {
            "owner": discord.Color.from_rgb(255, 110, 199),
            "staff": discord.Color.from_rgb(80, 235, 155),
            "verified": discord.Color.from_rgb(175, 255, 215),
            "unverified": discord.Color.from_rgb(120, 130, 125),
            "buyer": discord.Color.from_rgb(255, 165, 222),
        },
        "christmas": {
            "owner": discord.Color.from_rgb(255, 77, 109),
            "staff": discord.Color.from_rgb(92, 214, 136),
            "verified": discord.Color.from_rgb(255, 215, 226),
            "unverified": discord.Color.from_rgb(175, 185, 198),
            "buyer": discord.Color.from_rgb(255, 194, 110),
        },
        "pastel": {
            "owner": discord.Color.from_rgb(255, 175, 220),
            "staff": discord.Color.from_rgb(175, 250, 210),
            "verified": discord.Color.from_rgb(225, 255, 238),
            "unverified": discord.Color.from_rgb(185, 185, 195),
            "buyer": discord.Color.from_rgb(255, 205, 235),
        },
        "dark": {
            "owner": discord.Color.from_rgb(230, 90, 180),
            "staff": discord.Color.from_rgb(55, 205, 130),
            "verified": discord.Color.from_rgb(140, 230, 185),
            "unverified": discord.Color.from_rgb(95, 95, 115),
            "buyer": discord.Color.from_rgb(245, 145, 210),
        },
        "minimal": {
            "owner": discord.Color.from_rgb(235, 235, 240),
            "staff": discord.Color.from_rgb(190, 195, 205),
            "verified": discord.Color.from_rgb(210, 215, 225),
            "unverified": discord.Color.from_rgb(130, 135, 145),
            "buyer": discord.Color.from_rgb(225, 210, 220),
        },
    }
    colors = palette_map.get(theme, palette_map["green_pink"])

    if wipe_existing:
        for ch in list(guild.channels):
            try:
                await ch.delete(reason=f"Wiped via /designserver by {interaction.user}")
            except Exception:
                pass

    role_specs = [
        (f"🩷 {apply_font('owner', font)}", colors["owner"], True),
        (f"💚 {apply_font('staff', font)}", colors["staff"], True),
        (f"💚 {apply_font('verified', font)}", colors["verified"], False),
        (f"🩷 {apply_font('buyer', font)}", colors["buyer"], True),
        ("unverified", colors["unverified"], False),
    ]

    created_roles: Dict[str, discord.Role] = {}
    role_err: str | None = None
    for r_name, r_col, r_hoist in role_specs:
        r_obj, err = await _get_or_create_role(guild, r_name, r_col, hoist=r_hoist)
        if r_obj:
            created_roles[r_name] = r_obj
        elif err and not role_err:
            role_err = err

    verified_role = created_roles.get(f"💚 {apply_font('verified', font)}")
    unverified_role = created_roles.get("unverified")

    welcome_overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
        guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True)
    }
    if unverified_role:
        welcome_overwrites[unverified_role] = discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True)

    member_overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
        guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
    }
    if unverified_role:
        member_overwrites[unverified_role] = discord.PermissionOverwrite(view_channel=False)
    if verified_role:
        member_overwrites[verified_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

    built_layout = _build_theme_layout(theme, font, welcome_overwrites, member_overwrites)
    created_channels: list[str] = []
    first_welcome_channel: discord.TextChannel | None = None

    top_chans, top_ow = built_layout["top_channels"]
    for ch_name, ch_topic in top_chans:
        ch = await _get_or_create_text_channel(guild, ch_name, category=None, topic=ch_topic, overwrites=top_ow)
        if ch:
            created_channels.append(ch.mention)
            if first_welcome_channel is None:
                first_welcome_channel = ch

    for cat_name, cat_ow, ch_list in built_layout["categories"]:
        cat = await _get_or_create_category(guild, cat_name, overwrites=cat_ow)
        for ch_name, ch_topic in ch_list:
            ch = await _get_or_create_text_channel(guild, ch_name, category=cat, topic=ch_topic, overwrites=cat_ow)
            if ch:
                created_channels.append(ch.mention)

    video_note = ""
    if video is not None:
        showcase_embed = discord.Embed(
            title=f"💚 {apply_font('snow.hub // green & pink showcase', font)} 🩷",
            description=f"Theme: **{theme}** ・ Font: **{font}**",
            color=GREEN_PINK_COLOR,
        )
        showcase_embed.set_image(url=GREEN_PINK_GIF_URL)
        target_ch = first_welcome_channel or interaction.channel
        try:
            await _post_with_video(
                interaction,
                video,
                showcase_embed,
                target_channel=target_ch,
                defer_interaction=False,
            )
            video_note = (
                f"\n**video posted in:** {target_ch.mention}"
                if isinstance(target_ch, discord.abc.GuildChannel)
                else "\n**video posted.**"
            )
        except Exception as exc:
            traceback.print_exc()
            video_note = f"\n**video note:** {type(exc).__name__}: {exc}"

    summary_lines = [
        f"💚🩷 designed server with **{theme}** theme & **{font}** font!",
        f"**roles ready:** {', '.join(r.mention for r in created_roles.values()) or 'none'}",
        f"**channels ready:** {', '.join(created_channels) or 'none'}{video_note}",
    ]
    if role_err:
        summary_lines.append(f"**note on roles:** {role_err}")

    await interaction.followup.send("\n".join(summary_lines), ephemeral=True)


# ---------------- RUN BOTH TOGETHER ----------------
async def main():
    if not PUBLIC_BASE_URL:
        print("[snow.hub] WARNING: PUBLIC_BASE_URL is not set - loader snippets and the kick watcher can't reach /heartbeat.")
    if not _log_channel_id() and not LOG_WEBHOOK_URL:
        print("[snow.hub] WARNING: no log channel set - run /setlogchannel.")
    config = uvicorn.Config(app, host="0.0.0.0", port=PORT, log_level="info")
    server = uvicorn.Server(config)
    await asyncio.gather(
        server.serve(),
        bot.start(DISCORD_TOKEN),
    )


if __name__ == "__main__":
    asyncio.run(main())
