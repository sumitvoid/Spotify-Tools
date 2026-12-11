#!/usr/bin/env python3
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from core import *  # noqa: F401,F403

from check import run_check_cookies
from link_gen import run_link_generator
from remove import run_clean_family
from clean import run_clean_profile
from dead import run_cookie_killer


# ---------------------------------------------------------------------------
# MAIN INTERACTIVE MENU & OPTIONAL CLI ENTRYPOINT
# ---------------------------------------------------------------------------
def main():
    if len(sys.argv) > 1:
        parser = argparse.ArgumentParser(description="Spotify Multi-Tool Suite")
        parser.add_argument("--clean", action="store_true", help="Run /clean (update display name & profile picture from results/)")
        parser.add_argument("--dead", "--kill", action="store_true", help="Run /dead (kill & revoke cookie sessions outside results/)")
        parser.add_argument("--path", "-p", default=None, help="Cookie file or folder path for --clean or --dead")
        parser.add_argument("--name", default=DEFAULT_DISPLAY_NAME, help=f"Display name (default: '{DEFAULT_DISPLAY_NAME}')")
        parser.add_argument("--avatar", default=DEFAULT_AVATAR, help=f"Avatar image path (default: '{DEFAULT_AVATAR}')")
        parser.add_argument("--dry-run", action="store_true", help="Test without modifying accounts")
        parser.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompt")
        parser.add_argument("--results-dir", default=RESULTS_DIR, help="Directory to store results")
        args = parser.parse_args()
        if args.clean:
            run_clean_profile(
                target_path=args.path or args.results_dir,
                target_name=args.name,
                avatar_path=args.avatar,
                dry_run=args.dry_run,
                auto_confirm=args.yes,
                interactive=False,
                results_dir=args.results_dir,
            )
            return
        if args.dead:
            run_cookie_killer(
                target_path=args.path or SCRIPT_DIR,
                interactive=False,
                auto_confirm=args.yes,
            )
            return
        parser.print_help()
        return

    center_console_window()
    options = [
        ("check", "/check    - Check cookies & account details"),
        ("link-gen", "/link-gen - Generate family invite links"),
        ("remove", "/remove   - Clean inactive family members"),
        ("clean", "/clean    - Update profile name & picture"),
        ("dead", "/dead     - Kill & revoke cookie sessions"),
        ("exit", "/exit     - Exit program"),
    ]
    selected_index = 0
    max_label_w = max(len(opt[1]) for opt in options)

    while True:
        clear_console()
        render_banner()

        term_w = get_terminal_width()
        menu_block_w = max_label_w + 6
        margin = " " * max(0, (term_w - menu_block_w) // 2)

        prompt_str = f"{WHITE_BOLD}Use ↑ / ↓ Arrow Keys & Enter to Select:{RESET}"
        print(center_line(prompt_str) + "\n")

        for idx, (cmd_id, label) in enumerate(options):
            if idx == selected_index:
                print(f"{margin}{BG_ACTIVE}  ►  {label:<{max_label_w}} {RESET}")
            else:
                print(f"{margin}     {label:<{max_label_w}}")
        print()

        key = read_nav_key()

        if key == "UP":
            selected_index = (selected_index - 1) % len(options)
        elif key == "DOWN":
            selected_index = (selected_index + 1) % len(options)
        elif key in ("ENTER", "1", "2", "3", "4", "5", "6", "c", "l", "r", "p", "d", "k", "q"):
            if key == "ENTER":
                cmd = options[selected_index][0]
            elif key in ("1", "c"):
                cmd = "check"
            elif key in ("2", "l"):
                cmd = "link-gen"
            elif key in ("3", "r"):
                cmd = "remove"
            elif key in ("4", "p"):
                cmd = "clean"
            elif key in ("5", "d", "k"):
                cmd = "dead"
            elif key in ("6", "q"):
                cmd = "exit"
            else:
                cmd = "exit"

            if cmd == "check":
                run_check_cookies()
            elif cmd == "link-gen":
                run_link_generator()
            elif cmd == "remove":
                run_clean_family()
            elif cmd == "clean":
                run_clean_profile()
            elif cmd == "dead":
                run_cookie_killer()
            elif cmd == "exit":
                clear_console()
                print()
                print(center_line(f"{GREEN_BRIGHT}[*] Goodbye! Thanks for using Spotify Multi-Tool Suite.{RESET}"))
                print()
                sys.exit(0)
        elif key == "QUIT":
            clear_console()
            sys.exit(0)


if __name__ == "__main__":
    main()
