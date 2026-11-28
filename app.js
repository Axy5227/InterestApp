const groupedAmount = /^\d{1,3}([,. ])\d{3}(?:\1\d{3})*$/;
const smallNumbers = [
  "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
  "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
  "eighteen", "nineteen",
];
const tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"];
const scales = ["", "thousand", "million", "billion", "trillion", "quadrillion", "quintillion", "sextillion"];

function currencyDetails(option) {
  return { code: option.value, ...option.dataset, places: Number(option.dataset.places) };
}

function amountParts(value, currency, { editing = false, looseGrouping = false } = {}) {
  const text = value.trim().replace(/[\u00a0\u202f]/g, " ");
  const [whole, fraction, ...extra] = currency.places ? text.split(currency.decimal) : [text];
  if (extra.length || (fraction !== undefined &&
      (!/^\d*$/.test(fraction) || fraction.length > currency.places || (!editing && !fraction)))) {
    return null;
  }
  const grouping = groupedAmount.exec(whole)?.[1];
  let digits = whole;
  if (grouping && (!currency.places || grouping === currency.grouping || grouping === " ")) {
    digits = whole.replaceAll(grouping, "");
  } else if (looseGrouping) {
    digits = whole.replaceAll(currency.grouping, "");
  }
  if (!digits && fraction !== undefined) digits = "0";
  return /^\d+$/.test(digits) ? { digits, fraction } : null;
}

function formatAmount({ digits, fraction }, currency) {
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, currency.grouping);
  return fraction === undefined ? grouped : grouped + currency.decimal + fraction;
}

function wordsBelowThousand(value) {
  const hundreds = Math.floor(value / 100);
  const remainder = value % 100;
  const words = [];
  if (hundreds) words.push(smallNumbers[hundreds] + " hundred");
  if (remainder && remainder < 20) {
    words.push(smallNumbers[remainder]);
  } else if (remainder >= 20) {
    const units = remainder % 10;
    words.push(tens[Math.floor(remainder / 10)] + (units ? "-" + smallNumbers[units] : ""));
  }
  return words.join(" ");
}

function amountInWords({ digits, fraction }) {
  const groups = digits.match(/\d{1,3}(?=(?:\d{3})*$)/g);
  const words = [];
  for (const [index, group] of groups.entries()) {
    const value = Number(group);
    if (!value) continue;
    words.push(wordsBelowThousand(value));
    const scale = scales[groups.length - index - 1];
    if (scale) words.push(scale);
  }
  if (!words.length) words.push(smallNumbers[0]);
  const decimals = (fraction ?? "").replace(/0+$/, "");
  if (decimals) words.push("point", ...Array.from(decimals, digit => smallNumbers[Number(digit)]));
  const result = words.join(" ");
  return result[0].toUpperCase() + result.slice(1);
}

function formatAmountField(field, currency, parts) {
  if (!parts) return;
  const raw = field.value;
  const caret = field.selectionStart ?? raw.length;
  const isEditable = char => /\d/.test(char) || (currency.places && char === currency.decimal);
  const beforeCaret = Array.from(raw.slice(0, caret)).filter(isEditable).length;
  const formatted = formatAmount(parts, currency);
  if (formatted === raw) return;

  let position = 0;
  let characters = 0;
  while (characters < beforeCaret && position < formatted.length) {
    if (isEditable(formatted[position++])) characters++;
  }
  if (parts.fraction !== undefined && raw.startsWith(currency.decimal) && caret > 0) {
    position = Math.min(position + 1, formatted.length);
  }
  field.value = formatted;
  field.setSelectionRange(position, position);
}

function mountAmountField(field, currencySelection, signal) {
  let wasValid = true;
  field.addEventListener("beforeinput", event => {
    if (event.isComposing) return;
    const currency = currencyDetails(currencySelection.selectedOptions[0]);
    wasValid = field.value === "" || amountParts(field.value, currency, { editing: true }) !== null;
    // Keep backspace and delete moving past automatically inserted grouping separators.
    const start = field.selectionStart;
    if (!event.cancelable || !wasValid || start !== field.selectionEnd) return;
    const backwards = event.inputType === "deleteContentBackward";
    const forwards = event.inputType === "deleteContentForward";
    if (backwards && field.value[start - 1] === currency.grouping) {
      event.preventDefault();
      field.setRangeText("", start - 2, start, "start");
    } else if (forwards && field.value[start] === currency.grouping) {
      event.preventDefault();
      field.setRangeText("", start, start + 2, "start");
    } else {
      return;
    }
    formatAmountField(field, currency, amountParts(field.value, currency, { editing: true, looseGrouping: true }));
    field.dispatchEvent(new Event("input", { bubbles: true }));
  }, { signal });

  field.addEventListener("input", event => {
    if (event.isComposing) return;
    const currency = currencyDetails(currencySelection.selectedOptions[0]);
    const typedDigits = event.inputType === "insertText" && /^\d+$/.test(event.data ?? "");
    const typedOrDeleted = typedDigits || event.inputType?.startsWith("delete");
    const editing = event.inputType === "insertText" && event.data === currency.decimal;
    const parts = amountParts(field.value, currency, { editing: editing || typedOrDeleted, looseGrouping: wasValid && typedOrDeleted });
    formatAmountField(field, currency, parts);
  }, { signal });
}

function mountCurrency(root, selection, fields, resultCurrency, signal) {
  const help = root.querySelector("#initial-help");
  const note = root.querySelector("#currency-note");
  const units = root.querySelectorAll("[data-currency-unit]");
  const readouts = fields.map(field => root.querySelector("#" + field.id + "-words"));
  let previous = currencyDetails(selection.selectedOptions[0]);

  function updateWords(field, index) {
    const parts = amountParts(field.value, previous);
    readouts[index].textContent = parts ? amountInWords(parts) : "";
  }

  function updateNote(currency) {
    const fractionalVnd = !currency.places && fields.some(field => {
      if (amountParts(field.value, currency)) return false;
      const fraction = amountParts(field.value, { ...currency, places: 2 })?.fraction ?? "";
      return /[1-9]/.test(fraction);
    });
    if (fractionalVnd) {
      note.textContent = "Enter whole amounts to calculate in VND.";
    } else if (resultCurrency && resultCurrency !== currency.code) {
      note.textContent = "Calculate savings to update the results in " + currency.code + ".";
    } else {
      note.textContent = "";
    }
  }

  selection.addEventListener("change", () => {
    const currency = currencyDetails(selection.selectedOptions[0]);
    for (const field of fields) {
      let parts = amountParts(field.value, previous, { editing: true });
      if (!parts && !previous.places) {
        parts = amountParts(field.value, { ...previous, places: 2 });
      }
      if (parts) {
        if (!parts.fraction || (!currency.places && !/[1-9]/.test(parts.fraction))) parts.fraction = undefined;
        field.value = formatAmount(parts, currency);
      }
      field.inputMode = currency.places ? "decimal" : "numeric";
    }
    for (const unit of units) unit.textContent = currency.code;
    help.textContent = "Enter an amount in " + currency.code + ", e.g. " + currency.example + ".";
    previous = currency;
    fields.forEach(updateWords);
    updateNote(currency);
  }, { signal });
  fields.forEach((field, index) => {
    updateWords(field, index);
    field.addEventListener("input", () => {
      updateWords(field, index);
      updateNote(previous);
    }, { signal });
  });
  updateNote(previous);
}

function mountGrowthChart(container, currency, signal) {
  const canvas = container.querySelector("canvas");
  const context = canvas.getContext("2d");
  if (!context) return;

  const checkpoints = JSON.parse(container.querySelector(".growth-data").textContent);
  const last = checkpoints.length - 1;
  const duration = checkpoints[last].days;
  const slider = container.querySelector("input[type=range]");
  const selectedDate = container.querySelector(".selected-date");
  const values = container.querySelectorAll("dd");
  const printed = new Intl.NumberFormat(currency.locale, { maximumFractionDigits: currency.places });
  const scale = container.querySelector(".chart-scale");
  const totalLegend = container.querySelector("[data-total-legend]");
  const interestLegend = container.querySelector("[data-interest-legend]");
  const palette = getComputedStyle(container);
  const color = name => palette.getPropertyValue(name).trim();
  const muted = color("--muted");
  const grid = color("--edge");
  const guide = color("--chart-guide");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let viewAnimation;

  function makeView(series) {
    const maximum = Number(checkpoints[last][series[0].key]);
    const targetStep = Math.max(10 ** -currency.places, maximum / 4);
    const magnitude = 10 ** Math.floor(Math.log10(targetStep));
    const step = [1, 2, 5, 10].find(value => value * magnitude >= targetStep) * magnitude;
    const ticks = Math.max(1, Math.ceil(maximum / step));
    const max = ticks * step;
    const unit = max >= 1e10 ? 10 ** (Math.floor(Math.log10(step) / 3) * 3) : 1;
    const labels = Array.from({ length: ticks + 1 }, (_, index) => printed.format(index * step / unit));
    return { series, step, max, unit, labels };
  }

  const views = {
    total: makeView([
      { key: "balance", color: color("--chart-balance"), dash: [] },
      { key: "deposited", color: color("--chart-deposit"), dash: [5, 5] },
    ]),
    interest: makeView([{ key: "interest", color: color("--chart-interest"), dash: [] }]),
  };
  let view = views.total;

  let selected = last;
  let left;
  let plotWidth;

  function draw() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.font = '11px "Segoe UI", sans-serif';
    left = Math.ceil(Math.max(...view.labels.map(label => context.measureText(label).width))) + 12;
    plotWidth = Math.max(1, width - left - 22);
    const top = 10;
    const bottom = height - 24;
    const x = index => left + checkpoints[index].days * plotWidth / Math.max(1, duration);
    const y = value => bottom - value / view.max * (bottom - top);

    context.fillStyle = muted;
    context.textBaseline = "middle";
    context.textAlign = "right";
    for (const [index, label] of view.labels.entries()) {
      const lineY = y(view.step * index);
      context.fillText(label, left - 8, lineY);
      context.beginPath();
      context.strokeStyle = grid;
      context.moveTo(left, lineY);
      context.lineTo(left + plotWidth, lineY);
      context.stroke();
    }

    context.textAlign = "left";
    context.fillText(checkpoints[0].label, x(0), bottom + 15);
    if (last > 0) {
      context.textAlign = "right";
      context.fillText(checkpoints[last].label, x(last), bottom + 15);
      const middle = checkpoints.findIndex(point => point.days >= duration / 2);
      const middleLabel = checkpoints[middle].label;
      const half = context.measureText(middleLabel).width / 2;
      const startEdge = left + context.measureText(checkpoints[0].label).width;
      const endEdge = x(last) - context.measureText(checkpoints[last].label).width;
      if (x(middle) - half > startEdge + 12 && x(middle) + half < endEdge - 12) {
        context.textAlign = "center";
        context.fillText(middleLabel, x(middle), bottom + 15);
      }
    }

    context.beginPath();
    context.strokeStyle = guide;
    context.setLineDash([3, 4]);
    context.moveTo(x(selected), top);
    context.lineTo(x(selected), bottom);
    context.stroke();

    for (const { key, color, dash } of view.series) {
      context.beginPath();
      context.lineWidth = 2.5;
      context.lineJoin = "round";
      context.strokeStyle = color;
      context.setLineDash(dash);
      context.moveTo(x(0), y(Number(checkpoints[0][key])));
      for (let index = 1; index <= last; index++) {
        context.lineTo(x(index), y(Number(checkpoints[index][key])));
      }
      context.stroke();
      context.beginPath();
      context.fillStyle = color;
      context.arc(x(selected), y(Number(checkpoints[selected][key])), dash.length ? 3.5 : 5, 0, 2 * Math.PI);
      context.fill();
    }
  }

  function selectDate(index) {
    if (index === selected) return;
    selected = index;
    const point = checkpoints[selected];
    slider.value = selected;
    slider.style.setProperty("--range-progress", (selected / last * 100) + "%");
    selectedDate.textContent = point.label;
    slider.setAttribute("aria-valuetext", point.label);
    for (const [index, value] of point.amounts.entries()) {
      values[index].textContent = value;
    }
    draw();
  }

  function showView(name, animate = false) {
    view = views[name];
    totalLegend.hidden = name !== "total";
    interestLegend.hidden = name !== "interest";
    scale.textContent = view.unit === 1 ? currency.code : "Each axis unit equals " + printed.format(view.unit) + " " + currency.code;
    draw();
    if (animate && !reducedMotion.matches && typeof canvas.animate === "function") {
      viewAnimation?.cancel();
      viewAnimation = canvas.animate(
        [{ opacity: 0.55, transform: "translateY(3px)" }, { opacity: 1, transform: "translateY(0)" }],
        { duration: 180, easing: "ease-out" },
      );
    }
  }

  for (const radio of container.querySelectorAll('[name="chart-view"]')) {
    radio.addEventListener("change", () => showView(radio.value, true), { signal });
  }
  slider.addEventListener("input", () => selectDate(Number(slider.value)), { signal });
  canvas.addEventListener("pointerdown", event => {
    if (!plotWidth) return;
    const day = (event.clientX - canvas.getBoundingClientRect().left - left) * duration / plotWidth;
    const nearest = checkpoints.reduce((best, point, index) =>
      Math.abs(point.days - day) < Math.abs(checkpoints[best].days - day) ? index : best, 0);
    selectDate(nearest);
  }, { signal });

  container.hidden = false;
  slider.style.setProperty("--range-progress", last ? "100%" : "0%");
  showView("total");
  const resize = new ResizeObserver(draw);
  resize.observe(canvas);
  signal.addEventListener("abort", () => {
    resize.disconnect();
    viewAnimation?.cancel();
  }, { once: true });
}

function addCalendarMonths(isoDate, months) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(isoDate)) return null;
  const [year, month, day] = isoDate.split("-").map(Number);
  const end = new Date(0);
  end.setUTCFullYear(year, month + months, 0);
  if (end.getUTCFullYear() > 9999) return null;
  end.setUTCDate(Math.min(day, end.getUTCDate()));
  return end;
}

function mountSavingsPeriod(root, onWithdrawalChange, signal) {
  const period = root.querySelector("#savings-period");
  const deposit = root.querySelector("#deposit_date");
  const withdrawal = root.querySelector("#withdrawal_date");
  const mode = root.querySelector("#period-mode");
  const length = root.querySelector("#term_length");
  const unit = root.querySelector("#term_unit");
  const preview = root.querySelector("#term-preview");
  const dayMilliseconds = 86400000;

  function updatePeriod() {
    const byTerm = mode.value === "term";
    const { months: factor, max } = unit.selectedOptions[0].dataset;
    length.required = byTerm;
    withdrawal.required = !byTerm;
    if (byTerm) {
      const count = length.value.trim();
      const valid = /^\d+$/.test(count) && Number(count) >= 1 && Number(count) <= Number(max);
      const end = valid ? addCalendarMonths(deposit.value, Number(count) * Number(factor)) : null;
      withdrawal.value = end?.toISOString().slice(0, 10) ?? "";
    }

    let message = "";
    if (/^\d{4}-\d{2}-\d{2}$/.test(deposit.value) && /^\d{4}-\d{2}-\d{2}$/.test(withdrawal.value) &&
        withdrawal.value >= deposit.value) {
      const [startYear, startMonth] = deposit.value.split("-").map(Number);
      const [endYear, endMonth] = withdrawal.value.split("-").map(Number);
      const end = new Date(withdrawal.value);
      let months = 12 * (endYear - startYear) + endMonth - startMonth;
      if (addCalendarMonths(deposit.value, months) > end) months--;
      const days = (end - addCalendarMonths(deposit.value, months)) / dayMilliseconds;
      if (!byTerm) length.value = months % Number(factor) === 0 ? String(months / Number(factor)) : "";
      const parts = [[Math.floor(months / 12), "year"], [months % 12, "month"], [days, "day"]]
        .filter(([value]) => value > 0)
        .map(([value, label]) => value + " " + label + (value === 1 ? "" : "s"));
      message = "Actual term · " + (parts.join(", ") || "0 days");
    } else if (!byTerm) {
      length.value = "";
    }
    preview.hidden = !message;
    if (preview.textContent !== message) preview.textContent = message;
    onWithdrawalChange(withdrawal.value);
  }

  period.addEventListener("input", event => {
    if (event.target === length) mode.value = "term";
    if (event.target === withdrawal) mode.value = "date";
    if (event.target === unit && withdrawal.value) {
      const previous = mode.value;
      mode.value = "date";
      updatePeriod();
      if (previous === "term" && length.value) mode.value = "term";
      return;
    }
    updatePeriod();
  }, { signal });
  updatePeriod();
}

function mountInterestOptions(root, signal) {
  const deposit = root.querySelector("#deposit_date");
  const maturity = root.querySelector("#maturity_date");
  const preview = root.querySelector("#rate-preview");
  const fixedField = root.querySelector("#fixed-rate-field");
  const nonTermField = root.querySelector("#non-term-rate-field");
  const payout = root.querySelector("#payout");
  const method = root.querySelector("#interest-method");
  const payoutHelp = root.querySelector("#payout-help");
  const payoutCopy = {
    end: "Interest stays in savings until withdrawal and can earn compound interest.",
    monthly: "Interest is paid out monthly. Any remaining partial-month interest is paid at withdrawal.",
    beginning: "Interest for the remaining term is paid upfront whenever a deposit is made.",
  };

  function updateRates(withdrawal) {
    const valid = deposit.value && withdrawal && withdrawal >= deposit.value &&
      (!maturity.value || maturity.value > deposit.value);
    const fixedApplies = Boolean(maturity.value && withdrawal >= maturity.value);
    const nonTermApplies = !fixedApplies || withdrawal !== maturity.value;
    fixedField.hidden = Boolean(valid && !fixedApplies);
    nonTermField.hidden = Boolean(valid && !nonTermApplies);
    preview.hidden = !valid;
    if (!maturity.value) {
      preview.textContent = "The non-term rate applies throughout when the maturity date is blank.";
    } else if (!fixedApplies) {
      preview.textContent = "Early withdrawal uses the non-term rate throughout.";
    } else if (!nonTermApplies) {
      preview.textContent = "The fixed-term rate applies through the withdrawal date.";
    } else {
      preview.textContent = "The fixed-term rate applies until maturity. The non-term rate applies after that.";
    }
  }

  function updatePayout() {
    const value = payout.querySelector("input:checked").value;
    method.hidden = value !== "end";
    payoutHelp.textContent = payoutCopy[value];
  }

  mountSavingsPeriod(root, updateRates, signal);
  payout.addEventListener("change", updatePayout, { signal });
  updatePayout();
}

function mountGoose(root, signal) {
  const goose = root.querySelector(".goose");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const routes = [
    { edge: "bottom", fromRight: true },
    { edge: "top", fromRight: false },
    { edge: "bottom", fromRight: false },
    { edge: "top", fromRight: true },
  ];
  let routeIndex = 0;
  let timer;
  let walk;

  function finishVisit() {
    if (signal.aborted) return;
    goose.hidden = true;
    walk?.cancel();
    walk = undefined;
    if (!reducedMotion.matches) timer = window.setTimeout(visit, 14000);
  }

  function visit() {
    if (document.hidden) {
      timer = window.setTimeout(visit, 3000);
      return;
    }
    const { edge, fromRight } = routes[routeIndex++ % routes.length];
    const width = document.documentElement.clientWidth;
    const travel = Math.min(165, width * 0.36);
    const start = fromRight ? width + 4 : -54;
    const end = fromRight ? width - travel : travel - 54;
    goose.dataset.edge = edge;
    goose.dataset.facing = fromRight ? "left" : "right";
    goose.hidden = false;

    if (reducedMotion.matches || typeof goose.animate !== "function") {
      goose.style.left = Math.max(0, width - 62) + "px";
      timer = window.setTimeout(finishVisit, 2500);
      return;
    }
    walk = goose.animate([
      { transform: "translateX(" + start + "px)", opacity: 1 },
      { transform: "translateX(" + (end + (start - end) * 0.2) + "px)", opacity: 1, offset: 0.8 },
      { transform: "translateX(" + end + "px)", opacity: 0 },
    ], { duration: 4400, fill: "forwards" });
    walk.finished.then(finishVisit, () => {});
  }

  timer = window.setTimeout(visit, 2300);
  signal.addEventListener("abort", () => {
    window.clearTimeout(timer);
    walk?.cancel();
    goose.hidden = true;
  }, { once: true });
}

function mountSavings(root, onSubmit) {
  const controller = new AbortController();
  const { signal } = controller;
  const selection = root.querySelector("#currency");
  const fields = Array.from(root.querySelectorAll("#initial, #monthly"));
  const chart = root.querySelector(".growth-chart");
  for (const field of fields) mountAmountField(field, selection, signal);
  mountCurrency(root, selection, fields, chart?.dataset.currency, signal);
  mountInterestOptions(root, signal);
  mountGoose(root, signal);
  if (chart) {
    const option = Array.from(selection.options).find(option => option.value === chart.dataset.currency);
    mountGrowthChart(chart, currencyDetails(option), signal);
  }
  if (onSubmit) {
    root.querySelector("form").addEventListener("submit", event => {
      event.preventDefault();
      onSubmit(Object.fromEntries(new FormData(event.currentTarget)));
    }, { signal });
    root.querySelector("[autofocus]")?.focus();
  }
  return () => controller.abort();
}

if (document.currentScript) mountSavings(document);
