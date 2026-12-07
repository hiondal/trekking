/* =====================================================================
   같이걷길 프로토타입 공통 JavaScript
   - 순수 JS · 모듈 import 없음 · 외부 호출 없음 · file:// 에서 동작
   - 화면 HTML 에서 </body> 바로 앞에 <script src="common.js"></script> 로 넣고,
     그 아래에 화면별 <script> 를 둠(부품이 자식 요소를 읽으므로 반드시 본문 끝에서 불러옴)
   - 차례
     1. SCREENS  화면 53개 목록(uiux 3절)
     2. IMG      그림 경로(uiux 12.2)
     3. DATA     샘플 데이터(uiux 10절) — 모든 화면이 여기서만 가져옴
     4. COPY     문구 표(uiux 8.1 · 1.2 · 8.2 · 8.4) — 알림 · 안내 문구는 여기서만 가져옴
     5. Store    localStorage 유틸(화면 사이 공유 상태)
     6. 이동     navigateTo · getPageData · clearPageData · goMain · saveFormData · restoreFormData
     7. UI       toast · confirm · vibrate · formatPhone
     8. Proto    시험용 상태 바꾸기(proto-tools 와 함께)
     9. ICONS    아이콘 SVG(style-guide 3절)
     10. 부품(Web Components, 그림자 DOM 없이 common.css 를 그대로 씀)
   ===================================================================== */
(function () {
  'use strict';

  /* ------------------------------------------------------------------
     1. 화면 목록(uiux 3절). 파일 이름은 이 표만 씀
     ------------------------------------------------------------------ */
  var SCREENS = [
    ['01', '앱 소개', '01-앱소개.html'], ['02', '휴대폰 연결', '02-휴대폰연결.html'],
    ['03', '개인정보 동의', '03-개인정보동의.html'], ['04', '내 정보 확인', '04-내정보확인.html'],
    ['05', '간편 핀 만들기', '05-간편핀만들기.html'], ['06', '간편 핀 입력', '06-간편핀입력.html'],
    ['07', '메인', '07-메인.html'], ['08', '지역 고르기', '08-지역고르기.html'],
    ['09', '자녀 연결 요청', '09-자녀연결요청.html'], ['10', '자녀에게 보이는 것', '10-자녀에게보이는것.html'],
    ['11', '코스 상세', '11-코스상세.html'], ['12', '쉼터 목록', '12-쉼터목록.html'],
    ['13', '쉼터 상세', '13-쉼터상세.html'], ['14', '다음에 갈 길 담기', '14-다음에갈길담기.html'],
    ['15', '길 정보 내려받기', '15-길정보내려받기.html'], ['16', '함께 걷기 요청', '16-함께걷기요청.html'],
    ['17', '함께 걷기 참여 요청', '17-함께걷기참여요청.html'], ['18', '위치 동의', '18-위치동의.html'],
    ['19', '시작 확인', '19-시작확인.html'], ['20', '함께 걷기', '20-함께걷기.html'],
    ['21', '쉬는 중', '21-쉬는중.html'], ['22', "'우리 쉼' 보냄", '22-우리쉼보냄.html'],
    ['23', '가까운 쉼터 · 화장실 길', '23-가까운쉼터화장실길.html'], ['24', '걷는 길 보기', '24-걷는길보기.html'],
    ['25', '119', '25-119.html'], ['26', '마치기 확인', '26-마치기확인.html'],
    ['27', '나들이 결과', '27-나들이결과.html'], ['28', '한 줄 후기 쓰기', '28-한줄후기쓰기.html'],
    ['29', '사진 남기기', '29-사진남기기.html'], ['30', '세 가지 질문', '30-세가지질문.html'],
    ['31', '남기기 완료', '31-남기기완료.html'], ['32', '추억 상세', '32-추억상세.html'],
    ['33', '포인트 이력', '33-포인트이력.html'], ['34', '내 정보', '34-내정보.html'],
    ['35', '전화로 요청하기', '35-전화로요청하기.html'], ['36', '탈퇴하기', '36-탈퇴하기.html'],
    ['37', '배우자 휴대폰 연결 끊기', '37-배우자휴대폰연결끊기.html'],
    ['40', '부모님 번호 등록', '40-부모님번호등록.html'], ['41', '번호 다시 확인', '41-번호다시확인.html'],
    ['42', '문자 확인번호 넣기', '42-문자확인번호넣기.html'], ['43', '두 분 정보 준비', '43-두분정보준비.html'],
    ['44', '시작 문자 결과', '44-시작문자결과.html'], ['45', '부모님 연결 요청', '45-부모님연결요청.html'],
    ['46', '응원 보내기', '46-응원보내기.html'], ['47', '응원 저장 완료', '47-응원저장완료.html'],
    ['48', '링크 만료', '48-링크만료.html'], ['49', '내 번호 확인', '49-내번호확인.html'],
    ['50', '부모님 휴대폰 연결 끊기', '50-부모님휴대폰연결끊기.html'],
    ['60', '운영자 로그인', '60-운영자로그인.html'], ['61', '코스 등록', '61-코스등록.html'],
    ['62', '쉼터 확인 목록', '62-쉼터확인목록.html'], ['63', '통제 정보 관리', '63-통제정보관리.html'],
    ['64', '권리 요청 목록', '64-권리요청목록.html']
  ].map(function (r) { return { no: r[0], name: r[1], file: r[2] }; });

  var MAIN = '07-메인.html';          // 부모님 앱 [⌂ 메인으로] 도착점
  var CHILD_HOME = '45-부모님연결요청.html'; // 자녀 [⌂ 처음으로] 도착점
  var WALK = '20-함께걷기.html';      // 22 ~ 26 [← 걷는 화면으로] 도착점

  /* ------------------------------------------------------------------
     2. 그림(uiux 12.2). 확장자는 IMG_EXT 한 곳만 바꾸면 됨
     ------------------------------------------------------------------ */
  var IMG_DIR = 'images/';
  var IMG_EXT = '.jpg'; // 그림 12장 생성 결과(가로 1200px). 4:3 · 1:1 자리는 object-fit: cover 로 잘라 넣음
  var IMG = {
    'img-01': { file: 'img-01-쉼터벤치부부', alt: '쉼터 벤치에서 함께 쉬는 부부', ratio: '4/3' },
    'img-02': { file: 'img-02-같은길휴대폰', alt: '각자 휴대폰으로 같은 길을 보는 부부', ratio: '4/3' },
    'img-03': { file: 'img-03-저녁식탁앨범', alt: '함께 걸은 날을 돌아보는 식탁', ratio: '4/3' },
    'img-04': { file: 'img-04-빈벤치이정표', alt: '', ratio: '1/1', decorative: true },
    'img-05': { file: 'img-05-솔숲흙길', alt: '솔숲 둘레길 1코스 풍경', ratio: '16/9' },
    'img-06a': { file: 'img-06a-계곡데크길', alt: '물소리 계곡길 풍경', ratio: '4/3' },
    'img-06b': { file: 'img-06b-단풍능선길', alt: '단풍 능선 산책길 풍경', ratio: '4/3' },
    'img-07': { file: 'img-07-벤치그늘막', alt: '솔숲 벤치 쉼터 사진', ratio: '4/3' },
    'img-08': { file: 'img-08-물병모자', alt: '', ratio: '16/9', decorative: true },
    'img-09': { file: 'img-09-노을길두사람', alt: '', ratio: '16/9', decorative: true },
    'img-10': { file: 'img-10-쪽지와꽃', alt: '', ratio: '1/1', decorative: true },
    'img-11': { file: 'img-11-손흔드는사람', alt: '', ratio: '1/1', decorative: true }
  };
  function imgSrc(key) { return IMG[key] ? IMG_DIR + IMG[key].file + IMG_EXT : ''; }

  /* ------------------------------------------------------------------
     3. 샘플 데이터(uiux 10절). 모두 가상 값
     ------------------------------------------------------------------ */
  var DATA = {
    coupleName: '솔바람 부부',
    people: {
      wife: { call: '엄마', age: '60대 초반', pace: '천천히 쉬엄쉬엄', phone: '010-1234-5678', phoneMasked: '010-****-5678' },
      husband: { call: '아빠', age: '60대 중반', pace: '보통보다 빠르게', phone: '010-2345-1234', phoneMasked: '010-****-1234' },
      child: { name: '이은솔', call: '딸', phone: '010-3456-7890' }
    },
    connection: { wife: '연결됨', husband: '아직 고르지 않으셨어요' }, // 45 · 46 · 50
    startCode: '482913',     // 02 시작번호
    confirmCode: '715204',   // 42 확인번호
    supportPhone: '1588-0000', // 고객 센터(가상, uiux 10절에 값 없음)
    paces: ['보통보다 빠르게', '보통으로', '천천히 쉬엄쉬엄'],
    ages: ['50대 초반', '50대 중반', '50대 후반', '60대 초반', '60대 중반', '60대 후반'], // 43 연령대 6칸(이름은 가정)
    regions: [
      { key: 'seoul-north', name: '서울 북부', detail: '북한산 · 도봉산 쪽' },
      { key: 'seoul-east', name: '서울 동부' },
      { key: 'seoul-south', name: '서울 남부' },
      { key: 'gyeonggi-north', name: '경기 북부' },
      { key: 'gyeonggi-south', name: '경기 남부' },
      { key: 'incheon-west', name: '인천 · 경기 서부' }
    ],
    courses: {
      sol: {
        id: 'sol', name: '솔숲 둘레길 1코스', distance: '4.2km', time: '2시간 30분', totalMin: 150,
        slope: '오르막 조금 · 계단 짧게 1곳', likes: 12, img: 'img-05',
        reason: '쉼터 4곳이 20분 안팎마다 있어 두 분 걸음에 맞춘 길이에요',
        control: { status: 'open', text: '통제 없음', checked: '오전 6시 확인' },
        source: '산림청 숲길 정보 · 공공누리 제1유형 · 가공함',
        shelters: [
          { name: '들머리 화장실', kind: 'toilet', fromPrev: 0, status: 'ok', checked: '11월 28일', hours: '오전 6시 ~ 오후 10시' },
          { name: '솔숲 벤치 쉼터', kind: 'bench', fromPrev: 18, status: 'ok', checked: '11월 28일', img: 'img-07' },
          { name: '소나무 그늘 쉼터', kind: 'shade', fromPrev: 22, status: 'recheck', checked: '5월 30일' },
          { name: '산 아래 찻집', kind: 'teahouse', fromPrev: 20, status: 'unknown', checked: null }
        ],
        path: [[0.06, 0.86], [0.18, 0.74], [0.24, 0.56], [0.38, 0.48], [0.52, 0.56], [0.64, 0.40], [0.74, 0.26], [0.90, 0.14]]
      },
      water: {
        id: 'water', name: '물소리 계곡길', distance: '3.1km', time: '1시간 50분', totalMin: 110,
        slope: '거의 평지', likes: 8, img: 'img-06a',
        reason: '쉼터 3곳, 쉼터 사이 평균 16분', reasonIsTemplate: true,
        control: { status: 'unknown', text: '확인 불가', checked: null }, // 추천 제외 예시
        source: '산림청 숲길 정보 · 공공누리 제1유형 · 가공함',
        shelters: [
          { name: '계곡 입구 화장실', kind: 'toilet', fromPrev: 0, status: 'ok', checked: '11월 28일' },
          { name: '물가 벤치', kind: 'bench', fromPrev: 15, status: 'ok', checked: '11월 28일' },
          { name: '정자 그늘', kind: 'shade', fromPrev: 17, status: 'ok', checked: '11월 28일' }
        ],
        path: [[0.08, 0.50], [0.25, 0.42], [0.42, 0.55], [0.60, 0.46], [0.78, 0.52], [0.92, 0.40]]
      },
      maple: {
        id: 'maple', name: '단풍 능선 산책길', distance: '5.0km', time: '3시간', totalMin: 180,
        slope: '오르막 두 번 · 계단 40칸', likes: 21, img: 'img-06b',
        reason: '오르막이 짧고 쉼터 5곳이 있어요',
        control: { status: 'closed', text: '통제 중', checked: '오전 6시 확인' }, // 11 막힘 예시
        source: '산림청 숲길 정보 · 공공누리 제1유형 · 가공함',
        // 쉼터 이름은 uiux 10.2 에 없어 지어냄(종류 · 개수만 표대로)
        shelters: [
          { name: '능선 입구 화장실', kind: 'toilet', fromPrev: 0, status: 'ok', checked: '11월 28일' },
          { name: '전망 벤치 쉼터', kind: 'bench', fromPrev: 35, status: 'ok', checked: '11월 28일' },
          { name: '참나무 그늘 쉼터', kind: 'shade', fromPrev: 35, status: 'ok', checked: '11월 28일' },
          { name: '고갯마루 벤치', kind: 'bench', fromPrev: 35, status: 'ok', checked: '11월 28일' },
          { name: '능선 아래 찻집', kind: 'teahouse', fromPrev: 35, status: 'ok', checked: '11월 28일' }
        ],
        path: [[0.06, 0.80], [0.20, 0.60], [0.34, 0.66], [0.48, 0.38], [0.62, 0.30], [0.76, 0.44], [0.92, 0.22]]
      }
    },
    todayCourse: 'sol',
    recommended: ['water', 'maple'],
    planned: { courseId: 'maple', date: '12월 13일' },
    past: [{ courseId: 'water', date: '11월 30일' }],
    weatherAlert: { region: '서울 북부', text: '폭염주의보' },
    walk: {
      courseId: 'sol', nextIndex: 1, minutesToNext: 12, progressMin: 6, // 들머리에서 6분 걸음
      sunset: '17:42', sunsetLeft: '3시간 10분', lastFix: '10:42',
      ourRestDistance: '120m', lateMin: 12, descendMin: 50, passedNextMin: 18,
      ourRestLateMin: 8,       // 22 '많이 늦게 감' 예시(uiux 5.5 22, 가상 · 보충)
      descendRouteMin: 35,     // 24 하산 길 입구까지 걸음 시간(가상 · 보충)
      returnRouteMin: 4,       // 24 코스로 돌아가는 길 걸음 시간(가상 · 보충)
      toilets: [
        { name: '들머리 화장실', kind: 'toilet', min: 8, status: 'ok', checked: '11월 28일', hours: '오전 6시 ~ 오후 10시' },
        { name: '산 아래 찻집 화장실', kind: 'teahouse', min: 15, status: 'unknown' }
      ],
      sos: { address: '서울 도봉구 도봉동 산 29', grid: '다사 5487 6213', nearShelter: '솔숲 벤치 쉼터' }
    },
    record: { courseId: 'sol', date: '12월 13일(토)', duration: '2시간 40분', distance: '3.9km' },
    reviews: [
      { from: '엄마', to: '아빠', text: '오늘 쉬어 가자고 해 줘서 고마웠어요', stars: 5 },
      { from: '아빠', to: '엄마', text: '다음엔 단풍길 가요', stars: null }
    ],
    cheer: { from: '딸', text: '엄마 아빠 오늘도 천천히, 재밌게!', point: 10 },
    cheerPresets: ['천천히, 재밌게 다녀오세요', '쉬어 가면서 걸으세요', '사진 많이 찍어 오세요'],
    reviewPresets: ['고마웠어요', '같이 걸어 좋았어요', '다음에 또 가요'], // (C)
    photos: { count: 3, waiting: 1, max: 20 },
    summary: '오늘 두 분은 쉼터 3곳에서 쉬며 2시간 걸었어요', // (C)
    points: {
      total: 120,
      // 12월 13일 3줄은 uiux 10.4 값, 11월 30일 줄은 누적 120점을 맞추려 보충한 가상 값
      history: [
        { date: '12월 13일', reason: '자녀 응원 메시지', point: 10 },
        { date: '12월 13일', reason: '트래킹 후기', point: 20 },
        { date: '12월 13일', reason: '사진 등록', point: 20 },
        { date: '11월 30일', reason: '트래킹 후기', point: 20 },
        { date: '11월 30일', reason: '사진 등록', point: 20 },
        { date: '11월 30일', reason: '자녀 응원 메시지', point: 10 },
        { date: '11월 30일', reason: '트래킹 후기', point: 20 }
      ]
    },
    // 자녀 문자 링크 화면 시험값(가상 · 보충, uiux 10절에 값 없음)
    childDemo: {
      registered: ['01099990000'],                          // 40 '이미 가입된 번호' 시험용
      nameIdeas: ['숲길 부부', '들꽃 부부', '느린걸음 부부']   // 43 부부 닉네임 자동 추천 후보(첫 칸은 coupleName)
    },
    operator: {
      staff: [{ name: '운영자 김○○', role: '코스 관리' }, { name: '운영자 박○○', role: '개인정보 열람' }],
      shelterRate: '92%',
      sources: [{ name: '산림청 계열', last: '03-02 06:00' }, { name: '국립공원 계열', last: '02-27 06:00', stale: true }],
      rights: [{ item: '위치 기록 지우기', due: 'D-3', urgent: true }, { item: '내 정보 고치기', due: '처리 중' }],
      // 아래는 uiux 5.9 와이어프레임 예시 값(가상 · 보충)
      today: '2027-03-02',                                   // 61 · 62 확인 날짜(저절로)
      maxGapMin: 40,                                         // 61 쉴곳 사이 최대 40분(AFR-CRSE-010)
      reports: [{ course: 'sol', index: 0, text: '잠겼어요', n: 2 }],   // 62 제보 들어온 쉼터
      overdue: [{ course: 'sol', index: 2 }],                // 62 기한 지난 쉼터
      manual: { maple: '수기(운영자 · 03-01 · 공지 주소)' },   // 63 수기 확인
      rightsRows: [                                          // 64 받은 날 · 요청한 분
        { got: '2027-05-20', who: 'wife', couple: null },
        { got: '2027-05-25', who: 'husband', couple: '○○ 부부' }
      ],
      purge: { count: 12, last: '2027-08-13' }               // 64 보유 기간 지난 경로 일괄 삭제
    }
  };

  /* ------------------------------------------------------------------
     4. 문구 표(uiux 8.1 알림 · 1.2 말투 · 8.2 상태 · 8.4 오류)
        - 알림 · 띠 · 오류 문구는 반드시 여기서 가져옴(누가 · 화장실 · 체력 노출 방지)
        - {이름} 자리는 COPY.fill(문구, { 이름: 값 }) 으로 채움
     ------------------------------------------------------------------ */
  var COPY = {
    medical: '이 서비스는 의료 서비스가 아니에요. 위급하면 119에 전화하세요',
    fit: '두 분 걸음에 맞춘 길이에요',
    restDay: '오늘은 쉬어 가요',
    rest: { soon: '곧 쉼터예요. 잠깐 쉬어 가요', ok: '확인했어요', partnerOff: '상대 휴대폰을 확인할 수 없어요' },
    ourRest: {
      both: '우리 잠깐 쉬어 가요, 쉴 곳까지 {dist}', title: '우리 잠깐 쉬어 가요', dist: '쉴 곳까지 {dist}',
      sent: '알렸어요', undo: '되돌리기', undone: '보내지 않았어요', already: '이미 보냈어요',
      failed: '알리지 못했어요, 이 휴대폰만 진동으로 알려요', ok: '알겠어요', urgent: '화장실이 급해요'
    },
    routeArrived: '길 안내가 도착했어요', // 화장실 길 잠금화면 알림(화장실 글자 0건)
    descend: '남은 길 {n}분, 해 지기 전에 내려가려면 지금 내려가요',
    descendBtn: '내려가는 길 보기',
    offRoute: '길에서 벗어났어요', offRouteBtn: '돌아가는 길 보기',
    passed: '쉴곳을 지났어요. 다음 쉴곳은 {n}분',            // (C)
    controlNew: '가는 길에 통제가 생겼어요', controlBtn: '가까운 하산 길 보기', // (C)
    stillWalking: '아직 걷고 계세요?',
    finishGood: '여기까지도 좋은 나들이예요',
    finishAsk: '여기서 마칠까요, 더 걸을까요?',
    walkRequest: '{course}를 함께 걷자는 요청이 왔어요',
    threeQ: '오늘 나들이, 세 가지만 여쭤봐도 될까요?',
    sms: {
      start: '자녀분({call})이 번호를 등록해 주셨어요',
      day6: '아버님 번호가 내일 지워져요. 시작을 도와 드려 주세요',
      started: '부모님이 시작하셨어요',
      connectGuide: '부모님이 수락하시면 응원을 보낼 수 있어요',
      connectOk: '{call}가 연결을 수락하셨어요',
      connectNo: '{call}와 연결되지 않았어요',
      afterWalk: '엄마 아빠가 오늘 나들이를 마치셨어요. 쉼 {n}번',
      rightsDone: '요청하신 일을 처리했어요'
    },
    status: {
      locOn: '위치 켜짐', locFinding: '위치를 찾는 중이에요', locFindingLong: '하늘이 보이는 곳으로 가 주세요',
      locPaused: '위치를 멈췄어요', locResume: '다시 켜기',
      sigGood: '전파 좋음', sigWeak: '전파 약함', sigNone: '전파 없음',
      weakNote: '전파가 약해 알림이 늦을 수 있어요',
      lastFix: '마지막 위치 확인 {time}', late: '{n}분 전 알림', staleCalc: '{n}분 전 위치 기준'
    },
    sunset: '해 지는 시각 {time} · 내려갈 시간 넉넉해요',
    error: {
      weatherFail: '날씨를 못 불러와 기본 추천을 보여 드려요',
      weatherNone: '오늘 날씨를 확인하지 못했어요. 출발 전에 기상청에서 확인해 주세요',
      weatherOld: '{time} 기준',
      controlUnknown: '공식 사이트에서 확인해 주세요',
      codeWrong: '문자에 적힌 번호를 다시 확인해 주세요',
      codeWrongLeft: '문자에 적힌 번호를 다시 확인해 주세요. {n}번 더 넣을 수 있어요',
      codeLocked: '10분 동안 쉬어 가요. {time}에 다시 넣을 수 있어요',
      pinLocked: '10분 뒤에 다시 넣을 수 있어요({time})',
      codeExpired: '자녀분께 시작번호를 다시 받아 주세요',
      phoneCut: '이 휴대폰은 연결이 끊겼어요. 새 시작번호로 다시 연결해 주세요',
      storage: '휴대폰 공간이 모자라요',
      permission: '사진을 남기려면 허용이 필요해요',
      noRoute: '경로를 확인할 수 없어요',
      noCourse: '이 지역에 지금 맞는 길이 없어요',
      noPast: '아직 함께 걸은 날이 없어요. 첫 나들이를 골라 볼까요?',
      noPoint: '아직 모은 포인트가 없어요',
      noRegion: '어느 쪽에서 걸을까요?',
      phoneShort: '휴대폰 번호 11자리를 넣어 주세요',      // 02 · 40 · 49 칸 오류(설계 가정)
      codeShort: '시작번호 6자리를 모두 넣어 주세요'        // 02 칸 오류(설계 가정)
    },
    oneConnected: '두 분이 모두 연결되면 함께 걷기를 시작할 수 있어요',
    stoppedNotice: '지난 나들이가 위치 기록 없이 끝났어요',
    controlChanged: '통제 정보가 바뀌었어요',
    thanksReport: '알려 주셔서 고마워요',
    smsConfirmed: '문자 수신 확인 완료',
    pointNotMoney: '포인트는 돈이 아니에요',
    saved: '저장했어요',
    fill: function (str, vars) {
      return String(str).replace(/\{(\w+)\}/g, function (m, k) { return vars && vars[k] != null ? vars[k] : m; });
    }
  };

  /* ------------------------------------------------------------------
     5. Store — localStorage 유틸(키 앞에 'gw.' 붙음)
     ------------------------------------------------------------------ */
  var PREFIX = 'gw.';
  var DEFAULT_STATE = {
    me: 'wife',              // 이 휴대폰 주인(wife=엄마 · husband=아빠)
    region: '서울 북부',     // 08 에서 고른 지역(null 이면 미설정)
    bothConnected: true,     // 두 분 모두 앱 연결
    childRequest: true,      // 09 자녀 연결 요청 있음
    childVisible: { cheer: false, finished: false, restCount: false }, // 10 스위치(모두 꺼짐 시작)
    planned: DATA.planned,   // 14 에서 담은 길
    // 걷기 상태. 19 [함께 걷기 시작]이 resetWalk 로 새로 씀(지난 나들이 흔적 지움)
    walk: { courseId: 'sol', nextIndex: 1, partnerVisible: false, paused: false, ourRestAt: null,
      resting: false, nearEnd: false, finished: null, cheerOpened: false },
    left: { review: false, photo: false }, // 27 에서 남긴 것
    review: null,            // 28 에서 쓴 후기 { text, stars }
    points: DATA.points.total,
    showCould: false,        // '시범 중 추가 보기'
    // ↓ 화면이 쓰는 그 밖의 키(기본값 없음 = null, 화면이 Store.get(key, 대신값) 으로 읽음). 키 이름 겹침 방지용 목록
    toastNext: null,         // { to: 파일, text } 다음 화면에서 띄울 잠깐 알림(UI.toastNext)
    pageData: null,          // navigateTo 가 넘기는 값
    // 처음 연결(01 ~ 06)
    introSeen: null, connected: null, connectTries: null, consent: null, paceConsent: null,
    profile: null, pin: null, firstLoginDone: null,
    // 메인 · 코스(07 ~ 19)
    childAccepted: null, viewCourse: null, walkRequest: null, consentLoc: null, download: null, interest: null, reports: null,
    // 남기기 · 추억(27 ~ 33)
    photos: null, earned: null, pointAdds: null, threeQ: null, liked: null,
    // 내 정보(34 ~ 37)
    rightsRequest: null,
    // 자녀 문자 링크(40 ~ 50)
    proxy: null, childConn: null, childName: null, childCall: null, childAsked: null, childVerified: null,
    cheerLeft: null, cheerSent: null,
    // 운영자(60 ~ 64)
    operator: null           // { name, role: 'course' | 'privacy', roleName }
  };
  var Store = {
    get: function (key, fallback) {
      try {
        var raw = localStorage.getItem(PREFIX + key);
        if (raw != null) return JSON.parse(raw);
      } catch (e) { /* 저장 불가 환경 */ }
      if (fallback !== undefined) return fallback;
      return DEFAULT_STATE[key] !== undefined ? JSON.parse(JSON.stringify(DEFAULT_STATE[key])) : null;
    },
    set: function (key, value) {
      try { localStorage.setItem(PREFIX + key, JSON.stringify(value)); } catch (e) { /* 무시 */ }
      return value;
    },
    update: function (key, fn) { return Store.set(key, fn(Store.get(key))); },
    remove: function (key) { try { localStorage.removeItem(PREFIX + key); } catch (e) { /* 무시 */ } },
    reset: function () {
      try {
        Object.keys(localStorage).forEach(function (k) { if (k.indexOf(PREFIX) === 0) localStorage.removeItem(k); });
      } catch (e) { /* 무시 */ }
    },
    me: function () { return DATA.people[Store.get('me')] || DATA.people.wife; },
    partner: function () { return Store.get('me') === 'husband' ? DATA.people.wife : DATA.people.husband; },
    course: function (id) { return DATA.courses[id || Store.get('walk').courseId] || DATA.courses.sol; },
    // 새 나들이 시작(19): 지난 나들이의 마침 · 쉼 · '우리 쉼' 흔적을 지우고 코스만 바꿈. '배우자에게 내 위치 보임'은 그대로
    resetWalk: function (courseId) {
      var prev = Store.get('walk') || {};
      var w = JSON.parse(JSON.stringify(DEFAULT_STATE.walk));
      w.courseId = courseId || prev.courseId || 'sol';
      w.partnerVisible = !!prev.partnerVisible;
      return Store.set('walk', w);
    }
  };

  /* ------------------------------------------------------------------
     6. 이동 · 화면 사이 데이터 전달(가이드 17 '화면 전환')
     ------------------------------------------------------------------ */
  function currentFile() {
    try { return decodeURIComponent(location.pathname.split('/').pop()); } catch (e) { return ''; }
  }
  function navigateTo(file, data) {
    if (data !== undefined) Store.set('pageData', { from: currentFile(), to: file.split('#')[0], data: data });
    location.href = file;
  }
  function getPageData() {
    var pd = Store.get('pageData', null);
    if (!pd) return null;
    return pd.to === currentFile() ? pd.data : null;
  }
  function clearPageData() { Store.remove('pageData'); }
  function goMain() { navigateTo(MAIN); }
  function goBack(fallback) {
    if (history.length > 1 && document.referrer) history.back();
    else navigateTo(fallback || MAIN);
  }
  function saveFormData(formId) {
    var form = document.getElementById(formId);
    if (!form) return;
    var out = {};
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name) return;
      if (el.type === 'checkbox') out[el.name] = el.checked;
      else if (el.type === 'radio') { if (el.checked) out[el.name] = el.value; }
      else out[el.name] = el.value;
    });
    Store.set('form.' + formId, out);
  }
  function restoreFormData(formId) {
    var form = document.getElementById(formId);
    var saved = Store.get('form.' + formId, null);
    if (!form || !saved) return false;
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name || !(el.name in saved)) return;
      if (el.type === 'checkbox') el.checked = !!saved[el.name];
      else if (el.type === 'radio') el.checked = saved[el.name] === el.value;
      else el.value = saved[el.name];
    });
    return true;
  }
  // data-go="파일" 단추 · data-go-data='{"courseId":"sol"}' 를 한 곳에서 처리
  document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-go]');
    if (el && !el.closest('[aria-disabled="true"]')) {
      e.preventDefault();
      var d = el.getAttribute('data-go-data');
      navigateTo(el.getAttribute('data-go'), d ? JSON.parse(d) : undefined);
      return;
    }
    var open = e.target.closest('[data-open-sheet]');
    if (open) {
      var sheet = document.getElementById(open.getAttribute('data-open-sheet'));
      if (sheet && sheet.open) { e.preventDefault(); sheet.open(open); }
    }
  });

  /* ------------------------------------------------------------------
     7. UI 유틸
     ------------------------------------------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  /* 아래 창 · 확인 창은 dialog.showModal 로 열려 창 밖이 모두 눌리지 않음(뒤 화면 읽지 않음은 지킴).
     시험 도구까지 막히지 않게, 창이 열린 동안 <proto-tools> 를 그 창 안 맨 위로 옮겼다가 닫히면 제자리로 돌려놓음 */
  var ProtoDock = {
    into: function (dlg) {
      var pt = document.querySelector('proto-tools');
      if (!pt || !dlg || dlg.contains(pt)) return;
      if (!pt._home) pt._home = { parent: pt.parentNode, next: pt.nextSibling };
      dlg.insertBefore(pt, dlg.firstChild);
      pt.classList.add('is-docked');
    },
    out: function (dlg) {
      var pt = document.querySelector('proto-tools');
      if (!pt || !pt._home || (dlg && !dlg.contains(pt))) return;
      // 아직 열린 다른 창(아래 창 위에 뜬 확인 창 등)이 있으면 그 창으로
      var open = Array.prototype.filter.call(document.querySelectorAll('dialog[open]'), function (d) { return d !== dlg; });
      if (open.length) { open[open.length - 1].insertBefore(pt, open[open.length - 1].firstChild); return; }
      var h = pt._home;
      if (h.next && h.next.parentNode === h.parent) h.parent.insertBefore(pt, h.next); else h.parent.appendChild(pt);
      pt._home = null;
      pt.classList.remove('is-docked');
    }
  };

  var UI = {
    esc: esc,
    // 진동: 사용자가 이 페이지를 한 번도 누르지 않았으면 브라우저가 막고 콘솔 경고를 냄 → 누른 적 있을 때만
    // (실제 앱은 휴대폰 진동 기능으로 바로 울림)
    vibrate: function (pattern) {
      try {
        var ua = navigator.userActivation;
        if (ua && !ua.hasBeenActive) return;
        if (navigator.vibrate) navigator.vibrate(pattern || 40);
      } catch (e) { /* 진동 없는 기기 */ }
    },
    // 다음 화면에서 띄울 잠깐 알림(예: 09 거절 → 07 "거절했어요"). to 가 없으면 바로 다음에 열리는 화면
    toastNext: function (text, to) { Store.set('toastNext', { text: text, to: to || null }); },
    // 잠깐 뜨는 알림: 5초(style-guide 7), 중요 정보는 넣지 않음
    toast: function (text, ms) {
      var area = document.querySelector('.toast-area');
      if (!area) {
        area = document.createElement('div');
        area.className = 'toast-area';
        area.setAttribute('role', 'status');
        area.setAttribute('aria-live', 'polite');
        document.body.appendChild(area);
      }
      var t = document.createElement('div');
      t.className = 'toast';
      t.textContent = text;
      area.appendChild(t);
      UI.vibrate(30);
      setTimeout(function () { t.remove(); }, ms || 5000);
    },
    // 확인 창: 질문 H2 + 단추 2개(위 = 주 단추). 창 밖 누름으로 닫히지 않음. → Promise<boolean>
    confirm: function (opt) {
      opt = opt || {};
      return new Promise(function (resolve) {
        var dlg = document.createElement('dialog');
        dlg.className = 'confirm';
        var id = 'confirm-' + Date.now();
        dlg.setAttribute('aria-labelledby', id + '-t');
        if (opt.body) dlg.setAttribute('aria-describedby', id + '-b');
        dlg.innerHTML =
          '<div class="confirm__inner">' +
          '<h2 class="confirm__title" id="' + id + '-t" tabindex="-1">' + esc(opt.title || '') + '</h2>' +
          (opt.body ? '<p class="confirm__body" id="' + id + '-b">' + esc(opt.body) + '</p>' : '') +
          '<div class="btn-stack">' +
          '<button type="button" class="btn ' + (opt.danger ? 'btn--danger' : 'btn--primary') + '" data-r="1">' + esc(opt.ok || '네') + '</button>' +
          '<button type="button" class="btn btn--secondary" data-r="0">' + esc(opt.cancel || '아니요') + '</button>' +
          '</div></div>';
        document.body.appendChild(dlg);
        var done = function (v) { if (dlg.open) dlg.close(); ProtoDock.out(dlg); dlg.remove(); resolve(v); };
        dlg.addEventListener('click', function (e) {
          var b = e.target.closest('[data-r]');
          if (b) done(b.getAttribute('data-r') === '1');
        });
        dlg.addEventListener('cancel', function (e) { e.preventDefault(); done(false); });
        dlg.showModal();
        ProtoDock.into(dlg);
        dlg.querySelector('.confirm__title').focus();
      });
    },
    formatPhone: function (v) {
      var d = String(v || '').replace(/\D/g, '').slice(0, 11);
      if (d.length < 4) return d;
      if (d.length < 8) return d.slice(0, 3) + '-' + d.slice(3);
      return d.slice(0, 3) + '-' + d.slice(3, 7) + '-' + d.slice(7);
    },
    // 단추 '처리 중' 표시(두 번 누름 막음)
    busy: function (btn, on, text) {
      if (on) {
        btn.dataset.label = btn.innerHTML;
        btn.setAttribute('aria-busy', 'true');
        btn.innerHTML = '<span class="spinner" aria-hidden="true"></span>' + esc(text || '보내는 중');
      } else {
        btn.removeAttribute('aria-busy');
        if (btn.dataset.label) btn.innerHTML = btn.dataset.label;
      }
    }
  };

  /* ------------------------------------------------------------------
     8. Proto — 시험용 상태(실제 앱엔 없음). proto-tools 가 값을 바꿈
        - 주소 뒤 #state=이름 으로 바로 열 수 있음(시험 스크립트가 씀)
        - 화면 스크립트: Proto.onState(function (state) { ... })
     ------------------------------------------------------------------ */
  function readHash(key) {
    var m = new RegExp('[#&]' + key + '=([^&]*)').exec(location.hash);
    return m ? decodeURIComponent(m[1]) : null;
  }
  var Proto = {
    state: readHash('state') || 'default',
    listeners: [],
    onState: function (fn) { Proto.listeners.push(fn); fn(Proto.state); },
    setState: function (s) {
      Proto.state = s || 'default';
      document.body.setAttribute('data-state', Proto.state);
      try {
        var could = readHash('could');
        history.replaceState(null, '', '#state=' + encodeURIComponent(Proto.state) + (could ? '&could=' + could : ''));
      } catch (e) { /* file:// 에서도 대부분 됨 */ }
      Proto.listeners.forEach(function (fn) { fn(Proto.state); });
      var sel = document.querySelector('proto-tools select');
      if (sel && sel.value !== Proto.state) sel.value = Proto.state;
    },
    setCould: function (on) {
      document.body.classList.toggle('show-could', !!on);
      Store.set('showCould', !!on);
    }
  };
  // 앞 화면이 남긴 잠깐 알림(UI.toastNext)을 이 화면에서 띄움
  (function () {
    var tn = Store.get('toastNext', null);
    if (!tn) return;
    if (typeof tn === 'string') tn = { text: tn };
    if (tn.to && tn.to !== currentFile()) return;
    Store.remove('toastNext');
    var show = function () { setTimeout(function () { UI.toast(tn.text); }, 300); };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', show); else show();
  })();

  document.body.setAttribute('data-state', Proto.state);
  if (readHash('could') === '1') Store.set('showCould', true);
  if (readHash('could') === '0') Store.set('showCould', false);
  document.body.classList.toggle('show-could', !!Store.get('showCould'));

  /* ------------------------------------------------------------------
     9. 아이콘(style-guide 3.3). 선 굵기 2px 둥근 끝. 늘 글자와 함께 씀
     ------------------------------------------------------------------ */
  var P = function (d) { return d; };
  var ICONS = {
    back: P('<path d="M15 5l-7 7 7 7"/>'),
    home: P('<path d="M3 11l9-7 9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/>'),
    person: P('<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>'),
    pin: P('<path d="M12 22s7-7 7-12a7 7 0 10-14 0c0 5 7 12 7 12z"/><circle cx="12" cy="10" r="2.5"/>'),
    bench: P('<path d="M5 9V6h14v3"/><path d="M3 9h18v4H3z"/><path d="M6 13v6M18 13v6"/>'),
    toilet: P('<rect x="4" y="3" width="16" height="18" rx="2"/><circle cx="9" cy="8" r="1.5"/><circle cx="15" cy="8" r="1.5"/><path d="M9 11v6M15 11v6M12 3v18"/>'),
    flag: P('<path d="M5 21V4"/><path d="M5 4h12l-2.5 4L17 12H5"/>'),
    phone: P('<path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2z"/>'),
    gear: P('<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9L7 7M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>'),
    signalWeak: P('<path d="M5 20v-4"/><path d="M10 20v-8" stroke-dasharray="2 2.5"/><path d="M15 20V8" stroke-dasharray="2 2.5"/><path d="M20 20V4" stroke-dasharray="2 2.5"/>'),
    signalGood: P('<path d="M5 20v-4M10 20v-8M15 20V8M20 20V4"/>'),
    signalNone: P('<path d="M5 20v-4"/><path d="M13 7l7 7M20 7l-7 7"/>'),
    target: P('<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>'),
    pause: P('<path d="M9 5v14M15 5v14"/>'),
    sunset: P('<path d="M3 18h18M7 18a5 5 0 0110 0M12 6v3M5 11l1.5 1.5M19 11l-1.5 1.5M6 22h12"/>'),
    warning: P('<path d="M12 3l10 18H2L12 3z"/><path d="M12 10v5M12 18v.5"/>'),
    info: P('<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>'),
    letter: P('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>'),
    star: P('<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3l-5.5 2.9 1-6.2L3 9.6l6.2-.9z"/>'),
    camera: P('<path d="M4 7h4l2-3h4l2 3h4v13H4z"/><circle cx="12" cy="13" r="4"/>'),
    download: P('<path d="M12 4v11M7 10l5 5 5-5M4 20h16"/>'),
    thumb: P('<path d="M7 11v10H3V11z"/><path d="M7 11l4-8a2 2 0 012 2v4h6a2 2 0 012 2.3l-1.4 7A2 2 0 0117.6 20H7"/>'),
    check: P('<path d="M4 12l5 5L20 6"/>'),
    close: P('<path d="M6 6l12 12M18 6L6 18"/>'),
    chevronDown: P('<path d="M6 9l6 6 6-6"/>'),
    chevronRight: P('<path d="M9 6l6 6-6 6"/>'),
    hourglass: P('<path d="M7 3h10M7 21h10M8 3c0 5 8 5 8 9s-8 4-8 9M16 3c0 5-8 5-8 9s8 4 8 9"/>'),
    dot: '<circle cx="12" cy="12" r="6" fill="currentColor" stroke="none"/>'
  };
  function icon(name, cls) {
    return '<svg class="' + (cls || 'ico') + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + (ICONS[name] || '') + '</svg>';
  }

  // 쉼터 아이콘 네 종류: 흑백으로도 가르게 바깥 틀 모양이 다름(style-guide 3.2)
  var SHELTER = {
    toilet: { label: '화장실', frame: '<rect x="2" y="2" width="36" height="36" rx="4"/>',
      inner: '<circle cx="14" cy="12" r="2.5"/><circle cx="26" cy="12" r="2.5"/><path d="M14 16v13M26 16v13M20 8v24M10 20h8M22 20h8"/>' },
    bench: { label: '벤치', frame: '<rect x="2" y="2" width="36" height="36" rx="12"/>',
      inner: '<path d="M11 17v-5h18v5"/><path d="M9 17h22v5H9z"/><path d="M12 22v7M28 22v7"/>' },
    shade: { label: '그늘', frame: '<circle cx="20" cy="20" r="18"/>',
      inner: '<circle cx="20" cy="15" r="7"/><path d="M20 22v9M16 31h8"/>' },
    teahouse: { label: '찻집', frame: '<path d="M20 2l15.6 9v18L20 38 4.4 29V11z"/>',
      inner: '<path d="M12 18h14v5a7 7 0 01-14 0z"/><path d="M26 19h2a3 3 0 010 6h-2.5"/><path d="M16 9c-1 2 1 3 0 5M21 9c-1 2 1 3 0 5"/>' }
  };
  function shelterSvg(kind, status) {
    var s = SHELTER[kind] || SHELTER.bench;
    var dashed = status === 'recheck' ? ' stroke-dasharray="5 4"' : '';
    var frameColor = status === 'recheck' ? ' stroke="#B07A00"' : '';
    return '<svg viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true" focusable="false"><g' + dashed + frameColor + ' fill="#fff">' + s.frame + '</g>' + s.inner +
      (status === 'recheck' ? '<g transform="translate(26 26) scale(.5)" stroke="#7A4F00" fill="#FFF1CC"><circle cx="12" cy="12" r="12"/>' +
        '<path d="M8 6h8M8 18h8M9 6c0 3 6 3 6 6s-6 3-6 6M15 6c0 3-6 3-6 6s6 3 6 6" fill="none"/></g>' : '') +
      '</svg>';
  }

  /* ------------------------------------------------------------------
     10. 부품(Web Components). 그림자 DOM 없음 → common.css 가 그대로 적용
     ------------------------------------------------------------------ */
  function define(name, cls) { if (!customElements.get(name)) customElements.define(name, cls); }

  /* 10-1. 머리줄 <app-header title="휴대폰 연결" back="01-앱소개.html" home="none" step="1/2">
       home: main(기본, [⌂ 메인으로]) | none(01 ~ 06) | walk([← 걷는 화면으로], 22 ~ 26) | child([⌂ 처음으로])
       back: 돌아갈 파일(없으면 브라우저 뒤로, 그것도 없으면 메인). back="none" 이면 숨김 */
  /*   walk-to · walk-label: home="walk" 의 [←] 도착점 · 글자를 바꿀 때(24 를 27 에서 열면 [← 나들이 결과로])
       back-data: [←] 로 갈 때 넘길 값(JSON, navigateTo 로 전달)
       속성을 나중에 바꾸면 다시 그림(13 을 20 에서 열면 back 을 20 으로) */
  define('app-header', class extends HTMLElement {
    static get observedAttributes() { return ['title', 'back', 'home', 'step', 'walk-to', 'walk-label', 'back-data']; }
    attributeChangedCallback(name, oldV, newV) {
      if (name === 'title') {
        if (newV == null) return;
        this.dataset.title = newV;
        this.removeAttribute('title'); // 툴팁 겹침 방지
      }
      if (this._done) this.render();
    }
    connectedCallback() { if (!this._done) this.render(); }
    render() {
      this._done = true;
      if (this.hasAttribute('title')) { this.dataset.title = this.getAttribute('title'); this.removeAttribute('title'); }
      var title = this.dataset.title || '';
      var home = this.getAttribute('home') || 'main';
      var back = this.getAttribute('back');
      var step = this.getAttribute('step');
      var bdRaw = this.getAttribute('back-data');
      var backData;
      try { backData = bdRaw ? JSON.parse(bdRaw) : undefined; } catch (e) { backData = undefined; }
      var left = '', right = '';
      if (home === 'walk') {
        var wTo = this.getAttribute('walk-to') || WALK;
        left = '<a class="header-btn" href="' + esc(wTo) + '"' + (backData ? ' data-walk-go' : '') + '>' + icon('back') +
          esc(this.getAttribute('walk-label') || '걷는 화면으로') + '</a>';
      } else if (back !== 'none') {
        left = '<button type="button" class="header-btn" data-back>' + icon('back') + '뒤로</button>';
      }
      if (home === 'main') right = '<a class="header-btn" href="' + MAIN + '">' + icon('home') + '메인으로</a>';
      if (home === 'child') right = '<a class="header-btn" href="' + CHILD_HOME + '">' + icon('home') + '처음으로</a>';
      if (step) {
        var p = step.split('/');
        right = '<span class="app-header__step" aria-label="' + p[1] + '단계 중 ' + p[0] + '단계">' + esc(step) + '</span>' + right;
      }
      this.innerHTML =
        '<header class="app-header">' +
        '<div class="app-header__side">' + left + '</div>' +
        '<h1 class="app-header__title">' + esc(title) + '</h1>' +
        '<div class="app-header__side app-header__side--end">' + right + '</div>' +
        '</header>';
      var b = this.querySelector('[data-back]');
      if (b) b.addEventListener('click', function () { if (back) navigateTo(back, backData); else goBack(); });
      var wg = this.querySelector('[data-walk-go]');
      if (wg) wg.addEventListener('click', function (e) { e.preventDefault(); navigateTo(wg.getAttribute('href'), backData); });
      if (!document.title) document.title = title + ' - 같이걷길';
    }
  });

  /* 10-2. 걷는 중 큰 단추 넷 <walk-buttons>
       20 · 21 · 22 에서 똑같이 씀(자리 · 크기 72px · 색 고정, uiux 12.4)
       누르면 'walkaction' 이벤트(detail.action = rest | toilet | finish | sos).
       화면 스크립트가 event.preventDefault() 하면 기본 이동을 막고 직접 처리 */
  define('walk-buttons', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      document.body.classList.add('has-walk-buttons');
      this.innerHTML =
        '<nav class="walk-buttons" aria-label="걷는 중 큰 단추">' +
        '<button type="button" class="walk-btn walk-btn--rest" data-action="rest">' + icon('bench') + '쉬고 싶어요</button>' +
        '<button type="button" class="walk-btn walk-btn--toilet" data-action="toilet">' + icon('toilet') + '화장실</button>' +
        '<button type="button" class="walk-btn walk-btn--finish" data-action="finish">' + icon('flag') + '마치기</button>' +
        '<button type="button" class="walk-btn walk-btn--sos" data-action="sos">' + icon('phone') + '119</button>' +
        '</nav>';
      var self = this;
      this.addEventListener('click', function (e) {
        var b = e.target.closest('[data-action]');
        if (!b) return;
        UI.vibrate(40);
        var action = b.getAttribute('data-action');
        var ev = new CustomEvent('walkaction', { detail: { action: action }, bubbles: true, cancelable: true });
        if (!self.dispatchEvent(ev)) return;
        var walk = Store.get('walk');
        if (action === 'rest') navigateTo('22-우리쉼보냄.html');
        else if (action === 'toilet') navigateTo('23-가까운쉼터화장실길.html');
        // 도착점 가까이면 확인 창 없이 27(UFR-WALK-120a). 그 밖엔 26
        else if (action === 'finish') navigateTo(walk && walk.nearEnd ? '27-나들이결과.html' : '26-마치기확인.html');
        // 실제 앱: 휴대폰 기본 전화로 119(확인 창 없음) + 25 화면. 프로토타입은 25 화면만 엶
        else if (action === 'sos') navigateTo('25-119.html');
      });
    }
  });

  /* 10-3. 상태 줄 <walk-status location="on|finding|finding-long|paused" signal="good|weak|none" last="10:42">
       전파 약함 · 없음이면 "전파가 약해 알림이 늦을 수 있어요" + 마지막 위치 확인 시각을 함께 보임(uiux 8.2)
       [설정] 을 누르면 id="walk-settings" 아래 창을 엶(없으면 'opensettings' 이벤트) */
  define('walk-status', class extends HTMLElement {
    static get observedAttributes() { return ['location', 'signal', 'last']; }
    connectedCallback() { this.render(); }
    attributeChangedCallback() { if (this._done) this.render(); }
    render() {
      this._done = true;
      var loc = this.getAttribute('location') || 'on';
      var sig = this.getAttribute('signal') || 'good';
      var last = this.getAttribute('last');
      var S = COPY.status;
      var locHtml = {
        on: '<span class="status-dot status--good">' + icon('dot') + S.locOn + '</span>',
        finding: '<span class="status-dot status--finding">' + icon('target') + S.locFinding + '</span>',
        'finding-long': '<span class="status-dot status--finding">' + icon('target') + S.locFindingLong + '</span>',
        paused: '<span class="status-dot status--paused">' + icon('pause') + S.locPaused + '</span>'
      }[loc];
      var sigHtml = {
        good: '<span class="status-dot status--good">' + icon('signalGood') + S.sigGood + '</span>',
        weak: '<span class="status-dot status--weak">' + icon('signalWeak') + S.sigWeak + '</span>',
        none: '<span class="status-dot status--none">' + icon('signalNone') + S.sigNone + '</span>'
      }[sig];
      var showLast = last && sig !== 'good';
      this.innerHTML =
        '<div class="walk-status">' +
        '<div class="walk-status__text" role="status" aria-live="polite">' +
        '<span class="walk-status__line">' + locHtml + '<span aria-hidden="true">·</span>' + sigHtml + '</span>' +
        (sig !== 'good' ? '<span class="walk-status__note">' + S.weakNote + '</span>' : '') +
        (showLast ? '<span class="walk-status__last">' + COPY.fill(S.lastFix, { time: last }) + '</span>' : '') +
        '</div>' +
        '<button type="button" class="header-btn" data-settings>' + icon('gear') + '설정</button>' +
        '</div>';
      var self = this;
      this.querySelector('[data-settings]').addEventListener('click', function (e) {
        var sheet = document.getElementById('walk-settings');
        if (sheet && sheet.open) sheet.open(e.currentTarget);
        else self.dispatchEvent(new CustomEvent('opensettings', { bubbles: true }));
      });
    }
  });

  /* 10-4. 다음 쉴곳 카드 <next-rest-card name="솔숲 벤치 쉼터" kind="bench" minutes="12"
                          state="default|finding|paused|stale|last" stale="3" label="다음 쉴곳">
       paused 상태의 [다시 켜기] → 'resumelocation' 이벤트 */
  /*   href · go-data: 카드 전체를 눌러 쉼터 상세(13)로(uiux 5.3 '20 → 다음 쉴곳 카드 → 13'). 숫자가 보이는 상태(default · stale)에서만 */
  define('next-rest-card', class extends HTMLElement {
    static get observedAttributes() { return ['name', 'kind', 'minutes', 'state', 'stale', 'label', 'href', 'go-data']; }
    connectedCallback() { this.render(); }
    attributeChangedCallback() { if (this._done) this.render(); }
    render() {
      this._done = true;
      var st = this.getAttribute('state') || 'default';
      var name = this.getAttribute('name') || '';
      var kind = this.getAttribute('kind') || 'bench';
      var min = this.getAttribute('minutes') || '';
      var label = this.getAttribute('label') || '다음 쉴곳';
      var body;
      if (st === 'paused') {
        body = '<p class="next-rest__paused">' + COPY.status.locPaused + '</p>' +
          '<button type="button" class="btn btn--secondary" data-resume>' + COPY.status.locResume + '</button>';
      } else if (st === 'finding') {
        body = '<p class="next-rest__paused">' + COPY.status.locFinding + '</p>';
      } else if (st === 'last') {
        body = '<p class="next-rest__paused">마지막 쉼터를 지났어요</p>';
      } else {
        body = '<p class="next-rest__time"><span class="next-rest__num">' + esc(min) + '분</span></p>' +
          '<p class="next-rest__hint">' + (st === 'stale'
            ? COPY.fill(COPY.status.staleCalc, { n: this.getAttribute('stale') || 3 })
            : '쉴곳까지 남은 시간') + '</p>';
      }
      var href = this.getAttribute('href');
      var link = href && (st === 'default' || st === 'stale');
      var inner = '<p class="next-rest__label">' + esc(label) + '</p>' +
        (st === 'last' ? '' : '<p class="next-rest__name"><shelter-icon kind="' + kind + '" no-label></shelter-icon>' + esc(name) + '</p>') +
        body;
      this.innerHTML = link
        ? '<a class="next-rest next-rest--link" href="' + esc(href) + '">' + inner +
          '<span class="next-rest__go">자세히' + icon('chevronRight') + '</span></a>'
        : '<section class="next-rest" aria-label="' + esc(label) + '">' + inner + '</section>';
      var r = this.querySelector('[data-resume]');
      var self = this;
      if (r) r.addEventListener('click', function () { self.dispatchEvent(new CustomEvent('resumelocation', { bubbles: true })); });
      var a = this.querySelector('a.next-rest--link');
      var gd = this.getAttribute('go-data');
      if (a && gd) a.addEventListener('click', function (e) { e.preventDefault(); navigateTo(href, JSON.parse(gd)); });
    }
  });

  /* 10-5. 쉼터 아이콘 <shelter-icon kind="toilet|bench|shade|teahouse" status="ok|recheck|unknown" [no-label]>
       글자 이름을 늘 붙임(no-label 은 옆에 이름 글자가 따로 있을 때만) */
  define('shelter-icon', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      var kind = this.getAttribute('kind') || 'bench';
      var status = this.getAttribute('status') || 'ok';
      var label = SHELTER[kind] ? SHELTER[kind].label : '';
      var noLabel = this.hasAttribute('no-label');
      this.innerHTML = '<span class="shelter-icon shelter-icon--' + kind + (status === 'unknown' ? ' is-unknown' : '') + '">' +
        shelterSvg(kind, status) +
        (noLabel ? '<span class="sr-only">' + label + '</span>' : '<span class="shelter-icon__label">' + label + '</span>') +
        '</span>';
    }
  });

  /* 10-6. 아이콘 <app-icon name="sunset"> (꾸밈, 화면 읽어 주기 숨김) */
  define('app-icon', class extends HTMLElement {
    connectedCallback() { if (!this._done) { this._done = true; this.innerHTML = icon(this.getAttribute('name')); } }
  });

  /* 10-7. 알림 띠 <notice-band type="rest|ourrest|safety|info|success" text="..." action="확인했어요"
                      action-go="24-걷는길보기.html" action-data='{"purpose":"descend"}' late="12" dismiss inline>
       - inline: 글과 단추를 한 줄에(07 연결 요청 띠처럼 짧은 단추일 때)
       - text 가 없으면 안쪽 글자를 씀. action-go 가 없으면 단추는 'bandaction' 이벤트 후 dismiss 면 닫힘
       - rest · safety 는 role=alert(바로 읽어 줌), 나머지는 role=status */
  define('notice-band', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      var type = this.getAttribute('type') || 'info';
      var text = this.getAttribute('text') || this.textContent.trim();
      var action = this.getAttribute('action');
      var go = this.getAttribute('action-go');
      var late = this.getAttribute('late');
      var ic = { rest: 'bench', ourrest: 'bench', safety: 'warning', info: 'info', success: 'check' }[type] || 'info';
      var role = (type === 'rest' || type === 'safety' || type === 'ourrest') ? 'alert' : 'status';
      var btn = '';
      if (action) {
        btn = go
          ? '<a class="band__btn" href="' + esc(go) + '" data-band-go>' + esc(action) + '</a>'
          : '<button type="button" class="band__btn" data-band-btn>' + esc(action) + '</button>';
      }
      this.innerHTML = '<div class="band band--' + type + (this.hasAttribute('inline') ? ' band--inline' : '') + '" role="' + role + '">' +
        (late ? '<span class="band__late">' + COPY.fill(COPY.status.late, { n: late }) + '</span>' : '') +
        '<div class="band__head">' + icon(ic) + '<p class="band__text">' + esc(text) + '</p></div>' +
        (btn ? '<div class="band__actions">' + btn + '</div>' : '') + '</div>';
      var self = this;
      var b = this.querySelector('[data-band-btn]');
      if (b) b.addEventListener('click', function () {
        self.dispatchEvent(new CustomEvent('bandaction', { bubbles: true }));
        if (self.hasAttribute('dismiss')) self.remove();
      });
      var a = this.querySelector('[data-band-go]');
      var data = this.getAttribute('action-data');
      if (a && data) a.addEventListener('click', function (e) { e.preventDefault(); navigateTo(go, JSON.parse(data)); });
    }
  });

  /* 10-8. 아래 창 <bottom-sheet id="walk-settings" title="설정"> 안쪽 내용 </bottom-sheet>
       - 여는 법: <button data-open-sheet="walk-settings"> 또는 document.getElementById('walk-settings').open()
       - 열리면 창 제목으로 초점 이동, 뒤 화면은 읽지 않음(dialog.showModal). 맨 아래 [닫기]
       - 안쪽에서 data-close 를 단 단추는 창을 닫음. 닫히면 'sheetclose' 이벤트 */
  define('bottom-sheet', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      var title = this.getAttribute('title') || '';
      this.removeAttribute('title');
      var id = (this.id || 'sheet') + '-title';
      var dlg = document.createElement('dialog');
      dlg.className = 'sheet';
      dlg.setAttribute('aria-labelledby', id);
      var inner = document.createElement('div');
      inner.className = 'sheet__inner';
      inner.innerHTML = '<h2 class="sheet__title" id="' + id + '" tabindex="-1">' + esc(title) + '</h2>';
      while (this.firstChild) inner.appendChild(this.firstChild);
      if (!this.hasAttribute('no-close')) {
        var c = document.createElement('button');
        c.type = 'button'; c.className = 'btn btn--secondary'; c.setAttribute('data-close', ''); c.textContent = '닫기';
        inner.appendChild(c);
      }
      dlg.appendChild(inner);
      this.appendChild(dlg);
      this._dlg = dlg;
      var self = this;
      dlg.addEventListener('click', function (e) {
        if (e.target.closest('[data-close]')) self.close();
        else if (e.target === dlg) self.close(); // 아래 창은 바깥 막을 누르면 닫힘(확인 창은 안 닫힘)
      });
      dlg.addEventListener('close', function () {
        ProtoDock.out(dlg);
        if (self._opener && self._opener.focus) self._opener.focus();
        self.dispatchEvent(new CustomEvent('sheetclose', { bubbles: true }));
      });
    }
    open(opener) {
      this._opener = opener || document.activeElement;
      if (!this._dlg.open) this._dlg.showModal();
      ProtoDock.into(this._dlg);
      this._dlg.querySelector('.sheet__title').focus();
    }
    close() { if (this._dlg.open) this._dlg.close(); }
  });

  /* 10-9. 숫자 칸 <digit-input length="6" label="시작번호 6자리" name="code" [mask] [invalid] [locked]>
       - 한 칸에 숫자 하나, 넣으면 다음 칸으로, 붙여 넣기 · 문자 자동 채움(one-time-code) 나눠 채움
       - .value 로 읽고 씀, 다 채우면 'complete' 이벤트 */
  define('digit-input', class extends HTMLElement {
    static get observedAttributes() { return ['locked']; }
    connectedCallback() {
      if (this._done) return; this._done = true;
      var n = +(this.getAttribute('length') || 6);
      var label = this.getAttribute('label') || '숫자';
      var mask = this.hasAttribute('mask');
      var html = '<div class="digits" role="group" aria-label="' + esc(label) + '">';
      for (var i = 0; i < n; i++) {
        html += '<input class="digits__cell" type="' + (mask ? 'password' : 'text') + '" inputmode="numeric" pattern="[0-9]*" maxlength="1" ' +
          (i === 0 ? 'autocomplete="one-time-code" ' : 'autocomplete="off" ') +
          'aria-label="' + esc(label) + ' 가운데 ' + (i + 1) + '번째 숫자">';
      }
      this.innerHTML = html + '</div>';
      this.cells = Array.prototype.slice.call(this.querySelectorAll('input'));
      var self = this;
      this.cells.forEach(function (c, i) {
        c.addEventListener('input', function () {
          var d = c.value.replace(/\D/g, '');
          if (d.length > 1) { self.value = (self.value.slice(0, i) + d).slice(0, n); return self._after(); }
          c.value = d;
          if (d && i < n - 1) self.cells[i + 1].focus();
          self._after();
        });
        c.addEventListener('keydown', function (e) {
          if (e.key === 'Backspace' && !c.value && i > 0) { self.cells[i - 1].focus(); self.cells[i - 1].value = ''; e.preventDefault(); }
          if (e.key === 'ArrowLeft' && i > 0) self.cells[i - 1].focus();
          if (e.key === 'ArrowRight' && i < n - 1) self.cells[i + 1].focus();
        });
        c.addEventListener('paste', function (e) {
          var t = (e.clipboardData || window.clipboardData).getData('text').replace(/\D/g, '');
          if (t) { e.preventDefault(); self.value = t.slice(0, n); self._after(); }
        });
      });
      this.attributeChangedCallback();
    }
    attributeChangedCallback() {
      if (!this.cells) return;
      var locked = this.hasAttribute('locked');
      this.cells.forEach(function (c) { c.disabled = locked; });
    }
    _after() {
      this.removeAttribute('invalid');
      this.cells.forEach(function (c) { c.removeAttribute('aria-invalid'); });
      this.dispatchEvent(new CustomEvent('digitchange', { bubbles: true }));
      if (this.value.length === this.cells.length) this.dispatchEvent(new CustomEvent('complete', { bubbles: true }));
    }
    get value() { return this.cells ? this.cells.map(function (c) { return c.value; }).join('') : ''; }
    set value(v) {
      v = String(v || '').replace(/\D/g, '');
      this.cells.forEach(function (c, i) { c.value = v[i] || ''; });
      var next = this.cells[Math.min(v.length, this.cells.length - 1)];
      if (next && document.activeElement && this.contains(document.activeElement)) next.focus();
    }
    setInvalid(on) {
      this.toggleAttribute('invalid', !!on);
      this.cells.forEach(function (c) { if (on) c.setAttribute('aria-invalid', 'true'); else c.removeAttribute('aria-invalid'); });
    }
    focus() { var c = this.cells.find(function (x) { return !x.value; }) || this.cells[0]; c.focus(); }
  });

  /* 10-10. 사진 자리 <proto-img name="img-05" [ratio="16/9"] [alt="..."]>
       그림 파일이 없으면 배경색 + 대체 글로 자리만 잡음. 꾸밈 그림(IMG 표 decorative)은 읽지 않음 */
  define('proto-img', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      var key = this.getAttribute('name');
      var info = IMG[key] || { alt: '', ratio: '16/9' };
      var ratio = this.getAttribute('ratio') || info.ratio;
      var alt = this.hasAttribute('alt') ? this.getAttribute('alt') : info.alt;
      var deco = info.decorative || alt === '';
      this.innerHTML = '<div class="proto-img" style="aspect-ratio:' + ratio + '">' +
        '<img src="' + esc(imgSrc(key)) + '" alt="' + esc(deco ? '' : alt) + '"' + (deco ? ' aria-hidden="true"' : '') + ' loading="lazy">' +
        '<span class="proto-img__fallback" hidden' + (deco ? ' aria-hidden="true"' : '') + '>' + esc(alt || '그림 자리') + '</span></div>';
      var img = this.querySelector('img');
      var fb = this.querySelector('.proto-img__fallback');
      var fail = function () { img.hidden = true; fb.hidden = false; if (!deco) { fb.setAttribute('role', 'img'); fb.setAttribute('aria-label', alt); } };
      img.addEventListener('error', fail);
      if (img.complete && img.naturalWidth === 0 && img.getAttribute('src')) fail();
    }
  });

  /* 10-11. 코스 카드 <course-card course="sol" variant="today|small" [badge="다음에 갈 길"] [state="control-changed"]>
       카드 전체가 눌림 영역(안에 작은 단추 겹치지 않음). 누르면 11 코스 상세(courseId 전달) */
  define('course-card', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      var c = DATA.courses[this.getAttribute('course')] || DATA.courses.sol;
      var v = this.getAttribute('variant') || 'small';
      var badge = this.getAttribute('badge');
      var today = v === 'today';
      this.innerHTML =
        '<a class="card' + (today ? ' card--raised' : '') + '" href="11-코스상세.html">' +
        (badge ? '<span class="card__badge">' + esc(badge) + '</span>' : '') +
        // 카드 안 사진은 꾸밈(alt="") — 링크 이름이 '코스명 + 이유 문장'으로만 읽히게
        '<proto-img name="' + c.img + '" ratio="' + (today ? '16/9' : '4/3') + '" alt=""></proto-img>' +
        '<span class="' + (today ? 't-h1' : 'card__title') + '">' + esc(c.name) + '</span>' +
        '<span class="card__reason">' + esc(c.reason) + '</span>' +
        '<span class="card__meta">' + icon('thumb') + '좋았어요 ' + c.likes + '</span>' +
        '</a>';
      this.querySelector('a').addEventListener('click', function (e) {
        e.preventDefault(); navigateTo('11-코스상세.html', { courseId: c.id });
      });
    }
  });

  /* 10-12. 단순 그림 지도 <route-map course="sol" mode="walk|course" [progress-min="6"] [window="0,45"] [partner] [inset-top="120"]>
       - window: 보여 줄 구간(누적 분), inset-top: 지도 위에 겹친 띠 높이만큼 그림을 아래로 내림
       - 실제 지도 서비스 호출 없음. SVG 로 길 선 + 쉼터 순서만 그림
       - 남은 길: 숲 초록 6px + 흰 테두리 2px / 지나온 길: 흐린 먹색 6px 점선(style-guide 1.2)
       - 화면 크기에 맞춰 픽셀 그대로 다시 그림(글자 18px 이 줄어들지 않게) */
  define('route-map', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      this.innerHTML = '<div class="route-map"></div>';
      this._box = this.firstChild;
      var self = this;
      if (window.ResizeObserver) { this._ro = new ResizeObserver(function () { self.render(); }); this._ro.observe(this._box); }
      this.render();
    }
    disconnectedCallback() { if (this._ro) this._ro.disconnect(); }
    static get observedAttributes() { return ['progress-min', 'partner', 'mode', 'window', 'course', 'inset-top']; }
    attributeChangedCallback() { if (this._box) this.render(); }
    render() {
      var c = DATA.courses[this.getAttribute('course')] || DATA.courses.sol;
      var mode = this.getAttribute('mode') || 'course';
      var W = this._box.clientWidth || 360, H = this._box.clientHeight || 240;
      // 쉼터 자리(누적 분)
      var acc = 0, marks = c.shelters.map(function (s) { acc += s.fromPrev; return { s: s, min: acc }; });
      var prog = +(this.getAttribute('progress-min') || (mode === 'walk' ? DATA.walk.progressMin : 0));
      var win = (this.getAttribute('window') || '').split(',').map(Number);
      var a = 0, b = c.totalMin;
      if (mode === 'walk' && win.length !== 2) { a = 0; b = Math.min(c.totalMin, (marks[2] ? marks[2].min : c.totalMin) + 5); }
      if (win.length === 2 && !isNaN(win[0])) { a = win[0]; b = win[1]; }
      // 꺾은선 위 점
      var pts = c.path, seg = [], total = 0;
      for (var i = 1; i < pts.length; i++) { var d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push(d); total += d; }
      function at(min) {
        var t = Math.max(0, Math.min(1, min / c.totalMin)) * total;
        for (var j = 0; j < seg.length; j++) {
          if (t <= seg[j] || j === seg.length - 1) { var r = seg[j] ? Math.min(1, t / seg[j]) : 0; return [pts[j][0] + (pts[j + 1][0] - pts[j][0]) * r, pts[j][1] + (pts[j + 1][1] - pts[j][1]) * r]; }
          t -= seg[j];
        }
        return pts[pts.length - 1];
      }
      var N = 48, sample = [];
      for (var k = 0; k <= N; k++) sample.push(at(a + (b - a) * k / N));
      var xs = sample.map(function (p) { return p[0]; }), ys = sample.map(function (p) { return p[1]; });
      var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs), minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
      var padX = 48, padTop = 28 + (+(this.getAttribute('inset-top') || 0)), padBottom = 48; // inset-top: 위에 겹친 띠 높이
      // 가로 · 세로를 따로 늘려 칸을 꽉 채움(그림 지도라 비율보다 쉼터 사이 띄움이 중요). 한쪽이 3배 넘게 늘지 않게 막음
      var scX = (W - 2 * padX) / Math.max(0.01, maxX - minX), scY = (H - padTop - padBottom) / Math.max(0.01, maxY - minY);
      scX = Math.min(scX, scY * 3); scY = Math.min(scY, scX * 3);
      var ox = (W - (maxX - minX) * scX) / 2, oy = padTop + Math.max(0, ((H - padTop - padBottom) - (maxY - minY) * scY) / 2);
      function px(p) { return [Math.round((p[0] - minX) * scX + ox), Math.round((p[1] - minY) * scY + oy)]; }
      function line(from, to) {
        var out = [], n = 24;
        for (var q = 0; q <= n; q++) { var pp = px(at(from + (to - from) * q / n)); out.push(pp.join(',')); }
        return out.join(' ');
      }
      var svg = '<svg width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '" aria-hidden="true" focusable="false">';
      // 바탕 꾸밈(등고선 느낌)
      svg += '<g fill="none" stroke="#DCD7C9" stroke-width="2"><ellipse cx="' + W * 0.3 + '" cy="' + H * 0.4 + '" rx="' + W * 0.25 + '" ry="' + H * 0.2 + '"/>' +
        '<ellipse cx="' + W * 0.72 + '" cy="' + H * 0.3 + '" rx="' + W * 0.2 + '" ry="' + H * 0.16 + '"/></g>';
      var split = mode === 'walk' ? Math.max(a, Math.min(b, prog)) : a;
      if (mode === 'walk' && split > a) {
        svg += '<polyline points="' + line(a, split) + '" fill="none" stroke="#6E6A61" stroke-width="6" stroke-linecap="round" stroke-dasharray="2 10"/>';
      }
      svg += '<polyline points="' + line(split, b) + '" fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>';
      svg += '<polyline points="' + line(split, b) + '" fill="none" stroke="#1F6B4A" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>';
      /* 겹침 피해 놓기: 출발 · 도착 · 나 · 배우자 점을 먼저 놓고, 쉼터 아이콘(40px)과 이름 글자를 차례로 놓음.
         앞에 놓인 것과 겹치면 길에 수직 방향으로 비켜 놓고(가는 선으로 길과 이음), 이름은 아래 · 위 · 오른쪽 · 왼쪽 중 빈 곳 */
      var boxes = [];
      function hit(r) { return boxes.some(function (o) { return r.x < o.x + o.w && r.x + r.w > o.x && r.y < o.y + o.h && r.y + r.h > o.y; }); }
      function inside(r) { return r.x >= 2 && r.y >= 2 && r.x + r.w <= W - 2 && r.y + r.h <= H - 2; }
      function textW(t) { return String(t).length * 19 + 8; }
      function labelAt(cx, cy, t, rad, prefer) {
        var w = textW(t), h = 24, cands = {
          below: { x: cx - w / 2, y: cy + rad + 2 }, above: { x: cx - w / 2, y: cy - rad - 2 - h },
          right: { x: cx + rad + 4, y: cy - h / 2 }, left: { x: cx - rad - 4 - w, y: cy - h / 2 }
        };
        var order = (prefer || ['below', 'above', 'right', 'left']).map(function (k) { var r = cands[k]; r.w = w; r.h = h; return r; });
        var pick = order.find(function (r) { return inside(r) && !hit(r); }) || order.find(inside) || order[0];
        boxes.push(pick);
        return pick;
      }
      function textSvg(r, t, fill) {
        return '<text class="route-map__label" x="' + Math.round(r.x + r.w / 2) + '" y="' + Math.round(r.y + 18) + '" text-anchor="middle" fill="' + fill +
          '" stroke="#fff" stroke-width="4" paint-order="stroke">' + esc(t) + '</text>';
      }
      function normal(min) {
        var p1 = px(at(Math.max(0, min - 2))), p2 = px(at(Math.min(c.totalMin, min + 2)));
        var dx = p2[0] - p1[0], dy = p2[1] - p1[1], len = Math.hypot(dx, dy) || 1;
        return [-dy / len, dx / len];
      }
      var under = '', over = '', labels = '';
      // 출발 · 도착(코스 지도는 늘, 걷는 지도는 ends 속성이 있을 때). 보이는 구간 안에 있을 때만
      var showEnds = mode === 'course' || this.hasAttribute('ends');
      if (showEnds && a <= 0.01) {
        var st0 = px(at(0));
        over += '<circle cx="' + st0[0] + '" cy="' + st0[1] + '" r="9" fill="#1C1B19" stroke="#fff" stroke-width="3"/>';
        boxes.push({ x: st0[0] - 11, y: st0[1] - 11, w: 22, h: 22 });
        labels += textSvg(labelAt(st0[0], st0[1], '출발', 11, ['left', 'above', 'below', 'right']), '출발', '#1C1B19');
      }
      if (showEnds && b >= c.totalMin - 0.01) {
        var en0 = px(at(c.totalMin));
        over += '<circle cx="' + en0[0] + '" cy="' + en0[1] + '" r="11" fill="#fff" stroke="#1C1B19" stroke-width="4"/>' +
          '<circle cx="' + en0[0] + '" cy="' + en0[1] + '" r="4" fill="#1C1B19"/>';
        boxes.push({ x: en0[0] - 13, y: en0[1] - 13, w: 26, h: 26 });
        labels += textSvg(labelAt(en0[0], en0[1], '도착', 13, ['below', 'left', 'above', 'right']), '도착', '#1C1B19');
      }
      var walkMode = mode === 'walk';
      var meP = null, ptP = null;
      if (walkMode) {
        meP = px(at(split));
        boxes.push({ x: meP[0] - 12, y: meP[1] - 12, w: 24, h: 24 });
        if (this.hasAttribute('partner')) { ptP = px(at(Math.min(b, split + 3))); boxes.push({ x: ptP[0] - 12, y: ptP[1] - 12, w: 24, h: 24 }); }
      }
      // 쉼터 표시(40px + 글자 이름)
      marks.forEach(function (m) {
        if (m.min < a - 0.01 || m.min > b + 0.01) return;
        var p = px(at(m.min));
        var n = normal(m.min);
        var spots = [[0, 0]];
        [48, 96, 144].forEach(function (d) { spots.push([n[0] * d, n[1] * d], [-n[0] * d, -n[1] * d]); });
        var q = null;
        spots.some(function (o) {
          var r = { x: p[0] + o[0] - 22, y: p[1] + o[1] - 22, w: 44, h: 44 };
          if (inside(r) && !hit(r)) { q = [Math.round(p[0] + o[0]), Math.round(p[1] + o[1])]; return true; }
          return false;
        });
        if (!q) q = p;
        boxes.push({ x: q[0] - 22, y: q[1] - 22, w: 44, h: 44 });
        var color = m.s.status === 'unknown' ? '#6E6A61' : ({ toilet: '#1D5FA8', bench: '#7A5230', shade: '#2E6B2F', teahouse: '#A8481A' })[m.s.kind];
        if (q !== p) {
          // 비켜 놓은 아이콘은 길 위 작은 점과 가는 선으로 이음
          under += '<line x1="' + p[0] + '" y1="' + p[1] + '" x2="' + q[0] + '" y2="' + q[1] + '" stroke="' + color + '" stroke-width="2"/>' +
            '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="5" fill="' + color + '" stroke="#fff" stroke-width="2"/>';
        }
        over += '<g transform="translate(' + (q[0] - 20) + ' ' + (q[1] - 20) + ')" style="color:' + color + '">' +
          shelterSvg(m.s.kind, m.s.status).replace('<svg ', '<svg width="40" height="40" ') + '</g>';
        labels += textSvg(labelAt(q[0], q[1], SHELTER[m.s.kind].label, 20), SHELTER[m.s.kind].label, color);
      });
      if (walkMode) {
        over += '<circle cx="' + meP[0] + '" cy="' + meP[1] + '" r="10" fill="#1D5FA8" stroke="#fff" stroke-width="3"/>';
        labels += textSvg(labelAt(meP[0], meP[1], '나', 12, ['right', 'above', 'left', 'below']), '나', '#1D5FA8');
        if (ptP) {
          over += '<path d="M' + ptP[0] + ' ' + (ptP[1] - 11) + 'l11 19h-22z" fill="#A8481A" stroke="#fff" stroke-width="3" stroke-linejoin="round"/>';
          labels += textSvg(labelAt(ptP[0], ptP[1], Store.partner().call, 12, ['right', 'below', 'left', 'above']), Store.partner().call, '#8E3C15');
        }
      }
      svg += under + over + labels;
      svg += '</svg>';
      var names = marks.filter(function (m) { return m.min >= a && m.min <= b; })
        .map(function (m) { return m.s.name; }).join(', ');
      this._box.setAttribute('role', 'img');
      this._box.setAttribute('aria-label', '지도: ' + c.name + (walkMode ? ', 지금 위치 표시' : '') + '. 쉼터 순서: ' + names);
      this._box.innerHTML = svg;
    }
  });

  /* 10-12b. 운영자 화면(61 ~ 64) 머리줄 <admin-top> · 왼쪽 메뉴 <admin-nav>
       역할(Store 'operator', 60 에서 저장)은 GW.adminInit('course' | 'privacy') 가 그림:
       머리줄에 '이름 · 역할', 메뉴는 그 역할 것만(AFR-COMM-010), 지금 화면에 aria-current */
  var ADMIN_MENU = [
    { file: '61-코스등록.html', name: '코스 등록', role: 'course' },
    { file: '62-쉼터확인목록.html', name: '쉼터 확인', role: 'course' },
    { file: '63-통제정보관리.html', name: '통제 정보', role: 'course' },
    { file: '64-권리요청목록.html', name: '권리 요청', role: 'privacy' }
  ];
  define('admin-top', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      this.innerHTML = '<header class="admin-top"><p class="admin-top__brand">같이걷길 운영</p>' +
        '<div class="admin-top__right"><span data-who></span>' +
        '<a class="btn btn--secondary" href="60-운영자로그인.html">로그아웃</a></div></header>';
    }
  });
  define('admin-nav', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      this.innerHTML = '<nav class="admin-nav" aria-label="운영 메뉴">' + ADMIN_MENU.map(function (m) {
        return '<a href="' + m.file + '" data-role="' + m.role + '">' + esc(m.name) + '</a>';
      }).join('') + '</nav>';
    }
  });
  function operatorOf(role) {
    var s = DATA.operator.staff[role === 'privacy' ? 1 : 0];
    return { name: s.name, role: role === 'privacy' ? 'privacy' : 'course', roleName: s.role };
  }
  function paintAdmin(op) {
    var file = currentFile();
    document.querySelectorAll('admin-top [data-who]').forEach(function (w) { w.textContent = op.name + ' · ' + op.roleName; });
    document.querySelectorAll('admin-nav a').forEach(function (a) {
      a.hidden = a.getAttribute('data-role') !== op.role;
      if (a.getAttribute('href') === file) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
  }
  // 저장된 운영자(60 로그인)가 없으면 이 화면의 기본 역할로 그림. 돌려준 값 = { name, role, roleName }
  function adminInit(defaultRole) {
    var op = Store.get('operator', null) || operatorOf(defaultRole);
    paintAdmin(op);
    return op;
  }

  /* 10-13. 시험 도구 <proto-tools states="default:기본|wrong:틀림|..." quick="wrong|locked" [could]>
       - 상태 바꾸기 고르기 + 빠른 단추(quick) + '시범 중 추가 보기'(could 속성 있을 때) + 저장값 지우기
       - 실제 앱에는 없는 시험용. 컴퓨터 화면에선 폰 폭 밖 왼쪽에 붙음 */
  define('proto-tools', class extends HTMLElement {
    connectedCallback() {
      if (this._done) return; this._done = true;
      var list = (this.getAttribute('states') || 'default:기본').split('|').map(function (s) {
        var i = s.indexOf(':'); return { v: s.slice(0, i), t: s.slice(i + 1) };
      });
      this.states = list;
      var quick = (this.getAttribute('quick') || '').split('|').filter(Boolean);
      var html = '<details class="proto-tools"><summary>시험용 · 상태 바꾸기</summary><div class="proto-tools__body">' +
        '<label for="proto-state">화면 상태</label><select id="proto-state">' +
        list.map(function (s) { return '<option value="' + esc(s.v) + '">' + esc(s.t) + '</option>'; }).join('') + '</select>';
      if (quick.length) {
        html += '<div class="proto-tools__btns">' + quick.map(function (q) {
          var s = list.find(function (x) { return x.v === q; });
          return '<button type="button" class="proto-tools__btn" data-quick="' + esc(q) + '">' + esc(s ? s.t : q) + '</button>';
        }).join('') + '</div>';
      }
      // moves="21-쉬는중.html:쉼터에 머무름(→ 21)|...": 실제 앱에선 저절로 바뀌는 화면 이동(머무름 · 다시 움직임)을 시험용 단추로
      var moves = (this.getAttribute('moves') || '').split('|').filter(Boolean).map(function (s) {
        var i = s.indexOf(':'); return { f: s.slice(0, i), t: s.slice(i + 1) };
      });
      if (moves.length) {
        html += '<div class="proto-tools__btns">' + moves.map(function (m) {
          return '<button type="button" class="proto-tools__btn" data-move="' + esc(m.f) + '">' + esc(m.t) + '</button>';
        }).join('') + '</div>';
      }
      if (this.hasAttribute('could')) {
        html += '<label class="switch-row" style="font:inherit;min-height:48px"><span>시범 중 추가 보기(C)</span>' +
          '<input type="checkbox" id="proto-could" style="width:28px;height:28px;accent-color:#7A4F00"></label>';
      }
      html += '<div class="proto-tools__btns"><button type="button" class="proto-tools__btn" data-reset>저장값 지우고 처음부터</button></div>' +
        '</div></details>';
      this.innerHTML = html;
      var sel = this.querySelector('select');
      if (!list.some(function (s) { return s.v === Proto.state; })) Proto.state = list[0].v;
      sel.value = Proto.state;
      sel.addEventListener('change', function () { Proto.setState(sel.value); });
      this.querySelectorAll('[data-quick]').forEach(function (b) {
        b.addEventListener('click', function () { Proto.setState(b.getAttribute('data-quick')); });
      });
      var selfPt = this;
      this.querySelectorAll('[data-move]').forEach(function (b) {
        b.addEventListener('click', function () {
          var ev = new CustomEvent('protomove', { detail: { to: b.getAttribute('data-move') }, bubbles: true, cancelable: true });
          if (selfPt.dispatchEvent(ev)) navigateTo(b.getAttribute('data-move'));
        });
      });
      var cb = this.querySelector('#proto-could');
      if (cb) { cb.checked = !!Store.get('showCould'); cb.addEventListener('change', function () { Proto.setCould(cb.checked); }); }
      this.querySelector('[data-reset]').addEventListener('click', function () { Store.reset(); location.hash = ''; location.reload(); });
      // 화면 높이 계산용(걷는 중 화면이 한 화면에 들어오게)
      var self = this;
      var setH = function () {
        var fixed = getComputedStyle(self).position === 'fixed';
        document.documentElement.style.setProperty('--proto-h', fixed ? '0px' : self.offsetHeight + 'px');
      };
      setH();
      if (window.ResizeObserver) new ResizeObserver(setH).observe(this);
      window.addEventListener('resize', setH);
    }
  });

  /* ------------------------------------------------------------------
     내보내기(전역). 화면 스크립트는 window.GW 또는 각 이름으로 씀
     ------------------------------------------------------------------ */
  var GW = {
    SCREENS: SCREENS, IMG: IMG, IMG_DIR: IMG_DIR, IMG_EXT: IMG_EXT, imgSrc: imgSrc,
    DATA: DATA, COPY: COPY, Store: Store, UI: UI, Proto: Proto, ICONS: ICONS, icon: icon, shelterSvg: shelterSvg,
    navigateTo: navigateTo, getPageData: getPageData, clearPageData: clearPageData, goMain: goMain, goBack: goBack,
    saveFormData: saveFormData, restoreFormData: restoreFormData, MAIN: MAIN, CHILD_HOME: CHILD_HOME, WALK: WALK,
    adminInit: adminInit, paintAdmin: paintAdmin, operatorOf: operatorOf, ADMIN_MENU: ADMIN_MENU, currentFile: currentFile
  };
  window.GW = GW;
  Object.keys(GW).forEach(function (k) { if (!(k in window)) window[k] = GW[k]; });
})();
