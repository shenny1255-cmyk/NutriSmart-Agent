"""RAG-first external medical reference discovery. Never send a raw chat or profile to a search provider.
External search results are NOT expert-reviewed or evidence of clinical correctness.
"""
import logging
import re
import time
import unicodedata
from urllib.parse import urlsplit
from threading import Lock
import httpx
from app.config import settings

log = logging.getLogger(__name__)
# Public, fixed topics and aspects only. No name, number, user ID, or raw message leaves the server.
TOPICS = {
    'diabetes': ('tiểu đường', 'đái tháo đường', 'đường huyết', 'insulin', 'diabetes', 'diabetic', 'blood sugar', '糖尿病', '血糖', '胰岛素'),
    'hypertension': ('huyết áp', 'tăng huyết áp', 'hypertension', 'blood pressure', '高血压', '血压'),
    'gout': ('gout', 'gút', 'acid uric', 'uric acid', 'purin', 'purine', '痛风', '尿酸'),
    'chronic kidney disease': ('bệnh thận', 'suy thận', 'kidney disease', 'renal disease', '肾病', '肾衰竭'),
    'cardiovascular disease': ('tim mạch', 'bệnh tim', 'heart disease', 'cardiovascular', '心脏病', '心血管'),
    'high cholesterol': ('mỡ máu', 'cholesterol', 'rối loạn lipid', 'dyslipidemia', '胆固醇', '血脂'),
    'food allergy': ('dị ứng', 'allergy', 'allergies', 'allergen', '过敏'),
    'gastroesophageal reflux': ('trào ngược', 'dạ dày', 'gerd', 'reflux', '胃食管反流', '胃病'),
    'liver disease': ('bệnh gan', 'gan nhiễm mỡ', 'liver disease', 'fatty liver', '脂肪肝', '肝病'),
    'pregnancy nutrition': ('mang thai', 'bà bầu', 'thai kỳ', 'pregnancy', 'pregnant', '怀孕', '孕期'),
    'obesity': ('béo phì', 'obesity', 'obese', '肥胖'),
    'underweight': ('thiếu cân', 'suy dinh dưỡng', 'underweight', 'malnutrition', '营养不良', '体重过低'),
    'anemia': ('thiếu máu', 'anemia', 'anaemia', '贫血'),
    'osteoporosis': ('loãng xương', 'osteoporosis', '骨质疏松'),
    'cancer nutrition': ('ung thư', 'cancer', '癌症'),
    'asthma': ('hen suyễn', 'hen phế quản', 'asthma', '哮喘'),
    'thyroid disease': ('tuyến giáp', 'thyroid', '甲状腺'),
    'celiac disease': ('celiac', 'coeliac', 'bệnh celiac', '乳糜泻'),
    'lactose intolerance': ('không dung nạp lactose', 'lactose intolerance', '乳糖不耐受'),
}
ASPECTS = {
    'nutrition diet': ('ăn', 'kiêng', 'dinh dưỡng', 'thực phẩm', 'diet', 'nutrition', 'food', 'eat', '饮食', '营养', '食物'),
    'symptoms': ('triệu chứng', 'dấu hiệu', 'symptoms', 'symptom', '症状'),
    'prevention': ('phòng ngừa', 'phòng bệnh', 'prevent', 'prevention', '预防'),
    'treatment guidelines': ('điều trị', 'thuốc', 'medication', 'treatment', '药物', '治疗'),
    'exercise': ('vận động', 'tập luyện', 'exercise', '运动'),
}
MEDICAL = ('bệnh', 'y học', 'y tế', 'bác sĩ', 'triệu chứng', 'thuốc', 'điều trị', 'chẩn đoán', 'disease', 'medical', 'doctor', 'symptom', 'medication', 'diagnosis', 'treatment', '疾病', '医学', '医生', '症状', '药物', '治疗', '诊断')
DOMAINS = ('who.int', 'cdc.gov', 'nih.gov', 'medlineplus.gov', 'nhs.uk', 'mayoclinic.org', 'moh.gov.vn', 'vinmec.com')
_cache = {}
_lock = Lock()

def norm(s):
    s = unicodedata.normalize('NFD', str(s).casefold().replace('đ', 'd'))
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')

def contains(s, term):
    t = norm(term)
    if any('\u4e00' <= c <= '\u9fff' for c in t):
        return t in s
    return re.search(r'(?<!\w)' + re.escape(t) + r'(?!\w)', s) is not None

def medical_topics(message):
    s = norm(message)
    return [key for key, terms in TOPICS.items() if any(contains(s, term) for term in terms)]

def is_medical(message):
    return bool(medical_topics(message)) or any(contains(norm(message), t) for t in MEDICAL)

def public_query(message):
    topics = medical_topics(message)
    if not topics:
        return None  # fail closed: never forward the question itself
    aspects = [key for key, terms in ASPECTS.items() if any(contains(norm(message), term) for term in terms)]
    # Fixed public topics; at most two, not a profile or free-text query.
    return ' '.join(topics[:2] + aspects[:1])

def safe_url(url, *, official=False):
    try:
        p = urlsplit(str(url or ''))
        host = (p.hostname or '').lower().rstrip('.')
        if p.scheme not in ('https', 'http') or not host or p.username or p.password or p.port not in (None, 80, 443):
            return False
        if official:
            return p.scheme == 'https' and p.path not in ('', '/') and any(host == d or host.endswith('.' + d) for d in DOMAINS)
        return True
    except ValueError:
        return False

def related(title, query):
    # Explicit topic match prevents clearly unrelated search results. Search ranking alone is insufficient.
    s = norm(title)
    keys = [k for k in TOPICS if k in query]
    return bool(keys) and all(any(contains(s, term) for term in (key, *TOPICS[key])) for key in keys)

def citation(title, url):
    return {'document_id': None, 'title': str(title).strip()[:500], 'url': url,
            'snippet': None, 'source_type': 'EXTERNAL'}

def google_search(query):
    if not settings.MEDICAL_SERPER_API_KEY:
        return []
    sites = ' OR '.join('site:' + d for d in DOMAINS)
    response = httpx.post('https://google.serper.dev/search',
        headers={'X-API-KEY': settings.MEDICAL_SERPER_API_KEY},
        json={'q': f'{query} ({sites})', 'num': 10, 'hl': 'en'}, timeout=6.0, follow_redirects=False)
    response.raise_for_status()
    out = []
    for item in response.json().get('organic', []):
        title, url = item.get('title', ''), item.get('link', '')
        if title and safe_url(url, official=True) and related(title, query) and url not in {c['url'] for c in out}:
            out.append(citation(title, url))
    return out[:3]

def pubmed_search(query):
    base = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'
    with httpx.Client(timeout=5.0, follow_redirects=False) as client:
        r = client.get(base + 'esearch.fcgi', params={'db':'pubmed', 'term':query + ' AND (review[pt] OR guideline[pt])', 'retmode':'json', 'retmax':8, 'sort':'relevance', 'tool':'nutrismart'})
        r.raise_for_status()
        ids = [str(x) for x in r.json().get('esearchresult', {}).get('idlist', []) if str(x).isdigit()]
        if not ids:
            return []
        r = client.get(base + 'esummary.fcgi', params={'db':'pubmed', 'id':','.join(ids), 'retmode':'json', 'tool':'nutrismart'})
        r.raise_for_status()
        rows = r.json().get('result', {})
        return [citation(rows[i]['title'], f'https://pubmed.ncbi.nlm.nih.gov/{i}/') for i in ids
                if rows.get(i, {}).get('title') and related(rows[i]['title'], query)][:3]

def search_external(message, hits, user):
    # RAG has already filtered approved, non-deleted documents by the established relevance threshold.
    if not is_medical(message) or any(safe_url(h.source_url) for h in hits):
        return []
    if not settings.MEDICAL_WEB_SEARCH_ENABLED or getattr(getattr(user, 'profile', None), 'ai_local_only', False):
        return []
    query = public_query(message)
    if not query:
        return []
    # Khóa chỉ bảo vệ cache: gọi mạng nằm ngoài để câu hỏi này không chặn câu hỏi khác.
    with _lock:
        cached = _cache.get(query)
        if cached and time.monotonic() - cached[0] < 3600:
            return [dict(c) for c in cached[1]]
    try:
        sources = google_search(query)
    except Exception:
        # Do not log query, key, or raw response.
        log.warning('Medical Google search unavailable')
        sources = []
    if not sources and settings.MEDICAL_PUBMED_FALLBACK:
        try:
            sources = pubmed_search(query)
        except Exception:
            log.warning('Medical PubMed search unavailable')
    if sources:
        with _lock:
            if query not in _cache and len(_cache) >= 128:
                _cache.pop(next(iter(_cache)))
            _cache[query] = (time.monotonic(), sources)
    return [dict(c) for c in sources]

def source_instruction(message, hits, external):
    if not is_medical(message):
        return ''
    instruction = ('\nFor medical questions, give general educational information only. Never invent URLs, '
                   'titles, references or citation numbers. Only use numbered internal RAG evidence for claims it supports. '
                   'External search links are displayed separately by the server, not reviewed evidence. '
                   'Do not claim to have read their full text. Do not diagnose or prescribe. '
                   'For urgent symptoms advise timely emergency care, regardless of citations.')
    if not hits:
        instruction += ' No expert-reviewed evidence was retrieved: explicitly acknowledge uncertainty and recommend a qualified clinician.'
    return instruction


def missing_source_warning(message, hits, external, language):
    if not is_medical(message) or external or any(safe_url(h.source_url) for h in hits):
        return []
    msg = {'vi':'Chưa tìm được đường dẫn nguồn y tế phù hợp. Hãy kiểm chứng với chuyên gia y tế.',
           'en':'No relevant medical source URL was found. Verify with a qualified clinician.',
           'zh':'未找到相关医学来源链接，请向专业医务人员核实。'}.get(language, 'No relevant medical source URL was found.')
    return [{'level':'WARNING','code':'MEDICAL_SOURCE_UNAVAILABLE','message':msg,'source':None,'context':None}]
