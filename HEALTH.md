# Foundation health check — 2026-12-06

Checked on a Debian 13 (x86-64) Linux box. Client repo:
[ao-shades-of-death-client](https://github.com/izrielevan-create/ao-shades-of-death-client).

## Results

| Check | Result |
|---|---|
| Compile (vcpkg + CMake, `linux-release-enabled-tests`) | **Pass.** `canary` + `canary_ut` + `canary_it` built. |
| Unit tests (`canary_ut`) | **357 / 358 pass.** 1 upstream failure: `ConnectionWriteDiagnosticsTest.WriteFailureRetainsPeerAndReportsClosureWithBoundedWarnings` (a diagnostic-text timing check: expects `age_ms=-1`, got `age_ms=0`). Not related to Ao changes. |
| Integration tests (`canary_it`, MariaDB 11.8) | **39 / 40 pass** with upstream's sample `appearances.dat` copied in *locally* (not committed). The one failure is the RSA test, which needs the upstream test key we removed. It passes when that key is restored locally. |
| Boot on `data-ao` empty world | **Boots and goes online** ("Ao Shades of Death server online!"). Status port reports map `ao` 2048x2048. |
| Client to server | Client opens TCP to `127.0.0.1:7171` and delivers its 147-byte login packet; server closes without a reply. Expected for now: the client has no game-asset set for the protocol, so its login packet doesn't match a supported profile. See "Next" below. |

### What was needed to boot an empty world (all written from scratch, no Tibia content)
- `useAnyDatapackFolder = true` (Canary only accepts its two datapack names otherwise).
- `data-ao/lib/core/load.lua`: load quests from `DATA_DIRECTORY` instead of `data-canary`.
- `data-ao/scripts/lib/ao_lib.lua` (the folder must exist) and `data-ao/raids/raids.xml` (`<raids />`).
- `data-ao/world/ao.otbm` + empty `ao-house/monster/npc/zones.xml`: an 11x11 flagstone square at
  (1000,1000,7), protection zone, town "Ao Start" with its temple at the center.
- `data/items/appearances.dat`: a 45-byte file with two original ground types (ids 100/101).
  **Generated, not committed** (`*.dat` stays git-ignored):

```bash
python3 tools/ao_make_stub_world.py     # writes appearances.dat and the stub world
```

Remaining boot noise is harmless upstream core data (outfit/mount IDs not in our tiny
appearances file, a "Dragon" loot script, forge/boosted-creature jobs with no monsters).

## Run it locally

```bash
sudo apt install mariadb-server
sudo mariadb -e "CREATE DATABASE ao; CREATE USER 'ao'@'localhost' IDENTIFIED BY '<your-password>'; GRANT ALL ON ao.* TO 'ao'@'localhost';"
sudo mariadb ao < schema.sql
sudo mariadb ao -e "DELETE FROM accounts WHERE name='god';"   # see risk #2
cp config.lua.dist config.lua    # git-ignored; put the real DB password here only
python3 tools/ao_make_stub_world.py
./canary
```

## Top risks (ranked)

1. **Login encryption uses the public OpenTibia RSA key.** With no `key.pem`, the server uses the
   "standard" key, and the client ships the matching `OTSERV_RSA`. That private key is public, so
   anyone who can see the traffic can read account names and passwords. **Before any public
   server:** generate our own RSA key (never commit it) and put its public half in the client.
2. **`schema.sql` creates an admin account `god` with password `god`** (type 6 = god, unsalted
   SHA-1). Delete it right after import, every time.
3. **Weak default DB credentials** (`root`/`root` in upstream config; `canary`/`root` in
   `docker/.env.dist`; `root`/`root` in `tests/test.env`). `config.lua.dist` now uses user `ao`
   and a `CHANGE_ME` placeholder. Never run the game as DB root.
4. **Passwords stored as unsalted SHA-1** by default (`passwordType = "sha1"`). The engine can
   already verify Argon2 hashes. Switch new accounts to Argon2 when the account site/flow is built.
5. **Every port listens on all interfaces** (`7171` login+status, `7172` game, and the legacy
   `7173` 11.00 and `7174` 8.60 game ports). Ao only needs one client protocol: close the legacy
   profiles and firewall everything else. The status port is public by design and shows name,
   owner email, player counts, and map info (now set to Ao placeholders, email blank).
6. **Map auto-download** pointed at upstream's Tibia-recreation map (`toggleDownloadMap = true`).
   Now off, URL cleared.

## Dependencies (vcpkg baseline 9eec002, 2026-10-16; vcpkg master checked 2026-12-05)

Upstream: this fork equals current Canary `main` (666a60f, 2026-11-05). Nothing newer to pull.

| Package | In use | Latest port | Note |
|---|---|---|---|
| curl | 8.23.0 | 8.23.0 | current |
| openssl | 3.6.5 | 3.5.10 listed on master | not behind |
| mbedtls | 3.6.5 | 3.6.5 | current |
| libmariadb | 3.4.11 | 3.4.11 | current |
| protobuf (overlay) | 6.33.4 | 7.36.2 | major bump available; pinned by Canary's overlay, keep in step with upstream |
| asio | 1.32.0 | 1.38.2 | behind |
| luajit | 2026-10-14 | 2026-11-19 | slightly behind |
| argon2 | 20190702 | 20190702 | no newer upstream release |
| fmt / spdlog / pugixml / nlohmann-json / abseil / zlib | current or one patch behind | | |

Recommendation: don't bump the baseline by hand. Merge upstream Canary when it bumps it.

## Recommend now vs later

**Now (cheap, safe):** keep `toggleDownloadMap = false`; delete the `god` account after every
import; dedicated DB user; never commit `config.lua` / `key.pem` / `.env`.

**Before anyone outside can connect:** own RSA key in server and client; Argon2 passwords;
disable the 8.60/11.00 legacy ports; firewall to 7171/7172 only; real DB password in a secret
store; decide Ao's single client protocol version and build Ao's own asset set (`appearances`
+ sprites) so the client's login packet matches.

**Later:** trim upstream core data (outfits, mounts, items.xml) to Ao's own; fix or skip the
one flaky upstream unit test when upstream does.
