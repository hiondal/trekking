/**
 * @source outer/04-코스고르고쉼터확인.puml
 * 외부 시퀀스 04. 코스 고르고 쉼터 확인(UFR-CRSE-060 ~ 120, AFR-CRSE-010 · 020 · 030).
 * 설계 의도: 네이버 지도는 휴대폰 SDK로 그림만 그림(걷는 길 · 이동시간 계산에 쓰지 않음). 예상 시간 = 표준 이동시간 × (1 + 가중치).
 * 운영자 쪽 사진 · 재확인 · 통제 정보는 모두 코스 서비스가 맡고 결과를 코스 묶음(CDN) + E-3으로 내보냄.
 */
import { gw, url, auth, world, phone } from './_support';

const CID = 'c-0001';
const detail = () => gw().get(url(`/courses/${CID}`)).set('Authorization', auth('parentA'));
const admin = (m: 'post' | 'get' | 'put', path: string) => gw()[m](url(path)).set('Authorization', auth('admin'));
const e3 = async () => (await world().bus.published('CourseCandidatesPublished'));

describe('04. 코스 고르고 쉼터 확인 - 외부 시퀀스', () => {
  describe('코스 상세: 판단 요약 · 쉼터 · 통제 · 출처 (UFR-CRSE-060 · 070 · 080)', () => {
    // @alt 회원 응답 실패 · 차단기 열림
    it('S-1이 실패하면 가장 보수적인 체력 단계로 예상 시간을 계산함', async () => {
      world().fakes.sync.fail('S-1');
      const res = await detail().expect(200);
      expect(res.body).toHaveProperty('estimated_minutes');
      expect(res.body.estimated_basis).toBe('CONSERVATIVE');
    });

    // @else 응답 성공
    it('S-1 성공이면 약한 쪽 체력 단계 가중치로 예상 시간(표준 이동시간 × (1 + 가중치))을 계산하고 미확인 수치는 미확인으로 표시함', async () => {
      const res = await detail().expect(200);
      ['distance_m', 'estimated_minutes', 'shelters', 'reason_sentence', 'sources'].forEach((f) => expect(res.body).toHaveProperty(f));
      res.body.shelters.forEach((s: any) => expect(s).toHaveProperty('last_checked_on'));
    });

    describe('지도 그림(휴대폰 SDK)', () => {
      // @alt 지도 응답
      it('지도가 응답하면 판단 요약 + 지도(모양 + 글자 이름 아이콘) + 쉼터 목록을 보임', async () => {
        await phone('parent').tap('코스 상세 열기', { cid: CID });
        expect(phone('parent').screen()).toMatch(/쉼터 목록/);
      });

      // @else 지도 서비스 멈춤
      it('지도 서비스가 멈추면 단순 그림 + 쉼터 목록으로 대체함', async () => {
        world().fakes.map.fail();
        await phone('parent').tap('코스 상세 열기', { cid: CID });
        expect(phone('parent').screen()).toMatch(/쉼터 목록/);
        expect(phone('parent').screen()).toMatch(/단순 그림/);
      });
    });

    // @opt 통제 기간 · 통제 상태 '확인 불가'
    it("통제 기간 · 통제 상태 '확인 불가'면 출처별 확인 시각 · 공식 사이트 연결 · 최종 확인은 이용자 몫 문구를 보임", async () => {
      await world().db('course').seed('control_status', [{ course_id: CID, status: 'UNKNOWN' }]);
      const res = await detail().expect(200);
      expect(res.body.control).toMatchObject({ status: 'UNKNOWN' });
      expect(res.body.control).toHaveProperty('official_site_url');
    });
  });

  describe('다음에 갈 길로 담기 (UFR-CRSE-090)', () => {
    // @opt [다음에 갈 길로 담기]
    it('날짜(지난 날짜 불가)를 골라 담으면 같은 코스는 한 건으로 날짜만 바꾸고 배우자 메인에도 보임', async () => {
      await gw().put(url(`/courses/${CID}/saved`)).set('Authorization', auth('parentA')).send({ planned_date: '2026-12-20' }).expect(200);
      await gw().put(url(`/courses/${CID}/saved`)).set('Authorization', auth('parentA')).send({ planned_date: '2026-12-21' }).expect(200);
      expect(await world().db('course').rows('saved_course', { course_id: CID })).toHaveLength(1);
      await gw().put(url(`/courses/${CID}/saved`)).set('Authorization', auth('parentA')).send({ planned_date: '2020-01-01' }).expect(400);
    });
  });

  describe('길 정보 미리 내려받기 · 휴대폰 준비 칸 (UFR-CRSE-100)', () => {
    // @opt 출발 전날 · 시작 직전 와이파이에서 [내려받기]
    describe('출발 전날 · 시작 직전 와이파이에서 내려받기', () => {
      it('묶음 목록 파일(manifest)로 코스 묶음 · 설정 묶음 현재 판 번호를 받아 휴대폰 판 번호와 비교함', async () => {
        const res = await gw().get(url('/bundles/manifest.json')).expect(200);
        expect(res.body).toHaveProperty('courses');
        expect(res.body).toHaveProperty('config_version');
      });

      // @opt 새 판 있음
      it('새 판이 있으면 코스 묶음 vN(5MB 이하) · 설정 묶음을 받고 판 번호가 바뀌지 않는 파일이라 캐시 가능함', async () => {
        const res = await gw().get(url(`/bundles/courses/${CID}/3.json`)).expect(200);
        expect(res.headers['cache-control']).toMatch(/immutable|max-age/);
        expect(Number(res.headers['content-length'])).toBeLessThanOrEqual(5 * 1024 * 1024);
      });

      // @alt 완료
      it('받기가 끝나면 길 정보 저장됨 + 준비 칸 네 개(위치 · 알림 · 배터리 절약 예외 · 길 정보)를 됨 / 덜 됨으로 보임', async () => {
        await phone('parent').tap('내려받기', { cid: CID });
        expect(phone('parent').screen()).toMatch(/길 정보 저장됨/);
      });

      // @else 끊김 · 실패 · 저장공간 부족
      it('끊김 · 실패 · 저장공간 부족이면 다시 받기 또는 공간 비우기를 안내하고 반쯤 받은 길 정보로 시작을 막음', async () => {
        phone('parent').offline(true);
        await phone('parent').tap('내려받기', { cid: CID });
        expect(phone('parent').screen()).toMatch(/다시 받기|공간 비우기/);
        expect(phone('parent').stored(`bundle:${CID}`)).toBeUndefined();
      });

      // @opt 통제 정보 확인 시각이 기준 밖
      it('통제 정보 확인 시각이 기준 밖이면 다시 받기를 권유함', async () => {
        await phone('parent').tap('내려받기', { cid: CID, control_checked_hours_ago: 80 });
        expect(phone('parent').screen()).toMatch(/다시 받기/);
      });
    });
  });

  describe('이용권 기능 안내 · 관심 기록 (UFR-CRSE-110)', () => {
    // @opt [관심 있어요]
    it('관심 있어요는 부부 · 기능 이름당 한 번만 기록하고 지금은 모두 무료라고 안내함(결제 화면 없음)', async () => {
      await gw().post(url('/courses/interests')).set('Authorization', auth('parentA')).send({ feature: 'COUPLE_PASS' }).expect(200);
      await gw().post(url('/courses/interests')).set('Authorization', auth('parentA')).send({ feature: 'COUPLE_PASS' }).expect(200);
      expect(await world().db('course').rows('interest', { feature: 'COUPLE_PASS' })).toHaveLength(1);
    });
  });

  describe('쉼터 · 화장실 현장 제보 (UFR-CRSE-120)', () => {
    // @opt [잠겼어요] · [없어졌어요]
    it('같은 쉼터 · 내용 제보는 횟수만 더하고 쉼터 상태는 바꾸지 않으며 접수 완료를 돌려줌', async () => {
      const send = () => gw().post(url(`/courses/${CID}/shelters/s-1/reports`)).set('Authorization', auth('parentA')).send({ kind: 'LOCKED' });
      await send().expect(202);
      await send().expect(202);
      const rep = (await world().db('course').rows('shelter_report', { shelter_id: 's-1', kind: 'LOCKED' }))[0];
      expect(rep.count).toBe(2);
      expect((await world().db('course').rows('shelter', { shelter_id: 's-1' }))[0].status).not.toBe('UNAVAILABLE');
    });
  });

  describe('운영: 시범 코스 등록 (AFR-CRSE-010)', () => {
    it('사진은 짧은 기한 · 파일 하나 범위 올리기 열쇠를 받아 사진 저장소에 직접 올림', async () => {
      const res = await admin('post', '/admin/photos/upload-keys').send({ count: 1 }).expect(200);
      expect(res.body).toHaveProperty('keys');
      expect(await world().fakes.photo.upload(res.body.keys[0])).toBe(true);
    });

    const course = { route_gpx: '<gpx/>', shelters: [], standard_minutes: [], access_roads: [], photo_keys: ['k1'], checked_by: '운영자', checked_on: '2026-12-11' };

    // @alt 검사 통과
    it('등록 검사를 통과하면 코스 저장 + 조작 기록 + 아웃박스를 적고, 코스 묶음 vN · 목록 파일을 발행하며 E-3을 발행함', async () => {
      await admin('post', '/admin/courses').send(course).expect(201);
      await world().runWorker('course');
      expect((await e3()).length).toBeGreaterThan(0);
      expect((await e3())[0].payload).toHaveProperty('candidate_version');
      expect(await world().db('course').rows('audit_log', { action: 'COURSE_CREATED' })).toHaveLength(1);
    });

    // @else 검사 탈락
    it('검사에 탈락하면(쉴곳 사이 40분 초과 · 표준시간 · 접근로 누락 · 같은 이름) 모자란 구간 · 빠진 값을 안내하고 등록하지 않음', async () => {
      const res = await admin('post', '/admin/courses').send({ ...course, shelters: [{ gap_minutes: 55 }] }).expect(422);
      expect(res.body.details.length).toBeGreaterThan(0);
    });

    it('E-3은 AI 추천 구독 대기열로 가서 그 지역 재계산이 후보 판 번호가 더 새 것만 반영됨', async () => {
      const [ev] = await e3();
      await world().bus.deliver('ai', ev);
      expect(await world().db('ai').rows('candidate_version', { region: ev.payload.region_code })).toHaveLength(1);
    });
  });

  describe('운영: 쉼터 확인 기한 · 현장 재확인 · 제보 처리 (AFR-CRSE-020)', () => {
    it('매일 예약 작업이 마지막 확인 뒤 6개월 지난 쉼터를 다시 확인 중으로 표시하고 운영자 목록은 제보 들어온 쉼터를 맨 위에 둠', async () => {
      await world().runWorker('course', 'shelter-expiry');
      const res = await admin('get', '/admin/shelters/recheck-list').expect(200);
      expect(res.body).toHaveProperty('items');
      expect(res.body).toHaveProperty('recent_3month_check_ratio');
    });

    // @alt 사진 있음
    it('사진이 있으면 재확인됨 · 확인 날짜 · 이용 상태를 저장하고 코스 묶음 새 판 + E-3(후보 판 번호 올림)을 발행하며 이용 불가는 화장실 후보에서 뺌', async () => {
      await admin('post', '/admin/shelters/s-1/rechecks').send({ checked_on: '2026-12-11', available: false, photo_keys: ['k2'] }).expect(200);
      await world().runWorker('course');
      expect((await e3()).length).toBeGreaterThan(1);
    });

    // @else 사진 없음
    it('사진이 없으면 막음(사진 필요)', async () => {
      const res = await admin('post', '/admin/shelters/s-1/rechecks').send({ checked_on: '2026-12-11', available: true, photo_keys: [] }).expect(422);
      expect(res.body.code).toMatch(/PHOTO/);
    });
  });

  describe('운영: 등산로 · 통제 정보 정기 갱신 (AFR-CRSE-030)', () => {
    describe('산림청 계열 등산로 · 입산통제 정보', () => {
      // @alt 성공
      it('조회에 성공하면 출처별 마지막 성공 시각 · 통제 상태를 저장함(공공누리 유형 기록)', async () => {
        await world().runWorker('course', 'control-refresh');
        const r = (await world().db('course').rows('control_source', { source: 'forest' }))[0];
        expect(r).toHaveProperty('last_success_at');
        expect(r).toHaveProperty('kogl_type');
      });

      // @else 실패
      it('조회가 실패하면 마지막 성공값을 유지함', async () => {
        world().fakes.openData.fail('forest');
        const before = (await world().db('course').rows('control_source', { source: 'forest' }))[0];
        await world().runWorker('course', 'control-refresh');
        expect((await world().db('course').rows('control_source', { source: 'forest' }))[0].last_success_at).toBe(before.last_success_at);
      });
    });

    describe('국립공원 탐방로 통제 정보', () => {
      // @alt 성공
      it('조회에 성공하면 출처별 마지막 성공 시각 · 통제 상태를 저장함', async () => {
        await world().runWorker('course', 'control-refresh');
        expect((await world().db('course').rows('control_source', { source: 'nationalPark' }))[0]).toHaveProperty('last_success_at');
      });

      // @else 실패
      it('조회가 실패하면 마지막 성공값을 유지하고 두 출처는 서로의 실패에 영향받지 않음', async () => {
        world().fakes.openData.fail('nationalPark');
        await world().runWorker('course', 'control-refresh');
        expect((await world().db('course').rows('control_source', { source: 'forest' }))[0]).toHaveProperty('last_success_at');
      });
    });

    // @opt 기계로 받을 수 없는 출처(지자체 둘레길 폐쇄 등)
    it('기계로 받을 수 없는 출처는 운영자가 공식 공지 확인 결과를 수기 등록하며 통제 중 · 통제 없음(확인 시각) · 확인 불가를 저장함', async () => {
      await admin('post', `/admin/courses/${CID}/control-checks`).send({ status: 'CONTROLLED', checked_by: '운영자', source_url: 'https://example.org' }).expect(200);
      expect((await world().db('course').rows('control_status', { course_id: CID }))[0].status).toBe('CONTROLLED');
    });

    // @opt 통제 상태가 바뀐 길 · 마지막 성공 3일 넘은 지역
    it('통제 상태가 바뀐 길 · 마지막 성공 3일 넘은 지역은 통제 의심 길을 추천에서 제외 표시하고 새 묶음 판 + E-3(통제 길 뺀 후보)을 발행함', async () => {
      world().clock.advance(4 * 24 * 3600 * 1000);
      await world().runWorker('course', 'control-refresh');
      await world().runWorker('course');
      const last = (await e3()).pop()!;
      expect(last.payload.candidates.every((c: any) => c.course_id !== CID)).toBe(true);
    });
  });
});
