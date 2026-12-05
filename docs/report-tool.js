/* NichePilot local CSV report demo. No network requests or file uploads. */
(function (root) {
  "use strict";
  const SAMPLE_CSV = [
    "order_id,order_date,customer,amount,status",
    "NP-1001,2026-12-01,Example Customer A,1250.00,Paid",
    "NP-1002,2026-12-01,Example Customer B,850.00,Pending",
    "NP-1003,2026-12-02,Example Customer C,2100.00,Paid",
    "NP-1002,2026-12-01,Example Customer B,850.00,Pending",
    "NP-1005,not-a-date,Example Customer D,not available,Pending",
    ",2026-12-03,Example Customer E,500.00,Unpaid",
    "NP-1007,2026-12-03,Example Customer F,700.00,Paid"
  ].join("\n");

  function parseCsv(input) {
    const text = String(input == null ? "" : input).replace(/^\uFEFF/, "");
    const rows = [];
    let row = [];
    let field = "";
    let inQuotes = false;
    for (let i = 0; i < text.length; i += 1) {
      const ch = text[i];
      if (inQuotes) {
        if (ch === '"' && text[i + 1] === '"') { field += '"'; i += 1; }
        else if (ch === '"') inQuotes = false;
        else field += ch;
      } else if (ch === '"' && field.length === 0) inQuotes = true;
      else if (ch === ",") { row.push(field); field = ""; }
      else if (ch === "\n") { row.push(field); rows.push(row); row = []; field = ""; }
      else if (ch !== "\r") field += ch;
    }
    if (inQuotes) throw new Error("This CSV has an unclosed quoted field. Export it again as a standard CSV and retry.");
    if (field.length > 0 || row.length > 0) { row.push(field); rows.push(row); }
    return rows.filter((cells) => cells.some((cell) => String(cell).trim() !== ""));
  }

  function normalizeHeader(value) {
    return String(value || "").replace(/^\uFEFF/, "").trim().toLowerCase()
      .replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  }

  function findHeader(headers, aliases) {
    for (const alias of aliases) {
      const index = headers.indexOf(alias);
      if (index !== -1) return index;
    }
    return -1;
  }

  function parseAmount(value) {
    const normalized = String(value == null ? "" : value).trim()
      .replace(/^(INR|Rs\.?)\s*/i, "").replace(/[₹$,\s]/g, "");
    if (!normalized || !/^-?(?:\d+\.?\d*|\.\d+)$/.test(normalized)) return null;
    const number = Number(normalized);
    return Number.isFinite(number) ? number : null;
  }

  function quoteCsvCell(value) {
    const text = String(value == null ? "" : value);
    return /[",\r\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
  }

  function toCsv(rows) {
    return rows.map((row) => row.map(quoteCsvCell).join(",")).join("\r\n") + "\r\n";
  }

  function analyseOrders(csvText) {
    const rows = parseCsv(csvText);
    if (rows.length < 2) throw new Error("The CSV needs a header row and at least one data row.");
    const originalHeaders = rows[0].map((cell) => String(cell).trim());
    const headers = originalHeaders.map(normalizeHeader);
    const idIndex = findHeader(headers, ["order_id", "order_number", "order_no", "invoice_id", "invoice_number", "transaction_id", "id"]);
    const dateIndex = findHeader(headers, ["order_date", "date", "created_at", "created", "invoice_date"]);
    const amountIndex = findHeader(headers, ["amount", "total", "order_total", "invoice_total", "grand_total", "net_amount", "sales"]);
    const statusIndex = findHeader(headers, ["status", "order_status", "payment_status"]);
    if (idIndex === -1 || amountIndex === -1) {
      throw new Error("Required columns not found. Include an order ID column (for example order_id) and an amount column (for example amount or total).");
    }

    const issues = [];
    const seenIds = new Set();
    const duplicateIds = new Set();
    const statusTotals = Object.create(null);
    const cleanedRows = [originalHeaders];
    let recordCount = 0;
    let totalAmount = 0;
    let validAmountCount = 0;

    for (let i = 1; i < rows.length; i += 1) {
      const raw = rows[i];
      const cells = originalHeaders.map((_, column) => String(raw[column] == null ? "" : raw[column]).trim());
      if (cells.every((cell) => cell === "")) continue;
      recordCount += 1;
      cleanedRows.push(cells);
      const rowNumber = i + 1;
      const orderId = cells[idIndex] || "";
      if (!orderId) issues.push({ row: rowNumber, field: "order ID", problem: "Missing order ID" });
      else if (seenIds.has(orderId)) {
        duplicateIds.add(orderId);
        issues.push({ row: rowNumber, field: "order ID", problem: "Duplicate ID — review before treating this as a separate order" });
      } else seenIds.add(orderId);

      if (dateIndex !== -1) {
        const date = cells[dateIndex];
        if (!date) issues.push({ row: rowNumber, field: "date", problem: "Missing date" });
        else if (!Number.isFinite(Date.parse(date))) issues.push({ row: rowNumber, field: "date", problem: "Date could not be parsed; check the original value" });
      }

      const amountText = cells[amountIndex];
      const amount = parseAmount(amountText);
      if (!amountText) issues.push({ row: rowNumber, field: "amount", problem: "Missing amount" });
      else if (amount === null) issues.push({ row: rowNumber, field: "amount", problem: "Amount is not a plain number the demo can read" });
      else {
        totalAmount += amount;
        validAmountCount += 1;
        const status = statusIndex === -1 || !cells[statusIndex] ? "Unspecified" : cells[statusIndex];
        statusTotals[status] = (statusTotals[status] || 0) + amount;
      }
    }

    const rowsWithIssues = new Set(issues.map((issue) => issue.row)).size;
    return {
      recordCount, rowsWithIssues, issueCount: issues.length,
      duplicateIds: Array.from(duplicateIds).sort(), totalAmount, validAmountCount,
      statusTotals, issues, cleanedCsv: toCsv(cleanedRows),
      currencyNote: "Amounts are summed exactly as supplied; duplicates are flagged, not removed. This is not an accounting or tax report."
    };
  }

  const api = { SAMPLE_CSV, parseCsv, parseAmount, analyseOrders, toCsv };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.NichePilotReportTool = api;

  if (root.document) root.document.addEventListener("DOMContentLoaded", function () {
    const fileInput = root.document.getElementById("csv-file");
    const runButton = root.document.getElementById("run-report");
    const sampleButton = root.document.getElementById("load-sample");
    const downloadButton = root.document.getElementById("download-clean");
    const copyButton = root.document.getElementById("copy-brief");
    const feedback = root.document.getElementById("feedback");
    const results = root.document.getElementById("results");
    const issuesBody = root.document.getElementById("issues-body");
    const statusBody = root.document.getElementById("status-body");
    let latestCsv = "";

    function formatMoney(value) {
      return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 }).format(value);
    }
    function setFeedback(message, isError) {
      feedback.textContent = message;
      feedback.className = isError ? "feedback error" : "feedback";
    }
    function renderReport(report) {
      root.document.getElementById("record-count").textContent = String(report.recordCount);
      root.document.getElementById("amount-total").textContent = formatMoney(report.totalAmount);
      root.document.getElementById("issue-count").textContent = String(report.issueCount);
      root.document.getElementById("duplicate-count").textContent = String(report.duplicateIds.length);
      root.document.getElementById("summary-note").textContent = report.currencyNote;
      statusBody.replaceChildren();
      const statuses = Object.entries(report.statusTotals).sort((a, b) => a[0].localeCompare(b[0]));
      if (!statuses.length) {
        const empty = root.document.createElement("tr");
        const cell = root.document.createElement("td");
        cell.colSpan = 2; cell.textContent = "No valid amounts available.";
        empty.appendChild(cell); statusBody.appendChild(empty);
      } else {
        for (const [status, amount] of statuses) {
          const tr = root.document.createElement("tr");
          const a = root.document.createElement("td");
          const b = root.document.createElement("td");
          a.textContent = status; b.textContent = formatMoney(amount);
          tr.append(a, b); statusBody.appendChild(tr);
        }
      }
      issuesBody.replaceChildren();
      if (!report.issues.length) {
        const tr = root.document.createElement("tr");
        const td = root.document.createElement("td");
        td.colSpan = 3; td.textContent = "No basic validation issues detected in this file.";
        tr.appendChild(td); issuesBody.appendChild(tr);
      } else {
        for (const issue of report.issues) {
          const tr = root.document.createElement("tr");
          for (const value of [issue.row, issue.field, issue.problem]) {
            const td = root.document.createElement("td");
            td.textContent = String(value); tr.appendChild(td);
          }
          issuesBody.appendChild(tr);
        }
      }
      latestCsv = report.cleanedCsv;
      downloadButton.disabled = false;
      results.hidden = false;
    }
    function runText(text, label) {
      try {
        const report = analyseOrders(text);
        renderReport(report);
        setFeedback(label + " analysed. Your file stayed in this browser; nothing was uploaded.", false);
      } catch (error) {
        results.hidden = true; downloadButton.disabled = true;
        setFeedback(error.message || "Could not read this CSV.", true);
      }
    }

    runButton.addEventListener("click", function () {
      const file = fileInput.files && fileInput.files[0];
      if (!file) { setFeedback("Choose a CSV file first, or load the sample data.", true); return; }
      if (file.size > 5 * 1024 * 1024) { setFeedback("This demo is limited to 5 MB.", true); return; }
      const reader = new FileReader();
      reader.onload = function () { runText(String(reader.result || ""), file.name); };
      reader.onerror = function () { setFeedback("The file could not be read by this browser.", true); };
      reader.readAsText(file);
    });
    sampleButton.addEventListener("click", function () {
      fileInput.value = ""; runText(SAMPLE_CSV, "Sample data");
    });
    downloadButton.addEventListener("click", function () {
      if (!latestCsv) return;
      const blob = new Blob([latestCsv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = root.document.createElement("a");
      link.href = url; link.download = "nichepilot-trimmed-report.csv";
      link.click(); URL.revokeObjectURL(url);
    });
    copyButton.addEventListener("click", async function () {
      const message = "Hi — I’m testing a small spreadsheet-report automation service. If you spend time each week cleaning exports or rebuilding a report, I can inspect a redacted sample and show a tiny example first. A limited pilot starts at ₹999 after scope is agreed: one recurring CSV report, basic validation flags, a summary, and documented steps. No file upload to my server. Any paid work and billing would be supervised by my parent/guardian. Would this be useful for a workflow you already repeat?";
      try {
        await root.navigator.clipboard.writeText(message);
        setFeedback("Intro message copied. Share it only with a trusted business contact through your parent/guardian.", false);
      } catch (_error) {
        setFeedback("Clipboard access is unavailable. The intro message is available below to copy manually.", true);
        root.document.getElementById("intro-message").hidden = false;
      }
    });
  });
}(typeof window !== "undefined" ? window : globalThis));
