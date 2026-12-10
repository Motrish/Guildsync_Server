# Guildsync Server v0.3

Public and private guild portal, owner accounts, scoped upload keys and subscribable iCalendar feeds.

## Upgrade
Back up the existing calendar volume before deploying. The SQLite database is retained. Existing imported guilds become private and unclaimed; assign each to its registered leader in the platform admin dashboard. The legacy global upload token is no longer accepted.

```bash
git switch feature/v0.3
docker compose up -d --build
docker compose exec guildsync python app.py setup-token
```

Open https://guildsync.motrish.de/setup via HTTPS and enter the one-time setup code. Register a leader account, then use the admin dashboard to assign the existing guild or approve a new one. Create an upload key and enter it in the new desktop client. Old PowerShell clients also support the new key via GUILDSYNC_TOKEN.

If using a trusted reverse proxy set GUILDSYNC_TRUST_PROXY=1 in .env and recreate the container. Ensure only the trusted proxy can reach port 8080 and that it overwrites forwarded headers. HTTPS is required for session cookies. Redact private ICS paths from proxy access logs. Do not expose the database.

## Calendar
Enable subscriptions in guild settings. Copy the .ics URL to Google Calendar (Other calendars > From URL), Outlook or Apple Calendar. Personal feeds filter by selected character, not verified character ownership. They require login and visible names/statuses, and honor membership revocation. Feeds use the guild time zone, default Europe/Berlin; no end time is fabricated. External calendar providers control refresh timing and can retain previously downloaded data.

## Security
Owners manage approved guilds; platform administrators approve claims. Keys are scoped, hashed and separately revocable. Upload keys grant no read or admin privileges. Passwords are hashed; CSRF and secure cookies protect browser routes. Key holders can still forge local exports. Do not distribute upload keys to untrusted users. Password reset without current password and email verification are not implemented. This is a staging version; test before public rollout.

## Ginvite integration
The desktop client can optionally upload an allow-listed character directory to POST /api/v1/sync/ginvite using its guild-scoped upload key. The server validates the guild, source timestamp, names, levels, roles and specializations, and discards all other fields. This is separate from the calendar snapshot. The directory is initially visible only to the guild owner and platform administrator. Enable the separate Ginvite visibility setting to show it to users permitted to view the guild calendar. If the guild is public this includes anonymous users. To stop further imports, disable the option in each uploader (or revoke its upload key), then delete imported data in guild settings. Ginvite data is cached and may be incomplete.

`python -m unittest discover -s tests` runs integration tests.

## Recipes & professions
The current desktop client decodes Ginvite records.K profession entries, skill levels and base36 spell/item pairs. Uploads are merged by character and record timestamp; older clients cannot erase recipe data. The recipe directory is private by default, with a separate guild setting to enable visibility. Filter by German/English recipe name, spell/item ID, profession or crafter. The server fetches the public German recipe catalog from Umbral Market at most daily when the recipe page is viewed; no character names or guild data are transmitted to that provider. If unavailable, cached names or ID fallbacks remain usable. Exact spell/product matches are required. The catalog is credited on the page. Unknown IDs are not guessed. Data is cached, not a confirmed current guild roster.
