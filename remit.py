#!/usr/bin/env python3
import json, sys, pathlib, datetime, re, subprocess
from playwright.sync_api import sync_playwright

HOME = pathlib.Path.home() / "remit"

# First-run setup: copy template and prompt for required values
cfg_path = HOME / "config.json"
if not cfg_path.exists():
    import shutil
    shutil.copy(HOME / "config.template.json", cfg_path)

CFG = json.loads(cfg_path.read_text())
if "YOUR" in CFG.get("recipient_label", "") or "YOUR" in CFG.get("expected_upi", ""):
    print("=== First-time setup ===")
    CFG["recipient_label"] = input("Recipient name (as shown in Remitly Quick send, e.g. 'John Doe'): ").strip()
    CFG["expected_upi"]    = input("Recipient UPI ID (e.g. 9999999999@okaxis): ").strip()
    amount_str = input(f"Default send amount in USD [{CFG['amount_usd']}]: ").strip()
    if amount_str:
        CFG["amount_usd"] = float(amount_str)
    cfg_path.write_text(json.dumps(CFG, indent=2))
    print(f"Saved to {cfg_path}\n")

STATE_F = HOME / "last_run.json"
STATE = json.loads(STATE_F.read_text()) if STATE_F.exists() else {}
PERIOD = datetime.date.today().strftime("%Y-%m")
FORCE = "--force" in sys.argv

def abort(msg, close=None):
    print(json.dumps({"status": "ABORTED", "reason": msg}))
    if close:
        close()
    sys.exit(1)

# --- guardrail 1: hard cap (pre-flight, no browser needed)
if CFG["amount_usd"] > CFG["hard_cap_usd"]:
    abort(f"amount {CFG['amount_usd']} exceeds cap {CFG['hard_cap_usd']}")

# --- guardrail 2: already staged this period
if STATE.get("period") == PERIOD and not FORCE:
    abort(f"already staged for {PERIOD} on {STATE.get('ts')} — rerun with --force")

with sync_playwright() as p:

    # Try to attach to existing Chrome via CDP (requires --remote-debugging-port=9222)
    _owns_ctx = True
    try:
        browser = p.chromium.connect_over_cdp("http://localhost:9222")
        ctx = browser.contexts[0]
        pg = ctx.new_page()
        _owns_ctx = False
        print("Using existing Chrome.")
    except Exception:
        # Check if we have a saved session in our chrome-profile
        _has_session = (
            (HOME / "chrome-profile" / "Default" / "Cookies").exists() or
            (HOME / "chrome-profile" / "Default" / "Network" / "Cookies").exists()
        )
        if _has_session:
            print("Existing Chrome not available — opening Chrome with saved Remitly session.")
        else:
            print("Existing Chrome not available — opening Chrome. You will need to log in.")
        # Kill any stray Chrome that's holding our chrome-profile lock
        subprocess.run(
            ["powershell", "-Command",
             "Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" | "
             "Where-Object { $_.CommandLine -like '*chrome-profile*' } | "
             "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"],
            capture_output=True)
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(HOME / "chrome-profile"),
            channel="chrome", headless=False, viewport={"width": 1400, "height": 950})
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()

    def goto_send(page):
        try:
            page.goto("https://www.remitly.com/us/en/india/send", wait_until="domcontentloaded")
        except Exception:
            pass
        page.wait_for_timeout(4000)

    def on_login_page(page):
        return "login.remitly.com" in page.url or "login" in page.url or page.locator("input[type=password]").count() > 0

    pg.bring_to_front()
    goto_send(pg)

    while on_login_page(pg):
        print("Please log into Remitly in the Chrome window, then press Enter here.")
        input()
        goto_send(pg)

    if "--debug" in sys.argv:
        buttons = pg.locator("button").all()
        print("=== BUTTONS ON PAGE ===")
        for b in buttons:
            txt = b.inner_text().strip().encode("ascii", "replace").decode()
            print(repr(txt), b.get_attribute("type"), b.get_attribute("class"))
        pg.screenshot(path=str(HOME / "debug.png"))
        print("Screenshot saved to ~/remit/debug.png")
        if _owns_ctx:
            ctx.close()
        else:
            pg.close()
        sys.exit(0)

    close_btn = pg.locator("button:has-text('Close Modal')")
    if close_btn.count():
        try:
            close_btn.first.click(timeout=3000)
        except Exception:
            pass

    # Dismiss "resume unfinished transfer" on landing page — always start fresh
    if pg.locator("button:has-text('Start over')").count():
        pg.locator("button:has-text('Start over')").first.click()
        pg.wait_for_timeout(2000)

    # Click recipient specifically in the Quick send section (not in recent transfers)
    pg.locator("*").filter(has_text="Quick send").filter(
        has_text=re.compile(CFG["recipient_label"], re.IGNORECASE)
    ).last.get_by_text(CFG["recipient_label"], exact=False).first.click()
    pg.wait_for_timeout(2000)

    # Handle "Continue sending / Cancel" popup on the amount entry screen
    continue_btn = pg.locator("button:has-text('Continue sending')")
    if continue_btn.count():
        try:
            continue_btn.first.click(timeout=3000)
            pg.wait_for_timeout(1000)
        except Exception:
            pass

    amt = pg.locator("input[inputmode=decimal], input[name=sendAmount]").first
    amt.fill("")
    amt.type(str(CFG["amount_usd"]), delay=60)
    pg.get_by_role("button", name=re.compile(r"continue|next|send|review", re.IGNORECASE)).first.click()
    pg.wait_for_load_state("domcontentloaded")
    pg.wait_for_timeout(1500)

    # Click through payment method pages and any "Continue sending" prompts
    for _ in range(4):
        if pg.locator("text=Select payment method").count() or pg.locator("text=Confirm payment method").count():
            pg.get_by_role("button", name=re.compile(r"continue", re.IGNORECASE)).first.click()
            pg.wait_for_load_state("domcontentloaded")
            pg.wait_for_timeout(1500)
        elif pg.locator("button:has-text('Continue sending')").count():
            try:
                pg.locator("button:has-text('Continue sending')").first.click(timeout=3000)
                pg.wait_for_load_state("domcontentloaded")
                pg.wait_for_timeout(1500)
            except Exception:
                break
        else:
            break

    body = pg.locator("body").inner_text()

    # --- guardrail 3: recipient name fingerprint
    if CFG["recipient_label"].lower() not in body.lower():
        pg.screenshot(path=str(HOME / "review_screen.png"))
        print(f"WARNING: '{CFG['recipient_label']}' not found in page text — verify recipient in browser before confirming.")

    m = re.search(r"1\s*USD\s*=\s*([\d.]+)", body)
    rate = float(m.group(1)) if m else None
    inr  = re.search(r"receives\s*([\d,]+\.?\d*)\s*INR", body)

    # --- guardrail 4: rate drift
    prev = STATE.get("rate")
    if rate and prev:
        drift = abs(rate - prev) / prev * 100
        if drift > CFG["rate_drift_pct"]:
            abort(f"rate moved {drift:.1f}% ({prev} -> {rate}) — review manually")

    out = {"status": "STAGED", "period": PERIOD,
           "ts": datetime.datetime.now().isoformat(timespec="seconds"),
           "recipient": CFG["recipient_label"], "upi": CFG["expected_upi"],
           "amount_usd": CFG["amount_usd"], "rate": rate,
           "inr_received": inr.group(1) if inr else None,
           "payout": "UPI"}
    STATE_F.write_text(json.dumps(out, indent=2))
    print(json.dumps(out))
    input("Review screen is open. Press Enter here once you've confirmed payment...")
    if _owns_ctx:
        ctx.close()
    else:
        pg.close()
