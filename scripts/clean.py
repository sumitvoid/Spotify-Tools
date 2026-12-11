#!/usr/bin/env python3
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from core import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# OPTION 4: CLEAN / UPDATE PROFILE NAME & PICTURE (merged from clean.py)
# ---------------------------------------------------------------------------
def encode_varint(value: int) -> bytes:
    ret = bytearray()
    while value > 0x7F:
        ret.append((value & 0x7F) | 0x80)
        value >>= 7
    ret.append(value & 0x7F)
    return bytes(ret)


def encode_field(field_num: int, wire_type: int, data: bytes) -> bytes:
    key = (field_num << 3) | wire_type
    return encode_varint(key) + data


def encode_string(field_num: int, s: str) -> bytes:
    b = s.encode("utf-8")
    return encode_field(field_num, 2, encode_varint(len(b)) + b)


def encode_message(field_num: int, msg_bytes: bytes) -> bytes:
    return encode_field(field_num, 2, encode_varint(len(msg_bytes)) + msg_bytes)


def generate_spotify_totp(secret_str: str, timestamp_s: int, period: int = 30, digits: int = 6) -> str:
    """Calculates the TOTP token matching Spotify's web player algorithm."""
    r = [ord(c) ^ (idx % 33 + 9) for idx, c in enumerate(secret_str)]
    key_bytes = "".join(str(x) for x in r).encode("utf-8")
    counter = int(timestamp_s // period)
    counter_bytes = struct.pack(">Q", counter)
    mac = hmac.new(key_bytes, counter_bytes, hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    code = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(code % (10 ** digits)).zfill(digits)


def resolve_avatar_path(image_path: str) -> str:
    """Resolves avatar path directly, in assets/, BASE_DIR, SCRIPT_FILE_DIR, or case-insensitively."""
    if not image_path:
        return ""
    candidates = [image_path]
    if not os.path.isabs(image_path):
        bname = os.path.basename(image_path)
        candidates.extend([
            os.path.join("assets", bname),
            os.path.join(SCRIPT_DIR, image_path),
            os.path.join(SCRIPT_DIR, "assets", bname),
            os.path.join(BASE_DIR, image_path),
            os.path.join(BASE_DIR, "assets", bname),
            os.path.join(SCRIPT_FILE_DIR, image_path),
        ])

    for cand in candidates:
        if os.path.isfile(cand):
            return cand
        parent = os.path.dirname(cand) or "."
        target_name = os.path.basename(cand).lower()
        if os.path.isdir(parent):
            try:
                for entry in os.listdir(parent):
                    if entry.lower() == target_name:
                        full = os.path.join(parent, entry)
                        if os.path.isfile(full):
                            return full
            except Exception:
                pass
    return image_path


def save_clean_active_account(
    base_dir: str,
    file_path: str,
    username: str,
    display_name: str,
    raw_content: str,
    account_info: dict = None,
    account_idx: int = 1,
):
    """Appends active cookie to results/active/actives.txt and saves individual copy."""
    active_dir = os.path.join(base_dir, "active")
    dead_dir = os.path.join(base_dir, "dead")
    os.makedirs(active_dir, exist_ok=True)
    os.makedirs(dead_dir, exist_ok=True)
    actives_file = os.path.join(active_dir, "actives.txt")
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    info = account_info or {}

    entry = (
        f"# ==============================================================================\n"
        f"# Account: {display_name} (@{username})\n"
        f"# Email: {info.get('email', 'Unknown')} | Country: {info.get('country', 'Unknown')}\n"
        f"# Plan: {info.get('plan_name', 'Unknown')} | Role: {info.get('role', 'Unknown')}\n"
        f"# Source File: {file_path}\n"
        f"# Status: ACTIVE & UPDATED\n"
        f"# Checked At: {timestamp}\n"
        f"# ==============================================================================\n"
        f"{raw_content.strip()}\n\n"
    )
    with file_lock:
        with open(actives_file, "a", encoding="utf-8", errors="replace") as f:
            f.write(entry)

        base_name = os.path.basename(file_path)
        safe_user = re.sub(r"[^a-zA-Z0-9_\-]", "", username or "account")
        suffix = f"_{account_idx}" if account_idx > 1 else ""
        clean_target = os.path.join(active_dir, f"{safe_user}{suffix}_{base_name}")
        try:
            with open(clean_target, "w", encoding="utf-8", errors="replace") as f:
                f.write(raw_content)
        except Exception:
            pass


def save_clean_dead_account(base_dir: str, file_path: str, reason: str, raw_content: str, account_idx: int = 1):
    """Appends dead cookie to results/dead/dead.txt and saves individual copy."""
    dead_dir = os.path.join(base_dir, "dead")
    os.makedirs(dead_dir, exist_ok=True)
    dead_file = os.path.join(dead_dir, "dead.txt")
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    entry = (
        f"# ==============================================================================\n"
        f"# Source File: {file_path}\n"
        f"# Status: DEAD / INVALID\n"
        f"# Reason: {reason}\n"
        f"# Checked At: {timestamp}\n"
        f"# ==============================================================================\n"
        f"{(raw_content.strip() if raw_content else '# (No readable content)')}\n\n"
    )
    with file_lock:
        with open(dead_file, "a", encoding="utf-8", errors="replace") as f:
            f.write(entry)

        base_name = os.path.basename(file_path)
        suffix = f"_{account_idx}" if account_idx > 1 else ""
        dead_target = os.path.join(dead_dir, f"dead{suffix}_{base_name}")
        try:
            with open(dead_target, "w", encoding="utf-8", errors="replace") as f:
                f.write(raw_content)
        except Exception:
            pass


class SpotifyProfileUpdater:
    """Authenticates a Spotify cookie session and updates ONLY display name & profile picture."""

    def __init__(self, cookies: dict, raw_text: str = ""):
        self.cookies = dict(cookies)
        self.raw_text = raw_text
        self.session = create_spotify_session(self.cookies)
        self.token = None
        self.token_expiry = 0
        self.canonical_username = None
        self.display_name = None
        self.account_info = {
            "email": "Unknown",
            "country": "Unknown",
            "plan_name": "Unknown",
            "role": "Unknown",
            "status": "ACTIVE",
            "members_count": 0,
            "capacity": 0,
            "available_slots": 0,
        }

    def get_headers(self, is_graphql: bool = False) -> dict:
        h = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Referer": "https://open.spotify.com/",
            "Origin": "https://open.spotify.com",
            "Accept": "application/json",
        }
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        if is_graphql:
            h["Content-Type"] = "application/json"
        return h

    def _send_graphql_query(self, operation_name: str, sha256_hash: str, variables: dict) -> dict:
        payload = {
            "variables": variables,
            "operationName": operation_name,
            "extensions": {"persistedQuery": {"version": 1, "sha256Hash": sha256_hash}},
        }
        for attempt in range(4):
            res = self.session.post(
                "https://api-partner.spotify.com/pathfinder/v1/query",
                json=payload,
                headers=self.get_headers(is_graphql=True),
                timeout=REQUEST_TIMEOUT,
            )
            if res.status_code == 429:
                time.sleep(min(int(res.headers.get("Retry-After", 5)), 20))
                continue
            if res.status_code >= 500 and attempt < 3:
                time.sleep(1 + attempt)
                continue
            if res.status_code == 200:
                body = res.json()
                if body.get("errors") and not body.get("data"):
                    msgs = "; ".join(e.get("message", str(e)) for e in body["errors"])
                    raise RuntimeError(f"GraphQL error ({operation_name}): {msgs}")
                return body
            raise RuntimeError(f"GraphQL error ({operation_name}) HTTP {res.status_code}: {res.text[:200]}")
        raise RuntimeError(f"Failed to execute {operation_name} after retries.")

    def check_account_details(self) -> dict:
        info = dict(self.account_info)
        if self.raw_text:
            em = re.search(r"Email:\s*([^\r\n]+)", self.raw_text)
            if em:
                info["email"] = em.group(1).strip()
            cm = re.search(r"Country:\s*([^\r\n]+)", self.raw_text)
            if cm:
                info["country"] = cm.group(1).strip()

        try:
            resp_prof = self.session.get(
                "https://www.spotify.com/api/account-settings/v1/profile",
                timeout=REQUEST_TIMEOUT,
            )
            if resp_prof.status_code == 200:
                pdata = resp_prof.json().get("profile", {})
                if pdata.get("email"):
                    info["email"] = pdata["email"]
                if pdata.get("country"):
                    info["country"] = str(pdata["country"]).upper()
                if not self.canonical_username and pdata.get("username"):
                    self.canonical_username = pdata["username"]
        except Exception:
            pass

        try:
            resp = self.session.get(
                "https://www.spotify.com/account/overview/",
                allow_redirects=True,
                timeout=REQUEST_TIMEOUT,
            )
            if "login" not in resp.url and resp.status_code == 200:
                next_data = extract_next_data_from_html(resp.text)
                page_props = next_data.get("props", {}).get("pageProps", {})
                widgets = page_props.get("dynamicWidgets", {})
                cards = widgets.get("PlanCard", [])
                shortcuts = widgets.get("Shortcut", [])
                plan_card = cards[0].get("props", {}) if cards else None

                if plan_card:
                    plan_name = plan_card.get("planName", "Premium")
                    desc = plan_card.get("description", "")
                    sub_desc = plan_card.get("subDescription", "")
                    facepile = plan_card.get("facePile", {})
                    members = facepile.get("members", [])
                    cap = int(facepile.get("maxCapacity", 6) or 6)

                    info["plan_name"] = plan_name
                    info["members_count"] = len(members)
                    info["capacity"] = cap
                    info["available_slots"] = max(0, cap - len(members))

                    plan_lower = plan_name.lower()
                    if any(k in plan_lower for k in STUDENT_KEYWORDS):
                        info["status"] = "STUDENT"
                        info["role"] = "Premium Student"
                    elif any(k in plan_lower for k in FAMILY_KEYWORDS):
                        desc_lower = desc.lower()
                        has_member_kw = any(
                            k in desc_lower for k in ["member", "üye", "miembro", "membre", "mitglied"]
                        )
                        is_mgr = (
                            not has_member_kw
                            and (
                                "manager" in desc_lower
                                or "yöneticisisin" in desc_lower
                                or "gestor" in desc_lower
                                or bool(sub_desc)
                                or any(
                                    "card" in s.get("id", "").lower() or "payment" in s.get("id", "").lower()
                                    for s in shortcuts
                                )
                                or any(
                                    k in desc_lower
                                    for k in ["next bill", "bill is", "rechnung", "fatura", "cobro", "prochain"]
                                )
                            )
                        )
                        if is_mgr:
                            info["status"] = "MANAGER"
                            info["role"] = "Family Plan Manager (Admin)"
                        else:
                            info["status"] = "INVITED"
                            info["role"] = "Invited Family Member"
                    elif "free" in plan_lower:
                        info["status"] = "FREE"
                        info["role"] = plan_name
                    else:
                        info["status"] = "INDIVIDUAL"
                        info["role"] = plan_name
                else:
                    info["plan_name"] = "Spotify Free"
                    info["status"] = "FREE"
                    info["role"] = "Free Account"
        except Exception:
            pass

        self.account_info = info
        return info

    def authenticate(self):
        if "sp_dc" not in self.cookies or not self.cookies.get("sp_dc"):
            raise RuntimeError("Missing 'sp_dc' cookie.")

        try:
            st_res = self.session.get(
                "https://open.spotify.com/api/server-time",
                headers=self.get_headers(),
                timeout=REQUEST_TIMEOUT,
            )
            server_time_s = int(st_res.json().get("serverTime", time.time()))
        except Exception:
            server_time_s = int(time.time())

        totp_local = generate_spotify_totp(SPOTIFY_TOTP_SECRET, int(time.time()))
        totp_server = generate_spotify_totp(SPOTIFY_TOTP_SECRET, server_time_s)

        res = self.session.get(
            "https://open.spotify.com/api/token",
            params={
                "reason": "init",
                "productType": "web-player",
                "totp": totp_local,
                "totpServer": totp_server,
                "totpVer": SPOTIFY_TOTP_VER,
            },
            headers=self.get_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        if res.status_code != 200:
            raise RuntimeError(f"Failed to get token (HTTP {res.status_code})")

        data = res.json()
        if data.get("isAnonymous"):
            raise RuntimeError("Session expired (anonymous token returned).")

        self.token = data.get("accessToken")
        self.token_expiry = data.get("accessTokenExpirationTimestampMs", 0) / 1000
        if not self.token:
            raise RuntimeError("Missing accessToken in Spotify response.")

        attr_data = self._send_graphql_query("profileAttributes", HASH_PROFILE_ATTRIBUTES, {})
        me_profile = attr_data.get("data", {}).get("me", {}).get("profile", {})
        self.canonical_username = me_profile.get("username")
        self.display_name = me_profile.get("name", "Unknown")

        self.check_account_details()

    def _send_name_update(self, name_to_set: str):
        path_field = encode_string(1, "name")
        mask_msg = encode_message(1, path_field)
        val_field = encode_string(1, name_to_set)
        name_msg = encode_message(2, val_field)
        profile_msg = encode_message(2, name_msg)
        proto_body = mask_msg + profile_msg

        headers = self.get_headers()
        headers["Content-Type"] = "application/x-protobuf"
        headers["Accept"] = "application/x-protobuf"

        return self.session.post(
            f"https://spclient.wg.spotify.com/identity/v3/user/username/{self.canonical_username}",
            data=proto_body,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        )

    def update_display_name(self, new_name: str = DEFAULT_DISPLAY_NAME, dry_run: bool = False) -> str:
        if dry_run:
            return f"[DRY RUN] Would set to '{new_name}'"
        if not self.canonical_username:
            return "FAILED (missing username)"
        try:
            res = self._send_name_update(new_name)
            if res.status_code == 200:
                self.display_name = new_name
                return f"Updated -> '{new_name}' [✓]"
            if new_name != FALLBACK_DISPLAY_NAME:
                res_fb = self._send_name_update(FALLBACK_DISPLAY_NAME)
                if res_fb.status_code == 200:
                    self.display_name = FALLBACK_DISPLAY_NAME
                    return f"Updated -> '{FALLBACK_DISPLAY_NAME}' (fallback) [✓]"
                return f"FAILED (HTTP {res_fb.status_code})"
            return f"FAILED (HTTP {res.status_code})"
        except Exception as e:
            return f"ERROR ({e})"

    def update_profile_picture(self, image_path: str = DEFAULT_AVATAR, dry_run: bool = False) -> str:
        resolved = resolve_avatar_path(image_path)
        if not os.path.isfile(resolved):
            return f"Skipped ('{image_path}' not found)"
        if dry_run:
            return f"[DRY RUN] Would upload '{os.path.basename(resolved)}'"
        if not self.canonical_username:
            return "FAILED (missing username)"
        try:
            with open(resolved, "rb") as f:
                img_data = f.read()

            ext = os.path.splitext(resolved)[1].lower()
            content_type = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")

            upload_res = self.session.post(
                "https://image-upload.spotify.com/v4/user-profile",
                data=img_data,
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": content_type,
                    "Origin": "https://open.spotify.com",
                    "Referer": "https://open.spotify.com/",
                },
                timeout=REQUEST_TIMEOUT,
            )
            if upload_res.status_code not in (200, 201):
                return f"Upload failed (HTTP {upload_res.status_code})"

            upload_token = upload_res.json().get("uploadToken")
            if not upload_token:
                return "Upload failed (no uploadToken)"

            set_res = self.session.post(
                f"https://spclient.wg.spotify.com/identity/v3/profile-image/{self.canonical_username}/{upload_token}",
                headers=self.get_headers(),
                timeout=REQUEST_TIMEOUT,
            )
            if set_res.status_code == 200:
                return f"Updated -> '{os.path.basename(resolved)}' [✓]"
            return f"Binding failed (HTTP {set_res.status_code})"
        except Exception as e:
            return f"ERROR ({e})"


def clean_single_account(
    idx: int,
    total: int,
    entry: dict,
    target_name: str = DEFAULT_DISPLAY_NAME,
    avatar_path: str = DEFAULT_AVATAR,
    dry_run: bool = False,
    results_dir: str = RESULTS_DIR,
) -> dict:
    file_path = entry["file_path"]
    raw_content = entry.get("raw", "")

    if entry.get("parse_error") or not entry.get("cookies"):
        err_msg = entry.get("parse_error", "No valid cookies found")
        if not dry_run:
            save_clean_dead_account(results_dir, file_path, err_msg, raw_content, account_idx=entry["account_idx"])
        return {
            "index": idx,
            "total": total,
            "alive": False,
            "status": "EXPIRED",
            "title": os.path.basename(file_path),
            "error": err_msg,
        }

    updater = SpotifyProfileUpdater(cookies=entry["cookies"], raw_text=raw_content)
    try:
        updater.authenticate()
    except Exception as e:
        err_msg = str(e)
        if not dry_run:
            save_clean_dead_account(results_dir, file_path, err_msg, raw_content, account_idx=entry["account_idx"])
        return {
            "index": idx,
            "total": total,
            "alive": False,
            "status": "EXPIRED",
            "title": os.path.basename(file_path),
            "error": err_msg,
        }

    name_res = updater.update_display_name(target_name, dry_run=dry_run)
    avatar_res = updater.update_profile_picture(avatar_path, dry_run=dry_run)

    info = updater.account_info
    if not dry_run:
        save_clean_active_account(
            base_dir=results_dir,
            file_path=file_path,
            username=updater.canonical_username or "unknown",
            display_name=updater.display_name or "Unknown",
            raw_content=raw_content,
            account_info=info,
            account_idx=entry["account_idx"],
        )

    return {
        "index": idx,
        "total": total,
        "alive": True,
        "status": info.get("status", "ACTIVE"),
        "title": info.get("email") if info.get("email") != "Unknown" else (updater.canonical_username or os.path.basename(file_path)),
        "username": updater.canonical_username or "unknown",
        "email": info.get("email", "Unknown"),
        "country": info.get("country", "Unknown"),
        "plan_name": info.get("plan_name", "Unknown"),
        "role": info.get("role", "Unknown"),
        "name_result": name_res,
        "avatar_result": avatar_res,
        "source_file": os.path.relpath(file_path, SCRIPT_DIR),
    }


def _collect_clean_entries(target_path: str = None, results_dir: str = RESULTS_DIR) -> tuple[list, list]:
    """
    Collects accounts for /clean. By default scans ONLY results_dir (never workspace root),
    deduplicating repeated sp_dc cookies across results/*.txt.
    """
    if target_path is None or os.path.abspath(target_path) in (os.path.abspath(SCRIPT_DIR), os.path.abspath(results_dir)):
        cookie_files = find_results_cookie_files(results_dir)
    else:
        cookie_files = find_cookie_files(target_path, results_dir_name=results_dir)

    entries = []
    seen_sp_dc = set()
    for cf in cookie_files:
        try:
            parsed = parse_accounts_from_file(cf)
            if not parsed:
                raise ValueError("No valid cookies found")
            for acc_idx, acc in enumerate(parsed, 1):
                sp_dc = (acc.get("cookies") or {}).get("sp_dc", "")
                if sp_dc and sp_dc in seen_sp_dc:
                    continue
                if sp_dc:
                    seen_sp_dc.add(sp_dc)
                entries.append({
                    "file_path": cf,
                    "account_idx": acc_idx,
                    "total_in_file": len(parsed),
                    "cookies": acc["cookies"],
                    "raw": acc["raw"],
                })
        except Exception as e:
            raw = ""
            try:
                with open(cf, "r", encoding="utf-8-sig", errors="ignore") as f:
                    raw = f.read()
            except Exception:
                pass
            entries.append({
                "file_path": cf,
                "account_idx": 1,
                "total_in_file": 1,
                "cookies": None,
                "raw": raw,
                "parse_error": str(e),
            })
    return cookie_files, entries


def run_clean_profile(
    target_path: str = RESULTS_DIR,
    target_name: str = DEFAULT_DISPLAY_NAME,
    avatar_path: str = DEFAULT_AVATAR,
    dry_run: bool = False,
    auto_confirm: bool = False,
    interactive: bool = True,
    results_dir: str = RESULTS_DIR,
):
    if interactive:
        clear_console()
    render_banner()
    print(center_line(f"{WHITE_BOLD}>>> RUNNING /clean: UPDATE PROFILE NAME & PICTURE{RESET}") + "\n")

    os.makedirs(os.path.join(results_dir, "active"), exist_ok=True)
    os.makedirs(os.path.join(results_dir, "dead"), exist_ok=True)

    cookie_files, entries = _collect_clean_entries(target_path, results_dir=results_dir)
    total = len(entries)

    if total == 0:
        print(center_line(f"{RED_BRIGHT}[!] No checked cookie files found in {os.path.basename(results_dir)}/! Run /check first.{RESET}"))
        if interactive:
            wait_for_enter()
        return

    resolved_avatar = resolve_avatar_path(avatar_path)
    avatar_note = os.path.basename(resolved_avatar) if os.path.isfile(resolved_avatar) else f"{avatar_path} (not found - will skip)"

    print(center_line(f"{GREEN_BRIGHT}[*] Found {total} account(s) across {len(cookie_files)} cookie file(s).{RESET}"))
    print(center_line(f"{CYAN_BRIGHT}[*] Target Name: '{target_name}' | Avatar: {avatar_note}{RESET}"))
    print(center_line(f"{GRAY}[*] Updates ONLY display name & profile picture (playlists/library untouched).{RESET}") + "\n")

    if not auto_confirm and not dry_run:
        choice = input(
            center_line(f"{WHITE_BOLD}Update name & picture for all {total} account(s)? (y/n): {RESET}")
        ).strip().lower()
        if choice not in ("y", "yes"):
            print("\n" + center_line(f"{GRAY}[*] Operation cancelled. No accounts were modified.{RESET}"))
            if interactive:
                wait_for_enter()
            return
        print()

    print(center_line(f"{GRAY}[*] Processing with {NUM_THREADS} threads...{RESET}") + "\n")

    active_count = 0
    dead_count = 0

    with ThreadPoolExecutor(max_workers=NUM_THREADS) as executor:
        futures = [
            executor.submit(
                clean_single_account,
                i,
                total,
                entry,
                target_name,
                avatar_path,
                dry_run,
                results_dir,
            )
            for i, entry in enumerate(entries, 1)
        ]
        for fut in as_completed(futures):
            res = fut.result()
            if res["alive"]:
                active_count += 1
                with print_lock:
                    print_card_box(
                        title=f"[{res['index']}/{total}] {res['title']}",
                        lines=[
                            ("Source", res["source_file"]),
                            ("Username", f"@{res['username']}"),
                            ("Plan", f"{res['plan_name']} ({res['country']})"),
                            ("Role", res["role"]),
                            ("Display Name", res["name_result"]),
                            ("Avatar", res["avatar_result"]),
                        ],
                        status=res["status"],
                    )
            else:
                dead_count += 1
                with print_lock:
                    print_card_box(
                        title=f"[{res['index']}/{total}] {res['title']}",
                        lines=[
                            ("Status", "DEAD / EXPIRED"),
                            ("Reason", res["error"]),
                        ],
                        status="EXPIRED",
                    )

    mode_tag = " [DRY RUN]" if dry_run else ""
    print_summary_box(
        f"PROFILE UPDATE SUMMARY{mode_tag}",
        [
            f"  Total Accounts Checked : {WHITE_BOLD}{total:<12}{RESET}",
            f"  Active & Updated       : {GREEN_BRIGHT}{active_count:<12}{RESET} (results/active/actives.txt)",
            f"  Dead / Expired         : {RED_BRIGHT}{dead_count:<12}{RESET} (results/dead/dead.txt)",
        ],
        border_color=GREEN_BRIGHT,
    )
    if interactive:
        wait_for_enter()



if __name__ == "__main__":
    run_clean_profile()
