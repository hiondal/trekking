# NoticeBand

화면 위에 붙어 상황이 끝나거나 사용자가 닫을 때까지 남는 안내 띠임.

## 쓰는 법
- `gw-band` + `--rest`(쉬어가자 알림, 가장 중요, 높이 96px 이상, `color-rest` 바탕)
  · `--together`('우리 쉼' 판, `color-rest-soft` + `color-rest` 3px 테두리)
  · `--safety`(안전 안내, `color-warning-soft` + `color-warning-border`) · `--info`(정보 띠, `color-info-soft`)
- 안에 아이콘(32px) + `gw-band__text`(굵은 첫 줄은 `strong`) + 필요하면 `gw-band__action` 하나
- 알림은 늘 소리 · 진동 · 글자 가운데 둘 이상으로 알림. 띠는 `role="status"`

## 말투
- "곧 쉼터예요. 잠깐 쉬어 가요", "우리 잠깐 쉬어 가요, 쉴 곳까지 120m"
- 쓰지 않는 말: "아내분이 힘들어해요", "화장실 급하세요?", "연결 실패", "오류가 났어요"
