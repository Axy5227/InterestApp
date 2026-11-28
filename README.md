# Bank Savings Calculator

A local web app that runs on Python 3.9 or newer and uses only the Python standard library.

## Run the app

Run this command from the project directory.

```powershell
python app.py
```

Open the address printed in the terminal. The local server uses port 8000 by default and selects a free port if 8000 is already in use. Press `Ctrl+C` in the terminal to stop it.

## Host the app

On Streamlit Community Cloud, include `requirements.txt` and the Python, HTML, CSS, and JavaScript files in the repository. Select `app.py` as the entrypoint. To test the Streamlit version locally after installing the requirements, run `python -m streamlit run app.py`.

On a hosting service that runs `python app.py` directly, the app listens on the service's `PORT` when it is set. To specify the listening address and port manually, run `python app.py --host 0.0.0.0 --port 8000`.

## Calculate savings

Enter the starting deposit in Vietnamese đồng (VND), the deposit and withdrawal dates, and the applicable annual rates. The calculator derives the elapsed term in calendar years, months, and days, up to 50 years. Monthly deposits are optional. The starting deposit can be up to 1.000.000.000.000 VND, and monthly deposits can be up to 10.000.000.000 VND.

Enter whole amounts such as `100.000.000` or `100000000`. The amount fields insert dots as you type. The calculator displays VND amounts with no decimal places.

Use the chart or date slider to inspect the balance, total deposited, and interest earned. The chart shows monthly points for terms under one year and annual points for longer terms. It also marks the starting deposit, the withdrawal, and any maturity date where the rate changes.

### Annual rates

- **Non-term savings** use the non-term rate throughout. Leave the maturity date blank.
- **Withdrawal before maturity** uses the non-term rate for the entire elapsed period. The calculation assumes a full withdrawal.
- **Withdrawal at maturity** uses the fixed-term rate throughout.
- **Withdrawal after maturity** uses the fixed-term rate through maturity and the non-term rate thereafter. The calculator assumes the fixed term does not renew automatically.

### Interest and deposit timing

- **Simple interest** accrues on the total deposited at the start of each month.
- **Compound interest** accrues on the opening balance each month, including previously earned interest.

Both methods divide the applicable annual rate by 12. A partial month or a mid-month rate change is prorated using the actual days between the scheduled monthly anniversaries. Each anniversary falls on the starting deposit's day of the month, or the month's last day if it has fewer days. Optional deposits are added after interest at each anniversary, including any anniversary that falls on the withdrawal date. The calculation excludes tax and fees. Displayed amounts are rounded to the nearest đồng.
