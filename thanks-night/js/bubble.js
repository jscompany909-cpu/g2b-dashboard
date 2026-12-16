// 말풍선 하나를 만듭니다. 내용은 모두 textContent로 넣습니다.
export const FONTS = [
  { id: 'gaegu', fam: "'Gaegu'", label: '개구쟁이', k: 1 },
  { id: 'pen', fam: "'Nanum Pen Script'", label: '펜글씨', k: 1.28 },
  { id: 'gamja', fam: "'Gamja Flower'", label: '감자꽃', k: 1 },
  { id: 'melody', fam: "'Hi Melody'", label: '멜로디', k: 1.12 },
  { id: 'story', fam: "'Poor Story'", label: '이야기', k: 1 },
  { id: 'dodum', fam: "'Gowun Dodum'", label: '단정하게', k: .9 }
];
export const INKS = [
  ['#2b8fd6', '하늘'], ['#e04646', '빨강'], ['#8a4fc9', '보라'], ['#d64b9a', '분홍'],
  ['#1f9e78', '초록'], ['#b9770e', '금빛'], ['#3c3f48', '먹색']
];
export const TONES = [
  ['white', '흰 말풍선', '#fdfdff'], ['gray', '은은한 회색', '#b4b7c0'],
  ['sky', '하늘빛', '#e2f3fb'], ['blush', '분홍빛', '#fde6f0']
];
const PALS = [
  ['#8be3f2', '#f6d97c', '#c6a8f3', '#f59ad2'], ['#c6a8f3', '#8be3f2', '#f59ad2', '#f6d97c'],
  ['#f6d97c', '#f59ad2', '#8be3f2', '#c6a8f3'], ['#f59ad2', '#c6a8f3', '#f6d97c', '#8be3f2']
];
export const hash = s => { let h = 7; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) | 0; return Math.abs(h); };

export function bubble(m, w) {
  const f = FONTS.find(x => x.id === m.font) || FONTS[0];
  const tone = TONES.find(x => x[0] === m.tone) || TONES[0];
  const h = hash(m.id || m.text), p = PALS[h % PALS.length];
  const len = [...(m.text || '')].length;
  const base = len <= 6 ? 44 : len <= 10 ? 38 : len <= 16 ? 32 : len <= 26 ? 27 : 23;
  const fs = Math.round(base * f.k * (w / 320));
  const el = document.createElement('div');
  el.className = 'b' + (m.pinned ? ' pin' : '');
  el.style.cssText = `--w:${w}px;--fill:${tone[2]};--ink:${m.ink};--fs:${fs}px;--ss:${Math.round(18 * f.k * Math.max(.8, w / 320))}px;` +
    `--ang:${90 + (h % 4) * 45}deg;--c1:${p[0]};--c2:${p[1]};--c3:${p[2]};--c4:${p[3]};--tail:${22 + h % 50}%;--d:-${h % 7}s;` +
    `font-family:${f.fam},'Gowun Dodum',sans-serif`;
  const bi = document.createElement('div'); bi.className = 'bi';
  const t = document.createElement('p'); t.className = 'bt'; t.textContent = m.text;
  const s = document.createElement('p'); s.className = 'bs';
  for (const v of [m.team, m.name]) if (v) { const sp = document.createElement('span'); sp.textContent = v; s.append(sp); }
  bi.append(t, s); el.append(bi);
  return el;
}

export function qrSvg(text, px) {
  const q = window.qrcode(0, 'M'); q.addData(text); q.make();
  const n = q.getModuleCount(), cell = Math.max(2, Math.floor(px / n));
  return q.createSvgTag({ cellSize: cell, margin: 0, scalable: true });
}
