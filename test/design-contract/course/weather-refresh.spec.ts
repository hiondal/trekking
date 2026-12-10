import { ids, harness } from './_helpers';

/**
 * 시퀀스: docs/design/sequence/inner/course-날씨정기갱신.puml (E-4 WeatherBandChanged 발행)
 * 화면 경로가 기상청을 기다리지 않도록 작업자가 미리 격자 저장값을 채움(Cache-Aside의 미리 채우기).
 * 날씨 구간이 바뀐 지역만 E-4로 알림. 기상청 원본은 내보내지 않고 구간 값만 보냄.
 * HTTP 경로가 없는 정기 작업이라 '작업 실행 → 저장 · 발행 결과' 형태로 표현함.
 */
const JOB = 'weather-grid-refresh';

describe('course - 날씨 격자 정기 갱신과 날씨 구간 바뀜 발행 (UFR-CRSE-040 · 030b, NFR-COMM-030b, E-4)', () => {
  it('등록 코스가 있는 격자마다 단기예보 · 특보를 요청하고 격자 수만큼 결과를 기록(완료 시 성공 · 실패 수 반환)', async () => {
    // 출처: course-날씨정기갱신.puml:32 (loop 격자마다)
    await harness.seed('course_grid', [{ grid: 'g1' }, { grid: 'g2' }, { grid: 'g3' }]);
    await harness.stub('kma', 'ok', { band: 'NORMAL', warnings: [] });
    const result = await harness.runJob(JOB, 'run-2001');
    expect(await harness.calls('kma')).toBe(3);
    expect(result.success_count + result.failure_count).toBe(3);
  });

  describe('기상청 조회', () => {
    it('조회 성공 시 우리 날씨 모델로 바꿔 날씨 구간을 판정하고 격자 저장값(구간 · 특보 · 기준 시각)을 갱신', async () => {
      // 출처: course-날씨정기갱신.puml:36
      await harness.seed('course_grid', [{ grid: 'g1' }]);
      await harness.stub('kma', 'ok', { band: 'HOT', warnings: ['HEAT_WAVE'] });
      await harness.runJob(JOB, 'run-2002');
      const row = (await harness.table('weather_grid', { grid: 'g1' }))[0];
      expect(row.band).toBe('HOT');
      expect(row.warnings).toContain('HEAT_WAVE');
      expect(row).toHaveProperty('base_time');
      expect(JSON.stringify(row)).not.toContain('raw'); // 기상청 원문은 저장 · 발행하지 않음
    });

    it('실패 · 재시도 소진 · 차단기 열림 시 그 격자는 마지막 저장값 유지, 실패 기록(특보 없음으로 바꾸지 않음)', async () => {
      // 출처: course-날씨정기갱신.puml:57
      await harness.seed('weather_grid', [{ grid: 'g1', band: 'NORMAL', warnings: ['HEAVY_RAIN'], base_time: '2026-12-11T05:00:00Z' }]);
      await harness.stub('kma', 'timeout');
      const result = await harness.runJob(JOB, 'run-2003');
      expect(result.failure_count).toBeGreaterThan(0);
      const row = (await harness.table('weather_grid', { grid: 'g1' }))[0];
      expect(row.warnings).toContain('HEAVY_RAIN'); // 마지막 저장값 유지
      expect(row.base_time).toBe('2026-12-11T05:00:00Z');
      expect(await harness.outbox('WeatherBandChanged')).toHaveLength(0);
    });
  });

  describe('지역 날씨 구간 바뀜', () => {
    it('지역 날씨 구간이 이전과 다르면 E-4 WeatherBandChanged(지역 · 구간 · 계절 · 기준 시각)를 같은 트랜잭션으로 적재', async () => {
      // 출처: course-날씨정기갱신.puml:52
      await harness.seed('weather_grid', [{ grid: 'g1', region_code: ids.region, band: 'NORMAL', base_time: '2026-12-11T02:00:00Z' }]);
      await harness.stub('kma', 'ok', { band: 'STORM', warnings: ['HEAVY_RAIN'] });
      await harness.runJob(JOB, 'run-2004');

      const events = await harness.outbox('WeatherBandChanged');
      expect(events).toHaveLength(1);
      expect(events[0].payload).toMatchObject({ region_code: ids.region, weather_band: 'STORM' });
      expect(events[0].payload).toHaveProperty('season');
      expect(events[0].payload).toHaveProperty('base_time');
      expect(JSON.stringify(events[0].payload)).not.toMatch(/temperature|rain_mm|wind_speed/); // 구간 값만 보냄

      // 같은 구간으로 다시 갱신하면 사건을 더 만들지 않음
      await harness.runJob(JOB, 'run-2005');
      expect(await harness.outbox('WeatherBandChanged')).toHaveLength(1);
    });
  });
});
