# NextRestCard

걷는 중 화면 가운데서 다음 쉼터와 남은 시간을 큰 숫자로 보여 주는 카드임.

## 쓰는 법
- `gw-card gw-next` 안에 `gw-next__label`('다음 쉴곳') → `gw-next__name`(쉼터 아이콘 40px + 이름, `h2`) → `gw-next__num`(`display` 40px, `color-primary`) → `gw-next__label`('쉴곳까지 남은 시간')
- 큰 숫자는 한 화면에 1개. 고른 폭 숫자라 '12분 → 11분'이 바뀌어도 흔들리지 않음
- 위치가 늦으면 아래에 "3분 전 위치 기준"을 `body-sm`로 덧붙임(지어낸 수치 0건)
