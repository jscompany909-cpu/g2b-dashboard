# 연말 감사의 밤 · 실시간 말풍선 방명록

참석자가 QR을 찍고 Google로 로그인해 감사 인사를 남기면, 무대 화면에 **네온 말풍선**으로 크게 떠올랐다가 다른 말풍선들과 함께 천천히 흘러갑니다. 남긴 글은 모두 Firebase에 보관돼요.

- 무대 화면: https://jscompany909-cpu.github.io/g2b-dashboard/thanks-night/
- 휴대폰 작성: https://jscompany909-cpu.github.io/g2b-dashboard/thanks-night/write.html
- 관리자: https://jscompany909-cpu.github.io/g2b-dashboard/thanks-night/admin.html
- QR 포스터: https://jscompany909-cpu.github.io/g2b-dashboard/thanks-night/qr.html

| 무대 화면 | 새 말풍선 도착 |
|---|---|
| ![무대 화면](docs/stage.jpg) | ![스포트라이트](docs/stage-spotlight.jpg) |

| 1. 시작 | 2. 작성 | 3. 완료 |
|---|---|---|
| ![](docs/phone-1-login.jpg) | ![](docs/phone-2-write.jpg) | ![](docs/phone-3-done.jpg) |

## 바로 쓰기 — 로그인 없음, 설치 없음

`js/config.js` 의 `FIREBASE` 가 `null` 이면 **실시간 중계 모드**로 동작합니다.
휴대폰에서 쓴 글이 공개 중계 서버 [ntfy.sh](https://ntfy.sh) 를 거쳐 무대 화면에 바로 뜹니다.

- 로그인도 가입도 필요 없어요. GitHub Pages만 켜면 끝.
- 글은 중계 서버에 **약 12시간** 남았다가 사라져요. 행사가 끝나면 관리자 페이지에서 **CSV 내려받기**로 보관하세요.
- 주제 이름(`RELAY.topic`)을 아는 사람은 누구나 글을 보거나 보낼 수 있어요. 행사마다 임의 값으로 바꾸세요.
- 같은 와이파이에서 수백 명이 한꺼번에 보내면 ntfy.sh의 IP별 전송 제한에 걸릴 수 있어요. 그럴 땐 "보내지 못했어요"가 뜨고, 휴대폰 데이터(LTE/5G)로 보내면 됩니다.
- 영구 보관과 Google 로그인이 필요하면 아래 **설치**(Firebase)를 따르세요.

## 페이지

| 주소 | 누가 | 하는 일 |
|---|---|---|
| `/` (index.html) | 무대 스크린 | 말풍선이 떠오르는 화면. 오른쪽 아래 참여 QR. `F` 전체 화면, `Q` QR 숨기기 |
| `/write.html` | 참석자 휴대폰 | Google 로그인 → 메시지·팀·이름·글씨체·색 고르기 → 띄우기 |
| `/admin.html` | 운영진 | 숨기기/강조, 화면 문구 바꾸기, CSV·JSON 내려받기, QR |
| `/qr.html` | 운영진 | 테이블에 둘 A4 QR 포스터 인쇄 |
| `/demo.html` | 리허설 | 무대 화면과 휴대폰을 한 화면에서 시연 |

주소 끝에 `?demo` 를 붙이면 이 브라우저 안에서만 동작하는 **데모 모드**가 됩니다(예시 말풍선 포함).

## 개선한 점 (첫 버전 대비)

- **새 말풍선 스포트라이트** – 도착하면 화면 가운데 크게 등장 → 다른 말풍선은 살짝 흐려짐 → 흐름에 합류. 여러 개가 몰려도 순서대로 보여 줌
- **자연스러운 흐름** – 말풍선 크기·위치가 조금씩 달라 격자처럼 보이지 않고, 위아래 가장자리에서 부드럽게 사라짐. 같은 글이 화면에 3개 이상 겹치지 않음
- **QR이 무대 화면에 상시 표시** + 인쇄용 포스터
- **Google 로그인** – 이름 자동 입력, 본인 글만 내릴 수 있음
- **카카오톡·네이버 등 앱 안 브라우저 대응** – QR을 카톡으로 찍으면 Google이 로그인을 막기 때문에, 기본 브라우저로 여는 버튼을 보여 줌
- **추천 문구** 버튼, 미리보기, 8초 연속 전송 방지
- **모두 보관** – 데이터베이스 규칙에서 삭제 자체를 막음. "숨기기/내리기"는 화면에서만 빠지고 기록은 남음
- **관리자** – 부적절한 글 즉시 숨기기, 좋은 글 "자주 띄우기", 제목·부제 실시간 변경, 엑셀용 CSV 백업

---

## 설치 — Google 로그인 + 영구 보관 (선택, 약 15분)

### 1. Firebase 프로젝트 만들기
1. <https://console.firebase.google.com> → **프로젝트 추가** (Google Analytics는 꺼도 됨)
2. 왼쪽 **빌드 → Authentication → 시작하기 → 로그인 방법 → Google → 사용 설정 → 저장**
3. Authentication → **설정 → 승인된 도메인 → 도메인 추가**: `<GitHub 아이디>.github.io`
4. **빌드 → Firestore Database → 데이터베이스 만들기** → 위치 `asia-northeast3 (서울)` → **프로덕션 모드**
5. Firestore → **규칙** 탭에 [`firestore.rules`](firestore.rules) 내용을 통째로 붙여 넣고 **게시**
6. 프로젝트 설정(⚙️) → **내 앱 → 웹(</>)** 앱 추가 → 나오는 `firebaseConfig` 값을 [`js/config.js`](js/config.js) 의 `FIREBASE` 에 붙여 넣기

### 2. 관리자 등록
Firestore → **컬렉션 시작** → 컬렉션 ID `admins` → 문서 ID에 **관리자 Gmail 주소**(예: `me@gmail.com`) → 필드는 아무거나(`role` = `admin`) → 저장.
관리자가 여러 명이면 문서를 더 만드세요.

### 3. GitHub Pages 켜기
저장소 **Settings → Pages → Source: Deploy from a branch → `main` / `(root)` → Save**.
1–2분 뒤 `https://<GitHub 아이디>.github.io/<저장소 이름>/` 에서 열립니다.

### (선택) 회사 계정만 받기
`js/config.js` 의 `ALLOWED_DOMAIN` 과 `firestore.rules` 의 주석 줄을 같은 도메인으로 켜세요.

## 행사 당일 체크리스트

- [ ] 무대 PC에서 `/` 를 열고 `F` 로 전체 화면 (마우스를 움직이면 버튼이 잠깐 나타남)
- [ ] 휴대폰 2대로 QR 찍어서 로그인 → 글 남기기 → 무대에 뜨는지 확인 (카카오톡 QR, 기본 카메라 둘 다)
- [ ] `/admin.html` 을 운영진 노트북/휴대폰에 띄워 두기 → 이상한 글은 **숨기기**
- [ ] `/qr.html` 포스터를 테이블 수만큼 인쇄
- [ ] 행사 뒤 관리자 페이지에서 **CSV 내려받기**로 백업

## 비용
Firebase 무료(Spark) 요금제로 충분합니다. 하루 읽기 5만 회·쓰기 2만 회까지 무료이고, 300명이 한 번씩 남기고 무대 화면 2대가 4시간 켜져 있어도 한도에 한참 못 미칩니다.

## 구조
```
index.html  write.html  admin.html  qr.html  demo.html
css/common.css         공통 색·말풍선 스타일
js/config.js           ← Firebase 값과 행사 문구 (여기만 수정)
js/store.js            Firebase / 데모 저장소, 앱 내 브라우저 감지
js/bubble.js           말풍선 그리기, 글씨체·색 목록, QR
js/vendor/qrcode.js    QR 생성기 (MIT, Kazuhiko Arase)
firestore.rules        보안 규칙 (삭제 금지, 본인 글만 내리기, 관리자만 숨기기)
```
빌드 과정 없이 정적 파일만으로 동작합니다.
