# 랜딩 원본(src/landing.src.html) → ① 디자인 시스템 미리보기 ② 저장소 단독 페이지
import json, re, sys, os
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
uiux = os.path.dirname(root)
src = open(os.path.join(here, 'landing.src.html')).read()
B = json.load(open(sys.argv[1]))
I = json.load(open(sys.argv[2]))
I.update({
 'check': '<path d="M4 12l5 5L20 6"/>',
 'close': '<path d="M6 6l12 12M18 6L6 18"/>',
 'chevronDown': '<path d="M6 9l6 6 6-6"/>',
 'person': '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>',
 'pin': '<path d="M12 22s7-7 7-12a7 7 0 10-14 0c0 5 7 12 7 12z"/><circle cx="12" cy="10" r="2.5"/>',
})
def ico(m):
    return ('<svg class="gw-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + I[m.group(1)] + '</svg>')
src = re.sub(r'@@i-(\w+)@@', ico, src)
proto = {f.split('-')[0] + '-' + f.split('-')[1]: f for f in os.listdir(os.path.join(uiux, 'prototype/images')) if f.endswith('.jpg')}

def build(img, sh, head):
    s = re.sub(r'@@(img-\w+)@@', lambda m: img(m.group(1)), src)
    s = re.sub(r'@@sh-(\w+)@@', lambda m: sh(m.group(1)), s)
    return s.replace('@@HEAD@@', head)

# ① 디자인 시스템 미리보기: tokens.css · bundle.css 는 틀이 미리 불러옴
pv = build(lambda n: '/_blob/' + B['Photos'][n + '.jpg'],
           lambda k: '/_blob/' + B['Shelters']['shelter-' + k + '.svg'], '').replace('@@CONFIG@@', '')
pv = '<!-- @dsCard group="페이지" height=4000 width=1280 page subtitle="서비스 홍보 랜딩페이지" -->\n' + pv
os.makedirs(os.path.join(root, 'project/components/LandingPage'), exist_ok=True)
open(os.path.join(root, 'project/components/LandingPage/preview.html'), 'w').write(pv)

# ② 단독 페이지: 토큰 변수와 부품 스타일을 안에 넣음
tok = json.load(open(os.path.join(root, 'project/tokens.json')))
lines = [f'  --{t["name"]}: {t["value"]};' for fam in ('color',) for t in tok[fam]['tokens']]
for fam in ('spacing', 'radius', 'shadow', 'size'):
    lines += [f'  --{t["name"]}: {t["value"]};' for t in tok[fam]['tokens']]
lines += [f'  --font-{k}: {v};' for k, v in tok['type']['families'].items()]
css = '/* 같이걷길 - tokens.json 에서 만듦 */\n:root {\n' + '\n'.join(lines) + '\n}\n' + open(os.path.join(root, 'project/components/bundle.css')).read()
out = os.path.join(uiux, 'landing')
os.makedirs(os.path.join(out, 'images'), exist_ok=True)
import shutil
used_img, used_sh = set(), set()
def img(n):
    used_img.add(n); return 'images/' + n + '.jpg'
def sh(k):
    used_sh.add(k); return 'images/shelter-' + k + '.svg'
sa = build(img, sh, '<style>\n' + css + '</style>').replace('@@CONFIG@@', '<script src="config.js"></script>')
for n in used_img:
    shutil.copy(os.path.join(uiux, 'prototype/images', proto[n]), os.path.join(out, 'images', n + '.jpg'))
for k in used_sh:
    shutil.copy(os.path.join(root, 'project/assets/Shelters/shelter-' + k + '.svg'), os.path.join(out, 'images'))
cfg = os.path.join(out, 'config.js')
if not os.path.exists(cfg):
    open(cfg, 'w').write("// Supabase 프로젝트 주소와 공개 키(publishable 또는 anon). 비우면 신청 칸이 시안처럼 동작함\n"
                         "// 비밀 키(secret, service_role)는 절대 넣지 않음\n"
                         "window.GW_SUPABASE = { url: '', key: '' };\n")
open(os.path.join(out, 'index.html'), 'w').write(sa)
print('ok', len(pv), len(sa), sorted(used_img), sorted(used_sh))
