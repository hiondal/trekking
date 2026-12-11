# 공공데이터 실연동 재시험 (EXT-06 · 07 · 09)

시험일: 2026-12-11, 담당: 데브-백(공공데이터)  
호출 방식: 앱이 쓰는 HTTP 클라이언트(httpx)로 호출 (인증서 오류 없음 확인)  
응답 견본: `course/tests/fixtures/public/` (인증키 가림, 키 문자열 0건 확인)

## 1. API별 실호출 결과

| API | 주소 | 결과 | 비고 |
|-----|------|------|------|
| 기상청 단기예보 `getVilageFcst` | `/1360000/VilageFcstInfoService_2.0/` | 200 · 00 | 5일치 1,016건, 격자 (60,127) |
| 기상청 초단기실황 `getUltraSrtNcst` | 위와 같음 | 200 · 00 | 앱은 쓰지 않음(견본만 보관) |
| 기상청 기상특보 `getWthrWrnList` | `/1360000/WthrWrnInfoService/` | 403 · 코드 30 `SERVICE_KEY_IS_NOT_REGISTERED_ERROR` | **별도 서비스, 활용신청 안 됨** |
| 산림청 등산로정보 | `/1400000/trailInfoService/getforestspatialdataservice` | 200 · 00 | 산 이름 완전 일치 검색 |
| 두루누비 `courseList` | `/B551011/Durunubi/courseList` | 200 · 0000 | 전체 177건 (쪽당 100건) |

호출 횟수: API별 10회 이하.

## 2. 필드 대조표

| 대상 | 코드가 가정했던 것 | 실제 응답 | 조치 |
|------|--------------------|-----------|------|
| 산림청 주소 | `/1400000/service/cultureInfoService2/mntInfoOpenAPI2` | `/1400000/trailInfoService/getforestspatialdataservice` | 설정 기본값 수정 |
| 산림청 산 코드 | `mntnid` | 없음. 항목은 `mntnnm` · `mntnfile` · `mntninfourl` · `mntnimg` 4개뿐 | 코드를 `mntnfile` 끝 숫자(예: 1105040200)에서 읽고, 없으면 산 이름 |
| 산림청 결과 없음 | `items.item` | `items`가 빈 문자열 `""` | 기존 `items_of`가 이미 처리, 시험 추가 |
| 산림청 결과 1건 | 목록 | `item`이 객체 | 기존 `items_of`가 처리, 시험 추가 |
| 산림청 검색 | 부분 검색 가정 | `mntnNm` 완전 일치 (`북한` 0건, `관악산` 1건) | 문서화 |
| 두루누비 필드 | `crsIdx` · `crsKorNm` · `sigun` | 같음 (`crsIdx` = `T_CRS_MNG…`) | 변경 없음 |
| 두루누비 쪽 | 1쪽(100건)만 | 전체 177건, 서울 코스는 2쪽에만 있음 | `totalCount`까지 이어 읽기, 상한 `DURUNUBI_MAX_PAGES`(기본 5) |
| 두루누비 정상 코드 | `0000` | `0000` | 변경 없음 |
| 단기예보 필드 | `category` · `fcstDate` · `fcstValue` | 같음 (TMP · POP · PTY · WSD 등) | 변경 없음 |
| 단기예보 건수 | 한 번에 1,000건 | 1,016건 | `FORECAST_ROWS` 1,500 |
| 단기예보 TMX · TMN | 오늘 몫 | 20시 발표에는 오늘 몫 없음(다음 날부터) | 코드가 이미 TMP로 대체, 시험 추가 |
| 기상특보 필드 | `title` · `tmFc` · `tmSeq` | **확인 못 함**(키 미등록) | 미검증, 아래 4절 |
| 산불 입산통제 | 주소 설정 시 켜짐 | 공식 API 없음 | 꺼짐 유지, 운영자 수기 |

## 3. 시험 결과

- 신규 단위 시험 `course/tests/unit/test_public_data_fixtures.py` 7개 통과 (견본 기반)
- 실호출 시험 `course/tests/integration/test_public_data_real_calls.py`: 이제 서비스 전체 설정 없이 루트 `.env`의 키로 실행.
  산림청 · 두루누비 통과, 기상청은 특보 호출에서 코드 30으로 건너뜀 표시
- course 전체: 70 통과, 22 건너뜀(실제 DB · 대기열 필요), ruff 새 오류 0건(기존 파일 4건은 이번 변경 밖)

## 4. 남은 문제와 E-4 재시험

- **기상특보 API 활용신청 필요**: 기상청_기상특보조회서비스(공공데이터포털)를 신청해야 함.
  지금은 설계대로 특보를 못 읽으면 날씨 전체를 실패로 처리하므로(안전 우선) 날씨 갱신이 매번 실패함
- E-4(날씨 구간 변경) 실제 응답 재시험: **미실행**. 사유: (1) 특보 API 미승인, (2) course 재기동 신호 미수신.
  특보 신청 승인과 재기동 신호가 오면 날씨 갱신 작업자 1회 실행 → E-4 발행 · AI 수신 · 코스 조회 날씨 구간 확인을 진행하고 이 문서에 증거를 추가함
- 특보 응답 필드(`title` · `tmFc` · `tmSeq`)는 실제 견본 확보 후 대조 필요
