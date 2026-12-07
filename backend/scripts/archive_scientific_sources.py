"""Lưu bản gốc và SHA256 để truy vết; chạy có chủ đích, không tải khi ứng dụng phục vụ request."""
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.scientific_evidence import EVIDENCE, ROOT, REVIEWED_AT


def archive(row):
    sid, _, _, url, _ = row
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (NutriSmart source archive)'})
    with urlopen(req, timeout=25) as response:
        body = response.read(8 * 1024 * 1024 + 1)
        if response.status != 200 or len(body) > 8 * 1024 * 1024:
            raise ValueError(f'Không lưu được {sid}')
    ext = '.pdf' if body.startswith(b'%PDF') else '.html'
    filename = sid + ext
    (ROOT / filename).write_bytes(body)
    return sid, dict(original_filename=filename, original_sha256=hashlib.sha256(body).hexdigest(), archived_at=REVIEWED_AT)


if __name__ == '__main__':
    ROOT.mkdir(parents=True, exist_ok=True)
    manifest_path = ROOT / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
    rows = EVIDENCE + [('dash-original-pdf', [], '', 'https://www.nhlbi.nih.gov/files/docs/public/heart/new_dash.pdf', '')]
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = [(row[0], pool.submit(archive, row)) for row in rows]
        for sid, future in tasks:
            try:
                key, value = future.result()
                manifest[key] = value
                print('OK', key)
            except Exception as exc:
                print('FAILED', sid, type(exc).__name__)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
