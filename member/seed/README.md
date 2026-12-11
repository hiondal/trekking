# 회원 서비스 시드

- config.json: 설정 표(member_config) 정책 숫자 · 문구 틀. 마이그레이션 0002가 적재함
- consent_terms.json: 동의 약관 4종(2026.12-v1). 마이그레이션 0002가 적재함
- operators.json: 로컬 운영자 로그인 전용 계정(해시만 저장, OPERATOR_LOCAL_LOGIN_ENABLED=true일 때만 사용)

## 로컬 운영자 계정(개발 전용, 운영 사용 금지)

| operator_id | 역할 | 출입 번호 |
|-------------|------|-----------|
| ops-course | COURSE_MANAGER | 6V3XIM_ttrWv |
| ops-rights | RIGHTS_HANDLER | J35LISeT1aDm |

해시는 로컬 SEARCH_HASH_KEY로 만들었으므로 키를 바꾸면 이 계정은 다시 만들어야 함.
