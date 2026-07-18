# remit

Automates monthly Remitly transfers via a Claude Code slash command.
Navigates to the review screen and pauses — you confirm and send.

## Prerequisites

- [Claude Code](https://claude.ai/code)
- Python 3.8+
- Google Chrome installed

## Setup

### 1. Clone the repo

```
git clone https://github.com/YOUR_USERNAME/remit.git ~/remit
cd ~/remit
```

### 2. Install dependencies

```
pip install playwright
playwright install chromium
```

### 3. Configure your recipient

On first run the script will ask you three questions:

```
=== First-time setup ===
Recipient name (as shown in Remitly Quick send, e.g. 'John Doe'): 
Recipient UPI ID (e.g. 9999999999@okaxis): 
Default send amount in USD [650]: 
```

This creates `config.json` automatically. You can edit it later to change the amount, hard cap, or rate drift threshold.

### 4. Add the Claude Code skill

Copy `SKILL.md` into your Claude Code skills directory:

**Mac/Linux:**
```
mkdir -p ~/.claude/skills/remit
cp SKILL.md ~/.claude/skills/remit/SKILL.md
```

**Windows:**
```
mkdir "$env:USERPROFILE\.claude\skills\remit"
copy SKILL.md "$env:USERPROFILE\.claude\skills\remit\SKILL.md"
```

Restart Claude Code.

## Usage

Open Claude Code and type:

```
/remit 650
```

Replace `650` with any amount. Omit the amount to use the default in `config.json`.

### What happens

1. Chrome opens and navigates to Remitly
2. If not logged in: log in, then press Enter in the terminal
3. Script clicks your recipient, fills the amount, and steps through payment method screens
4. **Pauses at the review screen** — you verify everything in Chrome
5. Press Enter in the terminal to finish (script never clicks Send)

## Guardrails

| # | What it checks | Action |
|---|---|---|
| 1 | Amount ≤ hard cap | Aborts before opening browser |
| 2 | Not already run this month | Aborts (override with `--force`) |
| 3 | Recipient name on review screen | Warning + screenshot |
| 4 | Rate hasn't moved >2% since last run | Aborts for manual review |

## Monthly reminder

Add a recurring calendar event on the 3rd of each month reminding you to run `/remit`.
