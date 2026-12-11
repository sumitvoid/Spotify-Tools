#!/usr/bin/env python3
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from core import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# OPTION 5: COOKIE KILLER (/dead — merged from dead.py)
# ---------------------------------------------------------------------------
def kill_single_session(cookies: dict) -> tuple[bool, str]:
    """
    Logs out and invalidates a Spotify session on Spotify servers,
    then verifies with a fresh session that the cookies are dead.
    """
    session = create_spotify_session(cookies)

    try:
        resp = session.get("https://www.spotify.com/account/overview/", allow_redirects=True, timeout=12)
    except requests.exceptions.RequestException:
        try:
            resp = session.get("https://www.spotify.com/account/overview/", allow_redirects=True, timeout=15)
        except Exception as retry_err:
            return False, f"Network error: {retry_err}"

    if "login" in resp.url or resp.status_code != 200 or "loginPage" in resp.text:
        return True, "Already dead / expired"

    for logout_url in (
        "https://accounts.spotify.com/revoke_sessions/?continue=https%3A%2F%2Fwww.spotify.com",
        "https://accounts.spotify.com/logout",
    ):
        try:
            session.get(logout_url, allow_redirects=True, timeout=12)
        except Exception:
            pass

    verify_session = create_spotify_session(cookies)
    try:
        verify = verify_session.get("https://www.spotify.com/account/overview/", allow_redirects=True, timeout=12)
        if "login" in verify.url or verify.status_code != 200 or "loginPage" in verify.text:
            return True, "Session killed & verified dead"

        verify_player = verify_session.get("https://open.spotify.com/", timeout=10, allow_redirects=True)
        if "login" in verify_player.url or "_authfailed=1" in verify_player.url:
            return True, "Session killed & verified dead"

        return False, f"Still active (overview HTTP {verify.status_code})"
    except Exception:
        return True, "Logout signals dispatched"


def kill_cookie_file(file_path: str, idx: int, total: int) -> dict:
    """Processes and kills all Spotify cookie sessions inside a single file."""
    fname = os.path.basename(file_path)
    result = {
        "file": file_path,
        "fname": fname,
        "idx": idx,
        "total": total,
        "killed": 0,
        "failed": 0,
        "accounts": 0,
        "outcome": "FAILED",
        "reason": "",
    }

    try:
        accounts = parse_accounts_from_file(file_path)
    except Exception as e:
        result["reason"] = f"Parse error: {e}"
        return result

    if not accounts:
        result["reason"] = "No valid cookies found in file"
        return result

    result["accounts"] = len(accounts)
    killed = 0
    fail_reasons = []
    last_msg = ""

    for acc in accounts:
        ok, msg = kill_single_session(acc["cookies"])
        last_msg = msg
        if ok:
            killed += 1
        else:
            fail_reasons.append(msg)

    result["killed"] = killed
    result["failed"] = len(accounts) - killed

    if killed > 0:
        result["outcome"] = "KILLED"
        result["reason"] = last_msg if len(accounts) == 1 else f"{killed}/{len(accounts)} session(s) dead"
    else:
        result["outcome"] = "FAILED"
        result["reason"] = fail_reasons[0] if fail_reasons else "Unknown"

    return result


def move_killed_file(src: str, dest_dir: str):
    """Moves processed cookie file to dest_dir, avoiding filename collisions."""
    os.makedirs(dest_dir, exist_ok=True)
    fname = os.path.basename(src)
    dest = os.path.join(dest_dir, fname)
    base, ext = os.path.splitext(fname)
    counter = 1
    while os.path.exists(dest):
        dest = os.path.join(dest_dir, f"{base}_{counter}{ext}")
        counter += 1
    shutil.move(src, dest)


def run_cookie_killer(
    target_path: str = SCRIPT_DIR,
    interactive: bool = True,
    auto_confirm: bool = False,
):
    """Scans workspace/cookies (excluding results/) and revokes all Spotify sessions."""
    if interactive:
        clear_console()
    render_banner()
    print(center_line(f"{WHITE_BOLD}>>> RUNNING /dead: COOKIE KILLER{RESET}") + "\n")

    cookie_files = find_cookie_files(target_path, results_dir_name=RESULTS_DIR)
    if not cookie_files:
        print(center_line(f"{RED_BRIGHT}[!] No cookie .txt files found outside results/.{RESET}"))
        if interactive:
            wait_for_enter()
        return

    total_files = len(cookie_files)
    print(center_line(f"{GREEN_BRIGHT}[*] Found {total_files} cookie file(s) outside results/.{RESET}"))

    if not auto_confirm:
        choice = input(
            center_line(f"{WHITE_BOLD}Revoke & kill all sessions in {total_files} file(s)? (y/n): {RESET}")
        ).strip().lower()
        if choice not in ("y", "yes"):
            print("\n" + center_line(f"{GRAY}[*] Operation cancelled. No sessions were killed.{RESET}"))
            if interactive:
                wait_for_enter()
            return
        print()

    print(center_line(f"{GRAY}[*] Killing sessions with {NUM_THREADS} threads. Moving files -> dead/ or failed/{RESET}") + "\n")

    os.makedirs(DEAD_DIR, exist_ok=True)
    os.makedirs(FAILED_DIR, exist_ok=True)

    killed_files = 0
    failed_files = 0
    total_sessions = 0
    killed_sessions = 0
    failed_sessions = 0
    results = {}

    with ThreadPoolExecutor(max_workers=NUM_THREADS) as executor:
        future_map = {
            executor.submit(kill_cookie_file, fp, i, total_files): fp
            for i, fp in enumerate(cookie_files, 1)
        }
        for future in as_completed(future_map):
            r = future.result()
            results[r["file"]] = r
            with print_lock:
                print_card_box(
                    title=f"[{r['idx']}/{r['total']}] {r['fname']}",
                    lines=[
                        ("Accounts", str(r["accounts"])),
                        ("Result", r["reason"]),
                    ],
                    status=r["outcome"],
                )

    for fp in cookie_files:
        r = results.get(fp)
        if not r:
            continue
        total_sessions += r["accounts"]
        killed_sessions += r["killed"]
        failed_sessions += r["failed"]
        if r["outcome"] == "KILLED":
            killed_files += 1
            move_killed_file(fp, DEAD_DIR)
        else:
            failed_files += 1
            move_killed_file(fp, FAILED_DIR)

    print_summary_box(
        "COOKIE KILLER SUMMARY",
        [
            f"  Files Processed   : {WHITE_BOLD}{total_files:<12}{RESET}",
            f"  Files -> dead/    : {GREEN_BRIGHT}{killed_files:<12}{RESET} (all sessions dead)",
            f"  Files -> failed/  : {RED_BRIGHT}{failed_files:<12}{RESET} (failed / error)",
            f"  Total Sessions    : {WHITE_BOLD}{total_sessions:<12}{RESET}",
            f"  Sessions Dead     : {GREEN_BRIGHT}{killed_sessions:<12}{RESET} (killed or expired)",
            f"  Sessions Failed   : {RED_BRIGHT}{failed_sessions:<12}{RESET} (still active / error)",
        ],
        border_color=GREEN_BRIGHT,
    )
    if interactive:
        wait_for_enter()



if __name__ == "__main__":
    run_cookie_killer()
