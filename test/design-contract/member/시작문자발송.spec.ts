/**
 * member - 시작 문자 발송 (UFR-MEMB-030)
 * 시퀀스: docs/design/sequence/inner/member-시작문자발송.puml
 * API: GET /signup/start-messages, POST /signup/start-messages/resend (자녀 링크 열쇠)
 * 1번(문자 보내기)은 HTTP 아님 - 회원 서비스 작업자가 아웃박스를 짧은 주기로 읽어 보냄(확인번호 · 안내 · 결과 문자 모두 이 흐름).
 *
 * 설계 의도: 문자 광고 문구 0건, 미리 등록한 발신번호, 앱 이름 표시. 어댑터 안에서 재시도 · 차단기 처리,
 * 차단기 열림이면 바깥 호출 없이 바로 실패 반환. 외부 문자 발송 제한 시간 3초. 시작번호 문자는 보낸 뒤 시작번호 원문을 지움.
 */
import { api, bearer, expectErrorShape, harness } from './_support';

describe('member - 시작 문자 발송', () => {
  describe('1. 아웃박스 문자 작업 보내기(비동기)', () => {
    it('미발송 문자 작업이 여러 건이면 작업마다 문자를 만들어 보냄', async () => {
      // 출처: member-시작문자발송.puml:33 (loop) - 작업마다
      await harness.seed('outbox.pendingSms', { count: 3 });
      harness.smsProvider.mode('ok');
      const result = await harness.runRelayOnce('sms');
      expect(result.processed).toBe(3);
      expect(harness.smsProvider.sent()).toHaveLength(3);
    });

    it('문구에 자녀 호칭 · 앱 설치 안내 · 일회용 시작번호가 있고 광고 문구는 없음', async () => {
      // 출처: member-시작문자발송.puml:35 (main) - note: 첫머리 "자녀분(호칭)이 번호를 등록해 주셨어요", 광고 문구 0건
      await harness.seed('outbox.pendingSms', { count: 1, kind: 'START_MESSAGE' });
      harness.smsProvider.mode('ok');
      await harness.runRelayOnce('sms');
      const [sent] = harness.smsProvider.sent();
      expect(sent.text).toMatch(/번호를 등록해 주셨어요/);
      expect(sent.text).toMatch(/[0-9]{6,8}/); // 개인별 일회용 시작번호
      expect(sent.text).not.toMatch(/광고|\(광고\)/);
    });

    it("발송에 성공하면 기록 '발송 완료' 저장 · 작업 완료 표시 · 시작번호 원문 지움", async () => {
      // 출처: member-시작문자발송.puml:50 (alt) - 성공
      await harness.seed('outbox.pendingSms', { count: 1, kind: 'START_MESSAGE' });
      harness.smsProvider.mode('ok');
      await harness.runRelayOnce('sms');
      const logs = await harness.smsLog({ status: 'SENT' });
      expect(logs).toHaveLength(1);
      const [job] = await harness.outbox({ channel: 'DELIVERY_JOB', status: 'SENT' });
      expect(job.payload).toBeNull(); // 실린 시작번호 원문 지움
    });

    it("재시도를 다 써도 실패하거나 차단기가 열려 있으면 '받지 못함' 기록 · 작업 실패 표시, 발송 완료로 처리하지 않음", async () => {
      // 출처: member-시작문자발송.puml:59 (else) - 재시도를 다 써도 실패 또는 차단기 열림
      await harness.seed('outbox.pendingSms', { count: 1, kind: 'START_MESSAGE' });
      harness.smsProvider.mode('breaker-open'); // 바깥 호출 없이 바로 실패
      await harness.runRelayOnce('sms');
      expect(harness.smsProvider.sent()).toHaveLength(0);
      expect(await harness.smsLog({ status: 'NOT_RECEIVED' })).toHaveLength(1);
      expect(await harness.smsLog({ status: 'SENT' })).toHaveLength(0);
      const [job] = await harness.outbox({ channel: 'DELIVERY_JOB', status: 'FAILED' });
      expect(job).toBeDefined();
    });
  });

  describe('2. 자녀 화면 발송 상태 보기', () => {
    it("발송 상태 조회 시 200과 번호별 '발송 완료' · '받지 못한 번호' 반환", async () => {
      // 출처: member-시작문자발송.puml:75 (main) - 발송 상태 조회
      const { childLinkKey } = await harness.seed('parent.proxyRegistered', { count: 2, smsStatuses: ['SENT', 'NOT_RECEIVED'] });
      const res = await api().get('/signup/start-messages').set('Authorization', bearer(childLinkKey)).expect(200);

      // 응답 스키마(StartMessageStatusResponse > StartMessageStatusItem)
      expect(res.body.items).toHaveLength(2);
      for (const item of res.body.items) {
        expect(['PENDING', 'SENT', 'NOT_RECEIVED']).toContain(item.status);
        expect(item.phone_number_masked).toMatch(/\*/);
        expect(typeof item.appellation).toBe('string');
      }
      expect(res.body.items.map((i: { status: string }) => i.status).sort()).toEqual(['NOT_RECEIVED', 'SENT']);
    });
  });

  describe('3. 다시 보내기', () => {
    it('같은 번호 하루 재발송 한도(3회)를 넘으면 429 DAILY_LIMIT_EXCEEDED 반환', async () => {
      // 출처: member-시작문자발송.puml:111 (alt) - 한도 넘음
      const { childLinkKey, phone } = await harness.seed('parent.proxyRegistered', { resendsToday: 3 });
      const res = await api()
        .post('/signup/start-messages/resend')
        .set('Authorization', bearer(childLinkKey))
        .send({ phone_number: phone })
        .expect(429);
      expectErrorShape(res, 'DAILY_LIMIT_EXCEEDED');
    });

    it('한도 안이면 202 반환, 앞 시작번호 폐기 · 새 시작번호 저장 · 새 시작 문자 작업 적재', async () => {
      // 출처: member-시작문자발송.puml:115 (else) - 한도 안
      const { childLinkKey, phone } = await harness.seed('parent.proxyRegistered', { resendsToday: 0 });
      const res = await api()
        .post('/signup/start-messages/resend')
        .set('Authorization', bearer(childLinkKey))
        .send({ phone_number: phone })
        .expect(202);

      // 응답 스키마(ResendAcceptedResponse)
      expect(res.body.accepted).toBe(true);
      expect(typeof res.body.remaining_today).toBe('number');
      expect(await harness.outbox({ channel: 'DELIVERY_JOB', event_type: 'StartMessageSms', status: 'PENDING' })).toHaveLength(1);
      // 앞 시작번호는 폐기되어 새 번호만 유효
      const codes = await harness.find('verification_code', { kind: 'START_CODE', used: false });
      expect(codes).toHaveLength(1);
    });
  });
});
