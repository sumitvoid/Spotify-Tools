<p align="center">
  <img src="assets/wordmark.svg" alt="Spotify" width="320">
</p>

<p align="center">
  <b>All-in-One Spotify Multi-Tool CLI</b><br>
  Check cookies, generate Family invite links, remove Family members, clean profile details, and kill cookie sessions — all inside one <code>spotify</code> command.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-1ED760?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-191414" alt="Platform">
  <img src="https://img.shields.io/badge/UI-ANSI%20Interactive%20TUI-1ED760" alt="ANSI TUI">
</p>

---

## ⚡ Quick Install

**Linux / macOS**
```sh
curl -fsSL https://sumitvoid.github.io/spotify-tools.sh | sh
```

**Windows (PowerShell)**
```powershell
wsl -e sh -c "curl -fsSL https://sumitvoid.github.io/spotify-tools.sh | sh"
```

**Start Using**
```sh
spotify
```

---

## ✨ Features & Commands

| Command | Shortcut | Scans | Description |
| :--- | :---: | :--- | :--- |
| **`/check`** | `1` / `C` | Workspace / `cookies/` *(skips `results/`)* | Checks Spotify cookie `.txt` files, verifies live sessions, detects plan type (`MANAGER`, `INVITED`, `INDIVIDUAL`, `STUDENT`), and saves outputs into `results/*.txt`. |
| **`/link-gen`** | `2` / `L` | `results/` only | Extracts Family invite links, home address, free slots, upcoming payment, and billing history from `results/manager.txt` into `results/links.txt` & `results/links.json`. |
| **`/remove`** | `3` / `R` | `results/` only | Inspects Family Manager plans from `results/manager.txt` and removes non-owner members using CSRF token rotation. |
| **`/clean`** | `4` / `P` | `results/` only | Updates display name and profile picture (`Profile.jpg`) for active checked accounts inside `results/` — leaving playlists, liked songs, and follows untouched. |
| **`/dead`** | `5` / `D` / `K` | Workspace / `cookies/` *(skips `results/`)* | Revokes/logs out Spotify sessions across cookie `.txt` files outside `results/`, verifies dead status, and moves processed files to `dead/` or `failed/`. |
| **`/exit`** | `6` / `Q` | — | Exits cleanly. |

---

## 🚀 CLI Mode (Optional)

```sh
spotify --clean --dry-run
spotify --clean --yes
spotify --dead --yes
```

---

## 📁 Project Structure

```
Spotify-Tools/
├── assets/
│   └── wordmark.svg       # Header logo
├── Profile.jpg            # Default avatar for /clean
├── scripts/
│   ├── core.py            # Shared config, session, cookie & UI helpers
│   ├── check.py           # /check — cookie checker
│   ├── link_gen.py        # /link-gen — family invite link generator
│   ├── remove.py          # /remove — family member cleaner
│   ├── clean.py           # /clean — profile name & avatar updater
│   ├── dead.py            # /dead — cookie session killer
│   └── spotify.py         # Main interactive launcher & CLI entrypoint
├── install.sh             # One-liner CLI installer (auto-removes .sh after install)
├── setup.sh               # Local setup wrapper
├── requirements.txt       # Python dependencies (requests, beautifulsoup4)
└── README.md
```
