import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from deepecg_local_server import LocalServer
from test_folder_worker import synthetic


class DirectToolsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.server = LocalServer(0, self.root)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.patient = dict(id='a' * 32, surname='Synthetic', birthDate='1963-04-17', sex=None)
        self.server.store.save_patient(self.patient)
        path = self.root / 'synthetic'
        synthetic(path)
        raw = bytearray(path.read_bytes())
        raw[61:64] = bytes([63, 0, 4])
        self.payload = dict(filename='synthetic', record=base64.b64encode(raw).decode(),
                            patient_id=self.patient['id'], expected_sha256=hashlib.sha256(raw).hexdigest())

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def post(self, suffix, body=None, token=True):
        headers = {'Origin': self.base, 'Content-Type': 'application/json'}
        if token:
            headers['X-ECG-Token'] = self.server.token
        req = urllib.request.Request(self.base + '/api/tools/' + suffix,
            data=json.dumps(body or self.payload).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    def test_import_and_duplicate_never_create_a_patient(self):
        status, preview = self.post('inspect-ecg')
        self.assertEqual(status, 200)
        self.assertEqual(preview['devicePatient']['age']['years'], 63)
        self.assertEqual(self.server.store.list_records(self.patient['id']), [])
        status, result = self.post('import-ecg')
        self.assertEqual((status, result['status']), (200, 'imported'))
        self.assertEqual(result['patient']['birthDate'], '1963-04-17')
        self.assertEqual(self.post('import-ecg')[1]['status'], 'duplicate')
        self.assertEqual(len(self.server.store.list_records(self.patient['id'])), 1)
        self.assertEqual(len(self.server.store.list_patients()), 1)

    def test_bad_auth_changed_file_missing_patient_and_other_owner_do_not_write(self):
        self.assertEqual(self.post('import-ecg', token=False)[0], 403)
        self.assertEqual(self.post('import-ecg', dict(self.payload, expected_sha256='bad'))[0], 400)
        self.assertEqual(self.post('import-ecg', dict(self.payload, patient_id='b' * 32))[0], 400)
        self.assertEqual(self.post('import-ecg', dict(self.payload, patient_id='../x'))[0], 400)
        self.assertEqual(self.server.store.list_records(self.patient['id']), [])
        self.post('import-ecg')
        self.server.store.save_patient(dict(id='b' * 32, surname='Other'))
        self.assertEqual(self.post('import-ecg', dict(self.payload, patient_id='b' * 32))[0], 400)
        self.assertEqual(self.server.store.list_records('b' * 32), [])

    def test_refresh_only_matching_existing_ecg_preserves_notes_and_ai(self):
        self.assertEqual(self.post('refresh-demographics')[0], 400)
        self.post('import-ecg')
        [record] = self.server.store.list_records(self.patient['id'])
        record.update(notes='Keep', ai={'existing': [1, 2]}, devicePatient={'label': 'Legacy'})
        self.server.store.save_record(record)
        status, result = self.post('refresh-demographics')
        self.assertEqual((status, result['status']), (200, 'metadata_updated'))
        [saved] = self.server.store.list_records(self.patient['id'])
        for field in ('signal', 'notes', 'ai', 'createdAt', 'recordedAt'):
            self.assertEqual(saved[field], record[field])
        self.assertEqual(saved['devicePatient']['age']['years'], 63)

    def test_connection_file_is_local_and_private(self):
        connection = self.root / 'connection.json'
        self.assertEqual(json.loads(connection.read_text())['url'], self.base)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(connection.stat().st_mode), 0o600)


if __name__ == '__main__':
    unittest.main()
