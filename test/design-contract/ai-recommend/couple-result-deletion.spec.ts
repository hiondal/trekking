/**
 * @source inner/ai-recommend-부부추천결과삭제.puml
 * 설계 의도: 회원이 동의 철회 · 탈퇴 때 발행한 E-2를 받아 철회 종류별로 처리 범위를 나눔(DA-13, NFR-C03 · C07).
 * 이유 문장 표는 조합 키(부부 정보 없음)라 지우지 않음. 전부 삭제 갈래만 E-8을 내보냄.
 */
import { harness, e2, PS } from './_support';

const seedCouple = async () => {
  const h = harness();
  await h.seed('couple_input', [{ pseudonym_id: PS, region: 'SEOUL-NORTH', history_version: 2 }]);
  await h.seed('walk_history', [{ pseudonym_id: PS, outing_id: 'o-1' }]);
  await h.seed('couple_result', [{ pseudonym_id: PS, region: 'SEOUL-NORTH' }, { pseudonym_id: PS, region: 'GYEONGGI-SOUTH' }]);
  await h.seed('comparison_group', [{ pseudonym_id: PS, assigned: 1 }]);
};

describe('ai-recommend - 부부 추천 결과 삭제(동의 철회 · 탈퇴)', () => {
  // @alt 이미 처리한 사건
  it('이미 처리한 E-2는 건너뜀(데이터 변경 · E-8 발행 없음)', async () => {
    const h = harness();
    await seedCouple();
    await h.seed('processed_event', [{ event_id: e2('LEAVE').event_id }]);
    const r = await h.deliver(e2('LEAVE'));
    expect(r.skipped).toBe(true);
    expect(await h.rows('couple_input', { pseudonym_id: PS })).toHaveLength(1);
    expect(await h.outbox()).toHaveLength(0);
  });

  // @else 처음 받은 사건
  describe('처음 받은 사건', () => {
    // @alt ALL — 탈퇴 · 삭제 요청 · 처리정지 · 체력 동의 철회
    describe('ALL — 탈퇴 · 삭제 요청 · 처리정지 · 체력 동의 철회', () => {
      it.each(['LEAVE', 'DELETE_REQUEST', 'STOP_PROCESSING', 'PHYSICAL_CONSENT'] as const)(
        '%s 철회는 그 부부 데이터(입력 · 걷기 이력 · 모든 지역 결과 · 비교 묶음)를 한 트랜잭션으로 삭제하고 철회 기록 · E-8을 남김',
        async (kind) => {
          const h = harness();
          await seedCouple();
          await h.deliver(e2(kind));
          for (const t of ['couple_input', 'walk_history', 'couple_result', 'comparison_group']) {
            expect(await h.rows(t, { pseudonym_id: PS })).toHaveLength(0);
          }
          expect(await h.rows('withdrawal_record', { pseudonym_id: PS })).toEqual([expect.objectContaining({ withdrawn_consent_version: 3 })]);
          const ev = await h.outbox();
          expect(ev).toEqual([expect.objectContaining({ event_type: 'RecommendationDeleted' })]);
          expect(ev[0].payload).toMatchObject({ pseudonym_id: PS, cause_event_id: e2(kind).event_id });
          expect(await h.rows('processed_event', { event_id: e2(kind).event_id })).toHaveLength(1);
        },
      );

      it('철회 기록에는 가명 번호 · 동의 판 외 다른 값을 남기지 않음', async () => {
        const h = harness();
        await seedCouple();
        await h.deliver(e2('LEAVE'));
        expect(Object.keys((await h.rows('withdrawal_record', { pseudonym_id: PS }))[0]).sort())
          .toEqual(['pseudonym_id', 'withdrawn_consent_version'].sort());
      });

      it('이유 문장 표(조합 키)는 지우지 않음', async () => {
        const h = harness();
        await seedCouple();
        await h.seed('reason_sentence', [{ course_id: 'c-1', weather_band: 'MILD', stage: 1, season: 'WINTER' }]);
        await h.deliver(e2('LEAVE'));
        expect(await h.rows('reason_sentence')).toHaveLength(1);
      });
    });

    // @else WALK_HISTORY — 위치 동의 철회
    it('WALK_HISTORY는 걷기 이력만 지우고 이력 판 + 1, 부부 입력 · 결과 · 비교 묶음은 유지하며 E-8 · 철회 기록 없이 재계산 작업을 넣음', async () => {
      const h = harness();
      await seedCouple();
      await h.deliver(e2('LOCATION_CONSENT'));
      expect(await h.rows('walk_history', { pseudonym_id: PS })).toHaveLength(0);
      expect((await h.rows('couple_input', { pseudonym_id: PS }))[0].history_version).toBe(3);
      expect(await h.rows('couple_result', { pseudonym_id: PS })).toHaveLength(2);
      expect(await h.rows('comparison_group', { pseudonym_id: PS })).toHaveLength(1);
      expect(await h.rows('withdrawal_record', { pseudonym_id: PS })).toHaveLength(0);
      expect(await h.outbox()).toHaveLength(0);
      expect((await h.queuedJobs('COUPLE_RECOMPUTE')).every((j) => j.pseudonymId === PS)).toBe(true);
      expect(await h.queuedJobs('COUPLE_RECOMPUTE')).not.toHaveLength(0);
    });

    // @else NONE — 선택 동의 철회
    it('NONE은 데이터를 바꾸지 않고 사건 번호 처리 완료만 기록함(E-8 · 재계산 없음)', async () => {
      const h = harness();
      await seedCouple();
      await h.deliver(e2('OPTIONAL_CONSENT'));
      expect(await h.rows('couple_input', { pseudonym_id: PS })).toHaveLength(1);
      expect(await h.rows('processed_event', { event_id: e2('OPTIONAL_CONSENT').event_id })).toHaveLength(1);
      expect(await h.outbox()).toHaveLength(0);
      expect(await h.queuedJobs()).toHaveLength(0);
    });
  });

  describe('철회 뒤 늦은 작업 · 늦은 옛 E-1 차단(맺음 메모)', () => {
    it('철회 뒤 대기열에 남은 재계산 작업은 꺼낼 때 부부 입력 없음으로 끝나 결과 · E-7이 0건', async () => {
      const h = harness();
      await seedCouple();
      await h.deliver(e2('LEAVE'));
      const r = await h.worker.handleRecompute({ kind: 'COUPLE_RECOMPUTE', pseudonymId: PS, region: 'SEOUL-NORTH' });
      expect(r).toEqual({ acked: true, result: 'NO_COUPLE_INPUT' });
      expect((await h.outbox()).filter((e) => e.event_type === 'RecommendationComputed')).toHaveLength(0);
    });
  });
});
