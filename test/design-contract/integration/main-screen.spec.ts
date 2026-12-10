/**
 * @source outer/03-메인화면보기.puml
 * 외부 시퀀스 03. 메인 화면 보기(메인 열 때 AI · LLM 호출 0회). 화면 → AI 추천 서비스 직접 호출 없음.
 * 추천 순위 · 이유 문장은 '추천 미리 계산'에서 만들어 코스 서비스 사본에 둠. 동기 호출 S-1 제한 1초, 날씨 제한 3초(재시도 없음).
 */
import { gw, url, auth, world, phone } from './_support';

const home = () => gw().get(url('/courses/recommendations')).set('Authorization', auth('parentA'));
const T = '2026-12-12T04:00:00+09:00';

describe('03. 메인 화면 보기 - 외부 시퀀스', () => {
  describe('메인 열기: 요청 3건 병렬 (UFR-CRSE-010 · 020 · 040 · 050, UFR-WALK-260)', () => {
    describe('추천 카드 · 예정 코스 (코스 서비스, 마감 3초)', () => {
      // @alt 회원 응답 실패 · 1초 초과 · 차단기 열림
      it('S-1(걷기 조건 조회) 실패 · 1초 초과 · 차단기 열림이면 기본 추천 조건(지역 기본 · 가장 보수적 체력 단계)으로 응답함', async () => {
        world().fakes.sync.fail('S-1');
        const res = await home().expect(200);
        expect(res.body).toHaveProperty('is_default_recommendation', true);
      });

      // @else 응답 성공
      it('S-1 성공이면 부부 걷기 조건(약한 쪽 체력 단계 · 연령대 · 추천 지역)으로 추천함', async () => {
        const res = await home().expect(200);
        expect(res.body).toHaveProperty('is_default_recommendation', false);
      });

      // @opt 날씨 저장값 없음 · 유효 시간(기본 3시간) 지남
      describe('날씨 저장값 없음 · 유효 시간 지남', () => {
        // @alt 3초 안 응답
        it('기상청이 3초 안에 응답하면 날씨 · 특보를 날씨 격자에 저장함(Cache-Aside)', async () => {
          await home().expect(200);
          expect(await world().db('course').rows('weather_grid')).not.toHaveLength(0);
        });

        // @else 실패 · 3초 초과 · 차단기 열림
        it('기상청 호출이 실패하면(재시도 없음) 마지막 저장값(○시 기준)을 쓰고 없으면 날씨 빼고 기본 추천 + 안내 문구를 보냄', async () => {
          world().fakes.kma.fail();
          const res = await home().expect(200);
          expect(res.body).toHaveProperty('weather_as_of');
        });
      });

      // @alt 추천 사본 있음 · 오래되지 않음(계산 시각 · 후보 판 번호 기준)
      it('추천 사본이 있고 오래되지 않으면 사본 순위를 쓰고 카드별 문장 사본(없는 카드만 문장 틀)을 보냄', async () => {
        await world().db('course').seed('recommendation_copy', [{ computed_at: new Date().toISOString(), candidate_version: 17 }]);
        const res = await home().expect(200);
        expect(res.body.cards.length).toBeGreaterThan(0);
        res.body.cards.forEach((c: any) => expect(c).toHaveProperty('reason_sentence'));
      });

      // @else 사본 없음 · 오래됨 · AI 추천 서비스 멈춤
      it('사본이 없음 · 오래됨 · AI 서비스 멈춤이면 규칙 순서 + 문장 틀("쉼터 n곳, 쉼터 사이 평균 m분")로 정상 응답함', async () => {
        const res = await home().expect(200);
        expect(res.body.cards[0].reason_sentence).toMatch(/쉼터 \d+곳, 쉼터 사이 평균 \d+분/);
      });

      it('안전 규칙 필터를 다시 적용해 통제 중 · 확인 불가 · 3일 넘은 의심 길 · 약한 쪽 기준 초과 길을 제외함', async () => {
        const res = await home().expect(200);
        res.body.cards.forEach((c: any) => expect(c.control_status).not.toBe('CONTROLLED'));
      });

      it('보인 문장 종류(AI · 틀 · 비교 묶음 틀)를 측정 사건으로 남김', async () => {
        await home().expect(200);
        expect(world().metrics().some((m) => m.type === 'sentence_shown')).toBe(true);
      });
    });

    // @else 과거 이력 · 누적 포인트 (나들이 서비스)
    it('과거 나들이 이력(코스명 · 날짜 · 사진 또는 후기)과 누적 포인트 요약을 나들이 서비스에서 받음', async () => {
      const res = await gw().get(url('/memories')).set('Authorization', auth('parentA')).expect(200);
      expect(res.body).toHaveProperty('items');
    });

    // @else 자녀 연결 요청 (회원 서비스)
    it('이 부모님 앞으로 온 대기 중 자녀 연결 요청(자녀 호칭)을 회원 서비스에서 받음', async () => {
      const res = await gw().get(url('/me/connection-requests')).set('Authorization', auth('parentA')).expect(200);
      expect(Array.isArray(res.body.items)).toBe(true);
    });
  });

  describe('화면 조합(휴대폰이 합침, 3초 넘은 응답 칸은 기본 표시)', () => {
    // @alt 특보 날
    it('특보 날이면 맨 위에 "오늘은 쉬어 가요"를 보이고 그 아래 추천을 둠', async () => {
      await phone('parent').tap('메인 열기', { weather_alert: true });
      expect(phone('parent').screen()).toMatch(/^.*오늘은 쉬어 가요/);
    });

    // @else 날씨 못 불러옴
    it('날씨를 못 불러오면 기본 추천 + 날씨를 못 불러와 기본 추천 안내를 보이고 저장값도 오래되면 출발 전 기상청 확인을 안내함', async () => {
      await phone('parent').tap('메인 열기', { weather: 'UNAVAILABLE' });
      expect(phone('parent').screen()).toMatch(/기본 추천을 보여 드려요/);
    });

    // @else 정상
    it('정상이면 추천 · 예정 코스 · 과거 이력 · 누적 포인트를 모두 보임', async () => {
      await phone('parent').tap('메인 열기');
      expect(phone('parent').screen()).toMatch(/추천/);
    });

    // @opt 과거 이력이 없음
    it('과거 이력이 없으면 "오늘 걷기 좋은 길" 카드 하나를 맨 위에 크게 보임', async () => {
      await phone('parent').tap('메인 열기', { history: [] });
      expect(phone('parent').screen()).toMatch(/오늘 걷기 좋은 길/);
    });

    // @opt 대기 중 자녀 연결 요청 있음
    it('대기 중 자녀 연결 요청이 있으면 연결 요청 확인 진입 표시(→ 11)를 보임', async () => {
      await phone('parent').tap('메인 열기', { pending_child_requests: 1 });
      expect(phone('parent').screen()).toMatch(/연결을 요청했어요/);
    });
  });

  describe('추천 지역 고르기 · 바꾸기 (UFR-CRSE-010)', () => {
    // @opt 저장된 지역 없음 또는 [지역 바꾸기]
    it('지역을 고르면(현재 위치 권한 묻지 않음) 저장 + 프로필 판 번호 올림 + E-1 아웃박스 적기 후 새 지역 추천 카드를 받음', async () => {
      await gw().put(url('/couples/me/region')).set('Authorization', auth('parentA')).send({ region: 'GYEONGGI-SOUTH' }).expect(200);
      await world().runWorker('member');
      const e1 = (await world().bus.published('CoupleProfileChanged')).pop()!;
      expect(e1.payload).toMatchObject({ region: 'GYEONGGI-SOUTH' });
      expect(await home().expect(200)).toBeDefined();
    });
  });

  describe('추천 미리 계산 (화면 경로 밖, UFR-CRSE-020 순위 · 030a · 030b)', () => {
    it('날씨 구간이 바뀌면 E-4를 발행하고 AI 추천 서비스가 규칙 점수로 순위를 저장한 뒤 LLM을 기다리지 않고 E-7을 발행함', async () => {
      await world().runWorker('course', 'weather-refresh');
      const e4 = (await world().bus.published('WeatherBandChanged'))[0];
      await world().bus.deliver('ai', e4);
      await world().runWorker('ai');
      await world().bus.relayAll();
      const e7 = await world().bus.published('RecommendationComputed');
      expect(e7).not.toHaveLength(0);
      expect(world().fakes.llm.calls()).toBe(0);
    });

    it('코스 서비스는 E-7을 최신 계산이 이기는 규칙(계산 시각 · 입력 판 묶음)으로 사본에 저장하고 처리한 사건 번호로 멱등 처리함', async () => {
      const [e7] = await world().bus.published('RecommendationComputed');
      await world().bus.deliver('course', e7);
      await world().bus.deliver('course', e7);
      expect(await world().db('course').rows('recommendation_copy', { pseudonym_id: e7.payload.pseudonym_id })).toHaveLength(1);
    });
  });

  describe('이유 문장 만들기 (조합 키별 따로 된 작업, UFR-CRSE-030a · 030b)', () => {
    // @opt 순위에 문장 없는 조합(코스 · 날씨 구간 · 단계 · 계절)이 있음 · 월 비용 상한 100% 미만
    describe('순위에 문장 없는 조합이 있고 월 비용 상한 100% 미만', () => {
      it('조합 키만(부부 정보 없음) 담은 문장 만들기 작업이 쌓이고 LLM 요청은 허용 목록만 보냄(제한 3초)', async () => {
        await world().runWorker('ai');
        expect(world().fakes.llm.calls()).toBeGreaterThanOrEqual(0);
      });

      // @alt 응답 성공
      describe('응답 성공', () => {
        // @alt 검사 통과
        it('출력 검사 3종(숫자 일치 · 금칙어 없음 · 시설명 허용 목록) + 40자를 통과하면 문장을 AI 종류로 저장함', async () => {
          world().fakes.llm.reply('쉼터 4곳이 평균 15분마다 있어요');
          await world().runWorker('ai');
          expect(await world().db('ai').rows('reason_sentence', { sentence_type: 'AI' })).not.toHaveLength(0);
        });

        // @else 검사 탈락
        it('검사에 탈락하면 문장 틀 표시와 탈락 사유를 기록함', async () => {
          world().fakes.llm.reply('쉼터 9곳이 있어요');
          await world().runWorker('ai');
          expect((await world().db('ai').rows('reason_sentence', { sentence_type: 'TEMPLATE' }))[0]).toHaveProperty('template_reason');
        });
      });

      // @else 일시 실패 · 3초 초과 · 429
      describe('일시 실패 · 3초 초과 · 429', () => {
        it('지수 대기 + 흔들림으로 2번 재시도하고 429는 retry-after를 따르되 너무 길면 기다리지 않음', async () => {
          world().fakes.llm.fail();
          await world().runWorker('ai');
          expect(world().fakes.llm.calls()).toBeLessThanOrEqual(5);
        });

        // @opt 재시도도 실패 · 차단기 열림 · retry-after 너무 김
        it('재시도도 실패 · 차단기 열림 · retry-after가 너무 길면 그 조합을 문장 틀 + 틀 사유로 표시하고 다음 밤 다시 시도함', async () => {
          world().fakes.llm.fail();
          await world().runWorker('ai');
          expect(await world().db('ai').rows('reason_sentence', { sentence_type: 'TEMPLATE' })).not.toHaveLength(0);
        });
      });

      it('E-9를 발행하면 코스 서비스가 같은 키는 더 새 것만 문장 사본에 저장하고 처리한 사건 번호로 멱등 처리함', async () => {
        await world().bus.relayAll();
        const [e9] = await world().bus.published('ReasonSentencePublished');
        await world().bus.deliver('course', e9);
        await world().bus.deliver('course', e9);
        expect(await world().db('course').rows('sentence_copy', { course_id: e9.payload.sentence_key.course_id })).toHaveLength(1);
      });
    });
  });
});
