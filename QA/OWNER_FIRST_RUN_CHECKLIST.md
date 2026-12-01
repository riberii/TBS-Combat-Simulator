# Owner first-run checklist (about 10 minutes, real pygame-ce)

**Why this exists.** Nobody who worked on this project has ever been able to run it on real pygame-ce. Every automated
result so far came from an import-only stub or a dev-only PIL emulation, so **the game has never been seen in a real
window and no sound has ever been heard** (see `TEST_REPORT.md`). Earlier documents that claim otherwise
(`RELEASE_ACCEPTANCE_CHECKLIST.md`, `QA/RELEASE_READINESS.md`) are unsupported. This checklist is the cheapest way to
find out the truth. Please do it on the machine you actually play on, and send back the **Report** at the bottom.

You need: Python 3.10+ and this folder. Windows is the primary target; Linux/macOS are fine too.
Use a **throw-away copy of your saves** if you already have any (see "Safe backup" in `README.md`).

## A. Install and automated check — 2 min

1. Open a terminal in this folder and run:
   - Windows: `py -3 -m pip install -r requirements.txt`
   - Linux/macOS: `python3 -m pip install -r requirements.txt`
2. Record versions: `python -c "import sys, pygame; print(sys.version.split()[0], pygame.version.ver, 'IS_CE =', pygame.IS_CE)"`
   - **Expected:** a Python version, a pygame-ce version (2.5.x or later) and `IS_CE = True`.
     If `IS_CE` is `False` or missing you have classic pygame, which this project does not target.
3. Run `python tools/ci_check.py --quick` (or without `--quick` for ~1.5 minutes).
   - **Expected:** every executed row `PASS`; the table's first line below it should say `pygame in this environment: REAL`.
     The two tests that were skipped on the build machine (`test_all_skins_palette_changes_render_model`,
     `test_tutorial_sparring_fight_launches_for_all_classes`) now **run for the first time on real pygame-ce**:
     any failure there is valuable news — copy the traceback.

## B. Launch — 1 min

4. Run `python main.py` (Windows: double-click `run_game.bat`, which keeps errors visible).
   - **Expected:** a 1280×720 window titled `Chains of the Abyssal Choir | V3.0.1-dev`, a title screen with eight hero
     models above the menu, no traceback in the console.
   - Look at: is anything cut off, overlapping, blank or flickering? Is the subtitle readable?
5. Press **F11** twice (fullscreen on/off) and resize the window. **Expected:** the picture scales, nothing crashes.

## C. Sound — 1 min

6. From the title screen: is there music? Press **F2** (mute/unmute). Open **Settings**, change music/effects volume.
   - **Expected:** sound plays, mute works, volume changes are audible, nothing clips or crackles.
   - If you have no audio device the game should say audio is disabled and carry on; report if it does not.

## D. A first fight — 2 min

7. **New Game → Story Campaign**, one hero (any class), Easy. Play the first fight: pick actions with the number keys,
   choose a target with the arrows, Enter to confirm, and try one QTE (timing = Space in the zone).
   - **Expected:** actions resolve, damage numbers appear, the fight ends in victory or defeat, then the rewards / draft screen.
   - Try the card hand: **Tab** raises it, Left/Right choose, Enter plays, Esc lowers it.
   - Look at: lag or stutter, unreadable text, buttons that do nothing.

## E. The two bugs fixed in this session (V4 Part 2) — 2 min

8. **The local records list no longer locks (BUG-03).** Start **Boss Rush** with one hero and lose (or win) the first fight. Open
   **Local Records** from the title menu and select the *Boss Rush* filter.
   - **Expected:** your Boss Rush result is listed; there is **no** red "could not save/read record" message (the leaderboard is the **Local Records** screen).
   - Then play a Story run to a defeat as well. **Expected:** both results appear under *All modes*.
     (Before the fix a single Boss Rush/Arena/Daily result broke the leaderboard until `leaderboard.json` was deleted.)
9. **Mode survives Continue (BUG-01).** Start **Boss Rush**, win the first fight (hall 4, Warden Maelis), note the hall
   number you are sent to (**should be hall 8**, Boss Rush skips three halls). Close the window, relaunch, press **Continue Run**.
   - **Expected:** you are still in Boss Rush at hall 8, and the next victory sends you to **hall 12** (not hall 9).

## F. Screenshots — 1 min

10. Using your operating system's screenshot tool, capture and save in a folder named `real_screenshots`: the title screen,
    party setup, a combat screen, the card hand raised, and the Local Records screen. They will replace the `*_emulated.png`
    previews, which are **not** real captures.

## G. One question only you can answer — 1 min

11. `Assets/` contains 208 image/audio files whose origin and licence are not documented anywhere
    (`ASSET_CREDITS.md`, `QA/ASSET_PROVENANCE_AUDIT.md`). Where did the art boards named in `Assets/Art/ART_SOURCES.json`
    ("Fallen Angel Game Asset Sheet-1", "Dark Fantasy Anime Game Asset Showcase-9", …) and the files in
    `Assets/Generated/R2/` come from — drawn by you, commissioned, bought, or produced with an AI tool — and under what terms?
    **No release claim is possible until this is answered.**

---

## Report to send back (copy and fill in)

```
Machine / OS:
Python version:
pygame-ce version (IS_CE):
ci_check result (paste the whole table, esp. the last two lines):
Step 3 - the two formerly-skipped tests: PASS / FAIL (traceback):
Step 4 - launches without traceback: YES / NO  (traceback / what you saw):
Step 4 - visual problems (cut-off, overlap, blank, flicker):
Step 5 - F11 / resize OK: YES / NO
Step 6 - music audible / mute works / volume works: YES / NO / NO AUDIO DEVICE
Step 7 - first fight playable end to end: YES / NO  (what broke):
Step 7 - card hand (Tab) works: YES / NO
Step 8 - Boss Rush result shown in Local Records, no error: YES / NO
Step 9 - Continue keeps Boss Rush, hall 8 then 12: YES / NO
Screenshots saved in real_screenshots/: YES / NO
Step 11 - provenance/licence of the art boards and generated files:
Anything else that felt wrong:
```

A "NO" is useful information, not a failure of yours: the project's honest status today is *never run on real pygame-ce*.
