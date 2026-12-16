// 데이터 저장소: Firebase(실서비스) 또는 데모(이 브라우저의 localStorage + 탭 간 실시간 동기화)
import { FIREBASE, EVENT, ALLOWED_DOMAIN, MAX_TEXT, RELAY } from './config.js';

const SDK = 'https://www.gstatic.com/firebasejs/10.14.1/';
const params = new URLSearchParams(location.search);
const hasFirebase = !!(FIREBASE && FIREBASE.apiKey);
export const isDemo = params.has('demo') || (!hasFirebase && !(RELAY && RELAY.topic));
export const isRelay = !isDemo && !hasFirebase;

const str = (v, n) => String(v ?? '').slice(0, n);
const ms = v => typeof v === 'number' ? v : v && typeof v.toMillis === 'function' ? v.toMillis() : Date.now();

export function clean(id, d) {
  return {
    id: String(id),
    text: str(d.text, MAX_TEXT),
    team: str(d.team, 16),
    name: str(d.name, 12),
    ink: /^#[0-9a-f]{6}$/i.test(d.ink) ? d.ink : '#3c3f48',
    font: str(d.font, 12),
    tone: str(d.tone, 12),
    uid: str(d.uid, 128),
    createdAt: ms(d.createdAt),
    hidden: !!d.hidden,
    deleted: !!d.deleted,
    pinned: !!d.pinned
  };
}
const pick = m => ({
  text: str(m.text, MAX_TEXT).trim(), team: str(m.team, 16).trim(), name: str(m.name, 12).trim(),
  ink: m.ink, font: m.font, tone: m.tone
});
export const visible = m => !m.hidden && !m.deleted;

export function createStore() { return isDemo ? demoStore() : isRelay ? relayStore() : firebaseStore(); }

/* ───────────── Firebase ───────────── */
async function firebaseStore() {
  const [{ initializeApp }, A, F] = await Promise.all([
    import(SDK + 'firebase-app.js'), import(SDK + 'firebase-auth.js'), import(SDK + 'firebase-firestore.js')
  ]);
  const app = initializeApp(FIREBASE);
  const auth = A.getAuth(app);
  auth.languageCode = 'ko';
  const db = F.getFirestore(app);
  let user = null, admin = null;
  A.getRedirectResult(auth).catch(() => {});

  return {
    mode: 'firebase',
    get user() { return user; },
    onAuth(cb) {
      return A.onAuthStateChanged(auth, u => {
        admin = null;
        user = u ? { uid: u.uid, name: u.displayName || '', email: u.email || '', photo: u.photoURL || '' } : null;
        if (u) F.setDoc(F.doc(db, 'users', u.uid),
          { name: user.name, email: user.email, lastLogin: F.serverTimestamp() }, { merge: true }).catch(() => {});
        cb(user);
      });
    },
    async signIn() {
      const p = new A.GoogleAuthProvider();
      p.setCustomParameters(ALLOWED_DOMAIN ? { prompt: 'select_account', hd: ALLOWED_DOMAIN } : { prompt: 'select_account' });
      try { await A.signInWithPopup(auth, p); }
      catch (e) {
        if (e.code === 'auth/popup-blocked' || e.code === 'auth/operation-not-supported-in-this-environment')
          return A.signInWithRedirect(auth, p);
        throw e;
      }
    },
    signOut: () => A.signOut(auth),
    subscribe(cb, err) {
      const q = F.query(F.collection(db, 'messages'), F.orderBy('createdAt', 'desc'), F.limit(1000));
      return F.onSnapshot(q, { includeMetadataChanges: false }, s => {
        cb(s.docs.map(d => clean(d.id, d.data({ serverTimestamps: 'estimate' }))).reverse(), { fromCache: s.metadata.fromCache });
      }, err);
    },
    // 휴대폰은 내 글만 구독해요(무료 한도 절약: 300명이 전체를 구독하면 읽기 횟수가 크게 늘어요)
    subscribeMine(uid, cb) {
      const q = F.query(F.collection(db, 'messages'), F.where('uid', '==', uid));
      return F.onSnapshot(q, s => cb(s.docs.map(d => clean(d.id, d.data({ serverTimestamps: 'estimate' }))).sort((a, b) => a.createdAt - b.createdAt)), () => {});
    },
    async add(m) {
      if (!user) throw Object.assign(new Error('로그인이 필요해요'), { code: 'auth' });
      const r = await F.addDoc(F.collection(db, 'messages'), {
        ...pick(m), uid: user.uid, createdAt: F.serverTimestamp(), hidden: false, deleted: false, pinned: false
      });
      return r.id;
    },
    softDelete: id => F.updateDoc(F.doc(db, 'messages', id), { deleted: true }),
    setFlags: (id, f) => F.updateDoc(F.doc(db, 'messages', id), f),
    async isAdmin() {
      if (!user?.email) return false;
      if (admin !== null) return admin;
      try { admin = (await F.getDoc(F.doc(db, 'admins', user.email))).exists(); } catch (e) { admin = false; }
      return admin;
    },
    onSettings(cb) {
      return F.onSnapshot(F.doc(db, 'settings', 'event'),
        s => cb({ ...EVENT, ...(s.exists() ? s.data() : {}) }), () => cb({ ...EVENT }));
    },
    saveSettings: s => F.setDoc(F.doc(db, 'settings', 'event'), s, { merge: true })
  };
}

/* ───────────── 실시간 중계 (ntfy.sh, 로그인 없음) ───────────── */
function relayStore() {
  const base = RELAY.server.replace(/\/$/, '') + '/' + encodeURIComponent(RELAY.topic);
  const msgs = new Map(), flags = {};
  let settings = { ...EVENT }, ready = false, t = null, connected = false;
  const subs = new Set(), sets = new Set();
  let uid = '';
  try { uid = localStorage.getItem('gb-uid') || ''; } catch (e) {}
  if (!uid) { uid = 'u' + Math.random().toString(36).slice(2, 12); try { localStorage.setItem('gb-uid', uid); } catch (e) {} }
  const user = { uid, name: '', email: '', photo: '' };
  const list = () => [...msgs.values()].map(m => clean(m.id, { ...m, ...(flags[m.id] || {}) })).sort((a, b) => a.createdAt - b.createdAt);
  const emit = () => { if (!ready) return; clearTimeout(t); t = setTimeout(() => { const l = list(); subs.forEach(f => f(l, { fromCache: !connected })); }, 60); };
  const emitS = () => sets.forEach(f => f(settings));
  const goReady = () => { if (ready) return; ready = true; emit(); };
  setTimeout(goReady, 4000);
  const es = new EventSource(base + '/sse?since=all');
  es.addEventListener('open', () => { connected = true; setTimeout(() => { goReady(); emit(); }, 1200); });
  es.addEventListener('error', () => { if (connected) { connected = false; emit(); } });
  es.onmessage = e => {
    let j, b; try { j = JSON.parse(e.data); } catch (x) { return; }
    if (j.event && j.event !== 'message') return;
    try { b = JSON.parse(j.message); } catch (x) { return; }
    if (!b || typeof b !== 'object' || typeof b.id !== 'string') return;
    if (b.t === 'msg' && b.m) msgs.set(b.id, { ...b.m, id: b.id, uid: String(b.uid || ''), createdAt: (Number(j.time) || Date.now() / 1000) * 1000 });
    else if (b.t === 'flag' && b.f) flags[b.id] = { ...flags[b.id], hidden: b.f.hidden ?? flags[b.id]?.hidden, deleted: b.f.deleted ?? flags[b.id]?.deleted, pinned: b.f.pinned ?? flags[b.id]?.pinned };
    else if (b.t === 'set' && b.s) { settings = { ...settings, title: str(b.s.title, 40), subtitle: str(b.s.subtitle, 60), qrLine: str(b.s.qrLine, 60) }; emitS(); }
    emit();
  };
  const post = async o => {
    const r = await fetch(base, { method: 'POST', body: JSON.stringify(o) });
    if (!r.ok) throw Object.assign(new Error('relay ' + r.status), { code: r.status === 429 ? 'rate' : 'relay' });
  };
  const rid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  return Promise.resolve({
    mode: 'relay',
    get user() { return user; },
    onAuth(cb) { setTimeout(() => cb(user)); return () => {}; },
    async signIn() {}, async signOut() {},
    subscribe(cb) { subs.add(cb); if (ready) setTimeout(() => cb(list(), { fromCache: !connected })); return () => subs.delete(cb); },
    subscribeMine(id, cb) { const f = l => cb(l.filter(m => m.uid === id)); subs.add(f); if (ready) setTimeout(() => f(list())); return () => subs.delete(f); },
    async add(m) { const id = rid(); await post({ t: 'msg', id, uid, m: pick(m) }); return id; },
    softDelete: id => post({ t: 'flag', id, f: { deleted: true } }),
    setFlags: (id, f) => post({ t: 'flag', id, f }),
    async isAdmin() { return true; },
    onSettings(cb) { sets.add(cb); setTimeout(() => cb(settings)); return () => sets.delete(cb); },
    saveSettings: s => post({ t: 'set', id: 's', s })
  });
}

/* ───────────── 데모 ───────────── */
const SAMPLE = [
  ['한 해 동안 정말\n고마웠어요', '운영팀', '류수연', '#2b8fd6', 'gamja', 'white'],
  ['좋은 기운\n받아가요', '운영팀', '박하준', '#3c3f48', 'story', 'white'],
  ['멋진\n한 해였어요', '개발팀', '김다솜', '#b9770e', 'gaegu', 'gray'],
  ['모두의 내년이 빛나길', '총무팀', '이주원', '#8a4fc9', 'gaegu', 'white'],
  ['덕분에 든든했어요', '디자인팀', '정하늘', '#e04646', 'pen', 'blush'],
  ['내년에도 함께해요', '영업팀', '최민서', '#1f9e78', 'melody', 'sky'],
  ['수고 많으셨습니다!', '기획팀', '오지훈', '#d64b9a', 'gamja', 'white'],
  ['우리 팀 최고', '마케팅팀', '한유진', '#2b8fd6', 'pen', 'white'],
  ['늘 응원합니다', '재무팀', '서도윤', '#3c3f48', 'dodum', 'sky']
];
function demoStore() {
  const K = 'gb-demo-messages', KU = 'gb-demo-user', KS = 'gb-demo-settings';
  const read = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } };
  const write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  let list = read(K, null);
  if (!Array.isArray(list)) {
    const t = Date.now() - SAMPLE.length * 60000;
    list = SAMPLE.map((s, i) => ({ id: 'sample' + i, text: s[0], team: s[1], name: s[2], ink: s[3], font: s[4], tone: s[5], uid: 'sample', createdAt: t + i * 60000 }));
    write(K, list);
  }
  let user = read(KU, null);
  const subs = new Set(), auths = new Set(), sets = new Set();
  const bc = 'BroadcastChannel' in window ? new BroadcastChannel('gb-demo') : null;
  const emit = () => { const l = list.map(x => clean(x.id, x)); subs.forEach(f => f(l, { fromCache: false })); };
  const emitS = () => { const s = { ...EVENT, ...read(KS, {}) }; sets.forEach(f => f(s)); };
  const sync = () => { list = read(K, list); user = read(KU, null); emit(); emitS(); };
  if (bc) bc.onmessage = sync;
  addEventListener('storage', e => { if ([K, KU, KS].includes(e.key)) sync(); });
  // 저장소를 못 쓰는 미리보기 화면(iframe)에서도 동기화되도록 부모 창을 거쳐 전달
  const relay = () => { if (window.parent !== window) try { window.parent.postMessage({ gbDemo: list }, '*'); } catch (e) {} };
  addEventListener('message', e => { if (e.data && Array.isArray(e.data.gbDemo)) { list = e.data.gbDemo; write(K, list); emit(); } });
  const commit = () => { write(K, list); emit(); bc?.postMessage(1); relay(); };
  const update = (id, f) => { list = list.map(x => x.id === id ? { ...x, ...f } : x); commit(); };

  return Promise.resolve({
    mode: 'demo',
    get user() { return user; },
    onAuth(cb) { auths.add(cb); setTimeout(() => cb(user)); return () => auths.delete(cb); },
    async signIn() {
      user = { uid: 'demo-' + Math.random().toString(36).slice(2, 9), name: '', email: 'demo@example.com', photo: '' };
      write(KU, user); auths.forEach(f => f(user));
    },
    async signOut() { user = null; try { localStorage.removeItem(KU); } catch (e) {} auths.forEach(f => f(null)); },
    subscribe(cb) { subs.add(cb); setTimeout(() => cb(list.map(x => clean(x.id, x)), { fromCache: false })); return () => subs.delete(cb); },
    subscribeMine(uid, cb) { const f = l => cb(l.filter(m => m.uid === uid)); subs.add(f); setTimeout(() => f(list.map(x => clean(x.id, x)))); return () => subs.delete(f); },
    async add(m, uid) {
      const id = 'd' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
      list = [...list, { id, ...pick(m), uid: uid || user?.uid || 'demo', createdAt: Date.now() }];
      commit(); return id;
    },
    async softDelete(id) { update(id, { deleted: true }); },
    async setFlags(id, f) { update(id, f); },
    async isAdmin() { return true; },
    onSettings(cb) { sets.add(cb); setTimeout(() => cb({ ...EVENT, ...read(KS, {}) })); return () => sets.delete(cb); },
    async saveSettings(s) { write(KS, { ...read(KS, {}), ...s }); emitS(); bc?.postMessage(1); },
    async reset() { try { localStorage.removeItem(K); } catch (e) {} location.reload(); }
  });
}

// 휴대폰에 내장된 앱 브라우저(카카오톡, 네이버, 인스타그램 등)는 Google 로그인을 막습니다.
export function inAppBrowser() {
  const ua = navigator.userAgent;
  const m = ua.match(/KAKAOTALK|NAVER\(inapp|Instagram|FBAN|FBAV|Line\/|DaumApps|everytimeApp|SamsungBrowser\/[\d.]+ .*CrossApp|; wv\)/i);
  return m ? m[0] : '';
}
export function openExternal() {
  const url = location.href;
  const ua = navigator.userAgent;
  if (/KAKAOTALK/i.test(ua)) { location.href = 'kakaotalk://web/openExternal?url=' + encodeURIComponent(url); return true; }
  if (/Android/i.test(ua)) {
    location.href = 'intent://' + url.replace(/^https?:\/\//, '') + '#Intent;scheme=https;package=com.android.chrome;end';
    return true;
  }
  return false;
}

export function writeUrl() {
  const u = new URL('write.html', location.href);
  if (isDemo && params.has('demo')) u.search = '?demo';
  return u.href;
}
