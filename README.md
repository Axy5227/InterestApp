# Bank Savings Calculator

A local web app that runs on Python 3.9 or newer and uses only the Python standard library.

## Run the app

Run this command from the project directory.

```powershell
python app.py
```

Open the [Bank Savings Calculator](http://127.0.0.1:8000) in your browser. Press `Ctrl+C` in the terminal to stop the server.

If port 8000 is already in use, run `python app.py --port 8017` and open [the calculator on port 8017](http://127.0.0.1:8017).

## Calculate savings

Enter a starting deposit in Vietnamese đồng (VND), an annual nominal interest rate, and a term of 1–50 whole years. A monthly deposit is optional. The starting deposit can be up to 1.000.000.000.000 VND, and monthly deposits can be up to 10.000.000.000 VND.

Enter whole amounts such as `100.000.000` or `100000000`. The calculator displays VND amounts with dots between groups of three digits and no decimal places.

- **Simple interest** accrues on the total deposited at the start of each month.
- **Compound interest** accrues on the opening balance each month, including previously earned interest.

Both methods use the annual nominal rate divided by 12 and add deposits at the end of each month. The calculator assumes a fixed rate and excludes tax and fees. Displayed amounts are rounded to the nearest đồng.
