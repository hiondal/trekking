/**
 * member - 공개 범위 설정 (UFR-MEMB-120)
 * 시퀀스: docs/design/sequence/inner/member-공개범위설정.puml
 * API: GET · PATCH /me/visibility-settings (부모님 토큰, 부모님 각자 본인 설정만)
 *
 * 설계 의도: 켤 수 있는 항목은 응원 받기(CHEER_RECEIVE) · 나들이 마침 여부(OUTING_FINISHED) ·
 * 끝난 뒤 쉼 횟수(REST_COUNT) 3개뿐. 실시간 위치 · 경로, 지금 쉬는 중, 화장실, 체력 수준은 요청 모델에 항목 자체가 없음(NFR-C06).
 * 엄마 켬 · 아빠 끔이면 엄마 것만 보임.
 */
import { api, bearer, expectErrorShape, harness } from './_support';

describe('member - 공개 범위 설정', () => {
  describe("1. '자녀에게 보이는 것' 보기", () => {
    it('수락한 자녀별 3개 항목 켜짐 · 꺼짐과 늘 안 보이는 항목 안내를 200으로 반환', async () => {
      // 출처: member-공개범위설정.puml:18 (main) - 공개 설정 조회
      const { parentToken } = await harness.seed('child.accepted');
      const res = await api().get('/me/visibility-settings').set('Authorization', bearer(parentToken)).expect(200);

      // 응답 스키마(VisibilitySettingsResponse)
      expect(Array.isArray(res.body.children)).toBe(true);
      expect(Array.isArray(res.body.always_hidden_notice)).toBe(true);
      expect(res.body.always_hidden_notice.length).toBeGreaterThan(0);
      const child = res.body.children[0];
      expect(typeof child.child_id).toBe('string');
      expect(typeof child.child_name).toBe('string');
      expect(typeof child.child_appellation).toBe('string');
      expect(child.items).toHaveLength(3);
      for (const item of child.items) {
        expect(['CHEER_RECEIVE', 'OUTING_FINISHED', 'REST_COUNT']).toContain(item.item);
        expect(typeof item.enabled).toBe('boolean');
      }
    });
  });

  describe('2. 항목 켜고 끄기', () => {
    it('켤 수 없는 항목(실시간 위치 등)을 보내면 400 INVALID_INPUT 반환', async () => {
      // 출처: member-공개범위설정.puml:42 (main) - 입력 검증: 켤 수 있는 항목만 받음(NFR-C06)
      const { parentToken, childId } = await harness.seed('child.accepted');
      const res = await api()
        .patch('/me/visibility-settings')
        .set('Authorization', bearer(parentToken))
        .send({ child_id: childId, item: 'LIVE_LOCATION', enabled: true })
        .expect(400);
      expectErrorShape(res, 'INVALID_INPUT');
    });

    it('수락된 연결이 아니면 409 반환하고 설정을 저장하지 않음', async () => {
      // 출처: member-공개범위설정.puml:56 (alt) - 수락된 연결 아님
      const { parentToken, childId } = await harness.seed('child.pendingRequest');
      const res = await api()
        .patch('/me/visibility-settings')
        .set('Authorization', bearer(parentToken))
        .send({ child_id: childId, item: 'OUTING_FINISHED', enabled: true })
        .expect(409);
      expectErrorShape(res);
      expect(await harness.find('visibility_setting', { child_id: childId })).toHaveLength(0);
    });

    it('수락된 연결이면 200과 바뀐 설정 반환, 공개 설정 저장 + 정보 공개 동의 기록 추가', async () => {
      // 출처: member-공개범위설정.puml:60 (else) - 수락된 연결
      const { parentToken, personId, childId } = await harness.seed('child.accepted');
      const res = await api()
        .patch('/me/visibility-settings')
        .set('Authorization', bearer(parentToken))
        .send({ child_id: childId, item: 'OUTING_FINISHED', enabled: true })
        .expect(200);

      // 응답 스키마(ChildVisibilitySetting)
      expect(res.body.child_id).toBe(childId);
      expect(Array.isArray(res.body.items)).toBe(true);
      const changed = res.body.items.find((i: { item: string }) => i.item === 'OUTING_FINISHED');
      expect(changed.enabled).toBe(true);

      // 부모님별 · 자녀별로 저장, 정보 공개 동의 기록은 연결 수락과 따로 남음
      const settings = await harness.find('visibility_setting', { person_id: personId, child_id: childId });
      expect(settings.length).toBeGreaterThanOrEqual(1);
      const consents = await harness.find('consent_record', { person_id: personId });
      expect(consents.some((c) => String(c.consent_type).includes('VISIBILITY') || c.item === 'OUTING_FINISHED')).toBe(true);
    });

    it('한 부모님만 켜면 그 부모님 설정만 바뀌고 배우자 설정은 그대로', async () => {
      // 출처: member-공개범위설정.puml:73 (main) - note: 엄마 켬 · 아빠 끔이면 엄마 것만 보임
      const { parentToken, spouseToken, childId } = await harness.seed('child.accepted', { bothParentsAccepted: true });
      await api()
        .patch('/me/visibility-settings')
        .set('Authorization', bearer(parentToken))
        .send({ child_id: childId, item: 'REST_COUNT', enabled: true })
        .expect(200);

      const spouse = await api().get('/me/visibility-settings').set('Authorization', bearer(spouseToken)).expect(200);
      const spouseItem = spouse.body.children[0].items.find((i: { item: string }) => i.item === 'REST_COUNT');
      expect(spouseItem.enabled).toBe(false);
    });
  });
});
