import { api, parentAuth, ids, harness, expectErrorResponse, expectKeys } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-이용권관심기록.puml
 * 결제 화면 · 결제 정보 입력 0건. 같은 기능 두 번 누름 → 한 번만 기록(부부 번호 + 기능 이름 고유 키).
 * 이 시퀀스에는 alt/else/opt/loop 분기가 없어 아래 시험은 모두 [기본]/[스키마]임.
 */
describe('course - 이용권 관심 기록 (UFR-CRSE-110)', () => {
  it('[기본] 허용 목록 안 기능 이름이면 200 "지금은 모두 무료예요" 응답과 함께 관심 기록', async () => {
    // 출처: course-이용권관심기록.puml:30
    const res = await api().post('/courses/interests').set(parentAuth()).send({ feature_code: 'SHARED_ALBUM' }).expect(200);
    expect(res.body.feature_code).toBe('SHARED_ALBUM');
    expect(res.body.message).toContain('무료');
    expect(await harness.table('pass_interest', { couple_id: ids.couple, feature_code: 'SHARED_ALBUM' })).toHaveLength(1);
  });

  it('[기본] 같은 기능을 두 번 눌러도 같은 200 응답이고 기록은 한 번만 남음', async () => {
    // 출처: course-이용권관심기록.puml:24 (note: 같은 기능 두 번 누름 → 한 번만 기록)
    const a = await api().post('/courses/interests').set(parentAuth()).send({ feature_code: 'SHARED_ALBUM' }).expect(200);
    const b = await api().post('/courses/interests').set(parentAuth()).send({ feature_code: 'SHARED_ALBUM' }).expect(200);
    expect(b.body).toEqual(a.body);
    expect(await harness.table('pass_interest', { couple_id: ids.couple, feature_code: 'SHARED_ALBUM' })).toHaveLength(1);
  });

  it('[기본] 허용 목록 밖 기능 이름이면 400 ErrorResponse 반환(기록 없음)', async () => {
    // 출처: course-이용권관심기록.puml:18 (요청 검증: 기능 이름이 허용 목록 안인지)
    const res = await api().post('/courses/interests').set(parentAuth()).send({ feature_code: 'NOT_IN_LIST' }).expect(400);
    expectErrorResponse(res.body);
    expect(await harness.table('pass_interest', { feature_code: 'NOT_IN_LIST' })).toHaveLength(0);
  });

  it('[스키마] 200 PassInterestResponse 필드 · 타입 일치, 토큰 없음 401', async () => {
    // 출처: course-service-api.yaml POST /courses/interests
    const res = await api().post('/courses/interests').set(parentAuth()).send({ feature_code: 'SHARED_ALBUM' }).expect(200);
    expectKeys(res.body, ['feature_code', 'message']);
    expect(typeof res.body.message).toBe('string');
    expectErrorResponse((await api().post('/courses/interests').send({ feature_code: 'SHARED_ALBUM' }).expect(401)).body);
  });
});
