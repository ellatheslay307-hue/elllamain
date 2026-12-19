# snow.hub Python Discord Bot + Script Delivery & Cloud Sync

## Files
- `main.py` — Runs the Discord slash-command bot (`/genkey`, `/whitelist`, `/revoke`) and FastAPI backend together.
- `payload.lua` — Your full `snow.hub` Luau script delivered dynamically in wrapped/encoded form.
- `loader.lua` — Client loader with HWID + Roblox UserId binding and cloud config sync (`_G.SaveCloudConfig()` / `_G.LoadCloudConfig()`).
- `requirements.txt` — Python dependencies.

## Quick Start
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Set environment variables:
   - `DISCORD_TOKEN` = Your Discord bot token
   - `PORT` = `8000` (Render sets this automatically)
3. Start the server + bot:
   ```bash
   python main.py
   ```
