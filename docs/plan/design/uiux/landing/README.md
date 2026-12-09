# 쉬엄쉬엄 홍보 랜딩페이지

> 출시 전 홍보와 '출시 소식 받기' 신청을 받는 한 장짜리 페이지  
> 프로토타입 v2와 같은 사이트에 함께 올라감(`../prototype-v2/README.md` 참고)

## 1. 주소

| 구분 | 주소 |
|-----|-----|
| 공개 주소 | https://gatigeotgil.netlify.app |
| 프로토타입 v2 | https://gatigeotgil.netlify.app/prototype/ |
| Netlify 관리 화면 | https://app.netlify.com/projects/gatigeotgil (Unicorn 팀) |
| Supabase 관리 화면 | https://supabase.com/dashboard/project/qfhoolniqxgonskhcrdc (`trekking` 프로젝트) |
| 내 컴퓨터에서 보기 | http://localhost:8766/landing/index.html (`.claude/launch.json`의 `uiux-landing` 서버) |

사이트 번호 · Supabase 주소는 `tools/site/site.env`에 있음(비밀 값 아님)

## 2. 폴더 구성

| 파일 | 내용 | 직접 고침 |
|-----|-----|-----|
| `index.html` | 완성된 페이지. `build.py`가 만듦 | X (원본을 고침) |
| `images/` | 페이지에 쓰는 그림. `build.py`가 프로토타입 그림에서 복사함 | X |
| `config.js` | Supabase 주소와 공개 키. 비우면 신청 칸이 시안처럼 동작(저장 안 함) | O |
| `README.md` | 이 문서. 사이트에는 올라가지 않음 | O |

원본과 도구는 `../design-system/src/`에 있음  

- `landing.src.html`: 페이지 원본(글 · 모양 · 신청 칸 동작)  
- `build.py`: 원본으로 이 폴더와 디자인 시스템 미리보기를 함께 만듦  
- `waitlist.sql`: Supabase 신청 표를 만드는 문장

## 3. 고친 뒤 다시 올리는 법

### 3.1 처음 한 번만

```bash
npm install -g netlify-cli
```

```bash
netlify login
```

- `netlify login`은 브라우저가 열리면 Netlify 계정(Unicorn 팀에 속한 계정)으로 승인함  
- 설치하지 않아도 `deploy.sh`가 `npm exec`로 그때그때 받아서 씀(조금 느림)

### 3.2 글이나 모양을 고칠 때

1. `../design-system/src/landing.src.html`을 고침  
   - `index.html`을 직접 고치면 다음 빌드 때 덮어씀  
   - 그림 자리는 `@@img-01@@` 같은 표시로 적음(쓸 수 있는 그림은 `blobs.json`의 Photos 목록)
2. 페이지를 다시 만듦

```bash
python3 docs/plan/design/uiux/design-system/src/build.py \
  docs/plan/design/uiux/design-system/src/blobs.json \
  docs/plan/design/uiux/design-system/src/icons.json
```

3. 내 컴퓨터에서 확인함: http://localhost:8766/landing/index.html
4. 먼저 미리보기 주소에 올려 확인함(실제 주소는 그대로)

```bash
bash tools/site/deploy.sh --draft
```

5. 이상 없으면 실제 주소에 올림

```bash
bash tools/site/deploy.sh
```

- 명령은 모두 저장소 맨 위 폴더(`trekking/`)에서 실행함  
- `deploy.sh`는 랜딩과 프로토타입을 `.temp/site`에 함께 묶은 뒤 올림. 한쪽만 고쳐도 둘 다 다시 올라감  
- `.md` 파일과 `.DS_Store`는 올리지 않음
- 디자인 시스템 아티팩트(claude.ai)의 랜딩 미리보기는 따로 다시 올려야 바뀜

### 3.3 되돌리기

Netlify 관리 화면 › Deploys에서 예전 배포를 골라 'Publish deploy'를 누르면 바로 예전 화면으로 돌아감

## 4. 출시 소식 받기(Supabase)

| 항목 | 내용 |
|-----|-----|
| 저장 위치 | Supabase `trekking` 프로젝트(서울) › `public.waitlist` 표 |
| 저장하는 것 | 휴대폰 번호(숫자만), 들어온 곳(`landing`), 동의 시각, 저장 시각 |
| 공개 키로 할 수 있는 일 | 번호 넣기만 가능. 읽기 · 고치기 · 지우기는 막힘 |
| 같은 번호 | 한 번만 저장. 다시 넣으면 "이미 신청하신 번호예요" 안내 |
| 모인 번호 보기 | Supabase 관리 화면 › Table Editor › `waitlist` |
| 지우는 때 | 출시 알림을 보낸 뒤 바로, 늦어도 2027년 12월 31일(페이지 동의 문구에 약속함) |

- `config.js`에는 공개 키(`sb_publishable_…`)만 넣음. 비밀 키(`sb_secret_…`, `service_role`)를 넣으면  
  `build-site.sh`가 멈춤
- 표를 새로 만들어야 하면 `../design-system/src/waitlist.sql`을 SQL Editor에서 실행함
- Supabase 무료 프로젝트는 일주일 넘게 쓰지 않으면 잠시 멈춤. 멈추면 신청이  
  "지금은 신청을 받지 못했어요"로 실패하므로 관리 화면에서 다시 켬(Restore)
- 같은 사람이 번호를 많이 넣는 것을 막는 장치는 아직 없음. 본격 홍보 전에 붙일 것
