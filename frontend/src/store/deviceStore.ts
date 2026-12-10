import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'

/**
 * 이 휴대폰에 남겨 두는 값(다시 열어도 남음).
 * 접근 토큰은 남기지 않고, 기기에 묶인 갱신 토큰 · 기기 번호 · 화면 표시용 호칭만 둠.
 * 연결이 끊기면(401) clearDevice로 모두 지움.
 */
export interface LocationConsentDoc {
  version: string
  title: string
  summary: string
  documentUrl: string | null
}

interface DeviceState {
  deviceId: string | null
  refreshToken: string | null
  /** 01 앱 소개를 본 적 있는지(다음 실행부터 안 보임) */
  introSeen: boolean
  /** 06 간편 핀 입력 화면 위 딱지(부부 이름 · 호칭) */
  coupleNickname: string | null
  appellation: string | null
  /** 03 동의 화면 정보에 함께 온 위치 동의 문서(18에서 보여 주고 판 번호를 씀). 없으면 null */
  locationConsentDoc: LocationConsentDoc | null
  /** 위치 동의(18)에 동의한 문서 판. 19에서 준비 기록에 씀 */
  locationConsentVersion: string | null
  /** 배터리 절약 예외를 휴대폰 설정에서 바꿨다고 본인이 확인했는지(웹은 직접 알 수 없음) */
  batteryExceptionConfirmed: boolean
  setDevice: (deviceId: string) => void
  setRefreshToken: (refreshToken: string | null) => void
  setIntroSeen: (seen: boolean) => void
  setProfileLabel: (coupleNickname: string, appellation: string) => void
  setLocationConsentDoc: (doc: LocationConsentDoc | null) => void
  setLocationConsentVersion: (version: string | null) => void
  setBatteryExceptionConfirmed: (confirmed: boolean) => void
  clearDevice: () => void
}

export const useDeviceStore = create<DeviceState>()(
  persist(
    (set) => ({
      deviceId: null,
      refreshToken: null,
      introSeen: false,
      coupleNickname: null,
      appellation: null,
      locationConsentDoc: null,
      locationConsentVersion: null,
      batteryExceptionConfirmed: false,
      setDevice: (deviceId) => set({ deviceId }),
      setRefreshToken: (refreshToken) => set({ refreshToken }),
      setIntroSeen: (introSeen) => set({ introSeen }),
      setProfileLabel: (coupleNickname, appellation) => set({ coupleNickname, appellation }),
      setLocationConsentDoc: (locationConsentDoc) => set({ locationConsentDoc }),
      setLocationConsentVersion: (locationConsentVersion) => set({ locationConsentVersion }),
      setBatteryExceptionConfirmed: (batteryExceptionConfirmed) => set({ batteryExceptionConfirmed }),
      clearDevice: () =>
        set({
          deviceId: null,
          refreshToken: null,
          coupleNickname: null,
          appellation: null,
          locationConsentDoc: null,
          locationConsentVersion: null,
          batteryExceptionConfirmed: false,
        }),
    }),
    { name: 'swieom-device', storage: createJSONStorage(() => localStorage) },
  ),
)
