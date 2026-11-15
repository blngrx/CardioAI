import { test } from 'node:test';
import assert from 'node:assert/strict';
import { syntheticECG301 } from './fixtures.mjs';
import { parseECG301 } from '../../app/js/ecg301.js';
import { ageForRecord, patientAgeText } from '../../app/js/measure.js';
import { rememberDeviceAge } from '../../app/js/autofile.js';

test('device age is preserved with provenance; unknown units and invalid values stay unknown', () => {
  const raw = syntheticECG301(), bytes = new Uint8Array(raw), view = new DataView(raw);
  view.setUint16(61, 63, true); bytes[63] = 4;
  const age = parseECG301(raw).patient.age;
  assert.equal(age.years, 63);
  assert.equal(age.decodingVerified, false);
  bytes[63] = 2;
  assert.equal(parseECG301(raw).patient.age, undefined);
  bytes[63] = 4;
  for (const value of [0, 121, 65535]) {
    view.setUint16(61, value, true);
    assert.equal(parseECG301(raw).patient.age, undefined);
  }
});

test('DOB takes priority, uses ECG date, and device ages never leak into other recordings', () => {
  const patient = { birthDate: '1963-04-17', deviceAge: { years: 65 } };
  const record = { recordedAt: '2026-04-16T10:00:00', devicePatient: { age: { years: 65 } } };
  assert.equal(ageForRecord(patient, record), 62);
  assert.equal(ageForRecord(patient, { ...record, recordedAt: '2026-04-17T10:00:00' }), 63);
  assert.equal(ageForRecord({}, record), 65);
  assert.equal(ageForRecord({ deviceAge: { years: 65 } }, {}), null);
  assert.match(patientAgeText({ deviceAge: { years: 63, recordedAt: '2026-11-15' } }), /63.*2026-11-15/);
});

test('older imports cannot replace latest age or verified DOB', async () => {
  const patient = { id: 'p', birthDate: '1963-04-17', deviceAge: { years: 63, recordedAt: '2026-11-15' } };
  let saved;
  const store = { savePatient: async p => saved = p };
  const older = { recordedAt: '2026-11-09', devicePatient: { age: { years: 65 } } };
  assert.equal(await rememberDeviceAge(store, patient, older), patient);
  assert.equal(saved, undefined);
  await rememberDeviceAge(store, patient, { ...older, recordedAt: '2026-11-16' });
  assert.equal(saved.birthDate, '1963-04-17');
});
