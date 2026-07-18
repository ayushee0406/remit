---
name: remit
description: Run the monthly Remitly transfer for Ayushee. Trigger when the user says /remit, "send money", "do the remittance", "run remit", or anything about sending money to India this month.
---

# Remitly Monthly Transfer

## What to do

1. Read `~/remit/last_run.json` if it exists and show the previous run's details (recipient, amount, rate, INR received, timestamp).

2. If the user provided an amount (e.g. `/remit 5` or `/remit 650`), update `~/remit/config.json` by changing `amount_usd` to that number. Confirm the update before launching.

3. Launch the script in a new interactive PowerShell window using the PowerShell tool:
   ```
   Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$env:USERPROFILE\remit'; py remit.py --force"
   ```

3. Tell the user exactly:
   "Launched in a new terminal. A Chrome window will open automatically.
   - If prompted to log in: log into Remitly in Chrome, then press Enter in the terminal
   - When you see 'Review screen is open': verify the transfer details in Chrome, then press Enter in the terminal to finish
   Say 'done' here when complete and I'll pull the results."

4. When the user says they're done (or "done"), read `~/remit/last_run.json` and report:
   - Recipient name
   - USD amount sent
   - INR received
   - Exchange rate used
   - Payout method
   - Timestamp
   - If a previous run exists, compare the exchange rate and flag any change greater than 2%
   - If status is ABORTED, explain which guardrail fired and what the user should do to fix it
