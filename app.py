"""Local savings calculator, using only the Python standard library."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext
import errno
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
from string import Template
import sys
from typing import Optional
from urllib.parse import parse_qs


ROOT = Path(__file__).resolve().parent
PAGE = Template((ROOT / "index.html").read_text(encoding="utf-8"))
FRAGMENT = Template(PAGE.template.partition("<body>")[2].partition("</body>")[0])
STYLES = (ROOT / "style.css").read_bytes()
SCRIPTS = (ROOT / "app.js").read_bytes()
DEFAULTS = {
    "initial": "100.000.000", "monthly": "5.000.000", "fixed_rate": "3.5", "non_term_rate": "0.5",
    "deposit_date": "", "withdrawal_date": "", "maturity_date": "", "method": "compound",
    "currency": "VND", "payout": "end",
    "period_mode": "date", "term_length": "", "term_unit": "months",
}
AMOUNT_FIELDS = ("initial", "monthly")
DATE_FIELDS = ("deposit_date", "withdrawal_date", "maturity_date")
PERIOD_MODES = ("date", "term")
TERM_UNITS = {"months": 1, "years": 12}
MAX_TERM_MONTHS = 600
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
WHOLE_NUMBER = re.compile(r"[0-9]+")
RATE_NUMBER = re.compile(r"[0-9]+(?:[,.][0-9]{1,2})?")
GROUPED_AMOUNT = re.compile(r"[0-9]{1,3}([,. ])[0-9]{3}(?:\1[0-9]{3})*")
METHODS = {"simple": "Simple interest", "compound": "Compound interest"}
PAYOUTS = {
    "monthly": "Monthly interest",
    "end": "Interest at end of term",
    "beginning": "Interest at beginning of term",
}
AMOUNT_LIMITS = {"initial": Decimal("1000000000000"), "monthly": Decimal("10000000000")}
RATE_LABELS = {"fixed_rate": "fixed-term", "non_term_rate": "non-term"}


@dataclass(frozen=True)
class Currency:
    code: str
    name: str
    locale: str
    grouping: str
    decimal: str
    places: int

    def amount(self, value: Decimal) -> str:
        return f"{value:,.{self.places}f}".translate(str.maketrans({",": self.grouping, ".": self.decimal}))

    def money(self, value: Decimal) -> str:
        return f"{self.amount(value)} {self.code}"

    @property
    def example(self) -> str:
        return self.amount(Decimal("1234.56") if self.places else Decimal("1000000"))


CURRENCIES = {currency.code: currency for currency in (
    Currency("VND", "Vietnamese đồng", "vi-VN", ".", ",", 0),
    Currency("DKK", "Danish krone", "da-DK", ".", ",", 2),
    Currency("EUR", "Euro", "de-DE", ".", ",", 2),
    Currency("USD", "US dollar", "en-US", ",", ".", 2),
)}
DEFAULT_CURRENCY = CURRENCIES[DEFAULTS["currency"]]


def add_months(start: date, months: int) -> date:
    year, offset = divmod(start.year * 12 + start.month - 1 + months, 12)
    month = offset + 1
    return date(year, month, min(start.day, monthrange(year, month)[1]))


def default_fields() -> dict[str, str]:
    today = datetime.now(timezone(timedelta(hours=7))).date()
    next_year = add_months(today, 12).isoformat()
    return dict(DEFAULTS, deposit_date=today.isoformat(), withdrawal_date=next_year)


@dataclass(frozen=True)
class Term:
    start: date
    end: date
    months: int
    days: int

    @classmethod
    def between(cls, start: date, end: date) -> "Term":
        months = (end.year - start.year) * 12 + end.month - start.month
        if add_months(start, months) > end:
            months -= 1
        days = (end - add_months(start, months)).days
        return cls(start, end, months, days)

    def describe(self) -> str:
        years, months = divmod(self.months, 12)
        parts = [
            f"{amount} {unit}{'s' if amount != 1 else ''}"
            for amount, unit in ((years, "year"), (months, "month"), (self.days, "day")) if amount
        ]
        if len(parts) < 2:
            return parts[0] if parts else "0 days"
        return f"{', '.join(parts[:-1])} and {parts[-1]}"


@dataclass(frozen=True)
class RatePlan:
    annual_rate: Decimal
    description: str
    change_date: Optional[date] = None
    next_rate: Decimal = Decimal(0)

    def period_rate(self, start: date, end: date, month_days: int) -> Decimal:
        days = (end - start).days
        if self.change_date is None:
            return self.annual_rate * days / (1200 * month_days)
        first_days = max(0, (min(end, self.change_date) - start).days)
        weighted_rate = self.annual_rate * first_days + self.next_rate * (days - first_days)
        return weighted_rate / (1200 * month_days)


@dataclass(frozen=True)
class Checkpoint:
    day: date
    deposited: Decimal
    balance: Decimal
    interest_paid: Decimal = Decimal(0)
    payment: Decimal = Decimal(0)

    @property
    def interest(self) -> Decimal:
        with localcontext() as context:
            context.prec = 80
            return self.balance - self.deposited


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    month_days: int
    full_month: bool


def interest_periods(term: Term) -> list[Period]:
    periods = []
    previous = term.start
    for month in range(1, term.months + bool(term.days) + 1):
        full_month = month <= term.months
        if full_month:
            day = add_months(term.start, month)
            month_days = (day - previous).days
        else:
            day = term.end
            next_month = previous.month % 12 + 1
            next_year = previous.year + (next_month == 1)
            next_day = min(term.start.day, monthrange(next_year, next_month)[1])
            month_days = monthrange(previous.year, previous.month)[1] - previous.day + next_day
        periods.append(Period(previous, day, month_days, full_month))
        previous = day
    return periods


def calculate(initial: Decimal, monthly: Decimal, term: Term, plan: RatePlan, method: str,
              currency: Currency = DEFAULT_CURRENCY, payout: str = "end") -> list[Checkpoint]:
    """Track funds and interest transfers at each relevant date."""
    if method not in METHODS:
        raise ValueError("Unknown interest method")
    if payout not in PAYOUTS:
        raise ValueError("Unknown interest payout")
    with localcontext() as context:
        context.prec = 80
        quantum = Decimal(1).scaleb(-currency.places)
        periods = interest_periods(term)
        rates = [plan.period_rate(period.start, period.end, period.month_days) for period in periods]
        remaining = [Decimal(0)] * (len(periods) + 1)
        if payout == "beginning":
            for index in range(len(periods) - 1, -1, -1):
                remaining[index] = rates[index] + remaining[index + 1]
        compounds = method == "compound" and payout == "end"

        def rounded(amount: Decimal) -> Decimal:
            return amount.quantize(quantum, rounding=ROUND_HALF_UP)

        balance = initial
        deposited = initial
        paid = rounded(initial * remaining[0])
        checkpoints = [Checkpoint(term.start, initial, initial + paid, paid, paid)]
        interval = 1 if term.months <= 24 else 12
        for index, (period, rate) in enumerate(zip(periods, rates), start=1):
            interest_base = balance if compounds else deposited
            if plan.change_date is not None and period.start < plan.change_date < period.end:
                partial_rate = plan.period_rate(period.start, plan.change_date, period.month_days)
                accrued = interest_base * partial_rate if payout != "beginning" else Decimal(0)
                checkpoints.append(Checkpoint(plan.change_date, deposited, rounded(balance + paid + accrued), paid))

            payment = Decimal(0)
            interest = interest_base * rate
            if payout == "end":
                balance += interest
            elif payout == "monthly":
                payment = rounded(interest)
            elif period.full_month:
                payment = rounded(monthly * remaining[index])
            if period.full_month:
                balance += monthly
                deposited += monthly
            if payout == "end" and period.end == term.end:
                payment = rounded(balance) - deposited
            paid += payment
            if payment or period.end in (term.end, plan.change_date) or index % interval == 0:
                total = balance if payout == "end" else balance + paid
                checkpoints.append(Checkpoint(period.end, deposited, rounded(total), paid, payment))
        return checkpoints


def parse_amount(raw: str, currency: Currency) -> Optional[Decimal]:
    whole = raw.replace("\u00a0", " ").replace("\u202f", " ")
    fraction = ""
    if currency.places:
        whole, marker, fraction = whole.partition(currency.decimal)
        if marker and (not WHOLE_NUMBER.fullmatch(fraction) or len(fraction) > currency.places):
            return None
        if marker and not whole:
            whole = "0"
    grouped = GROUPED_AMOUNT.fullmatch(whole)
    if grouped and (not currency.places or grouped[1] in (currency.grouping, " ")):
        whole = whole.replace(grouped[1], "")
    if not WHOLE_NUMBER.fullmatch(whole):
        return None
    return Decimal(f"{whole}.{fraction}" if fraction else whole)


def read_numbers(fields: dict[str, str], currency: Currency = DEFAULT_CURRENCY) -> tuple[dict[str, Decimal], dict[str, str]]:
    numbers = {}
    errors = {}
    for name, maximum in AMOUNT_LIMITS.items():
        raw = fields[name].strip()
        if name == "monthly" and not raw:
            raw = "0"
        number = parse_amount(raw, currency)
        if number is None or number > maximum:
            kind = "a valid amount" if currency.places else "a whole amount"
            errors[name] = f"Enter {kind} between 0 and {currency.money(maximum)}."
        else:
            numbers[name] = number
    for name, label in RATE_LABELS.items():
        raw = fields[name].strip()
        if not raw:
            continue
        number = Decimal(raw.replace(",", ".")) if RATE_NUMBER.fullmatch(raw) else None
        if number is None or number > 100:
            errors[name] = f"Enter a {label} rate between 0 and 100%, with up to two decimal places."
        else:
            numbers[name] = number
    return numbers, errors


def withdrawal_after_term(fields: dict[str, str], deposit: Optional[date], errors: dict[str, str]) -> Optional[date]:
    unit = fields["term_unit"]
    if unit not in TERM_UNITS:
        errors["term_unit"] = "Choose months or years."
        return None
    months_per_unit = TERM_UNITS[unit]
    maximum = MAX_TERM_MONTHS // months_per_unit
    raw = fields["term_length"].strip()
    length = int(raw) if WHOLE_NUMBER.fullmatch(raw) else 0
    if not 1 <= length <= maximum:
        errors["term_length"] = f"Enter a whole number from 1 to {maximum} {unit}."
        return None
    if deposit is None:
        return None
    try:
        return add_months(deposit, length * months_per_unit)
    except ValueError:
        errors["term_length"] = "Choose a term that ends on or before 31 Dec 9999."
        return None


def read_dates(fields: dict[str, str], errors: dict[str, str], period_mode: str = "date") -> dict[str, date]:
    dates = {}
    for name in DATE_FIELDS:
        if name == "withdrawal_date" and period_mode == "term":
            continue
        raw = fields[name]
        if name == "maturity_date" and not raw:
            continue
        try:
            if not ISO_DATE.fullmatch(raw):
                raise ValueError
            dates[name] = date.fromisoformat(raw)
        except ValueError:
            errors[name] = f"Enter a valid {name.replace('_', ' ')}."
    if period_mode == "term":
        withdrawal = withdrawal_after_term(fields, dates.get("deposit_date"), errors)
        if withdrawal is not None:
            dates["withdrawal_date"] = withdrawal
    return dates


def read_term(dates: dict[str, date], errors: dict[str, str]) -> Optional[Term]:
    start = dates.get("deposit_date")
    end = dates.get("withdrawal_date")
    if start is None or end is None:
        return None
    if end < start:
        errors["withdrawal_date"] = "Choose a withdrawal date on or after the deposit date."
        return None
    term = Term.between(start, end)
    if (term.months, term.days) > (MAX_TERM_MONTHS, 0):
        errors["withdrawal_date"] = "Choose a withdrawal date within 50 years of the deposit date."
        return None
    return term


def read_rate_plan(numbers: dict[str, Decimal], dates: dict[str, date], term: Term,
                   errors: dict[str, str]) -> Optional[RatePlan]:
    maturity = dates.get("maturity_date")
    if maturity is not None and maturity <= term.start:
        errors["maturity_date"] = "Choose a maturity date after the deposit date."
    if "maturity_date" in errors:
        return None

    fixed_applies = maturity is not None and term.end >= maturity
    non_term_applies = not fixed_applies or term.end != maturity
    if not fixed_applies:
        errors.pop("fixed_rate", None)
    if not non_term_applies:
        errors.pop("non_term_rate", None)
    if fixed_applies and "fixed_rate" not in numbers:
        errors.setdefault("fixed_rate", "Enter the annual fixed-term rate.")
    if non_term_applies and "non_term_rate" not in numbers:
        errors.setdefault("non_term_rate", "Enter the annual non-term rate.")
    if errors:
        return None

    if maturity is None or term.end < maturity:
        rate = numbers["non_term_rate"]
        description = f"Non-term rate {rate.normalize():f}%"
        if maturity is not None:
            description += " for early withdrawal"
        return RatePlan(rate, description)

    rate = numbers["fixed_rate"]
    description = f"Fixed-term rate {rate.normalize():f}%"
    if not non_term_applies:
        return RatePlan(rate, description)
    next_rate = numbers["non_term_rate"]
    description += f" until {readable_date(maturity)}, then non-term rate {next_rate.normalize():f}%"
    return RatePlan(rate, description, maturity, next_rate)


def render(fields: dict[str, str], submitted: bool = False, *, template: Template = PAGE) -> bytes:
    fields = {**DEFAULTS, **fields}
    code = fields.get("currency") or DEFAULT_CURRENCY.code
    currency = CURRENCIES.get(code, DEFAULT_CURRENCY)
    numbers, errors = read_numbers(fields, currency)
    if code not in CURRENCIES:
        errors["currency"] = "Choose a supported currency."
    period_mode = fields["period_mode"] or DEFAULTS["period_mode"]
    if period_mode not in PERIOD_MODES:
        errors["period_mode"] = "Choose a withdrawal date or a term length."
        period_mode = DEFAULTS["period_mode"]
    if not fields["withdrawal_date"] and fields["term_length"].strip():
        period_mode = "term"
    dates = read_dates(fields, errors, period_mode)
    term = read_term(dates, errors)
    plan = read_rate_plan(numbers, dates, term, errors) if term is not None else None
    method = fields["method"]
    payout = fields.get("payout") or DEFAULTS["payout"]
    if method not in METHODS:
        errors["method"] = "Choose an interest method."
    if payout not in PAYOUTS:
        errors["payout"] = "Choose an interest payout schedule."
        payout = DEFAULTS["payout"]
    data = {name: escape(value, quote=True) for name, value in fields.items()}
    if period_mode == "term" and "withdrawal_date" in dates:
        data["withdrawal_date"] = dates["withdrawal_date"].isoformat()
    data["period_mode"] = period_mode
    data["term_unit_options"] = "\n".join(
        f'<option value="{unit}" data-months="{months}" data-max="{MAX_TERM_MONTHS // months}"'
        f'{" selected" if unit == fields["term_unit"] else ""}>{unit.title()}</option>'
        for unit, months in TERM_UNITS.items()
    )
    data["currency"] = currency.code
    data["amount_inputmode"] = "decimal" if currency.places else "numeric"
    data["amount_help"] = f"Enter an amount in {currency.code}, e.g. {currency.example}."
    data["currency_options"] = "\n".join(
        f'<option value="{option.code}" data-grouping="{option.grouping}" data-decimal="{option.decimal}" '
        f'data-places="{option.places}" data-locale="{option.locale}" data-example="{option.example}"'
        f'{" selected" if option == currency else ""}>{option.code} — {option.name}</option>'
        for option in CURRENCIES.values()
    )
    for option in PAYOUTS:
        data[f"payout_{option}_checked"] = " checked" if payout == option else ""
    for name in AMOUNT_FIELDS:
        if name in numbers and fields[name].strip():
            data[name] = currency.amount(numbers[name])
    for name in DEFAULTS:
        data[f"{name}_invalid"] = ' aria-invalid="true"' if name in errors else ""
        data[f"{name}_error"] = errors.get(name, "")
    for option in METHODS:
        data[f"{option}_checked"] = " checked" if method == option else ""
    data["status"] = ""
    if errors or term is None or plan is None:
        focus = ' tabindex="-1" autofocus' if submitted else ""
        data["status"] = f'<p class="form-error" role="alert"{focus}>Check the highlighted fields to calculate your savings.</p>'
        data["results"] = '<section class="card empty"><h2>Your savings</h2><p>Complete the form to see your balance and interest earned.</p></section>'
    else:
        checkpoints = calculate(numbers["initial"], numbers["monthly"], term, plan, method, currency, payout)
        data["results"] = render_results(checkpoints, term, plan, method, submitted, currency, payout)
    return template.substitute(data).encode("utf-8")


def readable_date(day: date) -> str:
    return f"{day.day} {day:%b} {day.year}"


def render_results(checkpoints: list[Checkpoint], term: Term, plan: RatePlan, method: str, submitted: bool,
                   currency: Currency, payout: str) -> str:
    money = currency.money
    final = checkpoints[-1]
    with localcontext() as context:
        context.prec = 80
        before_withdrawal = final.interest_paid - final.payment
        at_withdrawal = final.balance - before_withdrawal
    last_index = len(checkpoints) - 1
    final_date = readable_date(final.day)
    points = []
    rows = []
    for point in checkpoints:
        label = readable_date(point.day)
        points.append({"days": (point.day - term.start).days, "label": label,
                       "balance": str(point.balance), "deposited": str(point.deposited),
                       "interest": str(point.interest),
                       "amounts": [money(point.balance), money(point.deposited), money(point.interest),
                                   money(point.interest_paid)]})
        rows.append(
            f'<tr><th scope="row"><time datetime="{point.day.isoformat()}">{label}</time></th>'
            f'<td>{money(point.deposited)}</td><td>{money(point.interest)}</td>'
            f'<td>{money(point.payment)}</td><td>{money(point.balance)}</td></tr>'
        )
    focus = ' autofocus tabindex="-1"' if submitted else ""
    disabled = " disabled" if not last_index else ""
    effective_method = METHODS[method] if payout == "end" else METHODS["simple"]
    return f'''
      <section class="balance" aria-labelledby="balance-title">
        <h2 id="balance-title"{focus}>Total received by {final_date}</h2>
        <p class="total">{money(final.balance)}</p>
        <p class="result-method">{effective_method} <span aria-hidden="true">·</span> <span class="result-term">Term: {term.describe()}</span></p>
        <p class="result-rate">{plan.description}<br>{PAYOUTS[payout]}</p>
        <dl class="breakdown">
          <div><dt><span class="dot deposit"></span>Total deposited</dt><dd>{money(final.deposited)}</dd></div>
          <div><dt><span class="dot interest"></span>Interest earned</dt><dd>{money(final.interest)}</dd></div>
          <div><dt>Received before withdrawal</dt><dd>{money(before_withdrawal)}</dd></div>
          <div><dt>Received at withdrawal</dt><dd>{money(at_withdrawal)}</dd></div>
        </dl>
      </section>
      <section class="card growth" aria-labelledby="growth-title">
        <h2 id="growth-title">Savings growth over time</h2>
        <div class="growth-chart" data-currency="{currency.code}" hidden>
          <fieldset class="chart-views">
            <legend class="visually-hidden">Chart view</legend>
            <label><input type="radio" name="chart-view" value="total" checked> Total value</label>
            <label><input type="radio" name="chart-view" value="interest"> Interest only</label>
          </fieldset>
          <div class="legend" data-total-legend aria-hidden="true">
            <span><i class="line-key balance-key"></i>Total value</span>
            <span><i class="line-key deposit-key"></i>Total deposited</span>
          </div>
          <div class="legend" data-interest-legend aria-hidden="true" hidden>
            <span><i class="line-key interest-key"></i>Interest earned</span>
          </div>
          <p class="chart-scale" aria-hidden="true"></p>
          <canvas class="chart" aria-hidden="true"></canvas>
          <label class="chart-date" for="chart-date">Explore by date <span class="selected-date">{final_date}</span></label>
          <input id="chart-date" type="range" min="0" max="{last_index}" value="{last_index}" aria-valuetext="{final_date}"{disabled}>
          <dl class="chart-values" aria-live="polite">
            <div><dt>Total value</dt><dd>{money(final.balance)}</dd></div>
            <div><dt>Total deposited</dt><dd>{money(final.deposited)}</dd></div>
            <div><dt>Interest earned</dt><dd>{money(final.interest)}</dd></div>
            <div><dt>Interest paid out</dt><dd>{money(final.interest_paid)}</dd></div>
          </dl>
          <script type="application/json" class="growth-data">{json.dumps(points)}</script>
        </div>
        <details>
          <summary>View savings breakdown</summary>
          <div class="table-wrap" tabindex="0" role="region" aria-label="Savings breakdown by date">
            <table><thead><tr><th scope="col">Date</th><th scope="col">Deposited</th>
            <th scope="col">Total interest</th><th scope="col">Interest payment</th><th scope="col">Total value</th></tr></thead>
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
            self.reply(200, "text/html; charset=utf-8", render(default_fields()))
        elif self.path == "/style.css":
            self.reply(200, "text/css; charset=utf-8", STYLES)
        elif self.path == "/app.js":
            self.reply(200, "text/javascript; charset=utf-8", SCRIPTS)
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
            form = parse_qs(self.rfile.read(length).decode("ascii"), keep_blank_values=True, max_num_fields=len(DEFAULTS))
        except ValueError:
            self.send_error(400)
            return
        fields = {name: form.get(name, [""])[0][:80] for name in DEFAULTS}
        self.reply(200, "text/html; charset=utf-8", render(fields, submitted=True))


class SavingsServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def run_http() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Start the bank savings calculator.")
    parser.add_argument("--host", help="Address to listen on. Defaults to localhost for local use.")
    parser.add_argument("--port", type=int, default=os.environ.get("PORT"), help="Port to listen on. Defaults to PORT or 8000.")
    args = parser.parse_args()
    host = args.host or ("0.0.0.0" if "PORT" in os.environ else "127.0.0.1")
    port = 8000 if args.port is None else args.port
    if not 0 <= port <= 65535:
        parser.error("port must be between 0 and 65535")
    try:
        server = SavingsServer((host, port), SavingsHandler)
    except OSError as error:
        busy = error.errno == errno.EADDRINUSE or getattr(error, "winerror", None) in (10013, 10048)
        if not (busy and args.port is None and host == "127.0.0.1"):
            parser.exit(1, f"Cannot listen on {host}:{port}: {error}\n")
        print(f"Port {port} is unavailable. Using a free local port.", file=sys.stderr)
        try:
            server = SavingsServer((host, 0), SavingsHandler)
        except OSError as fallback_error:
            parser.exit(1, f"Cannot open a local server: {fallback_error}\n")
    with server:
        print(f"Open http://{host}:{server.server_port} in a browser. Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def run_streamlit(streamlit) -> None:
    streamlit.set_page_config(page_title="Bank Savings Calculator", layout="wide")
    saved = getattr(streamlit.session_state.get("savings_calculator"), "fields", None)
    defaults = default_fields()
    submitted = isinstance(saved, dict)
    fields = defaults if not submitted else {
        name: str(saved.get(name, value))[:80] for name, value in defaults.items()
    }
    component = streamlit.components.v2.component(
        "savings_calculator",
        html='<div class="savings-host"></div>',
        css=STYLES.decode("utf-8"),
        js=SCRIPTS.decode("utf-8") + '''
export default function ({parentElement, data, setStateValue}) {
  const host = parentElement.querySelector('.savings-host');
  host.innerHTML = data;
  return mountSavings(host, fields => setStateValue('fields', fields));
}
''',
    )
    component(
        key="savings_calculator",
        data=render(fields, submitted=submitted, template=FRAGMENT).decode("utf-8"),
    )


if __name__ == "__main__":
    streamlit = sys.modules.get("streamlit")
    if streamlit is not None and streamlit.runtime.exists():
        run_streamlit(streamlit)
    else:
        run_http()
