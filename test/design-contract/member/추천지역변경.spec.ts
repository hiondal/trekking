/**
 * member - 추천 지역 변경 (UFR-CRSE-010 시나리오 2의 회원 몫, UFR-MEMB-020)
 * 시퀀스: docs/design/sequence/inner/member-추천지역변경.puml
 * API: PUT /couples/me/region (부모님 토큰)
 *
 * 설계 의도: 추천 지역은 부부 정보라 회원 서비스가 저장하고 코스 서비스는 S-1로 읽기만 함(가정).
 * 한 분만 들어와도 저장 가능. AI 추천 서비스가 다시 계산하기 전에는 코스 서비스가 규칙 순서로 바로 보여 줌.
 */
import { api, bearer, expectErrorShape, harness } from './_support';

const put = (token: string, regionCode: unknown) =>
  api().put('/couples/me/region').set('Authorization', bearer(token)).send({ region_code: regionCode });

describe('member - 추천 지역 변경', () => {
  it('지역 코드 형식이 틀리면 400 INVALID_INPUT 반환', async () => {
    // 출처: member-추천지역변경.puml:23 (main) - 입력 검증(지역 코드 형식)
    const { parentToken } = await harness.seed('couple.bothConsented');
    const res = await put(parentToken, '').expect(400);
    expectErrorShape(res, 'INVALID_INPUT');
  });

  it('저장하면 200과 지역 코드 · 올라간 프로필 판 번호 반환', async () => {
    // 출처: member-추천지역변경.puml:26 (main) - 부부 추천 지역 저장, 프로필 판 번호 1 올림
    const { parentToken, coupleId } = await harness.seed('couple.bothConsented');
    const [before] = await harness.find('couple', { couple_id: coupleId });
    const res = await put(parentToken, 'GYEONGGI_SOUTH').expect(200);

    // 응답 스키마(RegionUpdateResponse)
    expect(res.body.region_code).toBe('GYEONGGI_SOUTH');
    expect(typeof res.body.profile_version).toBe('number');
    expect(res.body.profile_version).toBe(before.profile_version + 1);
  });

  it('동의 완료한 사람이 있으면 CoupleProfileChanged(E-1)를 같은 트랜잭션으로 적재', async () => {
    // 출처: member-추천지역변경.puml:33 (opt) - 동의 완료한 사람이 있음
    // 실림: 가명 번호, 약한 쪽 체력 단계, 연령대, 추천 지역, 동의 판, 프로필 판 번호
    const { parentToken } = await harness.seed('couple.oneConsented');
    const res = await put(parentToken, 'GYEONGGI_SOUTH').expect(200);
    const events = await harness.outbox({ event_type: 'CoupleProfileChanged', channel: 'SERVICE_EVENT' });
    expect(events).toHaveLength(1);
    for (const field of ['pseudonym_id', 'weaker_fitness_level', 'age_band', 'region_code', 'consent_version', 'profile_version']) {
      expect(events[0].payload).toHaveProperty(field);
    }
    expect(events[0].payload.region_code).toBe('GYEONGGI_SOUTH');
    expect(events[0].payload.profile_version).toBe(res.body.profile_version);
  });

  it('동의 완료한 사람이 없으면 저장은 되지만 사건은 적재하지 않음', async () => {
    // 출처: member-추천지역변경.puml:40 (main) - note: 한 분만 들어와도 저장 가능, 동의 전 사건 미발행(NFR-C07)
    const { parentToken } = await harness.seed('couple.noneConsented', { withParentToken: true });
    await put(parentToken, 'GYEONGGI_SOUTH').expect(200);
    expect(await harness.outbox({ event_type: 'CoupleProfileChanged' })).toHaveLength(0);
  });

  it('토큰이 없으면 401 반환', async () => {
    // 출처: member-추천지역변경.puml:19 (main) - 부모님 토큰 필요(API 명세 401)
    const res = await api().put('/couples/me/region').send({ region_code: 'SEOUL_NORTH' }).expect(401);
    expectErrorShape(res);
  });
});
