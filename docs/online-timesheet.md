# Online timesheet

After you approve a run, the agent writes the local `timesheet.xlsx` and can also
send the same row to Excel Online, Google Sheets or both. Each address is a
secret: put it only in `.env`.

The row is sent as JSON:

```json
{"date": "2026-12-03", "ticket": "ABC-123", "estimate_man_days": 2.0,
 "agent_minutes": 12.5, "review_minutes": 15.0, "tests": "passed"}
```

## Excel Online (Power Automate)

1. In OneDrive or SharePoint, create an Excel workbook. Type these headings in row
   1: `Date`, `Ticket`, `Estimate (man-days)`, `Agent minutes`, `Review minutes`,
   `Tests`. Select them and choose **Insert > Table** ("My table has headers").
2. At make.powerautomate.com choose **Create > Instant cloud flow**, with the
   trigger **When a Teams webhook request is received**. Set *Who can trigger* to
   **Anyone**.
3. Add the action **Excel Online (Business) > Add a row into a table** and pick the
   workbook and table.
4. In each column's box, choose **Expression** and enter:

   | Column | Expression |
   |---|---|
   | Date | `triggerBody()?['date']` |
   | Ticket | `triggerBody()?['ticket']` |
   | Estimate (man-days) | `triggerBody()?['estimate_man_days']` |
   | Agent minutes | `triggerBody()?['agent_minutes']` |
   | Review minutes | `triggerBody()?['review_minutes']` |
   | Tests | `triggerBody()?['tests']` |

5. **Save**, copy the trigger's HTTP URL and set `EXCEL_WEBHOOK_URL=` in `.env`.

The flow only says it accepted the request. If a row is missing, open the flow's
run history.

## Google Sheets (Apps Script)

1. Create a Google Sheet. Open **Extensions > Apps Script**.
2. Replace the code with [google-sheet.gs](google-sheet.gs) and save.
3. **Deploy > New deployment > Web app**. *Execute as*: **Me**. *Who has access*:
   **Anyone**. Authorise it when asked.
4. Copy the web app URL (it ends in `/exec`) to `GSHEET_WEBHOOK_URL=` in `.env`.

After editing the script, publish a new version under **Manage deployments**. A
company Google Workspace may not allow access for "Anyone".
