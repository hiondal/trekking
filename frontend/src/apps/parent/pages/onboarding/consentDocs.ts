import type { ConsentDocument, ConsentFormResponse } from '@/services/api/member'

/**
 * 동의 문서 고르기. 종류(consent_type)로 먼저 찾고, 없으면 설계서 순서(개인정보 → 체력 정보)대로 자리로 찾음
 */
export function pickConsentDocs(form: ConsentFormResponse): { personal: ConsentDocument | null; fitness: ConsentDocument | null; location: ConsentDocument | null } {
  const docs = form.consent_documents
  const personal = docs.find((d) => d.consent_type === 'PERSONAL_INFO') ?? docs[0] ?? null
  const fitness = docs.find((d) => d.consent_type === 'FITNESS_INFO') ?? docs.find((d) => d !== personal && d.consent_type !== 'LOCATION') ?? null
  const location = docs.find((d) => d.consent_type === 'LOCATION') ?? null
  return { personal, fitness, location }
}
