import { useUiStore } from '@/store'

/** 잠깐 알림 띄우기: const toast = useToast(); toast('저장했어요') */
export function useToast() {
  return useUiStore((s) => s.showToast)
}
