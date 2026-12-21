"""Use the second verified feed only when direct GeM access fails."""
import base64
import gzip
import json
import re
import subprocess
import sys
import time
from pathlib import Path

BASE = 'https://dhanbad-tender-desk-udani.plumtrail16384.chatgpt.site/'


def read(path):
    return subprocess.check_output(['curl', '-fsS', '--max-time', '60', '--retry', '2', BASE + path])


def validate_snapshot(data, old, now, read_document):
    """Return a fully validated copy; never modify the cached dashboard."""
    at = data.get('at')
    if data.get('baseline') or type(at) is not int or not 0 <= now - at / 1000 < 86400 or at < old['at']:
        raise ValueError('No current feed available')
    rows = data.get('rows')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2000 or len(rows) < len(old['rows']) * .45:
        raise ValueError('Verify reduced or invalid count')
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid bid row')
        ident, number, quantity, location = (row.get(k) for k in ('id', 'no', 'qty', 'location'))
        if not isinstance(ident, str) or not re.fullmatch(r'[0-9]{6,10}', ident):
            raise ValueError('Invalid document ID')
        if ident in seen:
            raise ValueError('Duplicate document ID')
        seen.add(ident)
        if not isinstance(number, str) or not re.fullmatch(r'GEM/[0-9]{4}/B/[0-9]+', number):
            raise ValueError('Invalid bid number')
        if type(quantity) is not int or quantity < 1:
            raise ValueError('Invalid goods quantity')
        if not isinstance(location, str) or not re.search(r'(?<![\w])(?:dhanbad|jharia|kusunda|sindri|धनबाद)(?![\w])', location, re.I):
            raise ValueError('Unverified Dhanbad location')
    docs = {}
    for row in rows:
        ident = row['id']
        raw = old['docs'].get(ident) or base64.b64encode(read_document('text/' + ident)).decode()
        text = gzip.decompress(base64.b64decode(raw, validate=True)).decode()
        if row['no'] not in text:
            raise ValueError('Document text does not match bid number: ' + ident)
        docs[ident] = raw
    return {**data, 'docs': docs, 'mirror': True}


def main(output):
    old = json.loads(Path('index.html').read_text().split('type="application/json">')[1].split('</script>')[0])
    data = validate_snapshot(json.loads(read('saved')), old, time.time(), read)
    Path(output).write_text(json.dumps(data))
    print('Secondary snapshot checked', data['at'], len(data['docs']))


if __name__ == '__main__':
    main(sys.argv[1])
