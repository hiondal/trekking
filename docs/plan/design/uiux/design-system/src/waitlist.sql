-- 같이걷길 랜딩 '출시 소식 받기' 번호 모음 표
-- Supabase 대시보드 > SQL Editor 에 붙여 넣고 Run
-- 공개 키(anon 역할)는 번호를 '넣기'만 가능. 읽기 · 고치기 · 지우기는 불가(대시보드에서만 봄)

create table if not exists public.waitlist (
  id          bigint generated always as identity primary key,
  phone       text not null unique check (phone ~ '^01[0-9]{8,9}$'),
  source      text not null default 'landing' check (char_length(source) <= 40),
  consent_at  timestamptz not null default now(),
  created_at  timestamptz not null default now()
);

comment on table public.waitlist is '랜딩 출시 알림 신청. 출시 알림 발송 뒤 바로 지움(늦어도 2027-12-31)';

alter table public.waitlist enable row level security;

revoke all on table public.waitlist from anon, authenticated;
grant insert (phone, source) on table public.waitlist to anon;

drop policy if exists "landing can add phone" on public.waitlist;
create policy "landing can add phone"
  on public.waitlist for insert to anon
  with check (source = 'landing' and consent_at <= now() + interval '1 minute');
