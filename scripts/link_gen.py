#!/usr/bin/env python3
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from core import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# OPTION 2: LINK GENERATOR (link.py)
# ---------------------------------------------------------------------------
def generate_link_for_manager(account_idx: int, total_accounts: int, account_data: dict) -> dict:
    session = create_spotify_session(account_data["cookies"])
    raw_text = account_data.get("raw", "")

    result = {
        "index": account_idx,
        "total": total_accounts,
        "status": "UNKNOWN",
        "email": "Unknown",
        "country": "Unknown",
        "plan_name": "Premium Family",
        "invite_link": None,
        "address": "Not found",
        "members_count": 0,
        "capacity": 6,
        "available_slots": 0,
        "upcoming_payment": "None",
        "payment_history": [],
    }

    em = re.search(r"Email:\s*([^\r\n]+)", raw_text)
    if em:
        result["email"] = em.group(1).strip()
    cm = re.search(r"Country:\s*([^\r\n]+)", raw_text)
    if cm:
        result["country"] = cm.group(1).strip()

    try:
        resp = session.get("https://www.spotify.com/family/home-hub/", allow_redirects=True, timeout=12)
        if "login" in resp.url or resp.status_code != 200:
            result["status"] = "EXPIRED"
            return result

        next_data = extract_next_data_from_html(resp.text)
        if next_data:
            pdata = next_data.get("props", {}).get("pageProps", {})
            hub = pdata.get("homeHubData", {})
            if hub:
                token = hub.get("inviteToken")
                if token:
                    result["invite_link"] = f"https://www.spotify.com/family/join/invite/{token}/"
                addr = hub.get("address")
                if addr:
                    result["address"] = str(addr).strip()
                cap = int(hub.get("maxCapacity", 6))
                result["capacity"] = cap
                members = hub.get("members", [])
                result["members_count"] = len(members)
                result["available_slots"] = max(0, cap - len(members))
                result["status"] = "SUCCESS"
    except Exception:
        pass

    if result["status"] == "SUCCESS":
        try:
            r_pay = session.get("https://www.spotify.com/account/payment-history/", allow_redirects=True, timeout=12)
            if "login" not in r_pay.url and r_pay.status_code == 200:
                pay_next = extract_next_data_from_html(r_pay.text)
                if pay_next:
                    pay_props = pay_next.get("props", {}).get("pageProps", {})

                    pinfo = pay_props.get("paymentInfoSectionResult", {})
                    if pinfo and pinfo.get("card"):
                        sections = pinfo.get("card", {}).get("sections", [])
                        for s_item in sections:
                            msg = s_item.get("message", "").strip()
                            pm = s_item.get("paymentMethod", {})
                            pm_lbl = pm.get("label", "").strip()
                            pm_brand = pm.get("iconAltText", "").strip()
                            method_str = f"{pm_brand} {pm_lbl}".strip()
                            if msg:
                                result["upcoming_payment"] = f"{msg} ({method_str})" if method_str else msg
                                break

                    phist = pay_props.get("paymentHistoryResult", {})
                    invoices = phist.get("invoices", []) if phist else []
                    for inv in invoices:
                        d_sold = inv.get("formattedSoldAt") or "N/A"
                        amt = inv.get("formattedAmountSummary") or "N/A"
                        line_items = inv.get("lineItems", [])
                        item_names = []
                        item_status = "Paid"
                        if line_items:
                            for li in line_items:
                                name = li.get("product", {}).get("name") or li.get("product", {}).get("type")
                                if name:
                                    item_names.append(name)
                            st_obj = line_items[0].get("status", {})
                            item_status = st_obj.get("label") or "Paid"
                        item_name = ", ".join(item_names) if item_names else "Spotify Premium"
                        result["payment_history"].append({
                            "date": d_sold,
                            "item": item_name,
                            "amount": amt,
                            "status": item_status,
                        })
        except Exception:
            pass

        if result["upcoming_payment"] == "None":
            for h in result["payment_history"]:
                if "await" in h.get("status", "").lower():
                    result["upcoming_payment"] = f"Awaiting payment: {h.get('amount')} ({h.get('date')})"
                    break

        if result["upcoming_payment"] == "None":
            exp_date = None
            exp_match = re.search(r"EXPIRE\s*:\s*([^\r\n]+)", raw_text, re.IGNORECASE)
            if exp_match and exp_match.group(1).strip().upper() != "N/A":
                exp_date = exp_match.group(1).strip()
            else:
                fm = re.search(r"File:\s*([^\r\n]+)", raw_text)
                if fm:
                    rel_f = fm.group(1).strip()
                    for cand in (os.path.join(COOKIES_DIR, rel_f), os.path.join(SCRIPT_DIR, rel_f), rel_f):
                        if os.path.isfile(cand):
                            try:
                                with open(cand, "r", encoding="utf-8", errors="ignore") as f_orig:
                                    em = re.search(r"EXPIRE\s*:\s*([^\r\n]+)", f_orig.read(), re.IGNORECASE)
                                    if em and em.group(1).strip().upper() != "N/A":
                                        exp_date = em.group(1).strip()
                                        break
                            except Exception:
                                pass
            if exp_date:
                result["upcoming_payment"] = f"Single Payment (Expires {exp_date})"

        return result

    result["status"] = "FAILED"
    return result


def run_link_generator():
    clear_console()
    render_banner()
    print(center_line(f"{WHITE_BOLD}>>> RUNNING /link-gen: FAMILY LINK GENERATOR{RESET}") + "\n")

    input_file = DEFAULT_MANAGER_FILE
    if not os.path.exists(input_file):
        print(center_line(f"{RED_BRIGHT}[!] No manager file found at results/manager.txt!{RESET}"))
        print(center_line(f"{YELLOW_BR}[*] Run /check first to generate results/manager.txt.{RESET}"))
        wait_for_enter()
        return

    accounts = parse_accounts_from_file(input_file)
    total = len(accounts)
    print(center_line(f"{GREEN_BRIGHT}[*] Loaded {total} manager accounts from {os.path.basename(input_file)}.{RESET}") + "\n")

    links_results = []
    success_count = 0
    full_count = 0

    for idx, acc in enumerate(accounts, 1):
        r = generate_link_for_manager(idx, total, acc)
        links_results.append(r)

        if r["status"] == "SUCCESS":
            success_count += 1
            is_full = r["available_slots"] == 0
            if is_full:
                full_count += 1
            card_status = "FULL" if is_full else "MANAGER"
            slot_note = f"{r['members_count']}/{r['capacity']} (FULL)" if is_full else f"{r['available_slots']} Free Slots"

            print_card_box(
                title=f"[{idx}/{total}] {r['email']}",
                lines=[
                    ("Address", r["address"]),
                    ("Capacity", f"{r['members_count']} / {r['capacity']}"),
                    ("Slots", slot_note),
                    ("Invite Link", r["invite_link"]),
                    ("Upcoming", r["upcoming_payment"]),
                ],
                status=card_status,
                payment_history=r.get("payment_history", [])
            )
        else:
            print_card_box(
                title=f"[{idx}/{total}] {r['email']}",
                lines=[("Status", "Session Expired or Inactive Plan")],
                status="EXPIRED"
            )

    with open(LINKS_TXT_FILE, "w", encoding="utf-8") as f:
        for r in links_results:
            if r["status"] == "SUCCESS":
                f.write(f"Email: {r['email']}\n")
                f.write(f"Address: {r['address']}\n")
                f.write(f"Slots: {r['available_slots']} Free / {r['capacity']} Max\n")
                f.write(f"Link: {r['invite_link']}\n")
                f.write(f"Upcoming Payment: {r.get('upcoming_payment', 'None')}\n")
                f.write("Payment History:\n")
                hist = r.get("payment_history", [])
                if hist:
                    for i, h in enumerate(hist):
                        is_last = (i == len(hist) - 1)
                        branch = "└── " if is_last else "├── "
                        f.write(f"  {branch}Date: {h.get('date', 'N/A')} | Item: {h.get('item', 'N/A')} | Amount: {h.get('amount', 'N/A')} | Status: {h.get('status', 'N/A')}\n")
                else:
                    f.write("  └── (No payment history found)\n")
                f.write("=" * 60 + "\n\n")

    with open(LINKS_JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(links_results, f, indent=2, ensure_ascii=False)

    print_summary_box(
        "LINK GENERATION SUMMARY",
        [
            f"  Total Managers Processed : {WHITE_BOLD}{total:<12}{RESET}",
            f"  Active Links Extracted   : {GREEN_BRIGHT}{success_count:<12}{RESET}",
            f"  Plans with 0 Free Slots  : {YELLOW_BR}{full_count:<12}{RESET}",
            f"  Results Exported To      : {CYAN_BRIGHT}results/links.txt & .json{RESET}",
        ],
        border_color=GREEN_BRIGHT,
    )
    wait_for_enter()



if __name__ == "__main__":
    run_link_generator()
