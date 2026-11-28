"""Local savings calculator, using only the Python standard library."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qs
import re


ROOT = Path(__file__).resolve().parent
PAGE = Template((ROOT / "index.html").read_text(encoding="utf-8"))
STYLES = (ROOT / "style.css").read_bytes()
DONG = Decimal("1")
DEFAULTS = {"initial": "100.000.000", "monthly": "5.000.000", "rate": "3.5", "years": "10", "method": "compound"}
AMOUNT_FIELDS = ("initial", "monthly")
WHOLE_NUMBER = re.compile(r"[0-9]+")
RATE_NUMBER = re.compile(r"[0-9]+(?:[,.][0-9]{1,2})?")
GROUPED_AMOUNT = re.compile(r"[0-9]{1,3}([,. ])[0-9]{3}(?:\1[0-9]{3})*")
METHODS = {"simple": "Simple interest", "compound": "Compound interest"}
LIMITS = {
    "initial": (Decimal("0"), Decimal("1000000000000"), "Enter a whole amount between 0 and 1.000.000.000.000 VND."),
    "monthly": (Decimal("0"), Decimal("10000000000"), "Enter a whole amount between 0 and 10.000.000.000 VND."),
    "rate": (Decimal("0"), Decimal("100"), "Enter a rate between 0 and 100% with up to two decimal places."),
    "years": (Decimal("1"), Decimal("50"), "Enter a whole number of years between 1 and 50."),
}


@dataclass(frozen=True)
class Year:
    number: int
    deposited: Decimal
    balance: Decimal

    @property
    def interest(self) -> Decimal:
        with localcontext() as context:
            context.prec = 80
            return self.balance - self.deposited


def calculate(initial: Decimal, monthly: Decimal, rate: Decimal, years: int, method: str) -> list[Year]:
    """Accrue interest on the opening balance or principal, then deposit."""
    if method not in METHODS:
        raise ValueError("Unknown interest method")
    with localcontext() as context:
        context.prec = 80
        monthly_rate = rate / 1200
        compounds = method == "compound"
        balance = initial
        deposited = initial
        annual = []
        for year in range(1, years + 1):
            for _ in range(12):
                interest_base = balance if compounds else deposited
                balance += interest_base * monthly_rate + monthly
                deposited += monthly
            annual.append(Year(year, deposited, balance.quantize(DONG, rounding=ROUND_HALF_UP)))
        return annual


def format_dong(value: Decimal) -> str:
    return f"{value:,.0f}".replace(",", ".")


def money(value: Decimal) -> str:
    return f"{format_dong(value)} VND"


def read_numbers(fields: dict[str, str]) -> tuple[dict[str, Decimal], dict[str, str]]:
    numbers = {}
    errors = {}
    for name, (minimum, maximum, message) in LIMITS.items():
        raw = fields[name].strip()
        if name == "monthly" and not raw:
            raw = "0"
        if name in AMOUNT_FIELDS:
            raw = raw.replace("\u00a0", " ").replace("\u202f", " ")
            grouped = GROUPED_AMOUNT.fullmatch(raw)
            if grouped:
                raw = raw.replace(grouped[1], "")
        pattern = RATE_NUMBER if name == "rate" else WHOLE_NUMBER
        if not pattern.fullmatch(raw):
            errors[name] = message
            continue
        number = Decimal(raw.replace(",", "."))
        if not minimum <= number <= maximum:
            errors[name] = message
            continue
        numbers[name] = number
    return numbers, errors


def render(fields: dict[str, str], submitted: bool = False) -> bytes:
    numbers, errors = read_numbers(fields)
    method = fields["method"]
    if method not in METHODS:
        errors["method"] = "Choose an interest method."
    data = {name: escape(value, quote=True) for name, value in fields.items()}
    for name in AMOUNT_FIELDS:
        if name in numbers and fields[name].strip():
            data[name] = format_dong(numbers[name])
    for name in DEFAULTS:
        data[f"{name}_invalid"] = ' aria-invalid="true"' if name in errors else ""
        data[f"{name}_error"] = errors.get(name, "")
    for option in METHODS:
        data[f"{option}_checked"] = " checked" if method == option else ""
    data["status"] = ""
    if errors:
        data["status"] = '<p class="form-error" role="alert">Check the highlighted fields to calculate your savings.</p>'
        data["results"] = '<section class="card empty"><h2>Your savings</h2><p>Complete the form to see your balance and interest earned.</p></section>'
    else:
        data["results"] = render_results(calculate(
            numbers["initial"], numbers["monthly"], numbers["rate"], int(numbers["years"]), method
        ), method, submitted)
    return PAGE.substitute(data).encode("utf-8")


def render_results(annual: list[Year], method: str, submitted: bool) -> str:
    final = annual[-1]
    scale = final.balance or Decimal(1)
    bars = []
    rows = []
    for year in annual:
        deposit_height = year.deposited / scale * 100
        interest_height = year.interest / scale * 100
        title = f"Year {year.number} · {money(year.balance)}"
        bars.append(
            f'<div class="bar-slot" title="{title}">'
            f'<div class="bar-interest" style="height:{interest_height:.6f}%"></div>'
            f'<div class="bar-deposit" style="height:{deposit_height:.6f}%"></div></div>'
        )
        rows.append(
            f'<tr><th scope="row">{year.number}</th><td>{money(year.deposited)}</td>'
            f'<td>{money(year.interest)}</td><td>{money(year.balance)}</td></tr>'
        )
    period = "1 year" if final.number == 1 else f"{final.number} years"
    focus = ' autofocus tabindex="-1"' if submitted else ""
    start_axis = "Year 1" if final.number > 1 else ""
    return f'''
      <section class="balance" aria-labelledby="balance-title">
        <h2 id="balance-title"{focus}>Balance after {period}</h2>
        <p class="total">{money(final.balance)}</p>
        <p class="result-method">{METHODS[method]}</p>
        <dl class="breakdown">
          <div><dt><span class="dot deposit"></span>Total deposited</dt><dd>{money(final.deposited)}</dd></div>
          <div><dt><span class="dot interest"></span>Interest earned</dt><dd>{money(final.interest)}</dd></div>
        </dl>
      </section>
      <section class="card growth" aria-labelledby="growth-title">
        <h2 id="growth-title">Savings growth by year</h2>
        <div class="legend" aria-hidden="true">
          <span><i class="dot deposit"></i>Deposits</span>
          <span><i class="dot interest"></i>Interest</span>
        </div>
        <div class="chart" aria-hidden="true">{"".join(bars)}</div>
        <div class="axis" aria-hidden="true"><span>{start_axis}</span><span>Year {final.number}</span></div>
        <details>
          <summary>View yearly breakdown</summary>
          <div class="table-wrap" tabindex="0" role="region" aria-label="Yearly savings breakdown">
            <table><thead><tr><th scope="col">Year</th><th scope="col">Deposited</th>
            <th scope="col">Total interest</th><th scope="col">Balance</th></tr></thead>
            <tbody>{"".join(rows)}</tbody></table>
          </div>
        </details>
      </section>'''


class SavingsHandler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-") -> None:
        if code != "-" and int(code) >= 400:
            super().log_request(code, size)

    def reply(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/":
            self.reply(200, "text/html; charset=utf-8", render(DEFAULTS))
        elif self.path == "/style.css":
            self.reply(200, "text/css; charset=utf-8", STYLES)
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        if self.path != "/":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400)
            return
        if not 0 < length <= 4096:
            self.send_error(400)
            return
        if self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.send_error(415)
            return
        try:
            form = parse_qs(self.rfile.read(length).decode("ascii"), keep_blank_values=True, max_num_fields=8)
        except ValueError:
            self.send_error(400)
            return
        fields = {name: form.get(name, [""])[0][:80] for name in DEFAULTS}
        self.reply(200, "text/html; charset=utf-8", render(fields, submitted=True))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Start the local bank savings calculator.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), SavingsHandler) as server:
        print(f"Open http://127.0.0.1:{server.server_port} in a browser. Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
