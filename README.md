# AI-Powered MCP File Organizer

An AI-powered filesystem automation server built using Python, Model Context Protocol (MCP) and Google Gemini. It organizes files using hybrid classification, detects duplicate content and provides controlled file operations through duplicate-aware human approval, plan validation, activity logging, rollback and Undo.

## Overview

Downloads folders often contain a mixture of documents, images, spreadsheets, source code and files with unfamiliar extensions. This project provides an MCP-based solution that allows an AI application to inspect and organize files through standardized tools without giving the model unrestricted filesystem access.

The server exposes **13 MCP tools** and operates within a dedicated `sandbox-downloads` directory. File movements are separated into planning and execution, with explicit human confirmation required before execution.

## Features

- **Filesystem inspection:** List and count root-level files or recursively scan files and retrieve metadata.
- **Rule-based classification:** Categorize files using predefined extension mappings.
- **AI-powered classification:** Use Gemini to classify unfamiliar or missing extensions based on filenames, with response validation, in-memory caching and fallback to `Others`.
- **Duplicate detection:** Identify identical non-empty files using chunk-based SHA-256 hashing without deleting or modifying them.
- **Duplicate-aware organization preview:** Generate a movement plan, required directories, destination conflicts and relevant duplicate groups with their SHA-256 hashes and file paths without moving files.
- **Human-in-the-loop approval:** Request explicit confirmation through MCP elicitation before executing organization or Undo operations. Display proposed movements and duplicate warnings directly on the organization approval screen.
- **Plan validation:** Use unique plan IDs, SHA-256 digests, five-minute expiry, filesystem metadata snapshots and duplicate revalidation to detect stale or modified organization plans.
- **Controlled file movement:** Validate paths, check destination conflicts and attempt rollback if execution fails.
- **Persistent activity logging:** Record successful organization and Undo operations in a JSON activity log.
- **Undo:** Restore the latest eligible organization operation after verifying file hashes, destination availability and human approval.
- **Double execution and double Undo protection:** Reject repeated execution of completed plans and repeated reversal of successfully logged operations.
- **Automated testing:** Use Python's `unittest`, temporary directories and mocked responses to test functionality and approval workflows.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core server and filesystem operations |
| MCP / FastMCP | Standardized tool exposure and communication |
| Google Gemini API | Semantic filename classification |
| Pydantic | Structured approval input validation |
| pathlib | Filesystem path handling |
| hashlib / hmac | SHA-256 hashing and digest comparison |
| JSON | Persistent activity logs |
| python-dotenv | Environment configuration |
| unittest / unittest.mock | Automated testing |
| MCP Inspector | Interactive tool testing |
| Antigravity | MCP-compatible development host |
| uv | Python tooling and development commands |

## Architecture

```mermaid
flowchart TD
    U[User] --> H[MCP Host / Inspector]
    H <--> C[MCP Client]
    C <--> S[Python FastMCP Server]
    S --> F[Authorized Sandbox]
    S --> R[Rule-based Classifier]
    S --> G[Gemini API - Optional]
    S --> D[SHA-256 Duplicate Detection]
    D --> P[Plan Validation and Approval]
    S --> P
    P --> F
    S --> L[JSON Activity Log]
    L --> N[Undo Workflow]
    N --> F
```

The MCP host discovers the available tools and sends tool requests through its MCP client. The server validates inputs and performs the requested operation. Gemini is used only when AI-assisted classification is explicitly selected and a filename cannot be categorized using the extension rules.

## Project Structure

```text
ai-powered-mcp-file-organizer/
├── mcp-file-organizer/
│   ├── server.py
│   ├── tests/
│   │   └── test_server.py
│   └── activity_log.json       # Generated at runtime
├── sandbox-downloads/         # Authorized filesystem root
├── screenshots/               # Project demonstrations
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

The local `.env`, `.venv`, Python cache and runtime activity logs should not be committed.

## Installation and Setup

### Prerequisites

- Python 3.10 or later (use a version supported by the pinned dependencies)
- Git
- Node.js and npm/npx for MCP Inspector
- A Gemini API key for optional AI classification
- An MCP-compatible host for agent integration (optional)

### 1. Clone the repository

```bash
git clone https://github.com/PurusharthRana/ai-powered-mcp-file-organizer.git
cd ai-powered-mcp-file-organizer
```

### 2. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
python -m pip check
```

The project uses the FastMCP API from the MCP Python SDK 1.x series. Use the versions recorded in `requirements.txt` rather than upgrading the SDK independently.

### 4. Configure environment variables

Copy `.env.example` to `.env` in the repository root. Set:

```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

Use a Gemini model available to your API key. Rule-based functionality works without a Gemini API key; unknown files fall back to `Others` when no client is configured.

### 5. Prepare the sandbox

Ensure `sandbox-downloads` exists at the repository root. Add synthetic sample files for testing. Do not use important personal files for initial demonstrations.

### 6. Start MCP Inspector

From the repository root, with the virtual environment activated:

```bash
cd mcp-file-organizer
mcp dev server.py
```

If the development launcher does not pick up installed dependencies, start Inspector with the virtual environment's Python executable explicitly (Windows PowerShell, from the repository root):

```powershell
npx @modelcontextprotocol/inspector .\.venv\Scripts\python.exe .\mcp-file-organizer\server.py
```

Connect in Inspector, list the tools and test the workflow below. For approval-based tools, use a client that supports MCP elicitation.

### 7. Connect to an MCP host (optional)

Example local stdio configuration for a compatible host on Windows. Replace both absolute paths with your actual installation paths:

```json
{
  "mcpServers": {
    "file-organizer": {
      "command": "D:/project-mcp-file-organizer/.venv/Scripts/python.exe",
      "args": ["D:/project-mcp-file-organizer/mcp-file-organizer/server.py"]
    }
  }
}
```

Host configuration formats and elicitation support vary. If the host cannot request human confirmation, use MCP Inspector for the approval workflow; do not bypass approval.

## Available MCP Tools

| Tool | Description |
|---|---|
| `list_files()` | List files directly inside the authorized root |
| `count_files()` | Count root-level files |
| `scan_files()` | Recursively scan files and return metadata |
| `categorize_files()` | Categorize files using extension rules |
| `intelligent_categorize_files()` | Use rules and optional Gemini classification |
| `find_duplicates()` | Identify duplicate non-empty file content |
| `preview_organization(use_ai=False)` | Generate a proposed organization plan with relevant duplicate groups |
| `get_plan_status(plan_id)` | Retrieve plan status and metadata |
| `reject_organization_plan(plan_id)` | Cancel a pending or approved plan |
| `execute_organization(plan_id, expected_digest)` | Execute a validated plan after duplicate-aware trusted human approval |
| `get_activity_log(limit=100)` | Retrieve recent activity events, newest first |
| `preview_undo()` | Preview reversal of the latest eligible operation |
| `undo_last_operation(undo_id, expected_digest)` | Restore files after validation and explicit approval |

## File Classification

The server supports Documents, Images, Spreadsheets, Presentations, Archives, Videos, Audio, Code and Others.

| Filename | Category | Classification method |
|---|---|---|
| `resume.pdf` | Documents | Rule-based |
| `photo.jpg` | Images | Rule-based |
| `expenses.xlsx` | Spreadsheets | Rule-based |
| `app.py` | Code | Rule-based |
| `family_vacation_picture.unknown` | Images | Possible AI result |
| `meeting_notes` | Documents | Possible AI result |
| `xyz123.abc` | Others | Fallback |

Known extensions bypass Gemini. For unknown extensions, the AI receives the filename and classification instructions, not the file contents. Its output is checked against an allowlist. Results are cached during the server session. API failures or invalid responses fall back to `Others`. AI predictions are not guaranteed to be correct.

## Example Workflow

### 1. Inspect and preview

Call `scan_files()` and then `preview_organization()` with `use_ai` set to `true` or `false`.

Example proposed movements:

```text
notes.txt       -> Documents/notes.txt
photo.jpg       -> Images/photo.jpg
expenses.xlsx   -> Spreadsheets/expenses.xlsx
```

The preview returns a plan ID, plan digest, expiry time, moves, conflicts and relevant duplicate groups with their SHA-256 hashes and relative file paths. No files are moved at this stage.

### 2. Approve and execute

Call `execute_organization` with the exact `plan_id` and `plan_digest` from the preview (pass the digest as `expected_digest`).

The elicitation dialog displays proposed file movements, duplicate content warnings, relevant duplicate groups, plan ID and plan digest. Users can review this information before approving or rejecting the organization plan.

Confirm the operation and enter the exact plan ID. Conflicting, expired, modified or unapproved plans are rejected. Duplicate information is revalidated before execution to detect changes since the preview.

All duplicate copies are preserved, and no files are automatically deleted.

### 3. Inspect activity

Call `get_activity_log()` to inspect the recorded operation. Successful organization events include original and destination paths, file hashes and created directories.

### 4. Undo

Call `preview_undo()` to obtain an Undo ID and digest. Call `undo_last_operation` with that `undo_id` and the `undo_digest` as `expected_digest`. In the approval dialog, enter the **Undo ID** in the `plan_id` field. Files are restored only after integrity and destination checks. Operations already successfully undone are excluded from future Undo previews.

## Security and Reliability

| Mechanism | Purpose |
|---|---|
| Authorized sandbox | Restrict operations to the configured directory |
| Path validation | Reject traversal, absolute paths and unsafe symbolic links during movement |
| Human approval | Prevent the model from granting its own approval through tool arguments |
| Duplicate-aware approval | Display duplicate groups and file paths before authorizing movements |
| Plan digest | Detect changes to planned operations and duplicate information |
| Duplicate revalidation | Detect changes in relevant duplicate groups before execution |
| Metadata snapshot | Detect source size, modification time and destination-existence changes |
| Plan expiry | Limit the lifetime of pending plans to 300 seconds |
| Destination checks | Avoid overwriting existing files during normal execution |
| SHA-256 file hashes | Detect duplicate content and verify files before Undo |
| Rollback | Attempt to reverse partial file movements on failure |
| Activity log | Provide an audit trail and support eligible Undo operations |
| Environment variables | Keep API credentials outside source code |

These are application-level safeguards, not an operating-system security boundary. MCP tool annotations are descriptive hints, not authorization controls.

## Testing

Run the test suite from the repository root:

```powershell
python -m unittest discover -s mcp-file-organizer/tests -v
```

The test suite covers scanning, categorization, organization previews, destination conflicts, plan expiry, digest validation, trusted approval, elicitation and repeated execution protection. The extended tests target duplicate detection, mocked Gemini responses, activity logging, Undo and simulated rollback failures.

All 37 existing unit tests passed after integrating duplicate-aware approval. Duplicate groups in organization previews and duplicate warnings in the human approval popup have also been manually verified.

Use temporary sandboxes and isolated activity logs to avoid modifying demonstration files. Mock external API calls to avoid consuming Gemini quota.

## Project Demonstration

### 1. MCP Tools
![MCP Tools](screenshots/mcp-tools.png)

### 2. AI-Powered Classification
![AI Classification](screenshots/ai-classification.png)

### 3. SHA-256 Duplicate Detection
![Duplicate Detection](screenshots/duplicate-detection.png)

### 4. Duplicate-Aware Organization Preview
![Organization Preview](screenshots/organization-preview.png)

### 5. Duplicate-Aware Human-in-the-Loop Approval
![Human Approval](screenshots/human-approval.png)

### 6. Successful Organization Execution
![Execution Result](screenshots/execution-result.png)

### 7. Successful Undo Operation
![Undo Result](screenshots/undo-result.png)

### 8. Automated Testing
![Unit Test Results](screenshots/unit-tests.png)

## Limitations and Future Improvements

- AI classification is filename-based and may misclassify ambiguous files; filenames are sent to Gemini when AI classification is enabled.
- Pending plans and classification cache are in-memory and do not survive server restarts.
- Undo depends on successfully recorded activity events and unchanged file contents; legacy entries without hashes are skipped.
- Organization may succeed even if activity logging fails. Such an operation may not be available for Undo.
- Rollback is best-effort, not a crash-safe filesystem transaction. Concurrent modifications and cross-platform filesystem edge cases require further hardening.
- Duplicate detection currently informs the user during approval, but individual duplicate files cannot yet be selectively approved or skipped.
- Approval message formatting depends on the MCP client's rendering capabilities.
- Future improvements include selective duplicate organization, dedicated duplicate-aware approval tests, durable transactional logging, concurrency controls, stronger filesystem isolation, configurable categories and a graphical interface.

## Author

**Purusharth Rana**

B.Tech in Information Technology, IIIT Una

Built as part of a hands-on AI Agent Development learning journey, with a focus on MCP integration and controlled AI-powered automation.
