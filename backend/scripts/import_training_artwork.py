"""Nhập ảnh CC0 theo đúng bài; giữ file gốc, pin commit và ghi hash để đối chiếu."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path, PurePosixPath
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
REPO = 'MarvinNazari/exercise-images'
MAPPING = {
 'barbell-squat':'squat','goblet-squat':'goblet-squat','leg-press':'leg-press',
 'deadlift':'deadlift','romanian-deadlift':'dumbbell-romanian-deadlift',
 'bodyweight-squat':'bodyweight-squat','glute-bridge':'glute-bridge','calf-raise':'calf-raises',
 'bench-press':'bench-press','db-press':'dumbbell-chest-press','chest-machine':'chest-press-machine',
 'push-up':'push-up','db-row':'dumbbell-row','lat-pulldown':'lat-pulldown','pull-up':'pull-up',
 'superman':'superman','overhead-press':'dumbbell-shoulder-press','lateral-raise':'lateral-raises',
 'pike-push-up':'pike-push-up','arm-circle':'arm-circles','db-curl':'biceps-curl',
 'triceps-pushdown':'tricep-pushdowns','chair-dip':'bench-dip','plank':'plank','crunch':'crunches',
 'dead-bug':'dead-bug','cycling':'stationary-bike','jumping-jack':'jumping-jacks','burpee':'burpees',
}

def fetch(url):
 return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HealthyRoute-artwork-import'}),timeout=30).read()

def main():
 sha=json.loads(fetch(f'https://api.github.com/repos/{REPO}/commits/main'))['sha']
 base=f'https://raw.githubusercontent.com/{REPO}/{sha}/'
 catalogue=json.loads(fetch(base+'exercises.json'))
 rows={row['id']:row for row in catalogue['exercises']}
 out=ROOT/'frontend/public/training/open-exercise';out.mkdir(parents=True,exist_ok=True)
 license=fetch(base+'LICENSE')
 if b'CC0 1.0 Universal' not in license:raise RuntimeError('Nguồn không còn giấy phép CC0 mong đợi')
 (out/'LICENSE-CC0.txt').write_bytes(license)
 existing=ROOT/'frontend/src/data/trainingArtwork.json'
 manifest={k:v for k,v in json.loads(existing.read_text(encoding='utf-8')).items() if v.get('license')=='PROJECT_ORIGINAL'} if existing.exists() else {}
 jobs=[]
 for local,remote in MAPPING.items():
  row=rows.get(remote)
  if row is None:
   print('missing',local,remote);continue
  frames=[]
  for frame in row['frames']:
   path=row['images'][frame]
   if not path.startswith('images/') or '..' in PurePosixPath(path).parts or not path.endswith('.webp'):raise ValueError('Đường dẫn media không hợp lệ')
   filename=f'{local}-{frame}.webp'
   frames.append({'label':frame,'src':f'/training/open-exercise/{filename}'})
   jobs.append((base+path,out/filename))
  manifest[local]={'frames':frames,'creator':'Open Exercise Illustrations', 'license':'CC0-1.0',
                   'source':f'https://github.com/{REPO}/tree/{sha}/images/{remote}',
                   'ai_generated':True,'commit':sha}
 def save(job):
  url,target=job;data=fetch(url)
  if data[:4]!=b'RIFF' or data[8:12]!=b'WEBP':raise ValueError('File không phải WebP')
  target.write_bytes(data)
  return target.name,hashlib.sha256(data).hexdigest()
 with ThreadPoolExecutor(max_workers=6) as pool:hashes=dict(pool.map(save,jobs))
 (out/'SHA256.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
 (ROOT/'frontend/src/data/trainingArtwork.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 (out/'README.md').write_text(f'# Nguồn hình minh họa\n\nẢnh gốc: https://github.com/{REPO}/tree/{sha}\n\nGiấy phép: CC0 1.0 Universal (LICENSE-CC0.txt). Ảnh giữ nguyên, không chỉnh sửa.\nNguồn công bố ảnh được tạo bằng AI, chưa được huấn luyện viên/bác sĩ thẩm định. Chỉ dùng làm minh họa, không làm bằng chứng khoa học hoặc thay mô tả kỹ thuật.\n\nĐi bộ, chạy bộ và lunge dùng ảnh 3D mới tạo bằng image_gen, ghi riêng trong manifest và GENERATED-3D.md; không thuộc giấy phép CC0 của bộ bên ngoài. SHA256.json lưu hash file ảnh gốc CC0.\n',encoding='utf-8')
 print('downloaded',len(manifest),'exercises',len(jobs),'frames',sha)

if __name__=='__main__': main()
