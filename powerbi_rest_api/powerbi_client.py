"""
Power BI REST API Client — Service Principal Authentication

This template authenticates using a service principal (app registration)
and provides helpers to:
  - List workspaces the service principal has access to
  - List reports in a workspace
  - Export report data (pages / visuals) via the Export API
  - Execute DAX queries against a dataset via the Execute Queries API

Requirements: see requirements.txt
Configuration: copy .env.example → .env and fill in your values
"""

import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Configuration — loaded from .env
# ---------------------------------------------------------------------------

TENANT_ID     = os.environ["POWERBI_TENANT_ID"]
CLIENT_ID     = os.environ["POWERBI_CLIENT_ID"]
CLIENT_SECRET = os.environ["POWERBI_CLIENT_SECRET"]

# IDs you want to work with (can also be passed as arguments to each function)
DEFAULT_WORKSPACE_ID = os.getenv("POWERBI_WORKSPACE_ID", "")
DEFAULT_REPORT_ID    = os.getenv("POWERBI_REPORT_ID", "")
DEFAULT_DATASET_ID   = os.getenv("POWERBI_DATASET_ID", "")

# OAuth / API constants
AUTHORITY_URL  = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
PBI_SCOPE      = "https://analysis.windows.net/powerbi/api/.default"
PBI_BASE_URL   = "https://api.powerbi.com/v1.0/myorg"


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def get_access_token() -> str:
    """
    Obtain a bearer token from Azure AD using client-credentials flow.
    Returns the raw access token string.
    """
    payload = {
        "grant_type":    "client_credentials",
        "client_id":     CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope":         PBI_SCOPE,
    }
    response = requests.post(AUTHORITY_URL, data=payload, timeout=30)
    response.raise_for_status()
    return response.json()["access_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---------------------------------------------------------------------------
# Workspaces
# ---------------------------------------------------------------------------

def list_workspaces(token: str) -> list[dict]:
    """
    Return all workspaces (groups) the service principal can see.
    Requires the service principal to be added as a workspace member.
    """
    url = f"{PBI_BASE_URL}/groups"
    response = requests.get(url, headers=auth_headers(token), timeout=30)
    response.raise_for_status()
    return response.json().get("value", [])


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def list_reports(token: str, workspace_id: str = DEFAULT_WORKSPACE_ID) -> list[dict]:
    """Return all reports in the given workspace."""
    url = f"{PBI_BASE_URL}/groups/{workspace_id}/reports"
    response = requests.get(url, headers=auth_headers(token), timeout=30)
    response.raise_for_status()
    return response.json().get("value", [])


def get_report(token: str, report_id: str, workspace_id: str = DEFAULT_WORKSPACE_ID) -> dict:
    """Return metadata for a single report."""
    url = f"{PBI_BASE_URL}/groups/{workspace_id}/reports/{report_id}"
    response = requests.get(url, headers=auth_headers(token), timeout=30)
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------------
# Export Report to File  (PDF / PPTX / PNG per page)
# ---------------------------------------------------------------------------

def export_report(
    token: str,
    report_id: str,
    workspace_id: str = DEFAULT_WORKSPACE_ID,
    export_format: str = "PDF",         # "PDF" | "PPTX" | "PNG"
    pages: list[str] | None = None,     # None = all pages
    poll_interval_seconds: int = 5,
    timeout_seconds: int = 300,
) -> bytes:
    """
    Trigger an export job and poll until it completes.
    Returns the raw file bytes of the exported report.

    `pages` is a list of report page names, e.g. ["ReportSection1"].
    Leave as None to export all pages.
    """
    url = f"{PBI_BASE_URL}/groups/{workspace_id}/reports/{report_id}/ExportTo"

    body: dict = {"format": export_format}
    if pages:
        body["powerBIReportConfiguration"] = {
            "pages": [{"pageName": p} for p in pages]
        }

    # 1. Start the export job
    response = requests.post(url, json=body, headers=auth_headers(token), timeout=30)
    response.raise_for_status()
    export_id = response.json()["id"]
    print(f"Export job started: {export_id}")

    # 2. Poll for completion
    status_url = f"{PBI_BASE_URL}/groups/{workspace_id}/reports/{report_id}/exports/{export_id}"
    elapsed = 0
    while elapsed < timeout_seconds:
        time.sleep(poll_interval_seconds)
        elapsed += poll_interval_seconds
        status_resp = requests.get(status_url, headers=auth_headers(token), timeout=30)
        status_resp.raise_for_status()
        status = status_resp.json()["status"]
        print(f"  status={status} ({elapsed}s elapsed)")
        if status == "Succeeded":
            break
        if status in ("Failed", "Cancelled"):
            raise RuntimeError(f"Export job {export_id} ended with status: {status}")

    else:
        raise TimeoutError(f"Export job {export_id} did not complete within {timeout_seconds}s")

    # 3. Download the file
    file_url = f"{status_url}/file"
    file_resp = requests.get(file_url, headers=auth_headers(token), timeout=120)
    file_resp.raise_for_status()
    return file_resp.content


# ---------------------------------------------------------------------------
# Execute DAX Queries against a Dataset
# ---------------------------------------------------------------------------

def execute_dax_query(
    token: str,
    dax_query: str,
    dataset_id: str = DEFAULT_DATASET_ID,
    workspace_id: str = DEFAULT_WORKSPACE_ID,
) -> list[dict]:
    """
    Run a DAX query against a dataset and return the rows as a list of dicts.

    Example DAX:
        EVALUATE SUMMARIZECOLUMNS('Date'[Year], "Total Sales", [Total Sales Amount])

    Requires the dataset to have 'Build' permission granted to the service principal,
    and the Execute Queries API must be enabled in the Power BI tenant settings.
    """
    url = f"{PBI_BASE_URL}/groups/{workspace_id}/datasets/{dataset_id}/executeQueries"
    body = {
        "queries": [{"query": dax_query}],
        "serializerSettings": {"includeNulls": True},
    }
    response = requests.post(url, json=body, headers=auth_headers(token), timeout=60)
    response.raise_for_status()

    results = response.json()["results"][0]["tables"][0]
    rows = results.get("rows", [])
    return rows


# ---------------------------------------------------------------------------
# Example usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    token = get_access_token()
    print("Token acquired.\n")

    # --- List workspaces ---
    workspaces = list_workspaces(token)
    print("Workspaces:")
    for ws in workspaces:
        print(f"  {ws['id']}  {ws['name']}")

    print()

    # --- List reports in the configured workspace ---
    if DEFAULT_WORKSPACE_ID:
        reports = list_reports(token)
        print(f"Reports in workspace {DEFAULT_WORKSPACE_ID}:")
        for r in reports:
            print(f"  {r['id']}  {r['name']}")

    print()

    # --- Export a report to PDF ---
    if DEFAULT_WORKSPACE_ID and DEFAULT_REPORT_ID:
        pdf_bytes = export_report(
            token,
            report_id=DEFAULT_REPORT_ID,
            workspace_id=DEFAULT_WORKSPACE_ID,
            export_format="PDF",
        )
        out_path = "report_export.pdf"
        with open(out_path, "wb") as f:
            f.write(pdf_bytes)
        print(f"Report exported to {out_path} ({len(pdf_bytes):,} bytes)")

    print()

    # --- Run a DAX query ---
    if DEFAULT_WORKSPACE_ID and DEFAULT_DATASET_ID:
        rows = execute_dax_query(
            token,
            dax_query="EVALUATE ROW(\"Count\", COUNTROWS(Sales))",
        )
        print("DAX query result:")
        for row in rows:
            print(f"  {row}")
