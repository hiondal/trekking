import { api, parentAuth, ids, harness, expectErrorResponse, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-쉼터제보접수.puml
 * 걷는 중에도 두 번 이내로 누름. 전파가 없으면 휴대폰 대기열에 두었다가 같은 제보 번호로 다시 보냄(멱등).
 * 제보만으로 쉼터 상태를 바꾸지 않음(운영자 확인 뒤 바뀜).
 */
const path = (c: string, s: string) => `/courses/${c}/shelters/${s}/reports`;

describe('course - 쉼터 · 화장실 현장 제보 접수 (UFR-CRSE-120)', () => {
  it('쉼터가 그 코스에 없으면 404 ErrorResponse 반환(제보 저장 없음)', async () => {
    // 출처: course-쉼터제보접수.puml:28
    const res = await api().post(path(ids.courseA, ids.shelterOther)).set(parentAuth()).send({ report_type: 'LOCKED', report_id: ids.report }).expect(404);
    expectErrorResponse(res.body);
    expect(await harness.table('shelter_report', { report_id: ids.report })).toHaveLength(0);
  });

  it('[기본] 쉼터가 있으면 201 "알려 주셔서 고마워요"로 접수하고 쉼터 상태는 바꾸지 않음', async () => {
    // 출처: course-쉼터제보접수.puml:45 (note: 제보만으로 쉼터 상태를 바꾸지 않음)
    const before = await harness.table('shelter', { id: ids.shelter });
    const res = await api().post(path(ids.courseA, ids.shelter)).set(parentAuth()).send({ report_type: 'LOCKED', report_id: ids.report }).expect(201);
    expect(res.body.report_id).toBe(ids.report);
    expect(res.body.message).toContain('고마워요');
    const after = await harness.table('shelter', { id: ids.shelter });
    expect(after[0].availability).toBe(before[0].availability);
  });

  it('[기본] 같은 제보 번호 재전송은 건너뛰고, 같은 쉼터 · 종류의 처리 전 제보는 횟수만 1 더함', async () => {
    // 출처: course-쉼터제보접수.puml:34-35
    await api().post(path(ids.courseA, ids.shelter)).set(parentAuth()).send({ report_type: 'GONE', report_id: ids.report }).expect(201);
    await api().post(path(ids.courseA, ids.shelter)).set(parentAuth()).send({ report_type: 'GONE', report_id: ids.report }).expect(201); // 재전송
    let rows = await harness.table('shelter_report', { shelter_id: ids.shelter, report_type: 'GONE', status: 'PENDING' });
    expect(rows).toHaveLength(1);
    expect(rows[0].report_count).toBe(1);
    await api().post(path(ids.courseA, ids.shelter)).set(parentAuth()).send({ report_type: 'GONE', report_id: '00000000-0000-4000-8000-0000000000d9' }).expect(201); // 다른 사람
    rows = await harness.table('shelter_report', { shelter_id: ids.shelter, report_type: 'GONE', status: 'PENDING' });
    expect(rows).toHaveLength(1);
    expect(rows[0].report_count).toBe(2);
    expect(JSON.stringify(rows[0])).not.toContain(ids.couple); // 제보는 부부 번호 없이 쉼터 단위 횟수만 남김
  });

  it('[스키마] 201 ShelterReportResponse 필드 · 타입 일치, 제보 종류 값 오류 400 · 토큰 없음 401', async () => {
    // 출처: course-service-api.yaml POST /courses/{course_id}/shelters/{shelter_id}/reports
    const ok = await api().post(path(ids.courseA, ids.shelter)).set(parentAuth()).send({ report_type: 'LOCKED', report_id: ids.report }).expect(201);
    expectKeys(ok.body, ['report_id', 'message']);
    expect(ok.body.report_id).toMatch(uuidPattern);
    expectErrorResponse((await api().post(path(ids.courseA, ids.shelter)).set(parentAuth()).send({ report_type: 'BROKEN', report_id: ids.report }).expect(400)).body);
    expectErrorResponse((await api().post(path(ids.courseA, ids.shelter)).send({ report_type: 'LOCKED', report_id: ids.report }).expect(401)).body);
  });
});
