# Git transfer note — V4 Part 2

**Part 2 repository.** The Part 1 upload had no `.git`. In Part 2 a new local repository was created: `846aefb` is the
transfer baseline (the supplied Part 1 snapshot, unchanged); every later commit is a real Part 2 commit (`git log --oneline`).
The Part 1 hashes (`aaf0df7`, `819c31c`, `ca39320`) are historical only and are not present.

**This hand-off includes the full git history as a bundle:**
- `ChainsOfTheAbyssalChoir_Pygame_V4_Part2.bundle` (~19 MB) — `git clone <bundle> ChainsOfTheAbyssalChoir_Pygame` restores history and working tree.
- `ChainsOfTheAbyssalChoir_Pygame_V4_Part2_worktree.zip` — same files without `.git`, for reading. (A zip containing both would be ~39 MB because the assets are stored twice, above the 30 MB limit.)

**GitHub:** NOT PUSHED. No remote is configured. Owner-supplied URL: https://github.com/riberii/TBS-Combat-Simulator; the session had no
GitHub access (account not linked, token invalid). The remote holds a different, non-compiling snapshot of this project, so push a NEW branch
and never force-push `main`; verify with `git ls-remote` before claiming anything.

Keep archives free of Python caches, virtual environments, `site-packages` and `node_modules`.
