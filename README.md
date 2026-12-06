# Ao: Shades of Death — game server

The server foundation for **Ao: Shades of Death**, an old-school, free-to-play MMO that brings
Izriel Bingaman's *Ao* novels to life (one permanent world; Wizard, Sorceress, Strider, Warden;
cosmetics/premium only, no pay-to-win).

This repo is the full source of [Canary](https://github.com/opentibiabr/canary) (OpenTibiaBR,
**GPL-2.0**), forked at commit `666a60f6fef803b043cbaf1c7b5fab219da9bfa9` (2026-11-05), re-pointed at an **empty Ao world**.

- **Client:** [ao-shades-of-death-client](https://github.com/izrielevan-create/ao-shades-of-death-client) (OTClient fork with the Ao menus).
- **Server (this repo):** Canary engine source, Ao datapack stub.

**Status: pre-alpha foundation. Compiles, tests run, and it boots online on a tiny from-scratch stub world. See [HEALTH.md](HEALTH.md).**

## What was changed from upstream Canary

| Change | Why |
|---|---|
| Removed `data-otservbr-global/` | It recreates the official Tibia world (map, quests, monsters, NPCs). Ao uses none of it. |
| Removed `data-canary/` | Canary's sample datapack (test map + Tibia creatures/NPCs). |
| Added `data-ao/` | Ao datapack stub: engine lib + migrations copied from the Canary sample, everything else empty with a README. |
| Removed `data/items/appearances.dat` | It's a Tibia client asset (CipSoft). Ao will ship its own. |
| Removed `key.pem` and the test RSA key | No private-key files in the repo. The engine falls back to its built-in standard key when `key.pem` is missing. |
| `config.lua.dist` | `dataPackDirectory = "data-ao"`, `mapName = "ao"`, `mysqlDatabase = "ao"`. |
| `docker/.env.dist` | Data pack `data-ao`, server name "Ao Shades of Death", location USA. Template defaults only, change them before any real deploy. |
| `data-ao/world/ao.otbm` + `tools/ao_make_stub_world.py` | 11x11 stub map and a generated 2-item `appearances.dat`, all original, so the empty world boots. |
| `.gitignore` | Blocks `.env`, `config.lua`, `*.pem`, `*.spr`, `*.dat`, `appearances.dat`, and the upstream datapack folders. |

Still upstream as-is (to be replaced over time): engine source in `src/`, core `data/` scripts and
XML (items/outfits/mounts/vocations lists still carry upstream names and IDs). Those are data
definitions, not art.

## Local test for a developer (nothing here gets committed)

The Ao world doesn't exist yet, so to see the engine boot today you borrow upstream's sample
content **locally**:

1. Build the server exactly as upstream documents (vcpkg + CMake, `linux-release` preset) — see
   `README-UPSTREAM-CANARY.md` and https://docs.opentibiabr.com.
2. Copy `data-canary/` from a local clone of https://github.com/opentibiabr/canary into this folder
   (it's git-ignored), and the `data/items/appearances.dat` that matches your test client.
3. `cp config.lua.dist config.lua` (git-ignored), set `dataPackDirectory = "data-canary"`,
   `mapName = "canary"`, and your local MySQL/MariaDB login; import `schema.sql`.
4. Run `./canary`. Switch back to `data-ao` when the Ao map exists.

## Character creator: where characters are saved

The client's character creator saves into this server's real database. Canary has no
"create character" packet, so a tiny **local dev service** does it:
`tools/ao_account_service/ao_account_service.py` (Python 3 + PyMySQL, listens on
`127.0.0.1:8099` only, refuses anything not from this machine, no player login yet).

```
cp tools/ao_account_service/local.env.example tools/ao_account_service/local.env   # git-ignored
# put your local MariaDB login in local.env, then:
python3 tools/ao_account_service/ao_account_service.py
```

It makes one dev account, `aodev` (unusable random password hash), and stores each character as:

| Creator field | Where it goes |
|---|---|
| Name | `players.name` (unique, case-insensitive check) |
| Class | `players.vocation`: Sorceress = 1 (sorcerer), Wizard = 2 (druid), Warden = 3 (paladin), Strider = 4 (knight) |
| Body type | `players.sex` (0 feminine, 1 masculine); placeholder `looktype` 136 / 128 |
| Outfit colors | `players.lookhead` / `lookbody` / `looklegs` / `lookfeet` = head / main / trim / detail (outfit palette 0-132) |
| Race, hair, beard, skin | `player_storage` keys `Storage.Ao` in `data-ao/lib/core/storages.lua`: Race 30001000 (1 Human, 2 Elf, 3 Dark Elf), Hair 30001001, Beard 30001002, Skin 30001003 (0-based option index) |

New characters start level 1 in town 1 ("Ao Start"), on the stub temple tile 1005,1005,7.
This is dev scaffolding: before any public server it needs real account login, rate limits, and
should move behind the login server.

## Roadmap

1. Ao map v0 in Remere's Map Editor (`data-ao/world/ao.otbm`) with Ao's own sprite/item set.
2. Four vocations (Wizard, Sorceress, Strider, Warden) in `data/XML/vocations.xml`.
3. NA host + login service; point the client's `AO_SERVERS` at it.
4. Bot-ban ladder (3/5/10/30 days, then permanent) and the rest of the planning doc.

## License and credit

GPL-2.0 — see `LICENSE` (unchanged). Canary is © OpenTibiaBR and contributors; this fork keeps
that license, and any distributed server binary must ship with its source.
