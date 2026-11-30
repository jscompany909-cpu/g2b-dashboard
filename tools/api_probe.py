"""
tools/api_probe.py — 나라장터 입찰공고 API 진단 2차 (조회 전용, 1회성)
- 면허제한 오퍼레이션을 공고번호(inqryDiv=2)로 조회 가능한지
- 7일 구간 물품 목록·구매대상물품 건수 (호출량 산정)
- 용역 목록 전체 필드명
"""
import datetime, os, requests, xml.etree.ElementTree as ET

KEY = requests.utils.unquote(os.environ["G2B_API_KEY"])
BASE = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService/"
today = datetime.date.today()
b7 = (today - datetime.timedelta(days=6)).strftime("%Y%m%d") + "0000"
end = today.strftime("%Y%m%d") + "2359"


def call(op, **p):
    q = {"serviceKey": KEY, "numOfRows": "3", "pageNo": "1", **p}
    r = requests.get(BASE + op, params=q, timeout=30)
    body = r.text
    for k in {KEY, os.environ["G2B_API_KEY"]}:
        body = body.replace(k, "***")
    print(f"\n===== {op} {p} → HTTP {r.status_code}")
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        print("  비XML:", body[:300].replace("\n", " "))
        return [], None
    tc = root.findtext(".//totalCount")
    print(f"  resultCode={root.findtext('.//resultCode')} msg={root.findtext('.//resultMsg')} totalCount={tc}")
    return [{c.tag: (c.text or "") for c in it} for it in root.findall(".//item")], tc


# 1) 용역 목록 전체 필드명 (1건)
items, _ = call("getBidPblancListInfoServcPPSSrch", inqryDiv="1", inqryBgnDt=b7, inqryEndDt=end, numOfRows="1")
if items:
    print("  [용역 전체 필드]", list(items[0].keys()))
    print("  [업종·품명 관련 값]", {k: v for k, v in items[0].items()
                               if any(s in k.lower() for s in ("indstryty", "lcns", "prdct", "clsfc", "lmt", "rgn"))})
    bid = items[0]["bidNtceNo"]
else:
    bid = "R26BK01863868"

# 2) 면허제한: 공고번호 단건 조회
for no in (bid, "R26BK01863868"):
    rows, _ = call("getBidPblancListInfoLicenseLimit", inqryDiv="2", bidNtceNo=no)
    for r in rows:
        print("  -", {k: r.get(k) for k in ("bidNtceNo", "lmtGrpNo", "lcnsLmtNm", "permsnIndstrytyList", "bsnsDivNm")})

# 3) 7일 구간 건수 (호출량 산정)
call("getBidPblancListInfoServcPPSSrch", inqryDiv="1", inqryBgnDt=b7, inqryEndDt=end, numOfRows="1")
call("getBidPblancListInfoThngPPSSrch", inqryDiv="1", inqryBgnDt=b7, inqryEndDt=end, numOfRows="1")
call("getBidPblancListInfoThngPurchsObjPrdct", inqryDiv="1", inqryBgnDt=b7, inqryEndDt=end, numOfRows="1")
call("getBidPblancListInfoLicenseLimit", inqryDiv="1", inqryBgnDt=b7, inqryEndDt=end, numOfRows="1")
