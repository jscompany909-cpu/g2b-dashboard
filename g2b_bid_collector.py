import datetime
import os
import re
import sqlite3
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from dotenv import load_dotenv

# .env 환경 변수 로드
load_dotenv()

# =====================================================================
# 🖥️ [온프레미스 고정 설정]
# =====================================================================

G2B_API_KEY = os.environ.get("G2B_API_KEY")

# =====================================================================
# 🪪 [경쟁입찰참가자격등록증 기준 — 2026-09-01 갱신본]
#   등록 분야: 물품·용역 (공사 미등록)
#   업종: 1426 소프트웨어사업자(패키지소프트웨어개발·공급사업)
#         1468 소프트웨어사업자(컴퓨터관련서비스사업)
#   물품(세부품명번호): 아래 MY_PRODUCTS
#   등록증 내용이 바뀌면 이 블록만 고친다.
# =====================================================================
MY_LICENSES = {
    "1426": "소프트웨어사업자(패키지소프트웨어개발·공급사업)",
    "1468": "소프트웨어사업자(컴퓨터관련서비스사업)",
}
MY_PRODUCTS = {
    "8111159901": "정보시스템개발서비스",
    "4323320501": "보안소프트웨어",
    "8111179901": "정보인프라구축서비스",
    "8111189901": "정보시스템유지관리서비스",
    "8111229901": "소프트웨어유지및지원서비스",
}
MY_PRODUCT_CLASSES = {no[:8] for no in MY_PRODUCTS}   # 공공조달분류(8자리) — 용역 품명제한 판정용

SERVC_LOOKBACK_DAYS = 14   # 용역 목록: 키워드 후보 수집 범위 (DB에 누적되므로 30일 전체를 매일 다시 받지 않음)
THNG_LOOKBACK_DAYS  = 7    # 물품 목록·구매대상물품·면허제한: 호출량(일일 한도) 고려

def is_relevant(title):
    t = title.lower()
    return any(kw.lower() in t for kw in INNOTIUM_KEYWORDS)


# 104개 사내 타겟 보안 매트릭스 키워드
INNOTIUM_KEYWORDS = [
    "HACKER", "RANSOM", "랜섬웨어", "랜섬웨어검사", "랜섬웨어탐지", "랜섬웨어탐지차단",
    "해킹", "랜섬웨어방지솔루션", "랜섬웨어차단", "컴퓨터바이러스", "해킹방지", "랜섬웨어방어",
    "BACKUP", "SMB", "데이터백업", "데이터이관", "랜섬웨어백업", "랜섬웨어백업솔루션",
    "문서복구", "문서이관", "백업", "백업솔루션", "백업파일", "보안백업", "자동백업",
    "컴퓨터데이터백업", "컴퓨터백업", "클라우드백업", "파일백업", "비가시성워터마크",
    "비가시성워터마크솔루션", "워터마크", "캡처방지", "프린트워터마크", "화면보안", "화면캡처",
    "화면캡처방지", "화면캡쳐", "화면캡쳐방지", "DLP", "화면워터마크", "DLP솔루션", "출력물보안",
    "출력물워터마크", "화면보안솔루션", "스마트워크", "DRM", "DRM솔루션", "N2SF", "N²SF",
    "제로트러스트", "Zero Trust", "ZTA", "개인정보", "개인정보등급분류", "개인정보보안솔루션",
    "개인정보보호", "개인정보보호솔루션", "개인정보전주기", "개인정보전주기관리", "기술정보전주기",
    "데이터등급분류", "데이터반출", "데이터암호화", "문서등급분류", "문서반출", "문서암호화",
    "문서외부반출", "문서외부반출시스템", "문서전주기", "문서전주기관리", "반출시스템", "암호화",
    "암호화솔루션", "외부반출", "전주기", "전주기관리", "AIECM", "AI문서중앙화", "ECM", "ECM문서관리",
    "문서보안솔루션", "문서보안프로그램", "문서중앙화", "문서중앙화솔루션", "문서협업솔루션", "이노티움문서중앙화",
    "노트북보안", "데이터유출방지", "시스템보호", "엔드포인트보안", "이노스마트플랫폼", "기업보안프로그램",
    "데이터보안", "보안솔루션", "통합보안솔루션", "SBOM", "공급망보안", "소프트웨어공급망",
    "정보보호솔루션", "정보보호시스템", "사이버보안솔루션",
]


def ask_azure_gpt4o_scoring(announcement_title):
    """Azure GPT-4o 채점 — 이노티움 납품 가능성 0~10점"""
    import re
    from openai import AzureOpenAI

    if not os.environ.get("AZURE_OPENAI_ENDPOINT") or not os.environ.get("AZURE_OPENAI_KEY"):
        return 0, "미설정", "Azure 환경변수 없음"

    client = AzureOpenAI(
        azure_endpoint=os.environ.get("AZURE_OPENAI_ENDPOINT"),
        api_key=os.environ.get("AZURE_OPENAI_KEY"),
        api_version=os.environ.get("AZURE_OPENAI_API_VERSION"),
    )
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT")

    prompt = f"""당신은 이노티움(Innotium) 사업개발팀 전문가입니다.

[이노티움 사업 특성 — 핵심]
이노티움은 보안 소프트웨어/솔루션을 '납품·구축'하는 기업입니다.
컨설팅·감사·관제·진단·교육은 우리 사업이 아닙니다.

[납품 가능한 핵심 제품군]
- 문서중앙화(ECM): 문서 보안·관리·협업 솔루션 구축
- DLP/정보유출방지: 화면보안, 출력물보안, 워터마크, 캡처방지 시스템
- 랜섬웨어 탐지·차단 및 보안백업 솔루션
- 제로트러스트/N2SF 아키텍처 구축
- SBOM/소프트웨어 공급망 보안 솔루션
- 개인정보보호 솔루션 (등급분류·암호화·전주기 관리 시스템)
- AI 기반 업무혁신(AX) 플랫폼

[채점 기준]
9~10점 : 이노티움 제품 직접 납품 가능 (문서중앙화 구축, DLP 도입, 랜섬웨어 방어시스템 등)
7~8점  : 보안 솔루션·시스템 구축·도입 관련
5~6점  : 관련 제품 일부 포함 가능성
2~4점  : 낮은 관련성
0~1점  : 무관하거나 컨설팅/감사/관제/교육/진단 전용

[반드시 0~1점 처리]
- 보안 컨설팅, 보안 감사, 취약점 진단, 모의해킹
- 보안 관제 서비스, 침해사고 대응
- 정보보호 인증 지원, 보안 교육·훈련
- 개인정보영향평가(PIA), 감리 전용

[평가 대상 공고]
{announcement_title}

아래 형식으로만 출력하세요:
SCORE: 숫자
TAG: 키워드
REASON: 한줄이유"""

    try:
        resp = client.chat.completions.create(
            model=deployment,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=100,
        )
        text = resp.choices[0].message.content.strip()
        score, tag, reason = 0, "기타", "-"
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("SCORE:"):
                m = re.search(r"\b(\d+)\b", line)
                score = min(10, max(0, int(m.group(1)))) if m else 0
            elif line.startswith("TAG:"):
                tag = line.split(":", 1)[1].strip()
            elif line.startswith("REASON:"):
                reason = line.split(":", 1)[1].strip()
        return score, tag, reason
    except Exception as e:
        return 0, "오류", str(e)[:50]


# 하위 호환 — harness 등 기존 import 유지
ask_local_qwen_scoring = ask_azure_gpt4o_scoring


FETCH_RETRIES = 4            # 연결 끊김·타임아웃·HTTP 오류 시 재시도 횟수 (첫 시도 포함)
FETCH_BACKOFF = (3, 8, 20)   # 재시도 전 대기(초) — 공공데이터포털이 요청을 끊을 때 잠시 쉬었다 다시 요청
FETCH_WORKERS = 2            # 동시 요청 수 (5 → 2: 동시 요청이 많으면 연결이 끊기는 경우가 잦음)

FETCH_BUDGET_SEC = 15 * 60   # 나라장터 API 전체 수집 시간 상한 — 넘으면 남은 페이지는 재시도 없이 '누락'으로 기록
WINDOW_MAX_FAILS = 4         # 한 구간에서 실패 페이지가 이만큼 쌓이면 그 구간의 남은 페이지는 건너뜀 (API가 막힌 날 무한정 기다리지 않도록)
_T0 = None


def _over_budget():
    import time
    global _T0
    if _T0 is None:
        _T0 = time.monotonic()
    return time.monotonic() - _T0 > FETCH_BUDGET_SEC


# 수집 상태 — 실행 끝에 output/collect_status.json 으로 남겨 대시보드·메일에 '일부 수집 실패'를 표시
_STATS_LOCK = threading.Lock()
G2B_STATS = {"pages_ok": 0, "pages_failed": 0, "rows_expected": 0, "rows_got": 0, "failed": []}


def _stat(key, n=1):
    with _STATS_LOCK:
        G2B_STATS[key] += n


def _fetch_page(page_num, base_params, url, headers):
    """단일 페이지 수집 (병렬 워커용). 반환: (page_num, items, ok, total_count)

    ok=False 는 재시도 후에도 응답을 못 받은 경우 — '마지막 페이지(100건 미만)'와 구분한다.
    """
    import time
    params = {**base_params, "pageNo": str(page_num)}
    last = ""
    for attempt in range(FETCH_RETRIES):
        if attempt and _over_budget():
            break
        if attempt:
            time.sleep(FETCH_BACKOFF[min(attempt - 1, len(FETCH_BACKOFF) - 1)])
        try:
            response = requests.get(url, params=params, headers=headers, timeout=20, verify=True)
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:120]}"
            continue

        def _diag(reason):
            # 오류 원인 진단용 — 응답 본문 앞부분만, 인증키는 가림
            body = response.text[:300].replace("\n", " ")
            for k in {G2B_API_KEY or "", requests.utils.unquote(G2B_API_KEY or "")} - {""}:
                body = body.replace(k, "***")
            return f"{reason} — HTTP {response.status_code} — {body}"

        if response.status_code == 429:
            # 일일 호출 한도 초과 — 다시 보내도 같고 한도만 더 쓴다
            print(f"⚠️ [G2B {page_num}페이지] {_diag('호출 한도 초과')}")
            return page_num, [], False, 0
        if response.status_code != 200:
            last = _diag("HTTP 오류")
            continue
        try:
            root = ET.fromstring(response.text)
        except ET.ParseError:
            last = _diag("XML 아님")
            continue
        code = root.findtext(".//resultCode", "")
        if code != "00":
            # 07 입력범위값 초과·08 필수값 등은 다시 보내도 같다 → 재시도하지 않음
            print(f"⚠️ [G2B {page_num}페이지] {_diag(f'resultCode={code} ' + root.findtext('.//resultMsg', ''))}")
            return page_num, [], False, 0
        items = [
            {child.tag: (child.text or "") for child in item_el}
            for item_el in root.findall(".//item")
        ]
        try:
            total = int(root.findtext(".//totalCount", "0") or 0)
        except ValueError:
            total = 0
        if page_num == 1 and items:
            print(f"  [필드목록] {list(items[0].keys())[:15]}")
        if attempt:
            print(f"  ↻ [{page_num}페이지] 재시도 {attempt}회 만에 성공")
        return page_num, items, True, total
    print(f"⚠️ [{page_num}페이지] {FETCH_RETRIES}회 시도 실패: {last}")
    return page_num, [], False, 0


API_BASE = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService/"
OP_SERVC   = "getBidPblancListInfoServcPPSSrch"       # 용역 입찰공고 목록
OP_THNG    = "getBidPblancListInfoThngPPSSrch"        # 물품 입찰공고 목록
OP_PRDCT   = "getBidPblancListInfoThngPurchsObjPrdct" # 물품 구매대상물품(세부품명번호)
OP_LICENSE = "getBidPblancListInfoLicenseLimit"       # 면허(업종)제한 — '업종명/코드'

G2B_WINDOW_DAYS = 7   # API '입력범위값 초과(07)' 방지: 조회 기간을 7일 이하 구간으로 분할
MAX_PAGES = 100       # 구간당 100페이지 × 100건 = 최대 10,000건


def fetch_range(op, days, window_days=G2B_WINDOW_DAYS):
    """최근 days일을 window_days 구간으로 나눠 조회 (일시는 YYYYMMDDHHMM)"""
    today = datetime.date.today()
    start = today - datetime.timedelta(days=days - 1)
    out = []
    while start <= today:
        end = min(start + datetime.timedelta(days=window_days - 1), today)
        items, missing = _fetch_g2b_window(op, start.strftime("%Y%m%d") + "0000", end.strftime("%Y%m%d") + "2359")
        name = op.replace('getBidPblancListInfo', '')
        print(f"  ├─ [{name}] {start} ~ {end}: {len(items)}건" + (f" ⚠️ 누락 {missing}페이지" if missing else ""))
        if missing:
            with _STATS_LOCK:
                G2B_STATS["failed"].append(f"{name} {start}~{end} {missing}페이지")
        out.extend(items)
        start = end + datetime.timedelta(days=1)
    return out


def _dedupe_notices(items):
    seen, out = set(), []
    for it in items:
        key = (it.get("bidNtceNo", ""), it.get("bidNtceOrd", ""), it.get("bidNtceNm", ""))
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out


def fetch_g2b_raw_data():
    """(하위 호환) 나라장터 용역 입찰공고 수집"""
    return _dedupe_notices(fetch_range(OP_SERVC, SERVC_LOOKBACK_DAYS))


def _fetch_g2b_window(op, bgn, end):
    """단일 기간 구간 수집. 반환: (items, 실패 페이지 수)

    첫 페이지의 totalCount로 페이지 수를 정하고, 실패한 페이지가 있어도 나머지는 끝까지 받는다.
    (예전에는 실패 페이지를 '마지막 페이지'로 오인해 그 구간 수집을 통째로 멈췄다.)
    """
    import math
    url = API_BASE + op
    base_params = {
        "serviceKey": requests.utils.unquote(G2B_API_KEY),
        "numOfRows": "100",
        "inqryDiv": "1",
        "inqryBgnDt": bgn,
        "inqryEndDt": end,
    }
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    _, first_items, ok, total = _fetch_page(1, base_params, url, headers)
    if not ok:
        _stat("pages_failed")
        return [], 1          # 구간 전체를 못 받음 (페이지 수 모름)
    _stat("pages_ok")
    all_items = list(first_items)
    if total:
        n_pages = min(MAX_PAGES, math.ceil(total / 100))
        _stat("rows_expected", min(total, MAX_PAGES * 100))
    else:
        n_pages = MAX_PAGES if len(first_items) >= 100 else 1
    if n_pages <= 1:
        _stat("rows_got", len(all_items))
        if not total:
            _stat("rows_expected", len(all_items))
        return all_items, 0

    missing = 0
    results = {}
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as executor:
        futures = {executor.submit(_fetch_page, p, base_params, url, headers): p for p in range(2, n_pages + 1)}
        fails = 0
        for future in as_completed(futures):
            if future.cancelled():
                continue
            page_num, items, ok, _ = future.result()
            results[page_num] = (items, ok)
            fails += not ok
            if fails >= WINDOW_MAX_FAILS or _over_budget():
                for f in futures:
                    f.cancel()
    for p in range(2, n_pages + 1):
        results.setdefault(p, ([], False))   # 취소돼 못 받은 페이지 = 누락
    for p in sorted(results):
        items, ok = results[p]
        if ok:
            _stat("pages_ok")
            all_items.extend(items)
        else:
            _stat("pages_failed")
            missing += 1
        if ok and not total and len(items) < 100:
            break            # totalCount가 없을 때만: 100건 미만이면 마지막 페이지
    _stat("rows_got", len(all_items))
    if not total:
        _stat("rows_expected", len(all_items))
    return all_items, missing


def write_collect_status(path=None):
    """수집 상태를 output/collect_status.json 에 기록 → g2b_export_json.py 가 announcements.json 에 실어 보낸다."""
    import json
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "collect_status.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    st = dict(G2B_STATS)
    st["partial"] = st["pages_failed"] > 0
    st["at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    if st["partial"]:
        print(f"⚠️ 나라장터 일부 수집 실패: 실패 {st['pages_failed']}페이지 / 받은 {st['rows_got']}건 (예상 {st['rows_expected']}건)")
    return st


# ── 참가자격 판정 (등록증 기준) ─────────────────────────────────────────────
_CODE_RE = re.compile(r"(\d{4})")


def build_license_map(rows):
    """면허제한 행 → {공고번호: [(그룹, '업종명/코드', {코드들})]}"""
    m = {}
    for r in rows:
        name = (r.get("lcnsLmtNm") or "").strip()
        codes = set(_CODE_RE.findall(name.rsplit("/", 1)[-1] if "/" in name else name))
        codes |= set(_CODE_RE.findall(r.get("permsnIndstrytyList") or ""))
        m.setdefault(r.get("bidNtceNo", ""), []).append((r.get("lmtGrpNo", ""), name, codes))
    return m


def build_product_map(rows):
    """구매대상물품 행 → {공고번호: {세부품명번호: 세부품명}}"""
    m = {}
    for r in rows:
        no = (r.get("dtilPrdctClsfcNo") or "").strip()
        if no:
            m.setdefault(r.get("bidNtceNo", ""), {})[no] = r.get("dtilPrdctClsfcNoNm", "")
    return m


def judge_eligibility(item, biz_div, lic_map, prd_map):
    """등록증(업종·물품) 기준 참가자격 판정 → (elig, note)
       elig: ok(자격 일치) / open(제한 없음) / mismatch(자격 불일치) / unknown(제한 정보 미수집)"""
    bid = item.get("bidNtceNo", "")
    ok, bad, unknown = [], [], []

    # 업종(면허) 제한
    if (item.get("indstrytyLmtYn") or "").upper() == "Y":
        rows = lic_map.get(bid)
        if rows is None:
            unknown.append("업종제한 정보 미수집")
        else:
            hit = sorted({c for _, _, codes in rows for c in codes} & set(MY_LICENSES))
            if hit:
                ok.append("업종 일치 " + "·".join(hit))
            else:
                names = list(dict.fromkeys(n for _, n, _ in rows))
                bad.append("업종 제한: " + ", ".join(names[:3]) + (" 외" if len(names) > 3 else ""))

    # 품명 제한
    if (item.get("prdctClsfcLmtYn") or "").upper() == "Y":
        if biz_div == "물품":
            nos = prd_map.get(bid)
            if nos is None:
                unknown.append("품명 정보 미수집")
            else:
                hit = sorted(set(nos) & set(MY_PRODUCTS))
                if hit:
                    ok.append("품명 일치 " + "·".join(MY_PRODUCTS[h] for h in hit))
                else:
                    bad.append("품명 제한: " + ", ".join(list(nos.values())[:3]))
        else:
            cls = (item.get("pubPrcrmntClsfcNo") or "")[:8]
            if cls in MY_PRODUCT_CLASSES:
                ok.append("품명 일치 " + (item.get("pubPrcrmntClsfcNm") or cls))
            else:
                bad.append("품명 제한: " + (item.get("pubPrcrmntClsfcNm") or cls or "미상"))
    elif biz_div == "물품":
        hit = sorted(set(prd_map.get(bid, {})) & set(MY_PRODUCTS))
        if hit:
            ok.append("품명 일치 " + "·".join(MY_PRODUCTS[h] for h in hit))

    if bad:
        return "mismatch", " / ".join(bad + ok)
    if unknown:
        return "unknown", " / ".join(unknown + ok)
    if ok:
        return "ok", " / ".join(ok)
    return "open", "업종·품명 제한 없음"


def _parse_budget(item):
    raw = item.get("presmptPrce") or item.get("asignBdgtAmt") or "0"
    try:
        return int(float(str(raw).replace(",", ""))) if str(raw).strip() else 0
    except (ValueError, TypeError):
        return 0


def run_innotium_reinforced_pipeline():
    print("🚀 [이노티움 데이터 센터] 가동...")

    if not G2B_API_KEY:
        print("❌ [중단] .env 파일에 G2B_API_KEY를 설정해 주세요.")
        return

    from scrapers import fetch_all_external

    db_filename = os.path.join(os.path.dirname(os.path.abspath(__file__)), "정부과제_트렌드_창고.db")
    conn = sqlite3.connect(db_filename)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            institution TEXT,
            title TEXT UNIQUE,
            reg_date TEXT,
            end_date TEXT,
            link TEXT,
            score INTEGER,
            category_tag TEXT,
            ai_reason TEXT,
            source TEXT DEFAULT 'G2B',
            budget INTEGER DEFAULT 0
        )
    """)
    # 기존 DB 컬럼 마이그레이션
    existing_cols = [r[1] for r in cursor.execute("PRAGMA table_info(announcements)").fetchall()]
    for col, ddl in (("source", "TEXT DEFAULT 'G2B'"), ("budget", "INTEGER DEFAULT 0"),
                     ("bid_no", "TEXT"), ("biz_div", "TEXT"), ("elig", "TEXT"), ("elig_note", "TEXT")):
        if col not in existing_cols:
            cursor.execute(f"ALTER TABLE announcements ADD COLUMN {col} {ddl}")
    conn.commit()

    # ── 1. 나라장터: 용역·물품 목록 + 참가자격 판정 자료 ──────────────────────
    print(f"📡 나라장터 용역 수집 중 (최근 {SERVC_LOOKBACK_DAYS}일)...")
    servc = _dedupe_notices(fetch_range(OP_SERVC, SERVC_LOOKBACK_DAYS))
    print(f" └─ 용역: {len(servc)}건")
    print(f"📡 나라장터 물품 수집 중 (최근 {THNG_LOOKBACK_DAYS}일)...")
    thng = _dedupe_notices(fetch_range(OP_THNG, THNG_LOOKBACK_DAYS))
    print(f" └─ 물품: {len(thng)}건")
    prd_map = build_product_map(fetch_range(OP_PRDCT, THNG_LOOKBACK_DAYS))
    print(f" └─ 물품 세부품명: 공고 {len(prd_map)}건")
    lic_map = build_license_map(fetch_range(OP_LICENSE, THNG_LOOKBACK_DAYS, window_days=2))
    print(f" └─ 면허(업종)제한: 공고 {len(lic_map)}건")
    write_collect_status()

    g2b_items = []
    for div, rows in (("용역", servc), ("물품", thng)):
        for it in rows:
            it["source"] = "G2B"
            it["_biz_div"] = div
            it["_elig"], it["_elig_note"] = judge_eligibility(it, div, lic_map, prd_map)
            it["_prdct_hit"] = div == "물품" and bool(set(prd_map.get(it.get("bidNtceNo", ""), {})) & set(MY_PRODUCTS))
            g2b_items.append(it)
    elig_cnt = {}
    for it in g2b_items:
        elig_cnt[it["_elig"]] = elig_cnt.get(it["_elig"], 0) + 1
    print(f" └─ 참가자격 판정: {elig_cnt}")

    # 이미 DB에 있는 나라장터 공고는 자격 정보만 갱신 (알던 값을 '미수집'으로 덮지 않음)
    upd = 0
    for it in g2b_items:
        title = it.get("bidNtceNm", "").strip()
        if not title:
            continue
        if it["_elig"] == "unknown":
            cursor.execute(
                "UPDATE announcements SET bid_no=?, biz_div=?, "
                "elig=COALESCE(elig, 'unknown'), elig_note=COALESCE(elig_note, ?) WHERE title=? AND source='G2B'",
                (it.get("bidNtceNo", ""), it["_biz_div"], it["_elig_note"], title))
        else:
            cursor.execute(
                "UPDATE announcements SET bid_no=?, biz_div=?, elig=?, elig_note=? WHERE title=? AND source='G2B'",
                (it.get("bidNtceNo", ""), it["_biz_div"], it["_elig"], it["_elig_note"], title))
        upd += cursor.rowcount
    conn.commit()
    print(f" └─ 기존 DB 공고 자격 갱신: {upd}건")

    # ── 2. 외부 사이트 수집 (KISA, NIPA, IITP) ────────────────────────────────
    print("📡 외부 사이트 수집 중 (KISA / NIPA / IITP)...")
    ext_items = fetch_all_external(pages=10)
    print(f" └─ 외부: {len(ext_items)}건")

    all_items = g2b_items + ext_items
    print(f"📦 전체 수집: {len(all_items)}건 (나라장터 {len(g2b_items)} + 외부 {len(ext_items)})")

    if not all_items:
        print("⚠️ 수집된 항목이 없습니다.")
        conn.close()
        return

    # ── 3. 후보 선정: 키워드 매칭 또는 (물품) 등록 품명 일치 + 중복 제거 ───────
    already_in_db = keyword_match = prdct_match = 0
    candidates, seen_titles = [], set()
    for item in all_items:
        title = item.get("bidNtceNm", "").strip()
        if not title or title in seen_titles:
            continue
        seen_titles.add(title)
        cursor.execute("SELECT 1 FROM announcements WHERE title = ?", (title,))
        if cursor.fetchone():
            already_in_db += 1
            continue
        if is_relevant(title):
            keyword_match += 1
            candidates.append(item)
        elif item.get("_prdct_hit"):
            prdct_match += 1
            candidates.append(item)

    print(f"🔎 전체: {len(all_items)}건 → 중복 스킵: {already_in_db}건 → 키워드 매칭: {keyword_match}건"
          f" + 등록 품명 일치(물품): {prdct_match}건 → 신규 채점: {len(candidates)}건")

    if not candidates:
        print("✅ 신규 항목 없음")
        conn.close()
        return

    # ── 4. AI 병렬 채점 ──────────────────────────────────────────────────────
    def score_item(item):
        title = item.get("bidNtceNm", "").strip()
        score, tag, reason = ask_local_qwen_scoring(title)
        return item, score, tag, reason

    new_inserted_count = 0
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(score_item, item): item for item in candidates}
        for future in as_completed(futures):
            item, score, tag, reason = future.result()
            title       = item.get("bidNtceNm", "").strip()
            institution = item.get("ntceInsttNm", "").strip() or "기관미상"
            source      = item.get("source", "G2B")
            reg_date    = item.get("bidNtceDt", "")[:10] if item.get("bidNtceDt") else "-"
            end_date_raw = item.get("bidClsDt") or item.get("bidClseDateTime") or item.get("bidClseDt") or ""
            end_date    = end_date_raw[:10] if end_date_raw.strip() else "-"
            link        = item.get("bidNtceDtlUrl", "")
            budget      = _parse_budget(item)
            is_g2b      = "_biz_div" in item

            cursor.execute("""
                INSERT OR IGNORE INTO announcements
                (institution, title, reg_date, end_date, link, score, category_tag, ai_reason, source, budget,
                 bid_no, biz_div, elig, elig_note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (institution, title, reg_date, end_date, link, score, tag, reason, source, budget,
                  item.get("bidNtceNo") if is_g2b else None,
                  item.get("_biz_div") if is_g2b else None,
                  item.get("_elig") if is_g2b else None,
                  item.get("_elig_note") if is_g2b else None))

            if cursor.rowcount > 0:
                new_inserted_count += 1
                div = f"/{item['_biz_div']}" if is_g2b else ""
                elig = f" [{item['_elig']}]" if is_g2b else ""
                print(f"📊 [{new_inserted_count}건] [{source}{div}] [{tag}] {score}점{elig} → {title}")

    conn.commit()
    conn.close()
    print("=" * 60)
    print(f"✨ 신규 적재: {new_inserted_count}건")
    print(f"✅ 완료.")


if __name__ == "__main__":
    run_innotium_reinforced_pipeline()
