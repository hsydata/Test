# Power BI REST API Template — Service Principal

A Python template for authenticating to the Power BI REST API using a **service principal** (Azure AD app registration) and pulling data from reports and datasets.

---

## What's included

| File | Purpose |
|---|---|
| `powerbi_client.py` | Main template — auth, list workspaces/reports, export reports, run DAX queries |
| `.env.example` | Config template — copy to `.env` and fill in your values |
| `requirements.txt` | Python dependencies |

---

## Setup guide

### Step 1 — Register an app in Azure AD

1. Go to [portal.azure.com](https://portal.azure.com) → **Azure Active Directory** → **App registrations** → **New registration**.
2. Give it a name (e.g. `powerbi-api-client`), leave the redirect URI blank, and click **Register**.
3. Note down:
   - **Directory (tenant) ID** → `POWERBI_TENANT_ID`
   - **Application (client) ID** → `POWERBI_CLIENT_ID`
4. Go to **Certificates & secrets** → **New client secret**. Copy the generated value immediately → `POWERBI_CLIENT_SECRET`.

### Step 2 — Grant the app Power BI API permissions

1. In your app registration, go to **API permissions** → **Add a permission** → **Power BI Service**.
2. Select **Application permissions** (not delegated) and add:
   - `Workspace.Read.All` (to list workspaces and reports)
   - `Report.ReadWrite.All` or `Report.Read.All` (to export reports)
   - `Dataset.ReadWrite.All` or `Dataset.Read.All` (to run DAX queries)
3. Click **Grant admin consent for [your tenant]**.

> **Note:** Application permissions require admin consent. Ask your Microsoft 365 / Azure AD admin if you cannot grant consent yourself.

### Step 3 — Enable service principal access in Power BI tenant settings

1. Open the **Power BI admin portal**: `app.powerbi.com` → ⚙️ Settings → **Admin portal**.
2. Go to **Tenant settings** → **Developer settings**.
3. Enable **"Allow service principals to use Power BI APIs"**.
4. You can restrict this to a specific security group if needed.

### Step 4 — Add the service principal to your workspace

1. Open your Power BI workspace → **Manage access**.
2. Click **Add people or groups** and search for your app registration name.
3. Assign at minimum the **Viewer** role. Use **Contributor** or higher if you need write access.
4. Note the **workspace ID** from the URL: `app.powerbi.com/groups/{WORKSPACE_ID}/...` → `POWERBI_WORKSPACE_ID`.

### Step 5 — Find your report and dataset IDs

- **Report ID**: open the report in the browser — the URL contains `.../reports/{REPORT_ID}/...`.
- **Dataset ID**: go to workspace → **Datasets** → click the three-dot menu on your dataset → **Settings** — the URL contains `...datasets/{DATASET_ID}`.

### Step 6 — Configure and run

```bash
# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env with your tenant ID, client ID, client secret, workspace/report/dataset IDs

# Run the example
python powerbi_client.py
```

---

## API reference — function summary

### `get_access_token() → str`
Fetches a bearer token using the client-credentials OAuth flow. Call this first and pass the token to all other functions.

### `list_workspaces(token) → list[dict]`
Returns all workspaces the service principal has access to.

### `list_reports(token, workspace_id) → list[dict]`
Returns all reports in a workspace.

### `get_report(token, report_id, workspace_id) → dict`
Returns metadata (name, embed URL, dataset ID, etc.) for a single report.

### `export_report(token, report_id, workspace_id, export_format, pages) → bytes`
Exports a report as **PDF**, **PPTX**, or **PNG** (per page). Polls until the async job completes, then returns the raw file bytes.

```python
pdf_bytes = export_report(token, report_id="...", export_format="PDF")
with open("report.pdf", "wb") as f:
    f.write(pdf_bytes)
```

### `execute_dax_query(token, dax_query, dataset_id, workspace_id) → list[dict]`
Runs a DAX query against a dataset and returns rows as a list of dicts.

```python
rows = execute_dax_query(
    token,
    dax_query="EVALUATE SUMMARIZECOLUMNS('Date'[Year], \"Sales\", [Total Sales])",
)
```

> **Prerequisite:** The *"Execute Queries REST API"* tenant setting must be enabled in the Power BI admin portal.

---

## Troubleshooting

| Error | Likely cause |
|---|---|
| `401 Unauthorized` | Token expired, wrong scope, or admin consent not granted |
| `403 Forbidden` | Service principal not added to the workspace, or tenant setting not enabled |
| `404 Not Found` | Wrong workspace/report/dataset ID |
| `Export job ended with status: Failed` | Report uses features not supported by Export API (e.g. live connections to some sources) |
| DAX query returns empty | Dataset not loaded / wrong dataset ID |

---

## Security notes

- Never commit your `.env` file. Add it to `.gitignore`.
- Rotate the client secret regularly via Azure AD → App registrations → Certificates & secrets.
- Prefer scoping the service principal to a dedicated security group rather than enabling it tenant-wide.
