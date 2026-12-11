#!/usr/bin/env python3
"""
Spotify Multi-Tool Suite (spotify.py)
=====================================

Features:
  • /check    - Check cookies & account details (scans workspace, skips results/)
  • /link-gen - Generate family invite links (from results/)
  • /remove   - Clean inactive family members (from results/)
  • /clean    - Update profile display name & picture (from results/)
  • /dead     - Kill & revoke cookie sessions (scans workspace, skips results/)
  • /exit     - Exit program

Interactive Arrow-Key Menu with ANSI styling (plus optional CLI flags).
"""

import os
import sys
import json
import re
import time
import hmac
import struct
import hashlib
import shutil
import textwrap
import argparse
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    BeautifulSoup = None
    HAS_BS4 = False

# Enable VT100 ANSI escape codes on Windows consoles
if os.name == "nt":
    os.system("")

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def center_console_window():
    """Centers the Windows console window on screen if running on Windows."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.windll.kernel32
            user32 = ctypes.windll.user32
            hwnd = kernel32.GetConsoleWindow()
            if hwnd:
                rect = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    win_w = rect.right - rect.left
                    win_h = rect.bottom - rect.top
                    screen_w = user32.GetSystemMetrics(0)
                    screen_h = user32.GetSystemMetrics(1)
                    pos_x = max(0, (screen_w - win_w) // 2)
                    pos_y = max(0, (screen_h - win_h) // 2)
                    user32.SetWindowPos(hwnd, 0, pos_x, pos_y, 0, 0, 0x0001 | 0x0004 | 0x0040)
        except Exception:
            pass


ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")


def visible_length(text: str) -> int:
    """Computes the visual length of a string by stripping ANSI escape codes."""
    return len(ANSI_ESCAPE_RE.sub("", text))


def get_terminal_width() -> int:
    """Returns the current terminal width, clamped to a safe minimum of 80."""
    try:
        cols = shutil.get_terminal_size((80, 24)).columns
        return max(80, cols)
    except Exception:
        return 80


def center_line(text: str, width: int = None) -> str:
    """Pads a string with spaces to center it horizontally in the terminal."""
    if width is None:
        width = get_terminal_width()
    vis_len = visible_length(text)
    pad = max(0, (width - vis_len) // 2)
    return (" " * pad) + text


SCRIPT_FILE_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_FILE_DIR)
SCRIPT_DIR = BASE_DIR
RESULTS_DIR = os.path.join(SCRIPT_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

DEFAULT_COOKIE_FILE = os.path.join(SCRIPT_DIR, "cookies.txt")
COOKIES_DIR = os.path.join(SCRIPT_DIR, "cookies")
DEAD_DIR = os.path.join(SCRIPT_DIR, "dead")
FAILED_DIR = os.path.join(SCRIPT_DIR, "failed")
DEFAULT_MANAGER_FILE = os.path.join(RESULTS_DIR, "manager.txt")
MANAGER_FILE = os.path.join(RESULTS_DIR, "manager.txt")
INVITED_FILE = os.path.join(RESULTS_DIR, "invited.txt")
EXPIRED_FILE = os.path.join(RESULTS_DIR, "expired.txt")
INDIVIDUAL_FILE = os.path.join(RESULTS_DIR, "individual.txt")
STUDENT_FILE = os.path.join(RESULTS_DIR, "student.txt")
LINKS_TXT_FILE = os.path.join(RESULTS_DIR, "links.txt")
LINKS_JSON_FILE = os.path.join(RESULTS_DIR, "links.json")

# Profile cleaner (/clean) defaults
DEFAULT_DISPLAY_NAME = "S U M I T"
FALLBACK_DISPLAY_NAME = "SUMIT"
DEFAULT_AVATAR = "Profile.jpg"
REQUEST_TIMEOUT = 15

# Spotify TOTP derivation secret and version (extracted from Web Player bundle)
SPOTIFY_TOTP_SECRET = ',7/*F("rLJ2oxaKL^f+E1xvP@N'
SPOTIFY_TOTP_VER = "61"
HASH_PROFILE_ATTRIBUTES = "08ffb4730af3746e04a8301396f20875dbbce10c75243803091a9274eacc8ac0"

STUDENT_KEYWORDS = [
    "student", "étudiant", "estudiante", "studente", "studenten",
    "студент", "öğrenci", "학생", "sinh viên", "universitaire",
]
FAMILY_KEYWORDS = [
    "family", "famille", "familia", "famiglia",
    "familien", "aile", "gia đình", "家庭", "família",
]
INDIVIDUAL_KEYWORDS = [
    "individual", "solo", "einzelperson", "individuel", "individuell",
    "standard", "basic", "duo", "mini", "lite", "essential",
]

NUM_THREADS = 5
print_lock = threading.Lock()
file_lock = threading.Lock()

# ---------------------------------------------------------------------------
# ANSI COLOR THEME
# ---------------------------------------------------------------------------
GREEN_BRIGHT = "\033[38;2;30;215;96m"
GREEN_LIGHT  = "\033[38;2;40;240;110m"
GREEN_DARK   = "\033[38;2;20;140;60m"
RED_BRIGHT   = "\033[38;2;255;75;75m"
CYAN_BRIGHT  = "\033[38;2;0;220;255m"
YELLOW_BR    = "\033[38;2;255;210;50m"
WHITE_BOLD   = "\033[1;97m"
GRAY         = "\033[90m"
RESET        = "\033[0m"
BOLD         = "\033[1m"

BG_RED_PILL  = "\033[48;2;230;33;23m\033[1;97m"
BG_ACTIVE    = "\033[48;2;30;215;96m\033[30m\033[1m"


def clear_console():
    os.system("cls" if os.name == "nt" else "clear")


def render_banner():
    """Renders the Spotify ASCII block logo centered."""
    term_w = get_terminal_width()
    lines = [
        "  ██████╗ ██████╗   ██████╗  ████████╗ ██╗ ███████╗ ██╗   ██╗",
        " ██╔════╝ ██╔══██╗ ██╔═══██╗ ╚══██╔══╝ ██║ ██╔════╝ ╚██╗ ██╔╝",
        " ╚█████╗  ██████╔╝ ██║   ██║    ██║    ██║ █████╗    ╚████╔╝ ",
        "  ╚═══██╗ ██╔═══╝  ██║   ██║    ██║    ██║ ██╔══╝     ╚██╔╝  ",
        " ██████╔╝ ██║      ╚██████╔╝    ██║    ██║ ██║         ██║   ",
        " ╚═════╝  ╚═╝       ╚═════╝     ╚═╝    ╚═╝ ╚═╝         ╚═╝   "
    ]
    banner_w = 63
    margin = " " * max(0, (term_w - banner_w) // 2)
    print()
    for i, l in enumerate(lines):
        color = GREEN_LIGHT if i < 2 else (GREEN_BRIGHT if i < 4 else GREEN_DARK)
        print(f"{margin}{color}{BOLD}{l}{RESET}")
    print()


# ---------------------------------------------------------------------------
# TERMINAL KEYBOARD INPUT (Cross-Platform)
# ---------------------------------------------------------------------------
def read_nav_key():
    """Reads arrow keys, Enter, or digits across Windows and Linux."""
    valid_chars = ("1", "2", "3", "4", "5", "6", "q", "Q", "c", "C", "l", "L", "r", "R", "p", "P", "d", "D", "k", "K")
    if os.name == "nt":
        import msvcrt
        ch = msvcrt.getch()
        if ch in (b"\x00", b"\xe0"):
            ch2 = msvcrt.getch()
            if ch2 == b"H":
                return "UP"
            elif ch2 == b"P":
                return "DOWN"
            elif ch2 == b"K":
                return "UP"
            elif ch2 == b"M":
                return "DOWN"
        elif ch in (b"\r", b"\n"):
            return "ENTER"
        elif ch in (b"\x03", b"\x1b"):
            return "QUIT"
        elif ch in tuple(c.encode("ascii") for c in valid_chars):
            return ch.decode("ascii").lower()
        return None
    else:
        import termios
        import tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == "\x1b":
                ch2 = sys.stdin.read(1)
                if ch2 == "[":
                    ch3 = sys.stdin.read(1)
                    if ch3 in ("A", "D"):
                        return "UP"
                    elif ch3 in ("B", "C"):
                        return "DOWN"
            elif ch in ("\r", "\n"):
                return "ENTER"
            elif ch in valid_chars:
                return ch.lower()
            elif ch == "\x03":
                return "QUIT"
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    return None


def wait_for_enter():
    print()
    print(center_line(f"{GRAY}[ Press Enter to return to main menu... ]{RESET}"))
    try:
        input()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# SHARED COOKIE & SESSION UTILITIES
# ---------------------------------------------------------------------------
def extract_cookies_from_text(text: str) -> dict:
    cookies = {}
    trimmed = text.strip()
    if not trimmed:
        return cookies

    if (trimmed.startswith("[") and trimmed.endswith("]")) or (trimmed.startswith("{") and trimmed.endswith("}")):
        try:
            data = json.loads(trimmed)
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and "name" in item and "value" in item:
                        cookies[str(item["name"])] = str(item["value"])
            elif isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, (str, int, float)):
                        cookies[str(k)] = str(v)
            if cookies:
                return cookies
        except Exception:
            pass

    m_json = re.search(r'\[\s*\{.*?"name"\s*:.*?"value"\s*:.*?\}\s*\]', text, re.DOTALL)
    if m_json:
        try:
            data = json.loads(m_json.group(0))
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and "name" in item and "value" in item:
                        cookies[str(item["name"])] = str(item["value"])
                if cookies:
                    return cookies
        except Exception:
            pass

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith("#httponly_"):
            line = line[len("#HttpOnly_"):].strip()
        elif line.startswith("#"):
            continue

        parts = line.split("\t")
        if len(parts) >= 7 and parts[5].strip():
            cookies[parts[5].strip()] = parts[6].strip()
            continue

        space_parts = re.split(r"\s+", line)
        if len(space_parts) >= 7 and "." in space_parts[0]:
            cookies[space_parts[5].strip()] = space_parts[6].strip()
            continue

        for sub in line.split(";"):
            if "=" in sub:
                k, v = sub.split("=", 1)
                k_clean = k.strip()
                if k_clean and k_clean.lower() not in {"email", "country", "plan", "role", "file"}:
                    cookies[k_clean] = v.strip()

    if "sp_dc" not in cookies:
        m = re.search(r"sp_dc[\s=\t:\"]+([A-Za-z0-9_\-]+)", text)
        if m:
            cookies["sp_dc"] = m.group(1)

    return cookies


def parse_accounts_from_file(file_path: str) -> list[dict]:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    content = ""
    for enc in ("utf-8-sig", "utf-8", "latin-1", "utf-16"):
        try:
            with open(file_path, "r", encoding=enc) as f:
                content = f.read()
            if content:
                break
        except Exception:
            continue

    if not content.strip():
        return []

    accounts = []

    if "SPOTIFY HIT" in content:
        raw_blocks = re.split(r"(?:✅\s*)?SPOTIFY HIT", content)
        for b in raw_blocks:
            b_str = b.strip()
            if not b_str:
                continue
            cookies = extract_cookies_from_text(b_str)
            if cookies and ("sp_dc" in cookies or len(cookies) >= 2):
                accounts.append({"cookies": cookies, "raw": b_str})
        if accounts:
            return accounts

    if content.count("# Netscape HTTP Cookie File") > 1 or content.count("# HTTP Cookie File") > 1:
        raw_blocks = re.split(r"#\s*(?:Netscape\s+)?HTTP Cookie File", content)
        for b in raw_blocks:
            b_str = b.strip()
            if not b_str:
                continue
            cookies = extract_cookies_from_text(b_str)
            if cookies and ("sp_dc" in cookies or len(cookies) >= 2):
                accounts.append({"cookies": cookies, "raw": b_str})
        if accounts:
            return accounts

    raw_blocks = re.split(r"={30,}|-{30,}", content)
    if len(raw_blocks) > 1:
        for b in raw_blocks:
            b_str = b.strip()
            if not b_str:
                continue
            cookies = extract_cookies_from_text(b_str)
            if cookies and ("sp_dc" in cookies or len(cookies) >= 2):
                accounts.append({"cookies": cookies, "raw": b_str})
        if accounts:
            return accounts

    single = extract_cookies_from_text(content)
    if single and ("sp_dc" in single or len(single) >= 2):
        accounts.append({"cookies": single, "raw": content})

    return accounts


def create_spotify_session(cookies: dict) -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    for k, v in cookies.items():
        if not k:
            continue
        session.cookies.set(k, str(v), domain=".spotify.com")
        session.cookies.set(k, str(v), domain="spotify.com")
    return session


def extract_next_data_from_html(html_text: str) -> dict:
    """Extracts Next.js __NEXT_DATA__ JSON payload using BeautifulSoup or regex fallback."""
    raw_json = None
    if HAS_BS4 and BeautifulSoup is not None:
        try:
            soup = BeautifulSoup(html_text, "html.parser")
            tag = soup.find("script", id="__NEXT_DATA__")
            if tag and tag.string:
                raw_json = tag.string
        except Exception:
            pass
    if not raw_json:
        m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html_text, re.DOTALL)
        if m:
            raw_json = m.group(1)
    if not raw_json:
        return {}
    try:
        return json.loads(raw_json)
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# BOX FORMATTERS
# ---------------------------------------------------------------------------
def print_card_box(title: str, lines: list[tuple[str, str]], status: str = "MANAGER", payment_history: list[dict] = None):
    """Renders a structured, centered terminal card box with multiline wrapping for long text like addresses,
    and an optional payment history tree at the bottom."""
    term_w = get_terminal_width()
    box_w = min(96, term_w - 2) if term_w >= 92 else max(78, term_w)
    margin = " " * max(0, (term_w - box_w) // 2)
    inner_w = box_w - 4

    if status == "MANAGER":
        border_col = GREEN_BRIGHT
        badge = f"{BG_ACTIVE} MANAGER {RESET}"
        raw_badge = " MANAGER "
    elif status == "ACTIVE":
        border_col = GREEN_BRIGHT
        badge = f"{BG_ACTIVE} ACTIVE {RESET}"
        raw_badge = " ACTIVE "
    elif status == "INVITED":
        border_col = CYAN_BRIGHT
        badge = f"\033[48;2;0;180;216m\033[30m\033[1m INVITED MEMBER {RESET}"
        raw_badge = " INVITED MEMBER "
    elif status == "EXPIRED":
        border_col = RED_BRIGHT
        badge = f"\033[48;2;220;53;69m\033[1;97m EXPIRED {RESET}"
        raw_badge = " EXPIRED "
    elif status == "KILLED":
        border_col = GREEN_BRIGHT
        badge = f"{BG_ACTIVE} KILLED {RESET}"
        raw_badge = " KILLED "
    elif status == "FAILED":
        border_col = RED_BRIGHT
        badge = f"\033[48;2;220;53;69m\033[1;97m FAILED {RESET}"
        raw_badge = " FAILED "
    elif status == "FULL":
        border_col = YELLOW_BR
        badge = f"\033[48;2;255;193;7m\033[30m\033[1m FULL {RESET}"
        raw_badge = " FULL "
    elif status == "INDIVIDUAL":
        border_col = "\033[38;2;147;112;219m"   # medium purple
        badge = f"\033[48;2;147;112;219m\033[1;97m INDIVIDUAL {RESET}"
        raw_badge = " INDIVIDUAL "
    elif status == "STUDENT":
        border_col = "\033[38;2;255;140;0m"      # dark orange
        badge = f"\033[48;2;255;140;0m\033[30m\033[1m STUDENT {RESET}"
        raw_badge = " STUDENT "
    elif status == "FREE":
        border_col = GRAY
        badge = f"\033[48;2;110;110;110m\033[1;97m FREE {RESET}"
        raw_badge = " FREE "
    else:
        border_col = YELLOW_BR
        badge = f"\033[48;2;255;193;7m\033[30m\033[1m {status} {RESET}"
        raw_badge = f" {status} "

    # Top border
    print(f"{margin}{border_col}╔{'═' * (box_w - 2)}╗{RESET}")

    # Title line
    max_title_len = max(10, inner_w - len(raw_badge) - 1)
    title_clean = title[:max_title_len]
    pad_title = max(0, inner_w - len(title_clean) - len(raw_badge))
    print(f"{margin}{border_col}║ {RESET}{WHITE_BOLD}{title_clean}{RESET}{' ' * pad_title}{badge}{border_col} ║{RESET}")

    # Divider
    print(f"{margin}{border_col}╠{'═' * (box_w - 2)}╣{RESET}")

    # Content lines with multiline text wrapping
    label_w = 12
    pref_w = 2 + label_w + 2  # 16 chars: "  " + label + ": "
    val_w = max(10, inner_w - pref_w)

    for label, val in lines:
        val_str = str(val) if val is not None else ""
        chunks = textwrap.wrap(val_str, width=val_w, break_long_words=True, break_on_hyphens=False) if val_str else [""]
        for i, chunk in enumerate(chunks):
            if i == 0:
                pref = f"  {label:<{label_w}}: "
            else:
                pref = f"  {'':<{label_w}}  "
            pad = " " * max(0, val_w - len(chunk))
            row = f"{border_col}║ {RESET}{pref}{WHITE_BOLD}{chunk}{RESET}{pad}{border_col} ║{RESET}"
            print(f"{margin}{row}")

    # Optional Payment History Tree
    if payment_history is not None:
        print(f"{margin}{border_col}╠{'═' * (box_w - 2)}╣{RESET}")
        hist_title = f"  Payment History ({len(payment_history)}):"
        pad_hist = max(0, inner_w - visible_length(hist_title))
        print(f"{margin}{border_col}║ {RESET}{WHITE_BOLD}{YELLOW_BR}{hist_title}{RESET}{' ' * pad_hist}{border_col} ║{RESET}")

        if not payment_history:
            empty_msg = "  └── (No payment history records found)"
            pad_e = max(0, inner_w - visible_length(empty_msg))
            print(f"{margin}{border_col}║ {RESET}{GRAY}{empty_msg}{RESET}{' ' * pad_e}{border_col} ║{RESET}")
        else:
            for idx, h in enumerate(payment_history):
                is_last = (idx == len(payment_history) - 1)
                br = "└── " if is_last else "├── "
                d = str(h.get("date", "N/A"))
                itm = str(h.get("item", "N/A"))
                amt = str(h.get("amount", "N/A"))
                st = str(h.get("status", "Paid"))
                st_lower = st.lower()
                st_col = GREEN_BRIGHT if "paid" in st_lower else (YELLOW_BR if "await" in st_lower else RED_BRIGHT)

                full_vis = f"  {br}Date: {d} | Item: {itm} | Amount: {amt} | Status: {st}"
                full_color = (
                    f"  {CYAN_BRIGHT}{br}{RESET}{WHITE_BOLD}Date:{RESET} {d} {GRAY}|{RESET} "
                    f"{WHITE_BOLD}Item:{RESET} {itm} {GRAY}|{RESET} "
                    f"{WHITE_BOLD}Amount:{RESET} {GREEN_BRIGHT}{amt}{RESET} {GRAY}|{RESET} "
                    f"{WHITE_BOLD}Status:{RESET} {st_col}{st}{RESET}"
                )

                compact_vis = f"  {br}{d} | {itm} | {amt} | {st}"
                compact_color = (
                    f"  {CYAN_BRIGHT}{br}{RESET}{d} {GRAY}|{RESET} "
                    f"{itm} {GRAY}|{RESET} "
                    f"{GREEN_BRIGHT}{amt}{RESET} {GRAY}|{RESET} "
                    f"{st_col}{st}{RESET}"
                )

                if visible_length(full_vis) <= inner_w:
                    target_color = full_color
                    vis_len = visible_length(full_vis)
                elif visible_length(compact_vis) <= inner_w:
                    target_color = compact_color
                    vis_len = visible_length(compact_vis)
                else:
                    avail_item = max(8, inner_w - (len(br) + len(d) + len(amt) + len(st) + 14))
                    trunc_item = itm[:avail_item - 1] + "…" if len(itm) > avail_item else itm
                    t_vis = f"  {br}{d} | {trunc_item} | {amt} | {st}"
                    target_color = (
                        f"  {CYAN_BRIGHT}{br}{RESET}{d} {GRAY}|{RESET} "
                        f"{trunc_item} {GRAY}|{RESET} "
                        f"{GREEN_BRIGHT}{amt}{RESET} {GRAY}|{RESET} "
                        f"{st_col}{st}{RESET}"
                    )
                    vis_len = visible_length(t_vis)

                pad = " " * max(0, inner_w - vis_len)
                row = f"{border_col}║ {RESET}{target_color}{pad}{border_col} ║{RESET}"
                print(f"{margin}{row}")

    # Bottom border
    print(f"{margin}{border_col}╚{'═' * (box_w - 2)}╝{RESET}\n")


def print_summary_box(title: str, lines: list[str], border_color: str = GREEN_BRIGHT):
    """Renders a centered summary box."""
    term_w = get_terminal_width()
    max_content = max([visible_length(title)] + [visible_length(l) for l in lines])
    box_w = min(term_w - 2, max(70, max_content + 4))
    margin = " " * max(0, (term_w - box_w) // 2)
    inner_w = box_w - 4

    top = f"{border_color}╔{'═' * (box_w - 2)}╗{RESET}"
    div = f"{border_color}╠{'═' * (box_w - 2)}╣{RESET}"
    bot = f"{border_color}╚{'═' * (box_w - 2)}╝{RESET}"

    t_vis = visible_length(title)
    l_p = max(0, (inner_w - t_vis) // 2)
    r_p = max(0, inner_w - t_vis - l_p)
    title_line = f"{border_color}║ {WHITE_BOLD}{' ' * l_p}{title}{' ' * r_p} {border_color}║{RESET}"

    print(f"{margin}{top}")
    print(f"{margin}{title_line}")
    print(f"{margin}{div}")

    for l in lines:
        v_len = visible_length(l)
        if v_len > inner_w:
            excess = v_len - inner_w + 1
            if len(l) > excess:
                l = l[:-excess] + "…"
                v_len = visible_length(l)
        pad = max(0, inner_w - v_len)
        row = f"{border_color}║ {RESET}{l}{' ' * pad} {border_color}║{RESET}"
        print(f"{margin}{row}")

    print(f"{margin}{bot}\n")



def find_cookie_files(root_path: str = SCRIPT_DIR, results_dir_name: str = RESULTS_DIR) -> list:
    """
    Recursively scans root_path for Spotify cookie .txt files
    while strictly ignoring results/, dead/, failed/, github-backup/, and hidden/build dirs.
    """
    if os.path.isfile(root_path):
        return [os.path.abspath(root_path)]

    roots = [os.path.abspath(root_path)]
    results_real = os.path.realpath(results_dir_name)
    results_base = os.path.basename(os.path.normpath(results_dir_name)).lower()

    ignored_dir_names = {
        "results",
        results_dir_name.lower(),
        results_base,
        "dead",
        "failed",
        "github-backup",
        ".git",
        ".gemini",
        "__pycache__",
        "venv",
        ".venv",
        "env",
        "node_modules",
        "build",
        "dist",
    }
    ignored_filenames = {"requirements.txt", "db.txt", "id.txt", "links.txt", "links.json"}

    seen = set()
    cookie_files = []

    for abs_root in roots:
        if not os.path.isdir(abs_root):
            continue
        for dirpath, dirnames, filenames in os.walk(abs_root):
            dir_real = os.path.realpath(dirpath)
            if dir_real == results_real or dir_real.startswith(results_real + os.sep):
                dirnames[:] = []
                continue

            dirnames[:] = [
                d for d in dirnames
                if not d.startswith(".")
                and d.lower() not in ignored_dir_names
                and os.path.realpath(os.path.join(dirpath, d)) != results_real
            ]

            for f in filenames:
                if not f.lower().endswith(".txt") or f.lower() in ignored_filenames:
                    continue

                full_path = os.path.abspath(os.path.join(dirpath, f))
                full_real = os.path.realpath(full_path)
                if full_path in seen or full_real == results_real or full_real.startswith(results_real + os.sep):
                    continue

                rel_path = os.path.relpath(full_path, abs_root)
                rel_parts = [p.lower() for p in os.path.normpath(rel_path).split(os.sep)]
                if any(ig in rel_parts for ig in ignored_dir_names):
                    continue

                try:
                    content = ""
                    for enc in ("utf-8-sig", "utf-8", "latin-1"):
                        try:
                            with open(full_path, "r", encoding=enc) as fp:
                                content = fp.read(8192)
                            break
                        except Exception:
                            continue

                    low = content.lower()
                    is_candidate = (
                        "sp_dc" in content
                        or "sp_key" in content
                        or "sp_t" in content
                        or "sp_landing" in content
                        or "\tsp_" in content
                        or "# netscape http cookie file" in low
                        or "# http cookie file" in low
                        or (content.strip().startswith("[") and '"value"' in content)
                    )
                    if is_candidate:
                        seen.add(full_path)
                        cookie_files.append(full_path)
                except Exception:
                    pass

    return sorted(cookie_files)


def find_results_cookie_files(results_dir: str = RESULTS_DIR) -> list:
    """
    Scans ONLY inside results_dir for active/checked Spotify account .txt files
    (used by /clean), ignoring results/dead/, expired.txt, and links.txt.
    """
    abs_results = os.path.abspath(results_dir)
    if not os.path.isdir(abs_results):
        return []

    skip_files = {"expired.txt", "links.txt", "links.json"}
    files = []
    for dirpath, dirnames, filenames in os.walk(abs_results):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d.lower() != "dead"]
        for f in sorted(filenames):
            if not f.lower().endswith(".txt") or f.lower() in skip_files:
                continue
            files.append(os.path.abspath(os.path.join(dirpath, f)))
    return sorted(files)


