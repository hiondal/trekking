/**
 * 출처: docs/design/sequence/inner/outing-함께걷기시작.puml
 * 분기: alt 4 + else 5 = B-1 ~ B-9
 *   B-1 이미 대기 · 진행 중 / B-2 진행 중 없음 / B-3 S-2 응답 성공 / B-4 S-2 시간 초과 · 차단기 /
 *   B-5 통제 중 · 확인 기한 밖 / B-6 특보 있음 · 확인함 아님 / B-7 출발 가능 · 확인 불가 /
 *   B-8 S-3 실패 / B-9 S-3 성공.  그 밖 [M] · [S]
 * API: POST /outings, GET /outings/invitations, POST /outings/{id}/readiness, GET /outings/{id}(개발 계획 G-3)
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, ext, uuid } from './_helpers';

const startBody = (over: Record<string, unknown> = {}) => ({
  course_id: fx.courseId,
  bundle_version: fx.bundleVersion,
  start_request_id: uuid(),
  pacesetter_person_id: fx.personWeak,
  ...over,
});

const s2Ok = { restricted: false, verification_overdue: false, bundle_version: fx.bundleVersion, weather_warning: false };

describe('outing - 함께 걷기 시작 (UFR-WALK-010)', () => {
  /**
   * 설계 의도: S-2(코스) · S-3(회원)는 시작 때 1회만 부르고 결과를 나들이에 고정 → 걷는 중 서버 간 의존 0.
   * 특보는 막지 않고 한 번 더 물음. 두 개 생김 0건: (부부 번호, 진행 상태) 고유 키로 저장 단계에서도 막음.
   */
  describe('1. 시작 요청(한 분)', () => {
    it('[B-1] 이미 참여 대기 · 진행 중인 나들이가 있으면 200 JOINED_EXISTING과 기존 나들이 번호 반환, 새 나들이 생성 0건', async () => {
      const before = await db.count('outing', { couple_id: 'couple-1', status: ['WAITING_PARTNER', 'WAITING_READY', 'IN_PROGRESS'] });
      const res = await api().post('/outings').set(bearer(fx.tokenStrong)).send(startBody()).expect(200);
      // 규칙 6: OutingStartResponse(result, outing_id, status, course_id, weather_warning, departure_check, message)
      expectProps(res.body, ['result', 'outing_id', 'course_id', 'weather_warning', 'departure_check', 'message']);
      expect(res.body.result).toBe('JOINED_EXISTING');
      expect(await db.count('outing', { couple_id: 'couple-1', status: ['WAITING_PARTNER', 'WAITING_READY', 'IN_PROGRESS'] })).toBe(before);
    });

    describe('진행 중 나들이 없음', () => {
      it('[B-2] 진행 중 나들이가 없으면 S-2(코스 출발 가능 여부)를 먼저 조회', async () => {
        await ext.course.respond(s2Ok);
        await ext.member.respond({ devices: 2 });
        await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody()).expect(201);
        // 구현 때 코스 대역의 호출 기록으로 확인(제한 1초, 차단기)
        expect(await db.count('__ext_call_log', { target: 'course', op: 'departure-check' })).toBeGreaterThanOrEqual(1);
      });

      describe('S-2 출발 가능 여부 조회', () => {
        it('[B-3] S-2 응답이 성공하면 통제 상태 · 확인 기한 · 묶음 판 번호 · 기상 특보 여부를 판정에 사용(departure_check=CONFIRMED)', async () => {
          await ext.course.respond(s2Ok);
          await ext.member.respond({ devices: 2 });
          const res = await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody()).expect(201);
          expect(res.body.departure_check).toBe('CONFIRMED');
        });

        it('[B-4] S-2 제한 시간 초과 · 차단기 열림이면 시작을 막지 않고 departure_check=UNVERIFIED로 휴대폰 판정에 넘김', async () => {
          // 대체 동작: 휴대폰 묶음의 통제 상태 · 마지막 확인 시각으로 판정, 특보는 '날씨 확인 불가' 고정 문구
          await ext.course.timeout();
          await ext.member.respond({ devices: 2 });
          const res = await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody()).expect(201);
          expect(res.body.departure_check).toBe('UNVERIFIED');
        });
      });

      describe('출발 판정', () => {
        it('[B-5] 통제 중이거나 확인 기한이 지났으면 409 COURSE_NOT_STARTABLE 반환하고 나들이를 만들지 않음(NFR-E05)', async () => {
          await ext.course.respond({ ...s2Ok, restricted: true });
          const before = await db.count('outing', {});
          const res = await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody()).expect(409);
          expectErrorResponse(res.body, 'COURSE_NOT_STARTABLE');
          expect(await db.count('outing', {})).toBe(before);
        });

        it('[B-6] 기상 특보가 있고 특보 확인함이 아니면 200 WEATHER_WARNING_CONFIRM_REQUIRED 반환, 나들이 만들지 않음(막지 않고 한 번 더 물음)', async () => {
          await ext.course.respond({ ...s2Ok, weather_warning: true });
          const before = await db.count('outing', {});
          const res = await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody()).expect(200);
          expect(res.body.result).toBe('WEATHER_WARNING_CONFIRM_REQUIRED');
          expect(res.body.weather_warning).toBe(true);
          expect(await db.count('outing', {})).toBe(before);
        });

        it('[B-7] 특보를 확인했거나 특보가 없으면(또는 확인 불가) 다음 단계로 진행해 S-3(회원)을 조회', async () => {
          await ext.course.respond({ ...s2Ok, weather_warning: true });
          await ext.member.respond({ devices: 2 });
          // [그래도 시작] → 같은 요청 번호에 특보 확인함=예
          const requestId = uuid();
          await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody({ start_request_id: requestId })).expect(200);
          const res = await api()
            .post('/outings')
            .set(bearer(fx.tokenWeak))
            .send(startBody({ start_request_id: requestId, weather_warning_acknowledged: true }))
            .expect(201);
          expect(res.body.result).toBe('CREATED');
        });

        describe('S-3 회원 조회', () => {
          it('[B-8] S-3 응답 실패 · 차단기 열림이면 503 TEMPORARILY_UNAVAILABLE 반환하고 나들이 만들지 않음', async () => {
            await ext.course.respond(s2Ok);
            await ext.member.fail();
            const before = await db.count('outing', {});
            const res = await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody()).expect(503);
            expectErrorResponse(res.body, 'TEMPORARILY_UNAVAILABLE');
            expect(await db.count('outing', {})).toBe(before);
          });

          it('[B-9] S-3 응답 성공이면 201 CREATED(WAITING_PARTNER) 반환하고 나들이 · 참여자 · 고정값 + 배우자 참여 요청 푸시 사건을 한 트랜잭션으로 저장', async () => {
            await ext.course.respond(s2Ok);
            await ext.member.respond({ devices: 2 });
            const res = await api().post('/outings').set(bearer(fx.tokenWeak)).send(startBody()).expect(201);
            expect(res.body.result).toBe('CREATED');
            expect(res.body.status).toBe('WAITING_PARTNER');
            expect(typeof res.body.outing_id).toBe('string');
            expect(await db.count('outing_participant', { outing_id: res.body.outing_id })).toBe(2);
            const outing = await db.one('outing', { outing_id: res.body.outing_id });
            expect(outing?.config_version).toBeDefined(); // 설정 판 고정
            expect(outing?.pacesetter_person_id).toBe(fx.personWeak); // 판정 기준 참여자 고정
            expect(await db.count('outbox', { channel: 'DELIVERY_JOB', event_type: 'PartnerJoinRequested' })).toBeGreaterThanOrEqual(1);
          });
        });
      });
    });

    it('[S] 필수값(course_id · bundle_version · start_request_id · pacesetter_person_id) 누락이면 400 ErrorResponse 반환', async () => {
      const { start_request_id, ...rest } = startBody();
      void start_request_id;
      const res = await api().post('/outings').set(bearer(fx.tokenWeak)).send(rest).expect(400);
      expectErrorResponse(res.body, 'INVALID_REQUEST');
      expect(Array.isArray(res.body.details ?? [])).toBe(true);
    });
  });

  describe('2. 대기 중 요청 보기(배우자가 알림을 놓친 경우)', () => {
    it('[S] GET /outings/invitations 200 PendingInvitationListResponse(invitations[outing_id, course_id, requested_at, weather_warning]) 반환', async () => {
      const res = await api().get('/outings/invitations').set(bearer(fx.tokenStrong)).expect(200);
      expectProps(res.body, ['invitations']);
      expect(Array.isArray(res.body.invitations)).toBe(true);
      for (const inv of res.body.invitations) {
        expectProps(inv, ['outing_id', 'course_id', 'requested_at', 'weather_warning']);
        expect(typeof inv.weather_warning).toBe('boolean');
      }
    });

    it('[S] 대기 요청이 없으면 200 빈 목록 반환', async () => {
      const res = await api().get('/outings/invitations').set(bearer(fx.tokenOutsider)).expect(200);
      expect(res.body.invitations).toEqual([]);
    });
  });

  describe('3. 배우자 참여 · 위치 동의 준비', () => {
    /**
     * 설계 의도: '배우자에게 내 위치 보임' 기본 꺼짐(NFR-C02, 본인이 켠 값만 받음).
     * 두 분 모두 동의 · 권한 준비 → IN_PROGRESS + 같은 시작 시각, 한 분이라도 미준비 → WAITING_READY.
     */
    it('[M] 두 분 모두 준비되면 200 IN_PROGRESS와 같은 시작 시각 · 설정 판 · 위치 보낼 주기 반환, 확인자료 추가 + 함께 시작됨 푸시 사건 기록', async () => {
      const res = await api()
        .post(`/outings/${fx.outingWaiting}/readiness`)
        .set(bearer(fx.tokenStrong))
        .send({ location_consent_version: 'v1', permissions_granted: true, location_visible_to_partner: false })
        .expect(200);
      // 규칙 6: OutingReadyResponse(outing_id, status, started_at, config_version, location_interval_seconds, message)
      expectProps(res.body, ['outing_id', 'status', 'message']);
      expect(res.body.status).toBe('IN_PROGRESS');
      expect(typeof res.body.started_at).toBe('string');
      expect(typeof res.body.config_version).toBe('number');
      expect(typeof res.body.location_interval_seconds).toBe('number');
      expect(await db.count('location_audit', { event_kind: 'CONSENT_START', outing_id: fx.outingWaiting })).toBeGreaterThanOrEqual(1);
    });

    it('[M] 한 분이라도 미준비(권한 거부)이면 상태 WAITING_READY 유지, 시작 시각 없음', async () => {
      const res = await api()
        .post(`/outings/${fx.outingWaiting}/readiness`)
        .set(bearer(fx.tokenStrong))
        .send({ location_consent_version: 'v1', permissions_granted: false })
        .expect(200);
      expect(res.body.status).toBe('WAITING_READY');
      expect(res.body.started_at ?? null).toBeNull();
    });

    it('[M] location_visible_to_partner를 보내지 않으면 기본 꺼짐(false)으로 저장', async () => {
      await api()
        .post(`/outings/${fx.outingWaiting}/readiness`)
        .set(bearer(fx.tokenWeak))
        .send({ location_consent_version: 'v1', permissions_granted: true })
        .expect(200);
      expect((await db.one('outing_participant', { outing_id: fx.outingWaiting, person_id: fx.personWeak }))?.location_visible_to_partner).toBe(false);
    });

    it('[S] 필수값 누락 400 · 이 나들이 참여자가 아니면 403 · 없는 나들이 404 ErrorResponse 반환', async () => {
      const bad = await api().post(`/outings/${fx.outingWaiting}/readiness`).set(bearer(fx.tokenStrong)).send({}).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
      const forbidden = await api().post(`/outings/${fx.outingWaiting}/readiness`).set(bearer(fx.tokenOutsider))
        .send({ location_consent_version: 'v1', permissions_granted: true }).expect(403);
      expectErrorResponse(forbidden.body, 'FORBIDDEN');
      const nf = await api().post(`/outings/${fx.missingId}/readiness`).set(bearer(fx.tokenStrong))
        .send({ location_consent_version: 'v1', permissions_granted: true }).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });

  describe('보완: 나들이 상태 조회(G-3, 개발 계획서 보완 엔드포인트)', () => {
    it('[S] GET /outings/{id} 200 OutingStatusResponse(outing_id, course_id, status, bundle_version, weather_warning, participants[], updated_at) 반환', async () => {
      const res = await api().get(`/outings/${fx.outingInProgress}`).set(bearer(fx.tokenWeak)).expect(200);
      expectProps(res.body, ['outing_id', 'course_id', 'status', 'bundle_version', 'weather_warning', 'participants', 'updated_at']);
      expect(['WAITING_PARTNER', 'WAITING_READY', 'IN_PROGRESS', 'ENDED', 'STOPPED']).toContain(res.body.status);
      expect(Array.isArray(res.body.participants)).toBe(true);
      for (const p of res.body.participants) {
        expectProps(p, ['relation', 'status', 'location_visible_to_partner']);
      }
    });

    it('[S] 없는 나들이 404 · 다른 부부의 나들이도 404 ErrorResponse 반환', async () => {
      const nf = await api().get(`/outings/${fx.missingId}`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
      const other = await api().get(`/outings/${fx.outingOtherCouple}`).set(bearer(fx.tokenWeak)).expect(404);
      expectErrorResponse(other.body, 'OUTING_NOT_FOUND');
    });
  });
});
