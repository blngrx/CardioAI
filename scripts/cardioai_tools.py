#!/usr/bin/env python3
"""CardioAI local MCP server and CLI. No model/API key or cloud service is used."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request


def data_dir():
    if os.environ.get('CARDIOAI_DATA'):
        return Path(os.environ['CARDIOAI_DATA'])
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/CardioAI'
    if sys.platform == 'win32':
        return Path(os.environ.get('APPDATA', Path.home() / 'AppData/Roaming')) / 'CardioAI'
    return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'CardioAI'


def call(path, data=None):
    try:
        connection = json.loads((data_dir() / 'connection.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ValueError('Open CardioAI 2.4.8 or later on this computer first.') from None
    url, token = connection.get('url', ''), connection.get('token', '')
    if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}', url) or not re.fullmatch('[a-f0-9]{64}', token):
        raise ValueError('Invalid local CardioAI connection file')
    headers = {'Content-Type': 'application/json', 'Origin': url, 'X-ECG-Token': token}
    request = urllib.request.Request(url + path, data=None if data is None else json.dumps(data).encode(), headers=headers)
    # Never use proxy environment variables or follow redirects with patient data/token.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            message = json.load(exc).get('error', 'CardioAI rejected the request')
        except ValueError:
            message = 'CardioAI rejected the request'
        raise ValueError(message) from None
    except OSError:
        raise ValueError('CardioAI is not responding. Open or restart the app.') from None


def file_payload(path):
    file = Path(path).expanduser()
    if not file.is_file():
        raise ValueError('ECG file not found')
    with file.open('rb') as stream:
        blob = stream.read(72982)
    if len(blob) not in (39381, 72981):
        raise ValueError('Unsupported ECG301 file size')
    return dict(filename=file.name, record=base64.b64encode(blob).decode('ascii'))


def list_patients():
    """List existing patient IDs, names, date of birth and device age. Read only."""
    return call('/api/store/patients')


def list_records(patient_id: str):
    """List ECG dates, hashes, device demographics and measurements for an existing patient."""
    if not re.fullmatch('[a-f0-9]{32}', patient_id):
        raise ValueError('Invalid patient ID')
    records = call('/api/store/patients/' + patient_id + '/records')
    keys = ('id', 'patientId', 'fileName', 'recordedAt', 'sha256', 'devicePatient', 'measurements')
    return [{k: r.get(k) for k in keys} for r in records]


def inspect_ecg(path: str):
    """Read a local/USB ECG301 file, returning date, device name, entered age and SHA-256. Saves nothing."""
    return call('/api/tools/inspect-ecg', file_payload(path))


def import_ecg(path: str, patient_id: str, expected_sha256: str):
    """Add a reviewed file ONLY to the specified existing patient. Inspect first, supply its SHA-256.

    Never creates a patient. Duplicate imports do not add another ECG. Requires user intent
    identifying the file and existing patient; do not guess between similar names.
    """
    return call('/api/tools/import-ecg', dict(file_payload(path), patient_id=patient_id, expected_sha256=expected_sha256))


def refresh_demographics(path: str, patient_id: str, expected_sha256: str):
    """Read age from the original file of an ALREADY imported ECG matching SHA-256.

    Updates device demographics only, preserves DOB, notes, AI results and signal;
    creates no patients or ECGs. Use when the user requests automatic age recovery.
    """
    return call('/api/tools/refresh-demographics', dict(file_payload(path), patient_id=patient_id, expected_sha256=expected_sha256))


TOOLS = {f.__name__: f for f in (list_patients, list_records, inspect_ecg, import_ecg, refresh_demographics)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tool', choices=TOOLS)
    parser.add_argument('--arguments', default='{}', help='JSON object for CLI mode')
    args = parser.parse_args()
    if args.tool:
        try:
            print(json.dumps(TOOLS[args.tool](**json.loads(args.arguments)), ensure_ascii=False))
        except (ValueError, TypeError) as exc:
            parser.exit(1, str(exc) + '\n')
        return
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations
    server = FastMCP('CardioAI', instructions='Local CardioAI patient tools. Select an existing patient ID explicitly. Inspect files before import. Device age is entered data, not DOB or a clinical measurement.')
    for name, function in TOOLS.items():
        server.add_tool(function, annotations=ToolAnnotations(readOnlyHint=name in ('list_patients', 'list_records', 'inspect_ecg'),
                       destructiveHint=False, idempotentHint=True, openWorldHint=False))
    server.run(transport='stdio')


if __name__ == '__main__':
    main()
