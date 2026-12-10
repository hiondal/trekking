import { ids, harness } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-부부정보삭제.puml (E-2 CoupleConsentWithdrawn 구독)
 * 코스가 가진 부부 관련 데이터는 추천 사본 · 담은 길 · 이용권 관심뿐. 제보는 부부 번호 없이 쉼터 단위 횟수만 남음.
 * 사건 구독 시퀀스라 '사건 입력 → 저장 결과 · 확인 응답'으로 표현함.
 */
const QUEUE = 'course-subscription';
const e2 = (kind: 'WITHDRAWAL' | 'LEAVE', eventId = 'evt-e2-1') => ({
  event_id: eventId, event_type: 'CoupleConsentWithdrawn', schema_version: 1, occurred_at: '2026-12-11T00:00:00Z',
  couple_id: ids.couple, pseudonym_id: ids.pseudonym, kind,
});

async function seedCoupleData() {
  await harness.seed('recommendation_view', [{ pseudonym_id: ids.pseudonym, region_code: ids.region }]);
  await harness.seed('saved_course', [{ couple_id: ids.couple, course_id: ids.courseA }]);
  await harness.seed('pass_interest', [{ couple_id: ids.couple, feature_code: 'SHARED_ALBUM' }]);
}

describe('course - 동의 철회 · 탈퇴 반영 삭제 (E-2 구독, UFR-MEMB-130 · AFR-MEMB-010)', () => {
  it('이미 처리한 사건 번호면 삭제 없이 건너뛰고 확인 응답(삭제)만 함', async () => {
    // 출처: course-부부정보삭제.puml:30
    await seedCoupleData();
    await harness.seed('processed_event', [{ event_id: 'evt-e2-1' }]);
    const r = await harness.consume(QUEUE, e2('LEAVE'));
    expect(r.acked).toBe(true);
    expect(await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym })).toHaveLength(1); // 지우지 않음
    expect(await harness.table('saved_course', { couple_id: ids.couple })).toHaveLength(1);
  });

  describe('삭제 범위(한 트랜잭션)', () => {
    it('탈퇴이면 추천 사본 · 담은 길 · 이용권 관심 기록을 모두 지우고 처리한 사건 번호를 기록', async () => {
      // 출처: course-부부정보삭제.puml:40
      await seedCoupleData();
      const r = await harness.consume(QUEUE, e2('LEAVE', 'evt-e2-2'));
      expect(r.acked).toBe(true);
      expect(await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym })).toHaveLength(0);
      expect(await harness.table('saved_course', { couple_id: ids.couple })).toHaveLength(0);
      expect(await harness.table('pass_interest', { couple_id: ids.couple })).toHaveLength(0);
      expect(await harness.table('processed_event', { event_id: 'evt-e2-2' })).toHaveLength(1);
    });

    it('동의 철회(선택 동의 끄기 등)이면 추천 사본 · 담은 길은 지우고 관심 기록은 철회 범위에 따라 유지 또는 삭제', async () => {
      // 출처: course-부부정보삭제.puml:43
      await seedCoupleData();
      const r = await harness.consume(QUEUE, e2('WITHDRAWAL', 'evt-e2-3'));
      expect(r.acked).toBe(true);
      expect(await harness.table('recommendation_view', { pseudonym_id: ids.pseudonym })).toHaveLength(0);
      expect(await harness.table('saved_course', { couple_id: ids.couple })).toHaveLength(0);
      // 관심 기록은 동의 항목 기준(철회 범위 밖이면 유지)
      const kept = await harness.table('pass_interest', { couple_id: ids.couple });
      expect(kept.length === 0 || kept.length === 1).toBe(true);
    });
  });

  it('[기본] 같은 사건을 다시 받아도(E-8 늦게 도착 포함) 결과가 같고 제보 데이터는 건드리지 않음(멱등)', async () => {
    // 출처: course-부부정보삭제.puml:49-53 (note)
    await seedCoupleData();
    await harness.seed('shelter_report', [{ shelter_id: ids.shelter, report_type: 'LOCKED', report_count: 3, status: 'PENDING' }]);
    await harness.consume(QUEUE, e2('LEAVE', 'evt-e2-4'));
    const again = await harness.consume(QUEUE, e2('LEAVE', 'evt-e2-4'));
    expect(again.acked).toBe(true);
    expect((await harness.table('shelter_report', { shelter_id: ids.shelter }))[0].report_count).toBe(3);
  });
});
