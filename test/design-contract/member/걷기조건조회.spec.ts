/**
 * member - 부부 걷기 조건 조회 (S-1, UFR-CRSE-010 · 020 · 040 · 050 · 060 지원)
 * 시퀀스: docs/design/sequence/inner/member-걷기조건조회.puml
 * API: GET /internal/couples/{couple_id}/walking-conditions (내부 창구, API Gateway 미경유)
 *
 * 설계 의도: 회원 쪽은 자기 DB만 읽고 바깥 호출을 하지 않음. 가명 번호는 코스 쪽 추천 사본 조회 키이고
 * 이름 · 전화번호 · 사람별 체력은 내보내지 않음. 제한 시간 · 차단기 · 기본 추천은 코스 쪽 몫.
 */
import { api, bearer, expectErrorShape, expectNoRawPhone, harness } from './_support';

describe('member - 부부 걷기 조건 조회 (S-1)', () => {
  const path = (coupleId: string) => `/internal/couples/${coupleId}/walking-conditions`;

  describe('내부 서비스 인증', () => {
    it('내부 서비스 토큰이 없으면 401 반환', async () => {
      // 출처: member-걷기조건조회.puml:21 (main) - 내부 서비스 인증 확인
      const { coupleId } = await harness.seed('couple.bothConsented');
      const res = await api().get(path(coupleId)).expect(401);
      expectErrorShape(res);
    });

    it('사람 토큰(부모님 접근 토큰)으로 부르면 401 반환', async () => {
      // 출처: member-걷기조건조회.puml:14 (main) - 내부 서비스 인증으로만 부름, 사람 토큰은 거부(HLA 11.2.1)
      const { coupleId, parentToken } = await harness.seed('couple.bothConsented');
      await api().get(path(coupleId)).set('Authorization', bearer(parentToken)).expect(401);
    });

    it('없는 부부 번호면 404 반환', async () => {
      // 출처: member-걷기조건조회.puml:24 (main) - 부부 정보 조회 결과 없음(API 명세 404)
      const res = await api()
        .get(path('00000000-0000-0000-0000-000000000000'))
        .set('Authorization', bearer(harness.token('internal', { sub: 'course-service', aud: 'member' })))
        .expect(404);
      expectErrorShape(res, 'NOT_FOUND');
    });
  });

  describe('동의 상태에 따른 응답', () => {
    const internalToken = () => harness.token('internal', { sub: 'course-service', aud: 'member' });

    it("동의한 사람이 없으면 200과 동의 상태 'NONE', 가명 번호 · 추천 지역만 반환", async () => {
      // 출처: member-걷기조건조회.puml:36 (alt) - 동의한 사람 없음, 코스는 지역 기본 · 가장 보수적 단계로 기본 추천(FR-017)
      const { coupleId } = await harness.seed('couple.noneConsented', { regionCode: 'SEOUL_NORTH' });
      const res = await api().get(path(coupleId)).set('Authorization', bearer(internalToken())).expect(200);

      // 응답 스키마(WalkingConditionResponse): 필수 pseudonym_id · consent_status · profile_version
      expect(typeof res.body.pseudonym_id).toBe('string');
      expect(res.body.consent_status).toBe('NONE');
      expect(typeof res.body.profile_version).toBe('number');
      expect(res.body.region_code).toBe('SEOUL_NORTH');
      // 체력 · 연령대는 동의 전이라 내보내지 않음
      expect(res.body.weaker_fitness_level ?? null).toBeNull();
      expect(res.body.age_band ?? null).toBeNull();
    });

    it('동의한 사람이 있으면 200과 약한 쪽 체력 단계 · 연령대 · 추천 지역 · 프로필 판 번호 반환', async () => {
      // 출처: member-걷기조건조회.puml:40 (else) - 동의한 사람 있음
      // 두 분 모두 동의면 두 분 중 낮은 단계, 배우자 미동의면 가장 보수적인 단계(NFR-C07)
      const { coupleId } = await harness.seed('couple.bothConsented', { fitness: ['HIGH', 'LOW'], regionCode: 'GYEONGGI_SOUTH' });
      const res = await api().get(path(coupleId)).set('Authorization', bearer(internalToken())).expect(200);

      expect(res.body.consent_status).toBe('BOTH');
      expect(res.body.weaker_fitness_level).toBe('LOW');
      expect(['FIFTIES_EARLY', 'FIFTIES_MID', 'FIFTIES_LATE', 'SIXTIES_EARLY', 'SIXTIES_MID', 'SIXTIES_LATE']).toContain(
        res.body.age_band,
      );
      expect(res.body.region_code).toBe('GYEONGGI_SOUTH');
      expect(typeof res.body.profile_version).toBe('number');
      expect(typeof res.body.pseudonym_id).toBe('string');
    });

    it('이름 · 전화번호 · 사람별 체력은 응답에 없음', async () => {
      // 출처: member-걷기조건조회.puml:45 (main) - note: 가명 번호만, 사람별 체력 미노출
      const { coupleId } = await harness.seed('couple.bothConsented');
      const res = await api().get(path(coupleId)).set('Authorization', bearer(internalToken())).expect(200);
      expectNoRawPhone(res.body);
      for (const forbidden of ['name', 'phone_number', 'appellation', 'fitness_levels', 'walking_pace']) {
        expect(res.body).not.toHaveProperty(forbidden);
      }
    });
  });
});
