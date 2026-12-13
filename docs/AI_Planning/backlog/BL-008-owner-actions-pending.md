# BL-008 — Owner actions pending

- **Status:** parked (waiting on the owner)
- **Origin:** [summary_suggestions TODO.md](../support/summary_suggestions/TODO.md), 2026-11-26. Owner direction: "If you are waiting on me, then put it on backlog."

Work the agent finished but that needs the owner to complete. Each item says why it matters. Tick them off here; when all are done, set Status to `dropped` with "done".

## 1. Move the backup private key off the PC (QW-6, PD-16) — important
The age private key that decrypts the off-site backups is at `%USERPROFILE%\.home-inventory-keys\home-inventory-backup.agekey` (readable by your Windows account only). PD-16 says it should **not** stay on the PC.
- [x] Copy it to a USB stick. **Done 2026-11-27 by the agent:** thumb drive `F:` (label THUMB), folder `HomeInventoryRecovery`: the key, a portable `age.exe` (+ licence), `backup-offsite.recipient` and `RECOVERY-SHEET.txt`. Hashes match. The USB key decrypted the real OneDrive file `20261123-152641.tar.age`: integrity ok, 9 containers, 56 items, 9 photo records (decrypted test copy then deleted).
- ⚠️ **2026-11-28: the thumb drive corrupted two of its files overnight** (`backup-offsite.recipient` and `age-LICENSE.txt` read back as all `FF` bytes). The key, `age.exe` and the sheet were intact. Both files were rewritten, `RECOVERY-SHEET.md` added, the drive flushed, and all six files verified against the PC originals. **Treat this stick as unreliable:** always use "Eject" before unplugging, and make the second copy on a different, good-quality drive (or the printed sheet).
- [ ] Print `F:\HomeInventoryRecovery\RECOVERY-SHEET.txt` (or `.md`) (key line, backup locations, step-by-step restore). Keep it with insurance papers.
- [ ] Put a second copy of the key (or the printed sheet) somewhere safe away from home.
- [x] Copy on the PC deleted 2026-12-02 (owner deleted it; agent removed it from the Recycle Bin and removed the empty folder; no `.agekey` left in the user profile). Before that, the USB key decrypted the latest OneDrive backup (34 entries, database present).
- **Why:** until then, someone with access to this PC could decrypt the off-site backups. Without any copy, the backups can't be restored.

## 2. Confirm the off-site file reached OneDrive (QW-6)
- [ ] On onedrive.com, check `HomeInventoryBackups` contains `20261123-152641.tar.age` (46.9 MB).

## 3. Restart the app to apply the new code (Phase 1 and 2)
- [x] Done 2026-12-01 by a PC restart (the app starts at boot under the system account). Checked 2026-12-02: migrations 008 and 009 applied, integrity ok, 56/56 items `in_home`; dashboard value and Lent-out panel, status filter, loans API, 20-column CSV and container verify/status controls all respond.
- On start, migrations `008_cost_lookup_attempts` and `009_lifecycle_and_loans` apply to the live database. Both are additive and were checked on a copy (all 56 items become "In home"; integrity `ok`). A backup of the current data exists on `D:` and in OneDrive.

## 4. Decisions deferred by "skip the testing for now" (2026-11-26)
Not waiting on the owner's action, but on the owner's go-ahead to run them:
- [x] **QW-4** (TODO 1.1): done 2026-12-02, suite green.
- [x] **WS-1 tests** (TODO 2.9): done 2026-12-02, 86 tests pass.
- [x] QW-6 scheduled run: 2026-11-29 03:00 task result 0; log `SKIPPED no changes` then `OFFSITE already present`.
- [ ] **QW-6 acceptance check** still open: a restore with the real key on a second computer (a restore with the real key from the USB on this PC passed 2026-11-27).
- [x] **SP-3** done 2026-12-03: recommends HTML + headless Edge (PD-7). **Owner: approve or reject PD-7.**
- [ ] **SP-7** (household hardware): first run done 2026-12-03 but confounded (see §5); rerun after §5 is fixed.

## 5. Two Bonsai servers are running at once (found 2026-12-03) — important
Two `llama-server.exe` processes (PIDs 22864 and 28192 on 2026-12-03) are **both listening on 127.0.0.1:1080**, each holding a copy of Bonsai 27B (about 11 GB and 15 GB of memory committed, sharing the 12 GB GPU). Effect: photo detection took a median **65 s per photo** instead of the ~7 s the code expects, one photo timed out, and the PC had little free memory. `startup.log` shows only one start after the 12/01 reboot, so the second copy comes from another launcher (a scheduled task or service running as SYSTEM, which the agent can't see or stop).
- **Rechecked 2026-12-12 after the 11:28 reboot: still two** (PIDs 12224 and 25920, both SYSTEM, session 0). Process trail (`Win32_Process` parent IDs and start times):
  - **Copy A, 11:28:51:** Task Scheduler service (`svchost` running `Schedule`) → `cmd` (11:28:28) → `powershell` → `llama-server`. This is `E:\AI\models\Bonsai\Bonsai-demo\start_bonsai.cmd`: `startup.log` records exactly one start at 11:28:31. Keep this one.
  - **Copy B, 11:29:58:** an unknown launcher (PID 21168, already exited) → `cmd` (11:29:49) → `powershell` → `llama-server`. It writes nothing to `startup.log`. **The same launcher then started the inventory app** at 11:34:56 (`cmd` → `powershell` → `python`, which listens on `:1800`) and two other `cmd` → `powershell` chains (a `python` and a `node` on `127.0.0.1:1300`). So the SYSTEM boot task that starts the inventory app, or a wrapper it calls, also starts Bonsai. Look there first.
  - The old Startup-folder shortcuts (`start_bonsai.cmd - Shortcut.lnk.disabled`, `Ollama.lnk.disabled`) are already disabled and aren't the cause. No Run-key entry or user-visible task mentions Bonsai. The agent isn't an administrator, so SYSTEM tasks are hidden from it.
- **Cause found and fixed 2026-12-13 (by the MHD-001 session; checked on disk by this agent).** Copy B was the `BonsaiWebApps` task (`E:\MyProjectsutostart\start_all.ps1`, about boot+120 s). Both it and `start_bonsai.cmd` call `scripts\start_llama_server.ps1`, whose `/health` check can't see a copy that is still loading (3–5 min), so both loaded the 27B. Fix (outside this repo): `start_llama_server.ps1` exits 0 if any `llama-server` process exists; `start_all.ps1` checks for the process too and uses the same 64K / KV4 settings. URL and model unchanged, so no HIP change is needed. HIP's `start.ps1` must not start Bonsai itself.
- [ ] Restart the PC (the two copies already running stay until then), or end one `llama-server.exe` (PID 25920 on 2026-12-12) in an **admin** Task Manager. Then tell the agent: it will check there's one server and rerun SP-7.

## Revisit when
The owner has a few minutes for items 1–3 (item 1 first), or gives the go-ahead for item 4.
