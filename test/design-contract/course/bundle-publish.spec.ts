import { ids, harness, expectKeys, uuidPattern } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-코스묶음발행.puml
 * 출처 작업자(OutboxRelay)가 안쪽 사건(CourseChanged · ConfigChanged)을 받아 CDN에 판 번호 파일을 올리고
 * 서비스 간 사건(E-3 · E-4)을 사건 주제로 보냄. 휴대폰은 코스 서비스를 부르지 않고 CDN에서 목록 파일로 새 판만 받음.
 * HTTP 경로가 없어 '사건 입력 → 저장 · 발행 결과' 형태로 표현함. 묶음 파일 모양은 API 명세 CourseBundle · ConfigBundle 기준.
 */
describe('course - 코스 묶음 · 설정 묶음 발행과 추천 후보 발행 (UFR-CRSE-100, AFR-CRSE-010, NFR-COMM-070a, E-3)', () => {
  describe('CourseChanged(등록 · 쉼터 재확인 · 통제 상태 바뀜)', () => {
    it('CourseChanged가 있으면 코스 묶음 vN을 5MB 이하로 만들어 CDN에 올리고 현재 판 번호를 기록', async () => {
      // 출처: course-코스묶음발행.puml:30
      await harness.seed('outbox', [{ event_type: 'CourseChanged', payload: { course_id: ids.courseA, region_code: ids.region, reason: 'REGISTERED' }, sent: false }]);
      await harness.relayOnce();

      const manifest = await harness.cdnFile('bundles/manifest.json');
      const ref = manifest.courses.find((c: any) => c.course_id === ids.courseA);
      expect(ref).toBeDefined();
      const bundle = await harness.cdnFile(`bundles/courses/${ids.courseA}/${ref.bundle_version}.json`);
      expectKeys(bundle, ['schema_version', 'course_id', 'bundle_version', 'rule_version', 'course_name', 'region_code', 'route_points', 'segments', 'shelters', 'sunset_table', 'control', 'attributions', 'published_at']);
      expect(bundle.course_id).toMatch(uuidPattern);
      expect(JSON.stringify(bundle).length).toBeLessThan(5 * 1024 * 1024); // NFR-P08
      const course = await harness.table('course', { id: ids.courseA });
      expect(course[0].current_bundle_version).toBe(bundle.bundle_version);
      // 일몰 시각표는 계산식으로 만들고 바깥 호출 0회
      expect(bundle.sunset_table.length).toBeGreaterThan(0);
      expect(await harness.calls('sunset-api')).toBe(0);
    });

    describe('추천 후보 발행(E-3)', () => {
      it('[기본] 지역 안전 필터 통과분만 후보 판 번호 1 올리고 E-3 CourseCandidatesPublished를 한 트랜잭션으로 적재', async () => {
        // 출처: course-코스묶음발행.puml:53 (== 추천 후보 발행(E-3) ==)
        const before = await harness.table('region_candidate_version', { region_code: ids.region });
        await harness.seed('outbox', [{ event_type: 'CourseChanged', payload: { course_id: ids.courseA, region_code: ids.region, reason: 'CONTROL_STATUS' }, sent: false }]);
        await harness.relayOnce();

        const e3 = (await harness.outbox('CourseCandidatesPublished')).pop();
        expect(e3?.payload.candidate_version).toBe((before[0]?.version ?? 0) + 1);
        expectKeys(e3?.payload, ['region_code', 'candidate_version', 'candidates']);
        for (const c of e3?.payload.candidates) expectKeys(c, ['course_id', 'shelter_count', 'facility_names']);
        // 통제 중 · 확인 불가 · 3일 넘은 통제 정보 코스는 후보에서 제외, 안쪽 사건은 보냄 처리
        const controlled = await harness.table('course', { control_status: 'CONTROLLED' });
        for (const c of controlled) expect(e3?.payload.candidates.map((x: any) => x.course_id)).not.toContain(c.id);
        const inner = await harness.table('outbox', { event_type: 'CourseChanged' });
        expect(inner.every((r) => r.sent === true)).toBe(true);
      });
    });

    it('[기본] 이용 불가로 확인된 화장실은 묶음의 화장실 후보에서 뺌', async () => {
      // 출처: course-코스묶음발행.puml:42 (UFR-WALK-140)
      await harness.seed('shelter', [{ id: ids.shelter, course_id: ids.courseA, shelter_type: 'TOILET', availability: 'UNAVAILABLE' }]);
      await harness.seed('outbox', [{ event_type: 'CourseChanged', payload: { course_id: ids.courseA, region_code: ids.region, reason: 'SHELTER_RECHECK' }, sent: false }]);
      await harness.relayOnce();
      const manifest = await harness.cdnFile('bundles/manifest.json');
      const ref = manifest.courses.find((c: any) => c.course_id === ids.courseA);
      const bundle = await harness.cdnFile(`bundles/courses/${ids.courseA}/${ref.bundle_version}.json`);
      expect(bundle.shelters.map((s: any) => s.shelter_id)).not.toContain(ids.shelter);
    });
  });

  describe('ConfigChanged(운영자가 휴대폰용 설정값을 바꿔 적재됨)', () => {
    it('ConfigChanged가 있으면 설정 묶음(설정 판 번호)을 CDN에 올리고 목록 파일을 갱신, 안쪽 사건은 보냄 처리', async () => {
      // 출처: course-코스묶음발행.puml:75
      await harness.seed('outbox', [{ event_type: 'ConfigChanged', payload: {}, sent: false }]);
      await harness.stub('config-store', 'ok', { config_version: 8 });
      await harness.relayOnce();

      const manifest = await harness.cdnFile('bundles/manifest.json');
      expectKeys(manifest, ['schema_version', 'generated_at', 'config', 'courses']);
      const cfg = await harness.cdnFile('bundles/config/8.json');
      expectKeys(cfg, ['schema_version', 'config_version', 'published_at', 'regions', 'walk_policy', 'survey_questions', 'cheer_phrases']);
      const rows = await harness.table('outbox', { event_type: 'ConfigChanged' });
      expect(rows.every((r) => r.sent === true)).toBe(true);
      // 설정 묶음 발행은 서비스 간 사건(E-3)을 만들지 않음
      expect(await harness.outbox('CourseCandidatesPublished')).toHaveLength(0);
    });
  });

  describe('서비스 간 사건 보내기 [기본]', () => {
    it('[기본] 보내지 않은 E-3 · E-4를 사건 주제로 최소 한 번 발행하고 성공 시에만 보냄 표시', async () => {
      // 출처: course-코스묶음발행.puml:94-103
      await harness.seed('outbox', [{ event_type: 'WeatherBandChanged', payload: { region_code: ids.region }, sent: false }]);
      await harness.relayOnce();
      const msgs = await harness.published('trekking-events');
      expect(msgs.some((m) => m.event_type === 'WeatherBandChanged')).toBe(true);
      for (const m of msgs) expectKeys(m, ['event_id', 'event_type', 'schema_version', 'occurred_at']);
    });

    it('[기본] CDN 올리기 · 발행 실패 시 보냄 표시를 하지 않아 다음 주기에 다시 하고, 같은 판 번호 파일은 덮어써도 같음', async () => {
      // 출처: course-코스묶음발행.puml:104-107
      await harness.stub('cdn', 'error');
      await harness.seed('outbox', [{ event_type: 'CourseChanged', payload: { course_id: ids.courseA, region_code: ids.region, reason: 'REGISTERED' }, sent: false }]);
      await harness.relayOnce();
      expect((await harness.table('outbox', { event_type: 'CourseChanged', sent: false })).length).toBeGreaterThan(0);

      await harness.stub('cdn', 'ok');
      await harness.relayOnce();
      const first = JSON.stringify(await harness.cdnFile(`bundles/courses/${ids.courseA}/1.json`));
      await harness.relayOnce();
      expect(JSON.stringify(await harness.cdnFile(`bundles/courses/${ids.courseA}/1.json`))).toBe(first);
    });
  });
});
