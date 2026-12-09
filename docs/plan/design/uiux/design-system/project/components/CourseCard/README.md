# CourseCard

메인 맨 위에 하나만 크게 놓는 '오늘 걷기 좋은 길' 카드이며, 작은 추천 카드도 같은 틀을 씀.

## 쓰는 법
- `a.gw-card` (+ 큰 카드는 `gw-card--raised` → `shadow-2`) 안에 순서대로:
  딱지 `gw-tag` → 사진 `gw-card__photo`(16 : 9) → 코스명 `gw-card__title`(`h2`) → 이유 문장 `gw-card__reason`(`body`, 40자 이내) → 좋아요 · 거리 · 시간 `gw-card__meta`(`body-sm`)
- 카드 전체가 눌림 영역. 누르면 `color-primary-soft` 바탕
- 사진은 Photos 묶음에서 고름. 사람 얼굴을 크게 드러내지 않는 길 · 벤치 · 뒷모습

## 하지 말 것
- 카드 안에 작은 단추를 겹쳐 두지 않음
- 이유 문장에 "무릎이 좋아져요", "체력이 약해요" 같은 몸 · 효과 말 금지. "두 분 걸음에 맞아요"
