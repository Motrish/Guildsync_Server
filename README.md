# Guildsync Server

Read-only guild calendar website and versioned upload API. No Discord integration yet.

Copy `.env.example` to `.env`, replace the token with a random secret (`openssl rand -hex 32`), then run `docker compose up -d --build`. Open port 8080 in your browser. Use an HTTPS reverse proxy for remote uploads. The website and GET API are unauthenticated: restrict access at the reverse proxy if guild events are private. Back up the `calendar` volume.

POST `/api/v1/sync/calendar` with Bearer token and schema version 1. GET `/api/v1/events` returns snapshots. GET `/health` checks availability. A newer snapshot replaces the previous snapshot per realm and guild. Times are displayed as supplied by the game, without timezone conversion.

See https://github.com/Motrish/Guildsync_Addon and https://github.com/Motrish/Guildsync_Sync.
