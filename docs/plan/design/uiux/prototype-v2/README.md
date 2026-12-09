# 같이걷길 프로토타입 v2

> 부모님 앱 · 자녀 문자 링크 화면 48개를 실제 앱처럼 눌러 보는 시안  
> 홍보 랜딩페이지와 같은 사이트의 `/prototype/` 아래에 올라감(`../landing/README.md` 참고)  
> 만드는 규칙은 `개발규칙.md` 참고

## 1. 주소

| 구분 | 주소 |
|-----|-----|
| 공개 주소 | https://gatigeotgil.netlify.app/prototype/ |
| 특정 화면 바로 열기 | https://gatigeotgil.netlify.app/prototype/#/07 (`#/` 뒤에 화면 번호) |
| 랜딩페이지 | https://gatigeotgil.netlify.app |
| Netlify 관리 화면 | https://app.netlify.com/projects/gatigeotgil (Unicorn 팀) |
| 내 컴퓨터에서 보기 | http://localhost:8766/prototype-v2/index.html (`.claude/launch.json`의 `uiux-landing` 서버) |

## 2. 폴더 구성

| 파일 | 내용 |
|-----|-----|
| `index.html` | 보는 틀(왼쪽 화면 목록 · 가운데 휴대폰 · 오른쪽 설명) |
| `css/` | 색 · 글자 값(`tokens.css`), 공통 부품(`app.css`), 보는 틀(`shell.css`) |
| `js/core.js` | 화면 목록 · 이동 · 공통 부품 함수 |
| `js/screens/*.js` | 화면 묶음별 파일 |
| `images/` | 사진풍 그림 8장(codex CLI로 만듦) |
| `개발규칙.md`, `README.md` | 안내 문서. 사이트에는 올라가지 않음 |

이 폴더는 빌드 없이 그대로 올라감. 파일을 고치면 바로 다시 올릴 수 있음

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

### 3.2 화면을 고칠 때

1. 이 폴더의 파일을 고침(`개발규칙.md`의 규칙을 따름)
2. 내 컴퓨터에서 확인함: http://localhost:8766/prototype-v2/index.html
3. 먼저 미리보기 주소에 올려 확인함(실제 주소는 그대로)

```bash
bash tools/site/deploy.sh --draft
```

4. 이상 없으면 실제 주소에 올림

```bash
bash tools/site/deploy.sh
```

- 명령은 모두 저장소 맨 위 폴더(`trekking/`)에서 실행함  
- `deploy.sh`는 랜딩(`/`)과 이 폴더(`/prototype/`)를 `.temp/site`에 함께 묶은 뒤 올림.  
  한쪽만 고쳐도 둘 다 다시 올라감
- 새 그림을 넣으면 `images/`에 두고, 그림 이름은 `js/core.js`의 그림 지도에 적음
- 그림을 새로 만들 때는 codex CLI(`~/.claude/tools/codex-image/codex_image.py`)를 씀

### 3.3 되돌리기

Netlify 관리 화면 › Deploys에서 예전 배포를 골라 'Publish deploy'를 누르면 바로 예전 화면으로 돌아감

## 4. 알아 둘 것

- 시안이라 입력한 내용은 어디에도 보내거나 저장하지 않음
- 글꼴(Pretendard)은 jsDelivr에서 불러옴. 인터넷이 없으면 기본 글꼴로 보임
- 공개 주소는 주소를 아는 누구나 볼 수 있음. 검색에 노출하지 않으려면 따로 막아야 함
