// 같이걷길 서비스 기획서 발표자료(10장) 빌드 스크립트
// 입력: docs/plan/think/서비스기획서스크립트.md (화면 글은 아래 코드에 옮김, 발표 노트는 스크립트에서 읽음)
// 출력: docs/plan/think/서비스기획서.pptx
// 규칙: references/pptx-guide.md + 10/20/30 규칙(10장, 20분, 글자 30pt 이상)
// 실행: NODE_PATH={pptxgenjs가 설치된 node_modules} node tools/pitch/build-service-deck.js
"use strict";
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const sizeOf = require("image-size").imageSize || require("image-size");

const ROOT = path.resolve(__dirname, "..", "..");
const THINK = path.join(ROOT, "docs/plan/think");
const SCRIPT = path.join(THINK, "서비스기획서스크립트.md");
const OUT = path.join(THINK, "서비스기획서.pptx");
const IMG = (n) => path.join(THINK, "images/pitch", n);

// 6-1 팔레트
const C = {
  title: "2C2926", lead: "000000",
  navy: "1E2A5C", blue: "2E74C6", ink: "2B3242",
  slate: "4A5364", sub: "7C8598", body: "3B4557",
  tint: "EEF3FA", altRow: "F5F8FC", tableHead: "E2EEF9",
  dark: "404155", border: "D9E0EC", line: "EDF0F6", pill: "C3CEE0",
  titleLine: "E2E8F0", footLine: "E9ECF3", pageNum: "6B6B7B", white: "FFFFFF",
};
const FONT = "Pretendard";
// 6-2 최소 글자 크기: 10/20/30 규칙에 따라 30pt (가이드 기본 14pt보다 엄격)
const MIN_FONT = 30;
const fsMin = (s) => {
  if (s < MIN_FONT) throw new Error(`fontSize ${s} < ${MIN_FONT}pt 금지(10/20/30 규칙)`);
  return s;
};
const LAYOUT = "내용_단쪽";
const X0 = 0.557, CW = 14.9, XR = X0 + CW;
const TOP = 1.25, BOTTOM = 8.3; // 출처 줄을 두지 않으므로 본문은 푸터(8.5″) 위까지 씀

let pptx;

function defineContentLayout() {
  pptx.defineSlideMaster({
    title: LAYOUT,
    background: { color: C.white },
    objects: [
      { line: { x: 0.556, y: 0.95, w: 14.888, h: 0, line: { color: C.titleLine, width: 1.5 } } },
      { text: { text: "무단전재 및 배포 금지",
          options: { x: 0.4875, y: 8.517, w: 1.675, h: 0.27, fontFace: FONT, fontSize: 12, color: "A6A6A6", margin: 0 } } },
      { placeholder: { options: { name: "title", type: "title", x: X0, y: 0.109, w: 15.025, h: 0.906,
          fontFace: FONT, fontSize: 32, bold: true, color: C.title, margin: 0, align: "left", valign: "middle" },
          text: "" } },
    ],
    slideNumber: { x: 11.913, y: 8.517, w: 3.6, h: 0.25, fontFace: FONT, fontSize: 16, color: C.pageNum, align: "right" },
  });
}

// ---------- 공통 도우미 ----------
function txt(slide, text, o) {
  const { x, y, w, h, size = 30, bold = false, italic = false, color = C.ink, align = "left", valign = "middle" } = o;
  if (x < X0 - 0.01 || x + w > XR + 0.01 || y < TOP - 0.01 || y + h > BOTTOM + 0.01)
    throw new Error(`본문 영역 밖: ${JSON.stringify({ text, x, y, w, h })}`);
  slide.addText(text, { x, y, w, h, fontFace: FONT, fontSize: fsMin(size), bold, italic, color, align, valign,
    margin: Math.round((o.margin ?? 0.12) * 72), isTextBox: true, // pptxgenjs margin 단위는 pt라 인치를 바꿔 넣음
    paraSpaceAfter: 0, lineSpacingMultiple: 0.95 });
}
function box(slide, o) {
  const { x, y, w, h, fill = C.tint, border = C.border, dash, radius = 0.1 } = o;
  slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: radius,
    fill: { color: fill }, line: border ? { color: border, width: 1.25, dashType: dash || "solid" } : { type: "none" } });
}
function card(slide, text, o) {
  box(slide, o);
  txt(slide, text, { ...o, margin: o.margin ?? 0.2 });
}
function header(slide, text, { x, y, w, h = 0.72, accent = false, fill }) {
  box(slide, { x, y, w, h, fill: fill || (accent ? C.blue : C.navy), border: null, radius: 0.06 });
  txt(slide, text, { x, y, w, h, color: C.white, bold: true, align: "center" });
}
function badge(slide, n, { x, y, size = 0.72, color = C.blue }) {
  box(slide, { x, y, w: size, h: size, fill: color, border: null, radius: 0.06 });
  txt(slide, String(n), { x, y, w: size, h: size, color: C.white, bold: true, align: "center", margin: 0 });
}
function badgeItem(slide, n, text, { x, y, w, h, color = C.blue, fill = C.altRow }) {
  box(slide, { x, y, w, h, fill });
  badge(slide, n, { x: x + 0.18, y: y + (h - 0.72) / 2, color });
  txt(slide, text, { x: x + 1.05, y, w: w - 1.15, h });
}
function callout(slide, text, { x, y, w, h, size = 36 }) {
  slide.addShape(pptx.shapes.RECTANGLE, { x, y, w: 0.09, h, fill: { color: C.blue }, line: { type: "none" } });
  txt(slide, text, { x: x + 0.2, y, w: w - 0.2, h, size, bold: true, italic: true, color: C.navy });
}
function arrow(slide, { x1, y1, x2, y2, color = C.sub, dash = "solid", width = 3 }) {
  slide.addShape(pptx.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1, line: { color, width, dashType: dash, endArrowType: "triangle" } });
}
// 이미지: 상자를 가득 채우도록 잘라 넣음. 파일이 없으면 같은 크기의 빈 틀 + 필 라벨 '이미지 자리'
function image(slide, file, { x, y, w, h, label }) {
  const p = IMG(file);
  if (fs.existsSync(p)) {
    const d = sizeOf(fs.readFileSync(p));
    const r = d.width / d.height;
    slide.addImage({ path: p, x, y, w: r * h > w ? r * h : w, h: r * h > w ? h : w / r,
      sizing: { type: "cover", w, h } });
    slide.addShape(pptx.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.04, fill: { type: "none" },
      line: { color: C.border, width: 1 } });
  } else {
    box(slide, { x, y, w, h, fill: C.altRow, border: C.pill, dash: "dash" });
    txt(slide, "이미지 자리", { x: x + w / 2 - 1.6, y: y + h / 2 - 0.4, w: 3.2, h: 0.8, bold: true, color: C.navy, align: "center" });
    missing.push(file);
  }
  if (label) {
    const lw = Math.min(w - 0.3, 0.42 * label.length + 0.6);
    box(slide, { x: x + 0.15, y: y + h - 0.85, w: lw, h: 0.7, fill: C.tint, border: C.pill, radius: 0.35 });
    txt(slide, label, { x: x + 0.15, y: y + h - 0.85, w: lw, h: 0.7, bold: true, color: C.navy, align: "center", margin: 0.05 });
  }
}
const missing = [];

const CHART_FONT = { fontFace: FONT };
function barChart(slide, { x, y, w, h, labels, series, colors, valMin, valMax, fmt = "#,##0", legend = true }) {
  slide.addChart(pptx.charts.BAR, series.map(([name, values]) => ({ name, labels, values })), {
    x, y, w, h, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
    chartColors: colors,
    catAxisLabelFontFace: FONT, catAxisLabelFontSize: fsMin(30), catAxisLabelColor: C.ink,
    valAxisHidden: true, valGridLine: { style: "none" }, valAxisMinVal: valMin, valAxisMaxVal: valMax,
    catAxisLineShow: true, catAxisLineColor: C.border,
    showValue: true, dataLabelFontFace: FONT, dataLabelFontSize: fsMin(30), dataLabelColor: C.ink,
    dataLabelFormatCode: fmt, dataLabelPosition: "outEnd",
    showLegend: legend, legendPos: "t", legendFontFace: FONT, legendFontSize: fsMin(30), legendColor: C.ink,
    ...CHART_FONT,
  });
}

// ---------- 발표 노트: 스크립트에서 장마다 '발표 시간' ~ '예상 질문과 답'을 옮김 ----------
function loadNotes() {
  const md = fs.readFileSync(SCRIPT, "utf8");
  const parts = md.split(/\n## (?=\d+\. )/).slice(1);
  const out = {};
  for (const p of parts) {
    const n = parseInt(p, 10);
    const body = p.split(/\n---\s*\n/)[0];
    const i = body.indexOf("**발표 시간**");
    const title = body.split("\n")[0].replace(/^\d+\.\s*/, "").trim();
    let note = i >= 0 ? body.slice(i) : "";
    note = note.replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, "$1($2)").replace(/\*\*/g, "").replace(/ {2}$/gm, "").trim();
    out[n] = { title, note };
  }
  return out;
}

// ---------- 슬라이드 ----------
function newSlide(n) {
  const s = pptx.addSlide({ masterName: LAYOUT });
  s.addText(NOTES[n].title, { placeholder: "title" });
  s.addNotes(NOTES[n].note);
  return s;
}

async function createSlide01() {
  const s = newSlide(1);
  const w = 7.3;
  card(s, "걷는 힘이 다른 50 ~ 60대 부부의", { x: X0, y: 1.3, w, h: 1.0 });
  arrow(s, { x1: X0 + w / 2, y1: 2.32, x2: X0 + w / 2, y2: 2.6 });
  card(s, "\"쉬자\" 못 해 갈라지는 나들이를", { x: X0, y: 2.62, w, h: 1.0 });
  arrow(s, { x1: X0 + w / 2, y1: 3.64, x2: X0 + w / 2, y2: 3.92 });
  card(s, "쉼이 정류장으로 정해진 길로 풂", { x: X0, y: 3.94, w, h: 1.0, fill: C.tableHead });
  callout(s, "둘 다 눈치 없이 쉬며 끝까지 함께", { x: X0, y: 5.25, w, h: 1.45 });
  box(s, { x: X0, y: 7.0, w, h: 0.95, fill: C.dark, border: null, radius: 0.06 });
  txt(s, "첫 투자 7억 원 요청(추정 계획)", { x: X0, y: 7.0, w, h: 0.95, color: C.white, bold: true, align: "center" });
  image(s, "hero-couple-bench-rest.png", { x: 8.15, y: 1.3, w: XR - 8.15, h: 6.65 });
}

async function createSlide02() {
  const s = newSlide(2);
  const y = 1.3, hh = 0.72, bodyY = y + hh + 0.15, bodyH = 4.5, gap = 0.45;
  const cols = [3.0, 3.5, 4.15, 2.9];
  let x = X0;
  const xs = cols.map((w) => { const v = x; x += w + gap; return v; });
  header(s, "고객", { x: xs[0], y, w: cols[0] });
  header(s, "현상문제", { x: xs[1], y, w: cols[1], accent: true });
  header(s, "근본원인", { x: xs[2], y, w: cols[2], fill: C.dark });
  header(s, "해결 방향", { x: xs[3], y, w: cols[3] });
  card(s, "걷는 힘 차이 큰 50 ~ 60대 부부", { x: xs[0], y: bodyY, w: cols[0], h: bodyH, valign: "middle" });
  card(s, "① 맞지 않는 길로 갈라지고 되돌아옴", { x: xs[1], y: bodyY, w: cols[1], h: (bodyH - 0.2) / 2, fill: C.altRow });
  card(s, "② \"쉬자\", \"화장실 가자\"를 못 꺼냄", { x: xs[1], y: bodyY + (bodyH + 0.2) / 2, w: cols[1], h: (bodyH - 0.2) / 2, fill: C.altRow });
  box(s, { x: xs[2], y: bodyY, w: cols[2], h: bodyH, fill: C.tableHead, border: C.dark });
  txt(s, "'나 때문에 상대가 손해 본다'는 마음", { x: xs[2], y: bodyY, w: cols[2], h: bodyH, size: 36, bold: true, color: C.navy, margin: 0.25, align: "center" });
  card(s, "둘 다 눈치 없이 쉬어 가는 걷기", { x: xs[3], y: bodyY, w: cols[3], h: bodyH });
  for (let i = 0; i < 3; i++) {
    const ax = xs[i] + cols[i] + 0.04;
    arrow(s, { x1: ax, y1: bodyY + bodyH / 2, x2: ax + gap - 0.08, y2: bodyY + bodyH / 2, color: C.blue, width: 4 });
  }
  box(s, { x: X0, y: 7.05, w: CW, h: 0.9, fill: C.tint });
  txt(s, "근거: 가상 인터뷰 10명 모두 겪음(팀이 만든 가상 조사)", { x: X0, y: 7.05, w: CW, h: 0.9, color: C.slate, align: "center" });
}

async function createSlide03() {
  const s = newSlide(3);
  callout(s, "UVP(한 줄 약속): 부부 걷기 버스 노선표", { x: X0, y: 1.3, w: CW, h: 0.95, size: 36 });
  const w = 8.0;
  badgeItem(s, 1, "쉼 정류장 길: 쉼터가 30 ~ 40분마다", { x: X0, y: 2.55, w, h: 1.2 });
  badgeItem(s, 2, "'우리 쉼' 버튼: 누가 눌렀는지 안 보임", { x: X0, y: 3.9, w, h: 1.2 });
  badgeItem(s, 3, "쉬면 열리는 자녀 응원(화장실 비공개)", { x: X0, y: 5.25, w, h: 1.2 });
  box(s, { x: X0, y: 6.75, w, h: 1.2, fill: C.dark, border: null, radius: 0.06 });
  txt(s, "지금: 60대 걷기여행 63.6%로 1위", { x: X0, y: 6.75, w, h: 1.2, color: C.white, bold: true, margin: 0.25 });
  image(s, "two-phones-rest-signal.png", { x: X0 + w + 0.35, y: 2.55, w: XR - (X0 + w + 0.35), h: 5.4, label: "쓰는 모습" });
}

async function createSlide04() {
  const s = newSlide(4);
  const lw = 7.2;
  txt(s, "한 해 시장 크기(추정)", { x: X0, y: 1.25, w: lw, h: 0.65, bold: true, color: C.navy });
  const tiers = [["TAM(전체)", "3,800억 원", 1.0, C.navy], ["SAM(공략)", "1,150억 원", 0.78, C.blue], ["SOM(3년 목표)", "35억 원", 0.56, C.dark]];
  tiers.forEach(([name, v, r, color], i) => {
    const w = lw * r, x = X0 + (lw - w) / 2, y = 2.0 + i * 1.25;
    box(s, { x, y, w, h: 1.12, fill: color, border: null, radius: 0.06 });
    txt(s, `${name}\n${v}`, { x, y, w, h: 1.12, color: C.white, bold: true, align: "center", margin: 0.05 });
  });
  card(s, "SOM = 4.85만 쌍 × 7.14만 원", { x: X0, y: 5.85, w: lw, h: 0.95 });
  box(s, { x: X0, y: 6.95, w: lw, h: 1.0, fill: C.tableHead, border: C.blue });
  txt(s, "계획 매출은 9.35억 원(추정)", { x: X0, y: 6.95, w: lw, h: 1.0, bold: true, color: C.navy, margin: 0.2 });

  const rx = X0 + lw + 0.5, rw = XR - rx;
  box(s, { x: rx, y: 1.25, w: rw, h: 0.8, fill: C.dark, border: null, radius: 0.06 });
  txt(s, "경쟁: 모두 '한 사람 기준'", { x: rx, y: 1.25, w: rw, h: 0.8, color: C.white, bold: true, align: "center" });
  const H = (t) => ({ text: t, options: { fill: { color: C.tableHead }, color: C.navy, bold: true, align: "center" } });
  const ox = (t, us) => ({ text: t, options: { align: "center", bold: us, color: us ? C.blue : C.slate, fill: { color: us ? C.tint : C.white } } });
  s.addTable([
    [H("구분"), H("두 사람 기준"), H("확인한 쉼터"), H("쉼 신호")],
    [{ text: "트랭글, 램블러", options: {} }, ox("X"), ox("X"), ox("X")],
    [{ text: "네이버 지도", options: { fill: { color: C.altRow } } }, ox("X"), ox("X"), ox("X")],
    [{ text: "같이걷길(계획)", options: { bold: true, color: C.navy, fill: { color: C.tint } } }, ox("O", true), ox("O", true), ox("O", true)],
  ], { x: rx, y: 2.25, w: rw, colW: [2.95, (rw - 2.95) / 3, (rw - 2.95) / 3, (rw - 2.95) / 3], rowH: [1.35, 1.15, 1.15, 1.15],
    fontFace: FONT, fontSize: fsMin(30), color: C.ink, valign: "middle", margin: 0.08,
    border: { type: "solid", color: C.border, pt: 1 } });
}

async function createSlide05() {
  const s = newSlide(5);
  const lw = 7.6;
  header(s, "따라 하기 어려운 까닭 둘", { x: X0, y: 1.3, w: lw });
  badgeItem(s, 1, "계절 4번 다시 확인한 쉼터 정보", { x: X0, y: 2.2, w: lw, h: 1.3, color: C.navy });
  badgeItem(s, 2, "걸음 보상 서비스는 따라 하면 제 손해", { x: X0, y: 3.7, w: lw, h: 1.3, color: C.navy });
  box(s, { x: X0, y: 5.3, w: lw, h: 1.3, fill: C.tableHead, border: C.blue });
  txt(s, "지금 0개 → 30, 80, 150개 길 목표", { x: X0, y: 5.3, w: lw, h: 1.3, bold: true, color: C.navy, margin: 0.25 });
  const rx = X0 + lw + 0.4, rw = XR - rx;
  image(s, "field-check-rest-stop.png", { x: rx, y: 1.3, w: rw, h: 4.25, label: "현장 확인" });
  box(s, { x: rx, y: 5.8, w: rw, h: 2.15, fill: C.altRow, border: C.border });
  box(s, { x: rx + 0.2, y: 5.98, w: 2.55, h: 0.7, fill: C.dark, border: null, radius: 0.06 });
  txt(s, "방어선 아님", { x: rx + 0.2, y: 5.98, w: 2.55, h: 0.7, color: C.white, bold: true, align: "center", margin: 0.03 });
  txt(s, "특허, 화면 설계는 보이면 따라 함", { x: rx + 0.2, y: 6.8, w: rw - 0.4, h: 1.0, color: C.slate });
}

async function createSlide06() {
  const s = newSlide(6);
  // 돈의 흐름 그림(도형): 왼쪽 세 곳 → 같이걷길
  const bw = 5.55, bh = 1.15, cx = X0 + bw + 0.75, cw = 2.35;
  const rows = [["부부 → 이용권 연 3만 원", 1.3], ["브랜드 → 쉼 응원 후원", 2.75], ["찻집, 숙소 → 제휴 수수료", 4.2]];
  rows.forEach(([t, y]) => {
    card(s, t, { x: X0, y, w: bw, h: bh, fill: C.altRow });
    arrow(s, { x1: X0 + bw + 0.05, y1: y + bh / 2, x2: cx - 0.06, y2: y + bh / 2, color: C.blue, width: 4 });
  });
  box(s, { x: cx, y: 1.3, w: cw, h: 4.05, fill: C.navy, border: null, radius: 0.08 });
  txt(s, "같이\n걷길", { x: cx, y: 1.3, w: cw, h: 4.05, size: 36, color: C.white, bold: true, align: "center" });
  box(s, { x: X0, y: 5.75, w: cx + cw - X0, h: 1.15, fill: C.white, border: C.sub, dash: "dash" });
  txt(s, "응원 포인트: 자녀 → 부부(무료)", { x: X0, y: 5.75, w: cx + cw - X0, h: 1.15, color: C.slate, margin: 0.25 });
  // 오른쪽: LTV와 CAC
  const rx = cx + cw + 0.45, rw = XR - rx;
  txt(s, "LTV(남기는 돈)와\nCAC(데려오는 비용), 만 원", { x: rx, y: 1.25, w: rw, h: 1.15, bold: true, color: C.navy, margin: 0.05 });
  barChart(s, { x: rx, y: 2.45, w: rw, h: 3.9, labels: ["1년차", "3년차"],
    series: [["LTV", [0.875, 4.5438]], ["CAC", [2.0, 1.2]]], colors: [C.blue, C.border], valMin: 0, valMax: 5.8, fmt: "0.0" });
  box(s, { x: rx, y: 6.5, w: rw, h: 1.45, fill: C.tableHead, border: C.blue });
  txt(s, "3년차 3.8배(추정)\n1년차는 못 미침", { x: rx, y: 6.5, w: rw, h: 1.45, bold: true, color: C.navy, margin: 0.2 });
}

async function createSlide07() {
  const s = newSlide(7);
  header(s, "GTM(시장 진입) 세 길", { x: X0, y: 1.3, w: CW });
  const gw = (CW - 0.6) / 3;
  ["산행 카페와 블로그", "보건소, 복지관 걷기 모임", "자녀 효도 선물과 응원"].forEach((t, i) => {
    badgeItem(s, i + 1, t, { x: X0 + i * (gw + 0.3), y: 2.2, w: gw, h: 1.55, color: C.navy });
  });
  header(s, "AARRR(성장 5단계) 3년차(추정)", { x: X0, y: 4.35, w: CW, accent: true });
  const chips = ["모으기\n4.85만 쌍", "첫 사용\n50%", "다시 찾기\n40%", "매출\n19,280원", "소개\n0.2"];
  const cw = (CW - 4 * 0.42) / 5;
  chips.forEach((t, i) => {
    const x = X0 + i * (cw + 0.42);
    box(s, { x, y: 5.3, w: cw, h: 2.0, fill: i % 2 ? C.altRow : C.tint, border: C.pill, radius: 0.25 });
    txt(s, t, { x, y: 5.3, w: cw, h: 2.0, bold: true, color: C.navy, align: "center", margin: 0.05 });
    if (i < 4) arrow(s, { x1: x + cw + 0.04, y1: 6.3, x2: x + cw + 0.38, y2: 6.3, color: C.blue, width: 3 });
  });
}

async function createSlide08() {
  const s = newSlide(8);
  box(s, { x: X0, y: 1.3, w: CW, h: 0.85, fill: C.dark, border: null, radius: 0.06 });
  txt(s, "실제 사용자, 매출: 아직 0", { x: X0, y: 1.3, w: CW, h: 0.85, color: C.white, bold: true, align: "center" });
  const lw = 7.4;
  txt(s, "가상 인터뷰 10명의 중요도", { x: X0, y: 2.35, w: lw, h: 0.7, bold: true, color: C.navy, margin: 0.05 });
  barChart(s, { x: X0, y: 3.05, w: lw, h: 3.5, labels: ["갈라짐", "말 못 함"],
    series: [["약한 쪽", [4.0, 4.5]], ["센 쪽", [4.4, 3.0]]], colors: [C.blue, C.border], valMin: 0, valMax: 5.5, fmt: "0.0" });
  card(s, "끝까지 못 걸은 부부 4/5(가상)", { x: X0, y: 6.75, w: lw, h: 1.2 });
  const rx = X0 + lw + 0.45, rw = XR - rx;
  header(s, "KPI(핵심 지표) 관문: 시범 50쌍", { x: rx, y: 2.35, w: rw, h: 0.8, accent: true });
  badgeItem(s, 1, "함께 끝까지 80% 이상", { x: rx, y: 3.4, w: rw, h: 1.3 });
  badgeItem(s, 2, "둘 다 들어온 부부 50% 이상", { x: rx, y: 4.92, w: rw, h: 1.3 });
  badgeItem(s, 3, "연 2만, 3만, 4만 원 반응", { x: rx, y: 6.44, w: rw, h: 1.3 });
}

async function createSlide09() {
  const s = newSlide(9);
  const lw = 9.7;
  txt(s, "3개년 수익, 비용, 영업이익(추정, 억 원)", { x: X0, y: 1.25, w: lw, h: 0.7, bold: true, color: C.navy, margin: 0.05 });
  barChart(s, { x: X0, y: 1.95, w: lw, h: 6.0, labels: ["1년차", "2년차", "3년차"],
    series: [["수익", [0.18, 1.79, 9.35]], ["비용", [5.62, 8.44, 12.01]], ["영업이익", [-5.44, -6.65, -2.66]]],
    colors: [C.blue, C.border, C.dark], valMin: -9, valMax: 15, fmt: "0.00" });
  const rx = X0 + lw + 0.4, rw = XR - rx;
  box(s, { x: rx, y: 1.95, w: rw, h: 1.95, fill: C.tableHead, border: C.blue });
  txt(s, "BEP(손익분기점)\n2030년 4월 무렵(추정)", { x: rx, y: 1.95, w: rw, h: 1.95, bold: true, color: C.navy, margin: 0.2 });
  card(s, "부부 약 5.3만 쌍\n월 8,517만 원", { x: rx, y: 4.05, w: rw, h: 1.8 });
  box(s, { x: rx, y: 6.0, w: rw, h: 1.95, fill: C.white, border: C.dark });
  txt(s, "후원 단가 절반이면\n2031년 이후", { x: rx, y: 6.0, w: rw, h: 1.95, color: C.dark, bold: true, margin: 0.2 });
}

async function createSlide10() {
  const s = newSlide(10);
  const lw = 7.3, rx = X0 + lw + 0.3, rw = XR - rx;
  header(s, "요청", { x: X0, y: 1.3, w: lw });
  callout(s, "첫 투자 7억 원(추정)", { x: X0, y: 2.2, w: lw, h: 1.15, size: 40 });
  badgeItem(s, 1, "2027년 말까지 씀", { x: X0, y: 3.55, w: lw, h: 1.25, color: C.navy });
  badgeItem(s, 2, "길 30개, 해결책 3개, 시범 50쌍", { x: X0, y: 5.0, w: lw, h: 1.3, color: C.navy });
  badgeItem(s, 3, "관문 넘으면 13억 원 더(추정)", { x: X0, y: 6.5, w: lw, h: 1.3, color: C.navy });
  header(s, "팀", { x: rx, y: 1.3, w: rw, accent: true });
  card(s, "6명: 기획 2, 개발 3, 현장 확인 1", { x: rx, y: 2.2, w: rw, h: 1.65 });
  card(s, "5060 이해, 현장 확인, 위치 기술", { x: rx, y: 4.05, w: rw, h: 1.65, fill: C.altRow });
  box(s, { x: rx, y: 5.9, w: rw, h: 1.9, fill: C.white, border: C.sub, dash: "dash" });
  txt(s, "[팀 이력 입력]", { x: rx, y: 5.9, w: rw, h: 1.9, color: C.sub, align: "center", bold: true });
}

let NOTES;
async function main() {
  NOTES = loadNotes();
  if (Object.keys(NOTES).length !== 10) throw new Error(`스크립트 장 수가 10이 아님: ${Object.keys(NOTES).length}`);
  pptx = new pptxgen();
  pptx.defineLayout({ name: "CUSTOM", width: 16, height: 9 });
  pptx.layout = "CUSTOM";
  pptx.title = "같이걷길 서비스 기획서";
  defineContentLayout();
  for (const fn of [createSlide01, createSlide02, createSlide03, createSlide04, createSlide05,
    createSlide06, createSlide07, createSlide08, createSlide09, createSlide10]) await fn();
  await pptx.writeFile({ fileName: OUT });
  console.log("✅ PPT 생성 완료:", OUT);
  if (missing.length) console.log("⚠️ 이미지 자리만 둔 파일:", missing.join(", "));
}
main().catch((e) => { console.error("❌ PPT 생성 실패:", e); process.exit(1); });
