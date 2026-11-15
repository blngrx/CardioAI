# Direct local connection (2.4.8)

The optional MCP server lets an AI client use CardioAI without clicking its window.
It uses the running application's authenticated loopback API, its normal data folder,
and the same storage lock. No OpenAI API key or model service is required.

Install the optional dependency in a virtual environment:

```sh
python3 -m venv .venv-tools
.venv-tools/bin/pip install -r requirements-tools.txt
codex mcp add cardioai -- /absolute/path/CardioAI/.venv-tools/bin/python /absolute/path/CardioAI/scripts/cardioai_tools.py
```

On Windows use `.venv-tools\Scripts\python.exe` and absolute Windows paths.
Open CardioAI 2.4.8 or later before calling a tool. The client discovers the random
port from `connection.json` in the application data directory. On macOS/POSIX this
file is created with mode 0600 and contains a session token; do not share or commit it.
`CARDIOAI_DATA` can select another installation's data directory.

Tools:

| Tool | Result |
| --- | --- |
| `list_patients` | Existing patients with stable IDs and demographics |
| `list_records(patient_id)` | ECG dates, hashes, device demographics and measurements |
| `inspect_ecg(path)` | Validate a local/USB file and read its metadata and SHA-256; no writes |
| `import_ecg(path, patient_id, expected_sha256)` | Add only to the selected existing patient; no patient creation |
| `refresh_demographics(path, patient_id, expected_sha256)` | Recover age for an existing ECG whose original file hash matches |

Inspect first, identify the intended existing patient explicitly, then import using
the returned SHA-256. If the file changed, the import fails. Repeated imports return
`duplicate`. A file already stored only under another patient is rejected. The tools
cannot delete ECGs, create patients, merge patients or modify a verified birth date.
The UI and exchange-folder workflows retain their existing patient-creation behavior.

The same interface works immediately from a terminal without the MCP dependency:

```sh
python3 scripts/cardioai_tools.py --tool list_patients
python3 scripts/cardioai_tools.py --tool inspect_ecg --arguments '{"path":"/Volumes/USB/data/record"}'
```

The local client does not follow redirects or use HTTP proxies. Its tools can read
the exact local ECG path supplied by the caller; only recognized file sizes are sent
to the app. Medical information returned to an AI client becomes part of that client's
context. This is a local connection, not a public network endpoint.

## Age from device files

Previously the app decoded only text patient fields and required a date of birth
to display age. Observed ECG301 files contain a little-endian integer at bytes 61–62
and a marker `4` at byte 63. Available files contain 25, 63 and 65 in this position,
consistent with operator-entered age; this interpretation has not been manufacturer
verified. Only values 1–120 with this marker are accepted. Unknown units/zero/invalid
values remain unknown. Sex is not inferred from unexplained header bytes.

Age is stored with its source, decoding status and ECG date, independently of DOB.
It is shown as an age entered on the device at that date. Each ECG retains its own
age, including contradictory values; a later import of an older ECG cannot overwrite
the latest displayed device age. When present, DOB always takes priority for age
calculation, including at the date of each ECG. No birthday is fabricated from age.
Reports using device age carry an explicit decoding limitation. Earlier imports can
recover the field with `refresh_demographics`; their ECG signal, AI results, notes,
dates and IDs are preserved. No private ECG files are included in the repository.
