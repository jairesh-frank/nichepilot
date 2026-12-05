const test = require("node:test");
const assert = require("node:assert/strict");
const { SAMPLE_CSV, parseCsv, parseAmount, analyseOrders } = require("../docs/report-tool.js");

test("parses commas, escaped quotes, and embedded newlines", () => {
  const rows = parseCsv('name,note\r\n"Ada Lovelace","Said ""hello"", then left"\r\n"Grace","two\nlines"\r\n');
  assert.deepEqual(rows, [
    ["name", "note"],
    ["Ada Lovelace", 'Said "hello", then left'],
    ["Grace", "two\nlines"],
  ]);
});

test("handles BOM and blank lines", () => {
  assert.deepEqual(parseCsv("\uFEFFid,amount\r\nA1,10\r\n\r\n"), [["id", "amount"], ["A1", "10"]]);
});

test("rejects unclosed quoted fields", () => {
  assert.throws(() => parseCsv('id,note\nA1,"unfinished'), /unclosed quoted field/i);
});

test("parses Indian currency and rejects invalid amounts", () => {
  assert.equal(parseAmount("₹ 1,250.50"), 1250.5);
  assert.equal(parseAmount("Rs. 500"), 500);
  assert.equal(parseAmount("not available"), null);
});

test("analyses sample file without deleting duplicate rows", () => {
  const report = analyseOrders(SAMPLE_CSV);
  assert.equal(report.recordCount, 7);
  assert.equal(report.totalAmount, 6250);
  assert.equal(report.validAmountCount, 6);
  assert.deepEqual(report.duplicateIds, ["NP-1002"]);
  assert.ok(report.issues.some((issue) => issue.problem.includes("Duplicate ID")));
  assert.ok(report.issues.some((issue) => issue.field === "amount" && issue.problem.includes("not a plain number")));
  assert.ok(report.issues.some((issue) => issue.field === "order ID" && issue.problem.includes("Missing")));
  assert.equal((report.cleanedCsv.match(/NP-1002/g) || []).length, 2);
});

test("accepts common alternate column names", () => {
  const report = analyseOrders('invoice number,created at,grand total,payment status\nI-1,2026-12-01,"₹1,000",Paid\n');
  assert.equal(report.recordCount, 1);
  assert.equal(report.totalAmount, 1000);
});

test("requires an ID and amount column", () => {
  assert.throws(() => analyseOrders("date,customer\n2026-12-01,Ada\n"), /Required columns not found/);
});

test("keeps supplied rows and does not silently drop duplicate transactions", () => {
  const report = analyseOrders("order_id,amount\nA,10\nA,10\nB,20\n");
  assert.equal(report.recordCount, 3);
  assert.equal(report.totalAmount, 40);
  assert.equal(report.duplicateIds.length, 1);
});

test("status totals contain valid amounts only", () => {
  const report = analyseOrders("order_id,amount,status\nA,10,Paid\nB,bad,Pending\nC,5,Paid\n");
  assert.deepEqual({ ...report.statusTotals }, { Paid: 15 });
});
