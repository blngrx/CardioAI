"""Direct local ECG import. All writes use the running app's store and lock."""
from pathlib import Path
import hashlib

from folder_worker import record_from_ecg301, remember_device_age


def summary(record):
    return {key: record.get(key) for key in ('id', 'patientId', 'fileName', 'recordedAt', 'sha256', 'devicePatient', 'measurements')}


def inspect(blob, filename):
    return summary(record_from_ecg301(blob, Path(filename).name))


def import_existing(store, blob, filename, patient_id, expected_sha256, refresh=False):
    """Never creates patients, guesses an identity, overwrites an ECG, or deletes data."""
    store.check_id(patient_id)
    if hashlib.sha256(blob).hexdigest() != expected_sha256:
        raise ValueError('Файл изменился после проверки; прочитайте его заново')
    record = record_from_ecg301(blob, Path(filename).name)
    with store.lock:
        patients = store.list_patients()
        patient = next((p for p in patients if p['id'] == patient_id), None)
        if patient is None:
            raise ValueError('Пациент не найден; новые пациенты этим инструментом не создаются')
        matches = [(p, r) for p in patients for r in store.list_records(p['id']) if r.get('sha256') == record['sha256']]
        own = [r for p, r in matches if p['id'] == patient_id]
        if refresh:
            if len(own) != 1:
                raise ValueError('Для обновления возраста нужна ровно одна существующая ЭКГ этого пациента с той же SHA-256')
            # Preserve notes, AI results, timestamps and every other existing field.
            saved = dict(own[0], devicePatient=record['devicePatient'])
            store.save_record(saved)
            patient = remember_device_age(store, patient, saved)
            return dict(status='metadata_updated', patient=patient, record=summary(saved))
        if matches:
            if not own:
                raise ValueError('Этот файл уже есть у другого пациента; повторный импорт запрещён')
            return dict(status='duplicate', patient=patient, record=summary(own[0]))
        record['patientId'] = patient_id
        store.save_record(record)
        patient = remember_device_age(store, patient, record)
        return dict(status='imported', patient=patient, record=summary(record))
