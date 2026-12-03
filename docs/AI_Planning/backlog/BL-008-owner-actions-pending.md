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
- [ ] **SP-7** (household hardware, before WS-4/WS-9).

## Revisit when
The owner has a few minutes for items 1–3 (item 1 first), or gives the go-ahead for item 4.
