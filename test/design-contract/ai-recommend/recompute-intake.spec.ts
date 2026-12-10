/**
 * @source inner/ai-recommend-재계산요청받기.puml
 * 설계 의도: 사건(E-1 · E-3 ~ E-6)을 받아 입력을 저장하고 '계산할 일을 줄 세우기'까지만 함.
 * 최소 한 번 전달 · 순서 보장 없음 전제 → '처리한 사건 번호' 표로 한 번만 반영함(NFR-C07, NFR-X04).
 */
import { api, serviceToken, harness, e1, PS, COURSE, KEY } from './_support';

describe('ai-recommend - 재계산 요청 받기', () => {
  describe('공통: 사건 꺼내기 · 멱등 확인', () => {
    // @alt 이미 처리한 사건
    it('이미 처리한 사건 번호면 건너뛰고 ack하며 입력 · 작업이 늘지 않음', async () => {
      const h = harness();
      await h.seed('processed_event', [{ event_id: e1().event_id }]);
      const r = await h.deliver(e1());
      expect(r).toEqual({ acked: true, skipped: true });
      expect(await h.queuedJobs('COUPLE_RECOMPUTE')).toHaveLength(0);
    });

    // @else 처음 받은 사건
    it('처음 받은 사건이면 입력 저장과 처리한 사건 번호 기록이 한 트랜잭션으로 묶이고 ack함', async () => {
      const h = harness();
      const r = await h.deliver(e1());
      expect(r.acked).toBe(true);
      expect(await h.rows('processed_event', { event_id: e1().event_id })).toHaveLength(1);
      expect(await h.rows('couple_input', { pseudonym_id: PS })).toHaveLength(1);
    });
  });

  describe('E-1 CoupleProfileChanged(회원 → 동의 완료 뒤에만 발행)', () => {
    // @alt 사건 종류 = E-1
    describe('사건 종류 = E-1', () => {
      // @alt 받은 프로필 판 번호 <= 저장된 프로필 판 번호
      it('받은 프로필 판 번호가 저장된 번호 이하면 반영하지 않고 재계산 작업도 넣지 않음', async () => {
        const h = harness();
        await h.seed('couple_input', [{ pseudonym_id: PS, profile_version: 4, consent_version: 1 }]);
        await h.deliver(e1({ event_id: 'e-old', profile_version: 4 }));
        expect((await h.rows('couple_input', { pseudonym_id: PS }))[0].profile_version).toBe(4);
        expect(await h.queuedJobs('COUPLE_RECOMPUTE')).toHaveLength(0);
      });

      // @else 받은 동의 판 <= 철회한 동의 판
      it('받은 동의 판이 철회한 동의 판 이하면 철회 앞의 옛 E-1로 보고 반영하지 않음(철회 뒤 계산 0건, NFR-C07)', async () => {
        const h = harness();
        await h.seed('withdrawal_record', [{ pseudonym_id: PS, withdrawn_consent_version: 3 }]);
        await h.deliver(e1({ profile_version: 9, consent_version: 3 }));
        expect(await h.rows('couple_input', { pseudonym_id: PS })).toHaveLength(0);
        expect(await h.queuedJobs()).toHaveLength(0);
      });

      // @else 더 새 프로필
      describe('더 새 프로필', () => {
        // @loop 지역마다
        it('후보가 있는 지역 수만큼 부부 재계산 작업을 넣고 작업에는 판 번호를 싣지 않음', async () => {
          const h = harness();
          await h.seed('candidate', [{ region: 'SEOUL-NORTH' }, { region: 'GYEONGGI-SOUTH' }]);
          await h.deliver(e1({ profile_version: 5, consent_version: 2 }));
          const input = (await h.rows('couple_input', { pseudonym_id: PS }))[0];
          expect(input).toMatchObject({ profile_version: 5, weakest_stage: 2, region: 'SEOUL-NORTH' });
          const jobs = await h.queuedJobs('COUPLE_RECOMPUTE');
          expect(jobs).toHaveLength(2);
          jobs.forEach((j) => expect(j).not.toHaveProperty('profile_version'));
        });

        it('체력 단계 · 연령대는 문장 만들기 작업(LLM 쪽)으로 넘기지 않음(NFR-C08)', async () => {
          const h = harness();
          await h.deliver(e1({ profile_version: 5, consent_version: 2 }));
          expect(await h.queuedJobs('SENTENCE_BUILD')).toHaveLength(0);
        });
      });
    });

    // @else 사건 종류 = E-3
    describe('사건 종류 = E-3 CourseCandidatesPublished(코스 → 안전 필터 통과 후보)', () => {
      // @alt 받은 후보 판 번호 <= 저장된 판 번호
      it('받은 후보 판 번호가 저장된 번호 이하면 낡은 후보로 보고 반영하지 않음', async () => {
        const h = harness();
        await h.seed('candidate_version', [{ region: 'SEOUL-NORTH', version: 17 }]);
        await h.deliver({ event_id: 'e3-old', event_type: 'CourseCandidatesPublished', region_code: 'SEOUL-NORTH', candidate_version: 17, candidates: [] });
        expect((await h.rows('candidate_version', { region: 'SEOUL-NORTH' }))[0].version).toBe(17);
        expect(await h.queuedJobs()).toHaveLength(0);
      });

      // @else 더 새 후보
      describe('더 새 후보', () => {
        const e3 = { event_id: 'e3-new', event_type: 'CourseCandidatesPublished', region_code: 'SEOUL-NORTH', candidate_version: 18,
          candidates: [{ course_id: COURSE, shelter_count: 4, gap_minutes: 15, facility_names: ['쉼터A'] }] };

        // @loop 부부마다
        it('그 지역 부부마다 부부 재계산 작업을 1건씩 넣고 후보를 새 판으로 교체함', async () => {
          const h = harness();
          await h.seed('couple_input', [{ pseudonym_id: 'ps_a', region: 'SEOUL-NORTH' }, { pseudonym_id: 'ps_b', region: 'SEOUL-NORTH' }]);
          await h.deliver(e3);
          expect(await h.queuedJobs('COUPLE_RECOMPUTE')).toHaveLength(2);
          expect((await h.rows('candidate_version', { region: 'SEOUL-NORTH' }))[0].version).toBe(18);
        });

        // @loop 새 코스 · 수치 바뀐 코스의 조합 키마다(코스 · 현재 날씨 구간 · 단계 1 ~ 3 · 계절)
        it('새 코스 · 수치가 바뀐 코스는 현재 날씨 구간 × 단계 1 ~ 3 조합 키마다 문장 만들기 작업을 넣음', async () => {
          const h = harness();
          await h.seed('weather_band', [{ region: 'SEOUL-NORTH', weather_band: 'MILD', season: 'WINTER' }]);
          await h.deliver(e3);
          const jobs = await h.queuedJobs('SENTENCE_BUILD');
          expect(jobs.map((j) => j.sentenceKey!.stage).sort()).toEqual([1, 2, 3]);
          jobs.forEach((j) => expect(j.sentenceKey).toMatchObject({ course_id: COURSE, weather_band: 'MILD', season: 'WINTER' }));
        });
      });
    });

    // @else 사건 종류 = E-4
    describe('사건 종류 = E-4 WeatherBandChanged(새벽 몰림)', () => {
      const e4 = { event_id: 'e4', event_type: 'WeatherBandChanged', region_code: 'SEOUL-NORTH', weather_band: 'RAINY', season: 'WINTER', as_of: '2026-12-12T04:00:00+09:00' };

      // @opt 갱신됨
      describe('기준 시각이 더 새 값이라 갱신됨', () => {
        // @loop 부부마다
        it('그 지역 부부마다 부부 재계산 작업을 넣음', async () => {
          const h = harness();
          await h.seed('couple_input', [{ pseudonym_id: PS, region: 'SEOUL-NORTH' }]);
          await h.deliver(e4);
          expect(await h.queuedJobs('COUPLE_RECOMPUTE')).toHaveLength(1);
        });

        // @loop 없는 조합 키마다
        it('저장 문장이 없는 새 날씨 구간 조합 키만 문장 만들기 작업을 넣고 있는 조합은 다시 쓰므로 넣지 않음(LLM 0회)', async () => {
          const h = harness();
          await h.seed('reason_sentence', [{ course_id: COURSE, weather_band: 'MILD', stage: 1, season: 'WINTER' }]);
          await h.deliver(e4);
          const keys = (await h.queuedJobs('SENTENCE_BUILD')).map((j) => j.sentenceKey!.weather_band);
          expect(keys.every((b) => b === 'RAINY')).toBe(true);
        });
      });

      it('기준 시각이 더 오래된 E-4는 갱신하지 않아 작업이 늘지 않음', async () => {
        const h = harness();
        await h.seed('weather_band', [{ region: 'SEOUL-NORTH', weather_band: 'MILD', as_of: '2026-12-12T05:00:00+09:00' }]);
        await h.deliver(e4);
        expect(await h.queuedJobs()).toHaveLength(0);
      });
    });

    // @else 사건 종류 = E-5 또는 E-6
    describe('사건 종류 = E-5 OutingFinished 또는 E-6 CourseLiked', () => {
      const e5 = { event_id: 'e5', event_type: 'OutingFinished', pseudonym_id: PS, course_id: COURSE, outing_id: 'o-1', completed: true, rest_count: 3 };

      // @alt 부부 입력 없음
      it('부부 입력이 없는(동의 전 · 철회) 부부의 E-5는 반영하지 않음(동의 전 계산 0건, NFR-C07)', async () => {
        const h = harness();
        await h.deliver(e5);
        expect(await h.rows('walk_history', { pseudonym_id: PS })).toHaveLength(0);
        expect(await h.queuedJobs()).toHaveLength(0);
      });

      // @else 있음
      it('부부 입력이 있으면 걷기 이력을 나들이 번호 고유 키로 1회 저장하고 이력 판을 1 올림', async () => {
        const h = harness();
        await h.seed('couple_input', [{ pseudonym_id: PS, history_version: 6, region: 'SEOUL-NORTH' }]);
        await h.deliver(e5);
        await h.deliver({ ...e5, event_id: 'e5-dup' });
        expect(await h.rows('walk_history', { outing_id: 'o-1' })).toHaveLength(1);
        expect((await h.rows('couple_input', { pseudonym_id: PS }))[0].history_version).toBe(7);
      });

      // @opt 반영됨
      it('반영되면 그 부부의 추천 지역 재계산 작업을 넣음(걸은 위치 · 세 가지 질문 답은 받지 않음)', async () => {
        const h = harness();
        await h.seed('couple_input', [{ pseudonym_id: PS, history_version: 6, region: 'SEOUL-NORTH' }]);
        await h.deliver(e5);
        expect(await h.queuedJobs('COUPLE_RECOMPUTE')).toEqual([expect.objectContaining({ pseudonymId: PS, region: 'SEOUL-NORTH' })]);
      });
    });
  });

  describe('처리 오류 · 재전달', () => {
    // @opt 처리 중 오류(DB 끊김 등)
    it('처리 중 오류가 나면 ack하지 않아 대기열이 다시 전달하고, 재전달돼도 한 번만 반영됨', async () => {
      const h = harness();
      await h.seed('__fault', [{ table: 'couple_input', once: true }]);
      const first = await h.deliver(e1());
      expect(first.acked).toBe(false);
      const second = await h.deliver(e1());
      expect(second.acked).toBe(true);
      expect(await h.rows('couple_input', { pseudonym_id: PS })).toHaveLength(1);
    });
  });

  describe('운영 도구 · 정기 작업의 수동 재계산(내부 창구, POST /internal/recompute)', () => {
    // @loop 부부 · 지역마다
    it('202 접수와 넣은 작업 수를 돌려주고 부부 · 지역마다 재계산 작업을 1건씩 넣음', async () => {
      const h = harness();
      await h.seed('couple_input', [{ pseudonym_id: 'ps_a', region: 'SEOUL-NORTH' }, { pseudonym_id: 'ps_b', region: 'SEOUL-NORTH' }]);
      const res = await api().post('/internal/recompute').set('Authorization', serviceToken('ai.recompute'))
        .send({ target_type: 'REGION', region: 'SEOUL-NORTH', reason: 'WEIGHT_CHANGED', requested_by: 'ops-tool' }).expect(202);
      expect(res.body).toMatchObject({ target_type: 'REGION', target_couple_count: 2, accepted_job_count: 2 });
      expect(await h.queuedJobs('COUPLE_RECOMPUTE')).toHaveLength(2);
      expect(res.headers).toHaveProperty('x-request-id');
    });

    // 규칙 6: 응답 스키마 / 규칙 7: 오류 응답 (API 명세 /internal/recompute)
    it('응답 스키마가 명세와 일치(request_id · target_type · target_couple_count · accepted_job_count · accepted_at)', async () => {
      const res = await api().post('/internal/recompute').set('Authorization', serviceToken('ai.recompute'))
        .send({ target_type: 'COUPLE', pseudonym_id: PS, reason: 'DATA_FIX', requested_by: 'ops-tool' }).expect(202);
      ['request_id', 'target_type', 'target_couple_count', 'accepted_job_count', 'accepted_at'].forEach((f) => expect(res.body).toHaveProperty(f));
      expect(typeof res.body.accepted_job_count).toBe('number');
    });

    it('부부 입력이 없는(동의 전 · 철회) 가명 번호는 대상에서 빠져 접수 작업 0건', async () => {
      const res = await api().post('/internal/recompute').set('Authorization', serviceToken('ai.recompute'))
        .send({ target_type: 'COUPLE', pseudonym_id: 'ps_unknown', reason: 'OPERATOR_MANUAL', requested_by: 'ops-tool' }).expect(202);
      expect(res.body).toMatchObject({ target_couple_count: 0, accepted_job_count: 0 });
    });

    it('요청 형식 오류(REGION인데 region 없음)는 400과 ErrorResponse를 돌려줌', async () => {
      const res = await api().post('/internal/recompute').set('Authorization', serviceToken('ai.recompute'))
        .send({ target_type: 'REGION', reason: 'DATA_FIX', requested_by: 'ops-tool' }).expect(400);
      ['code', 'message', 'trace_id'].forEach((f) => expect(res.body).toHaveProperty(f));
    });

    it('토큰이 없으면 401, scope가 모자라면 403', async () => {
      const body = { target_type: 'REGION', region: 'SEOUL-NORTH', reason: 'DATA_FIX', requested_by: 'ops-tool' };
      await api().post('/internal/recompute').send(body).expect(401);
      await api().post('/internal/recompute').set('Authorization', serviceToken('ai.metrics.read')).send(body).expect(403);
    });
  });
});
