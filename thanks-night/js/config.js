// ─────────────────────────────────────────────────────────────
//  행사 설정 — 이 파일만 고치면 됩니다.
// ─────────────────────────────────────────────────────────────

// 1) Firebase 웹 앱 설정을 붙여 넣으세요. (README의 "Firebase 연결" 참고)
//    비워 두면(null) 데모 모드로 동작합니다: 이 브라우저에만 저장됩니다.
//    이 값은 공개되어도 괜찮은 값입니다. 보안은 firestore.rules가 지킵니다.
export const FIREBASE = null;
/* 예시
export const FIREBASE = {
  apiKey: "AIza...",
  authDomain: "my-thanks-night.firebaseapp.com",
  projectId: "my-thanks-night",
  storageBucket: "my-thanks-night.appspot.com",
  messagingSenderId: "1234567890",
  appId: "1:1234567890:web:abcdef"
};
*/

// 1-1) Firebase 없이 쓰는 "실시간 중계" 모드 (로그인·영구 저장 없음)
//    FIREBASE 가 null 이면 공개 중계 서버(ntfy.sh)를 통해 휴대폰 → 무대 화면으로 바로 전달됩니다.
//    글은 중계 서버에 약 12시간 남고 그 뒤 사라집니다. 행사마다 TOPIC 을 새 임의 값으로 바꾸세요.
export const RELAY = { server: 'https://ntfy.sh', topic: 'thanks-night-99b32f3fdfa1' };

// 2) 화면에 보일 기본 문구. 당일에는 관리자 페이지에서도 바꿀 수 있어요.
export const EVENT = {
  title: '2026 연말 감사의 밤',
  subtitle: '한 해 동안 함께해 주셔서 고맙습니다',
  qrLine: '휴대폰 카메라로 찍고\n감사 인사를 남겨 주세요'
};

// 3) 회사 Google Workspace 계정만 받으려면 도메인을 적으세요. 예: 'mycompany.com'
//    (firestore.rules 의 같은 줄도 함께 켜 주세요.) 비워 두면 모든 Google 계정 허용.
export const ALLOWED_DOMAIN = '';

// 4) 메시지 길이 제한
export const MAX_TEXT = 50;
