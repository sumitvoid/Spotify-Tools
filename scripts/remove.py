#!/usr/bin/env python3
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from core import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# OPTION 3: CLEAN FAMILY MEMBERS (remove.py with CSRF Rotation Fix)
# ---------------------------------------------------------------------------
def inspect_manager_hub(session: requests.Session) -> dict:
    url = "https://www.spotify.com/family/home-hub/"
    resp = session.get(url, allow_redirects=True, timeout=12)

    if "login" in resp.url or resp.status_code != 200:
        return {"status": "EXPIRED", "error": f"Session expired (HTTP {resp.status_code})"}

    data = extract_next_data_from_html(resp.text)
    if not data:
        return {"status": "ERROR", "error": "Missing Next.js hydration data"}

    props = data.get("props", {})
    csrf = props.get("csrfToken")
    hub = props.get("pageProps", {}).get("homeHubData", {})

    if not hub:
        return {"status": "ERROR", "error": "Not a manager account"}

    capacity = int(hub.get("maxCapacity", 6))
    members = hub.get("members", [])
    joined = len(members)
    free = max(0, capacity - joined)
    master = next((m for m in members if m.get("isMaster")), None)
    removable = [m for m in members if not m.get("isMaster")]

    return {
        "status": "SUCCESS",
        "hub_url": resp.url,
        "csrf_token": csrf,
        "capacity": capacity,
        "joined_count": joined,
        "free_slots": free,
        "manager_name": master.get("name") if master else "Manager",
        "removable_members": removable,
    }


def remove_member_robust(session: requests.Session, csrf_token: str, hub_url: str, member_id: str) -> tuple[bool, str]:
    """Sends DELETE request with dynamic token rotation & 401 handshake retry."""
    api_url = f"https://www.spotify.com/api/family/remove-member/{member_id}/"
    headers = {
        "x-csrf-token": csrf_token,
        "Referer": hub_url,
        "Origin": "https://www.spotify.com",
        "Accept": "application/json, text/plain, */*",
    }

    resp = session.delete(api_url, headers=headers, timeout=12)
    next_csrf = resp.headers.get("x-csrf-token") or csrf_token

    if resp.status_code == 401 and resp.headers.get("x-csrf-valid") == "false" and resp.headers.get("x-csrf-token"):
        next_csrf = resp.headers.get("x-csrf-token")
        headers["x-csrf-token"] = next_csrf
        resp = session.delete(api_url, headers=headers, timeout=12)
        next_csrf = resp.headers.get("x-csrf-token") or next_csrf

    return resp.status_code == 200, next_csrf


def run_clean_family():
    clear_console()
    render_banner()
    print(center_line(f"{WHITE_BOLD}>>> RUNNING /remove: CLEAN FAMILY MEMBERS{RESET}") + "\n")

    input_file = DEFAULT_MANAGER_FILE
    if not os.path.exists(input_file):
        print(center_line(f"{RED_BRIGHT}[!] No manager file found at results/manager.txt!{RESET}"))
        print(center_line(f"{YELLOW_BR}[*] Run /check first to generate results/manager.txt.{RESET}"))
        wait_for_enter()
        return

    accounts = parse_accounts_from_file(input_file)
    print(center_line(f"{GREEN_BRIGHT}[*] Found {len(accounts)} manager account(s). Inspecting plans...{RESET}") + "\n")

    plan_data = []
    total_joined = 0
    total_cap = 0
    total_free = 0
    total_removable = 0

    for idx, acc in enumerate(accounts, 1):
        session = create_spotify_session(acc["cookies"])
        raw = acc.get("raw", "")
        email = "Unknown"
        em = re.search(r"Email:\s*([^\r\n]+)", raw)
        if em:
            email = em.group(1).strip()

        info = inspect_manager_hub(session)
        info["index"] = idx
        info["email"] = email
        info["session"] = session

        if info["status"] == "SUCCESS":
            joined = info["joined_count"]
            cap = info["capacity"]
            free = info["free_slots"]
            rem_count = len(info["removable_members"])

            total_joined += joined
            total_cap += cap
            total_free += free
            total_removable += rem_count

            member_names = ", ".join([m.get("name", "User") for m in info["removable_members"]]) or "(None)"
            print_card_box(
                title=f"[{idx}/{len(accounts)}] {info['manager_name']} ({email})",
                lines=[
                    ("Members", f"{joined} / {cap}"),
                    ("Free Slots", f"{free} Available"),
                    ("To Remove", f"{rem_count} member(s): {member_names}"),
                ],
                status="FULL" if free == 0 else "MANAGER"
            )
        else:
            print(center_line(f"{RED_BRIGHT}[!] Manager [{idx}] {email} -> {info.get('error')}{RESET}\n"))

        plan_data.append(info)

    print_summary_box(
        "FAMILY PLANS OVERALL SUMMARY",
        [
            f"  Total Manager Accounts : {WHITE_BOLD}{len(accounts):<12}{RESET}",
            f"  Total Joined Members   : {WHITE_BOLD}{total_joined} / {total_cap:<8}{RESET}",
            f"  Total Free Slots       : {CYAN_BRIGHT}{total_free:<12}{RESET}",
            f"  Removable Members      : {RED_BRIGHT}{total_removable:<12}{RESET} (all non-owners)",
        ],
        border_color=GREEN_BRIGHT,
    )

    if total_removable == 0:
        print(center_line(f"{GREEN_BRIGHT}[+] All family plans already have 0 extra members! Nothing to remove.{RESET}"))
        wait_for_enter()
        return

    print(center_line(f"{YELLOW_BR}[?] Ready to remove all {total_removable} members across all manager accounts.{RESET}"))
    choice = input(center_line(f"{WHITE_BOLD}Remove all members from all family? (y/n): {RESET}")).strip().lower()

    if choice != "y":
        print("\n" + center_line(f"{GRAY}[*] Operation cancelled. No members were removed.{RESET}"))
        wait_for_enter()
        return

    print("\n" + center_line(f"{GREEN_BRIGHT}{BOLD}>>> STARTING MEMBER REMOVALS...{RESET}") + "\n")
    success_count = 0
    fail_count = 0

    term_w = get_terminal_width()
    box_w = 84 if term_w >= 92 else 74
    margin = " " * max(0, (term_w - box_w) // 2)

    for item in plan_data:
        if item.get("status") != "SUCCESS":
            continue
        removable = item.get("removable_members", [])
        if not removable:
            continue

        print(f"{margin}{WHITE_BOLD}[*] Manager: {item['manager_name']} ({item['email']}){RESET}")
        sess = item["session"]
        csrf = item["csrf_token"]
        hub_url = item["hub_url"]

        for m in removable:
            m_id = m.get("id")
            m_name = m.get("name") or m.get("username") or "Member"
            print(f"{margin}    [-] Removing: {WHITE_BOLD}{m_name:<20}{RESET} ... ", end="", flush=True)

            ok, csrf = remove_member_robust(sess, csrf, hub_url, m_id)
            if ok:
                print(f"{GREEN_BRIGHT}SUCCESS [✓]{RESET}")
                success_count += 1
            else:
                print(f"{RED_BRIGHT}FAILED [✗]{RESET}")
                fail_count += 1
        print()

    print_summary_box(
        "REMOVAL RESULT SUMMARY",
        [
            f"  Successfully Removed : {GREEN_BRIGHT}{success_count:<12}{RESET}",
            f"  Failed Removals      : {RED_BRIGHT}{fail_count:<12}{RESET}",
            f"  Slots Freed Up       : {CYAN_BRIGHT}{success_count:<12}{RESET}",
        ],
        border_color=GREEN_BRIGHT,
    )
    print(center_line(f"{GREEN_BRIGHT}[+] Done! You can now select /link-gen to generate fresh invite links.{RESET}"))
    wait_for_enter()



if __name__ == "__main__":
    run_clean_family()
