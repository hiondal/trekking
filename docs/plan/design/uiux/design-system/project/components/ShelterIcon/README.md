# ShelterIcon

지도 · 목록 · 카드에서 쉼터 종류를 모양 + 글자 이름으로 보여 주는 표시임.

## 쓰는 법
- `gw-shelters` 안에 `gw-shelter`(그림 `img` 40px + `span` 글자 이름). 그림은 Shelters 묶음의 SVG
- 바깥 틀 모양이 종류마다 다름: 화장실 네모(`icon-toilet`) · 벤치 둥근 네모(`icon-bench`) · 그늘 동그라미(`icon-shade`) · 찻집 육각형(`icon-teahouse`). 흑백으로 봐도 가름
- 이용 상태를 모르면 `gw-shelter--unknown`(흐린 먹색 + '미확인'). 확인한 쉼터는 확인 날짜를 늘 함께 씀

## 하지 말 것
- 글자 이름 없이 아이콘만 두지 않음
