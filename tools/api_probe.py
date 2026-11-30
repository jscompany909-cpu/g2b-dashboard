"""
tools/api_probe.py — 나라장터 입찰공고 API 필드 진단 (조회 전용, 1회성)

업종(면허)제한·세부품명번호를 어떤 오퍼레이션/필드로 받을 수 있는지 확인한다.
호출 수 약 10회. 인증키는 출력하지 않는다.
"""
import datetime, os, requests, xml.etree.ElementTree as ET

KEY = requests.utils.unquote(os.environ["G2B_API_KEY"])
BASE = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService/"
today = datetime.date.today()
d1 = (today - datetime.timedelta(days=1)).strftime("%Y%m%d")
d7 = (today - datetime.timedelta(days=7)).strftime("%Y%m%d")
end = today.strftime("%Y%m%d") + "2359"


def call(op, rows=3, **extra):
    p = {"serviceKey": KEY, "numOfRows": str(rows), "pageNo": "1", "inqryDiv": "1",
         "inqryBgnDt": d1 + "0000", "inqryEndDt": end, **extra}
    r = requests.get(BASE + op, params=p, timeout=30)
    body = r.text
    for k in {KEY, os.environ["G2B_API_KEY"]}:
        body = body.replace(k, "***")
    print(f"\n===== {op} {extra} → HTTP {r.status_code}")
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        print("  비XML:", body[:300].replace("\n", " "))
        return []
    print(f"  resultCode={root.findtext('.//resultCode')} msg={root.findtext('.//resultMsg')} "
          f"totalCount={root.findtext('.//totalCount')}")
    items = [{c.tag: (c.text or "") for c in it} for it in root.findall(".//item")]
    return items


def show(items, keys=None, n=3):
    if not items:
        print("  (item 없음)")
        return
    print("  [전체 필드]", list(items[0].keys()))
    for it in items[:n]:
        sel = {k: it.get(k, "") for k in (keys or it.keys()) if it.get(k)}
        print("  -", sel)


# 1) 용역 목록: 전체 필드 + 업종 관련 값
it = call("getBidPblancListInfoServcPPSSrch", rows=3)
show(it, keys=None, n=1)

# 2) 용역 목록에 업종코드 조건 (1468 컴퓨터관련서비스) — 파라미터 지원 여부
it = call("getBidPblancListInfoServcPPSSrch", rows=5, inqryBgnDt=d7 + "0000", indstrytyCd="1468")
show(it, keys=["bidNtceNo", "bidNtceNm", "ntceInsttNm"], n=5)

# 3) 면허(업종)제한 정보 오퍼레이션
it = call("getBidPblancListInfoLicenseLimit", rows=5)
show(it, n=5)

# 4) 물품 목록: 전체 필드
it = call("getBidPblancListInfoThngPPSSrch", rows=2)
show(it, keys=None, n=1)

# 5) 물품 목록에 세부품명번호 조건 (보안소프트웨어 4323320501)
it = call("getBidPblancListInfoThngPPSSrch", rows=5, inqryBgnDt=d7 + "0000", dtilPrdctClsfcNo="4323320501")
show(it, keys=["bidNtceNo", "bidNtceNm", "ntceInsttNm", "dtilPrdctClsfcNo", "dtilPrdctClsfcNoNm"], n=5)

# 6) 물품 구매대상물품(세부품명) 오퍼레이션
it = call("getBidPblancListInfoThngPurchsObjPrdct", rows=3)
show(it, n=3)
