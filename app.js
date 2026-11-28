const wholeAmount = /^(?:\d+|\d{1,3}([,. \u00a0\u202f])\d{3}(?:\1\d{3})*)$/;

function groupDigits(digits) {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

function formatAmountField(field) {
  const raw = field.value;
  const caret = field.selectionStart ?? raw.length;
  const digitsBeforeCaret = raw.slice(0, caret).replace(/\D/g, "").length;
  const formatted = groupDigits(raw.replace(/\D/g, ""));
  if (formatted === raw) return;

  let position = 0;
  let digits = 0;
  while (digits < digitsBeforeCaret && position < formatted.length) {
    if (formatted[position++] !== ".") digits++;
  }
  field.value = formatted;
  field.setSelectionRange(position, position);
}

function mountAmountField(field, signal) {
  let wasValid = true;
  field.addEventListener("beforeinput", event => {
    wasValid = field.value === "" || wholeAmount.test(field.value.trim());
    if (event.isComposing) return;

    // When deleting beside a separator, remove the adjacent digit as well.
    const start = field.selectionStart;
    if (!event.cancelable || !wasValid || start !== field.selectionEnd) return;
    const backwards = event.inputType === "deleteContentBackward";
    const forwards = event.inputType === "deleteContentForward";
    if (backwards && field.value[start - 1] === ".") {
      event.preventDefault();
      field.setRangeText("", start - 2, start, "start");
      formatAmountField(field);
    } else if (forwards && field.value[start] === ".") {
      event.preventDefault();
      field.setRangeText("", start, start + 2, "start");
      formatAmountField(field);
    }
  }, { signal });

  field.addEventListener("input", event => {
    if (event.isComposing) return;
    const value = field.value.trim();
    const typedDigits = event.inputType === "insertText" && /^\d+$/.test(event.data ?? "");
    const typedOrDeleted = typedDigits || event.inputType?.startsWith("delete");
    if (!value || wholeAmount.test(value) || (wasValid && typedOrDeleted && /^[\d.]+$/.test(value))) {
      formatAmountField(field);
    }
  }, { signal });
}

function mountGrowthChart(container, signal) {
  const canvas = container.querySelector("canvas");
  const context = canvas.getContext("2d");
  if (!context) return;

  const checkpoints = JSON.parse(container.querySelector(".growth-data").textContent);
  const points = checkpoints.map(point => point.amounts.slice(0, 2).map(Number));
  const last = points.length - 1;
  const duration = checkpoints[last].days;
  const slider = container.querySelector("input[type=range]");
  const selectedDate = container.querySelector(".selected-date");
  const values = container.querySelectorAll("dd");
  const targetStep = Math.max(1, points[last][0] / 4);
  const magnitude = 10 ** Math.floor(Math.log10(targetStep));
  const multiplier = [1, 2, 5, 10].find(value => value * magnitude >= targetStep);
  const step = multiplier * magnitude;
  const ticks = Math.max(1, Math.ceil(points[last][0] / step));
  const max = ticks * step;
  const unit = max >= 1e10 ? 10 ** (Math.floor(Math.log10(step) / 3) * 3) : 1;
  const printed = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });
  container.querySelector(".chart-scale").textContent = unit === 1 ? "VND" : `Each axis unit equals ${printed.format(unit)} VND`;

  let selected = last;
  let left;
  let plotWidth;
  const tickLabels = Array.from({ length: ticks + 1 }, (_, index) => printed.format(index * step / unit));
  const balanceColor = "#204f90";
  const depositColor = "#9b5b18";

  function draw() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.font = '11px "Segoe UI", sans-serif';
    left = Math.ceil(Math.max(...tickLabels.map(label => context.measureText(label).width))) + 12;
    plotWidth = Math.max(1, width - left - 22);
    const top = 10;
    const bottom = height - 24;
    const x = index => left + checkpoints[index].days * plotWidth / Math.max(1, duration);
    const y = value => bottom - value / max * (bottom - top);

    context.fillStyle = "#4a5d75";
    context.textBaseline = "middle";
    context.textAlign = "right";
    for (const [index, label] of tickLabels.entries()) {
      const lineY = y(step * index);
      context.fillText(label, left - 8, lineY);
      context.beginPath();
      context.strokeStyle = "#dce3ee";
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
    context.strokeStyle = "#71849e";
    context.setLineDash([3, 4]);
    context.moveTo(x(selected), top);
    context.lineTo(x(selected), bottom);
    context.stroke();

    for (const [series, color] of [balanceColor, depositColor].entries()) {
      context.beginPath();
      context.lineWidth = 2.5;
      context.lineJoin = "round";
      context.strokeStyle = color;
      context.setLineDash(series === 0 ? [] : [5, 5]);
      context.moveTo(x(0), y(points[0][series]));
      for (let index = 1; index <= last; index++) {
        context.lineTo(x(index), y(points[index][series]));
      }
      context.stroke();
      context.beginPath();
      context.fillStyle = color;
      context.arc(x(selected), y(points[selected][series]), series === 0 ? 5 : 3.5, 0, 2 * Math.PI);
      context.fill();
    }
  }

  function selectDate(index) {
    if (index === selected) return;
    selected = index;
    const point = checkpoints[selected];
    slider.value = selected;
    selectedDate.textContent = point.label;
    slider.setAttribute("aria-valuetext", point.label);
    for (const [index, value] of point.amounts.entries()) {
      values[index].textContent = `${groupDigits(value)} VND`;
    }
    draw();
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
  draw();
  const resize = new ResizeObserver(draw);
  resize.observe(canvas);
  signal.addEventListener("abort", () => resize.disconnect(), { once: true });
}

function mountSavings(root, onSubmit) {
  const controller = new AbortController();
  const { signal } = controller;
  for (const field of root.querySelectorAll("#initial, #monthly")) mountAmountField(field, signal);
  const chart = root.querySelector(".growth-chart");
  if (chart) mountGrowthChart(chart, signal);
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
