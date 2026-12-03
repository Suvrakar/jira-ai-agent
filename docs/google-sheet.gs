// Paste into the sheet's Extensions > Apps Script, then deploy as a web app.
const HEADER = ["Date", "Ticket", "Estimate (man-days)", "Agent minutes", "Review minutes", "Tests"];
const KEYS = ["date", "ticket", "estimate_man_days", "agent_minutes", "review_minutes", "tests"];

function doPost(e) {
  const row = JSON.parse(e.postData.contents);
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  if (sheet.getLastRow() === 0) sheet.appendRow(HEADER);
  sheet.appendRow(KEYS.map(key => row[key]));
  return ContentService.createTextOutput(JSON.stringify({ ok: true }))
    .setMimeType(ContentService.MimeType.JSON);
}
