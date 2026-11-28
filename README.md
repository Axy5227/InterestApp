# Bank Savings Calculator

A local web app that runs on Python 3.9 or newer and uses only the Python standard library.

## Run the app

Run this command from the project directory.

```powershell
python app.py
```

Open the address printed in the terminal. The local server uses port 8000 by default and selects a free port if 8000 is already in use. Press `Ctrl+C` in the terminal to stop it.

## Host the app

On Streamlit Community Cloud, include `requirements.txt`, `translations.json`, and the Python, HTML, CSS, and JavaScript files in the repository. Select `app.py` as the entrypoint. To test the Streamlit version locally after installing the requirements, run `python -m streamlit run app.py`.

On a hosting service that runs `python app.py` directly, the app listens on the service's `PORT` when it is set. To specify the listening address and port manually, run `python app.py --host 0.0.0.0 --port 8000`.

## Calculate savings

Use the flags in the header to choose English, Danish, Vietnamese, German, or French. Language and currency are independent settings.

Use the Savings goal page to enter a target amount, annual interest rate, and a target date or term. The estimate compounds monthly and rounds the required monthly deposit up to the currency's smallest unit. Use Show goose to turn the mascot on or off in your browser.

Choose VND, DKK, EUR, or USD, then enter the starting amount, deposit date, and applicable annual rates. Enter a fixed term in whole months or years, up to 100 years (1,200 months), to calculate the maturity date. Keep the withdrawal switch off to calculate through maturity, or turn it on and enter a date to model an earlier or later withdrawal. For non-term savings, leave the term blank and turn on the withdrawal date. Turn on the monthly deposit switch to include regular deposits.

Changing currency preserves the numeric amount and applies the chosen currency's formatting. Use whole amounts for VND, such as `100.000.000`, and up to two decimal places for DKK, EUR, and USD, such as `1.234,56` in DKK or EUR and `1,234.56` in USD. If you switch to VND with a fractional amount, edit it to a whole amount before calculating.

Use the chart or date slider to inspect the total value, deposits, interest earned, and interest paid out. Total value includes interest received before withdrawal. The chart also marks payment dates, the withdrawal date, and any maturity date where the rate changes.

### Annual rates

- **Non-term savings** use the non-term rate throughout. Leave the maturity date blank.
- **Withdrawal before maturity** uses the non-term rate for the entire elapsed period. The calculation assumes a full withdrawal.
- **Withdrawal at maturity** uses the fixed-term rate throughout.
- **Withdrawal after maturity** uses the fixed-term rate through maturity and the non-term rate thereafter. The calculator assumes the fixed term does not renew automatically.

### Interest and deposit timing

- **Simple interest** accrues on the total deposited at the start of each month.
- **Compound interest** accrues on the opening balance, including interest kept in savings.

Choose whether to receive interest monthly, at the end of the term, or at the beginning of the term. Monthly payments include a final prorated payment at withdrawal. End-of-term interest stays in savings until withdrawal. The upfront estimate pays interest for each deposit's remaining term on the day that deposit is made.

Both methods divide the applicable annual rate by 12. A partial month or a mid-month rate change is prorated using the actual days between the scheduled monthly anniversaries. Each anniversary falls on the starting deposit's day of the month, or the month's last day if it has fewer days. Optional deposits are added after interest at each anniversary, including any anniversary that falls on the withdrawal date. The calculation excludes tax and fees. Interest payments are rounded to the selected currency's smallest unit.
