/**
 * 출처: docs/design/sequence/inner/outing-사진남기기.puml
 * 분기: alt 2 + else 2 = B-1 ~ B-4 (B-1 올리기 불가 / B-2 올리기 가능 / B-3 파일 없음 / B-4 파일 있음)
 * API: POST /outings/{outing_id}/photos/upload-keys (200 · 409), POST /outings/{outing_id}/photos (201 · 409)
 * 설계 의도: 사진 파일은 서버를 거치지 않고 미리 서명된 주소로 저장소에 직접 올림(Valet Key). 1MB 초과 거절.
 */
import { api, bearer, fx, expectProps, expectErrorResponse, db, ext, uuid } from './_helpers';

const MAX_BYTES = 1_000_000;

describe('outing - 사진 남기기 (UFR-WALK-210)', () => {
  describe('1. 올리기 열쇠 받기', () => {
    it('[B-1] 최대 장수를 넘거나 1MB를 넘으면 409 PHOTO_LIMIT_EXCEEDED 반환하고 열쇠를 발급하지 않음', async () => {
      // 최대 장수 +1 → "사진은 N장까지 남길 수 있어요"
      await db.seed('__photo_count__', { outing_id: fx.outingEnded, count: 'MAX' });
      const over = await api().post(`/outings/${fx.outingEnded}/photos/upload-keys`).set(bearer(fx.tokenWeak))
        .send({ photo_id: uuid(), file_size_bytes: 500_000 }).expect(409);
      expectErrorResponse(over.body, 'PHOTO_LIMIT_EXCEEDED');
      // 1MB 넘는 파일(휴대폰 줄이기 누락 방지)
      const big = await api().post(`/outings/${fx.outingEnded}/photos/upload-keys`).set(bearer(fx.tokenStrong))
        .send({ photo_id: uuid(), file_size_bytes: MAX_BYTES + 1 }).expect(409);
      expectErrorResponse(big.body);
    });

    it('[B-2] 가능하면 200으로 photo_key · upload_url · expires_at(수 분 기한) 반환(최대 장수 −1 · 딱 → 가능)', async () => {
      await db.seed('__photo_count__', { outing_id: fx.outingEnded, count: 'MAX_MINUS_1' });
      const photoId = uuid();
      const res = await api().post(`/outings/${fx.outingEnded}/photos/upload-keys`).set(bearer(fx.tokenWeak))
        .send({ photo_id: photoId, file_size_bytes: 400_000, content_type: 'image/jpeg' }).expect(200);
      // 규칙 6: PhotoUploadKeyResponse(photo_key, upload_url, expires_at)
      expectProps(res.body, ['photo_key', 'upload_url', 'expires_at']);
      expect(res.body.photo_key).toContain(fx.outingEnded); // 저장 위치 키 = 나들이 번호/사진 번호
      expect(new Date(res.body.expires_at).getTime()).toBeGreaterThan(Date.now());
    });

    it('[S] 필수값 누락 400 · 없는 나들이(또는 다른 부부) 404 ErrorResponse 반환', async () => {
      const bad = await api().post(`/outings/${fx.outingEnded}/photos/upload-keys`).set(bearer(fx.tokenWeak)).send({}).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
      const nf = await api().post(`/outings/${fx.outingOtherCouple}/photos/upload-keys`).set(bearer(fx.tokenWeak))
        .send({ photo_id: uuid(), file_size_bytes: 1000 }).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });

  describe('2. 올린 사진 등록', () => {
    it('[B-3] 사진 키에 파일이 없으면 409 PHOTO_FILE_NOT_FOUND 반환하고 등록하지 않음', async () => {
      const res = await api().post(`/outings/${fx.outingEnded}/photos`).set(bearer(fx.tokenWeak))
        .send({ photo_id: uuid(), photo_key: `${fx.outingEnded}/never-uploaded` }).expect(409);
      expectErrorResponse(res.body, 'PHOTO_FILE_NOT_FOUND');
    });

    it('[B-4] 파일이 있으면 201로 사진 키 저장 + PhotoPosted 사건을 한 트랜잭션으로 기록, 다시 등록은 건너뜀', async () => {
      const photoId = uuid();
      const key = `${fx.outingEnded}/${photoId}`;
      await ext.photoStore.putObject(key, 400_000);
      const res = await api().post(`/outings/${fx.outingEnded}/photos`).set(bearer(fx.tokenWeak))
        .send({ photo_id: photoId, photo_key: key }).expect(201);
      // 규칙 6: PhotoRegisterResponse(photo_id, outing_id, registered_count, message)
      expectProps(res.body, ['photo_id', 'outing_id', 'registered_count', 'message']);
      expect(typeof res.body.registered_count).toBe('number');
      expect(await db.count('outing_photo', { outing_id: fx.outingEnded, photo_id: photoId })).toBe(1);
      const events = await db.count('outbox', { event_type: 'PhotoPosted' });
      expect(events).toBeGreaterThanOrEqual(1);

      // 같은 (나들이, 사진 번호) 다시 등록 → 고유 키로 건너뜀, 사건도 추가되지 않음
      await api().post(`/outings/${fx.outingEnded}/photos`).set(bearer(fx.tokenWeak)).send({ photo_id: photoId, photo_key: key });
      expect(await db.count('outing_photo', { outing_id: fx.outingEnded, photo_id: photoId })).toBe(1);
      expect(await db.count('outbox', { event_type: 'PhotoPosted' })).toBe(events);
    });

    it('[S] 필수값 누락 400 · 없는 나들이 404 ErrorResponse 반환', async () => {
      const bad = await api().post(`/outings/${fx.outingEnded}/photos`).set(bearer(fx.tokenWeak)).send({ photo_id: uuid() }).expect(400);
      expectErrorResponse(bad.body, 'INVALID_REQUEST');
      const nf = await api().post(`/outings/${fx.missingId}/photos`).set(bearer(fx.tokenWeak))
        .send({ photo_id: uuid(), photo_key: 'x' }).expect(404);
      expectErrorResponse(nf.body, 'OUTING_NOT_FOUND');
    });
  });
});
