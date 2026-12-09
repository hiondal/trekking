# Button

한 화면의 할 일을 누르는 단추로, 주 · 보조 · 글자 · 위험 네 종류가 있음.

## 쓰는 법
- 클래스: `gw-btn` + `gw-btn--primary` | `--secondary` | `--text` | `--danger`. 화면 너비로 늘릴 때 `gw-btn--block`
- 주 단추(`color-primary` 바탕, 흰 글자)는 **한 화면에 1개**. 걷는 중 큰 단추 넷만 예외(WalkButtons)
- 높이 `size-button`(56px) 이상, 글자 `button` 단계(20px · 600), 모서리 `radius-m`
- 글자 단추는 누를 넓이 `size-text-button`(48px) 이상, `color-accent` + 밑줄
- 단추 글은 할 일을 그대로: "함께 걷기 시작", "보내기", "다음". "확인"처럼 뜻이 흐린 말 피함

## 하지 말 것
- '쓸 수 없음'을 기본으로 두지 않음. 누르게 두고 빠진 칸을 칸 아래에 알려 줌
- 아이콘만 있는 단추 금지. 아이콘은 늘 글자와 함께
- 그림자만으로 누를 곳임을 알리지 않음. 채운 색 또는 `color-border-strong` 테두리가 늘 있음
