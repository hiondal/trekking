"""구조 정합성 검사: 시퀀스(puml)의 alt/else/opt/loop 분기와 spec의 `// @kind 조건` 태그를 대조함.
사용: python verify-structure.py            (ai-recommend · integration 전체 대조, 불일치 있으면 종료 코드 1)
      python verify-structure.py --list F   (puml 한 파일의 분기 목록 출력)
spec 쪽 대응: 각 it()(또는 describe) 바로 위에 `// @alt 조건 문구` 형식 주석을 둠. 출처 파일은 파일 머리 `@source` 주석.
"""
import re, sys, pathlib, collections
sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parents[2]
SEQ = ROOT / 'docs/design/sequence'
HERE = pathlib.Path(__file__).resolve().parent
BR = re.compile(r'^\s*(alt|else|opt|loop)\b\s*(.*?)\s*$')
TAG = re.compile(r'^\s*//\s*@(alt|else|opt|loop)\s*(.*?)\s*$')
SRC = re.compile(r'@source\s+(\S+)')

def puml_branches(p):
    out = []
    for line in p.read_text(encoding='utf-8').splitlines():
        m = BR.match(line)
        if m:
            out.append((m.group(1), m.group(2)))
    return out

def spec_tags(p):
    return [(m.group(1), m.group(2)) for l in p.read_text(encoding='utf-8').splitlines() if (m := TAG.match(l))]

def main():
    if len(sys.argv) > 2 and sys.argv[1] == '--list':
        for k, t in puml_branches(pathlib.Path(sys.argv[2])):
            print(f'{k} {t}')
        return 0
    bad = 0
    pairs = []
    for spec in sorted(HERE.glob('integration/*.spec.ts')) + sorted(HERE.glob('ai-recommend/*.spec.ts')):
        m = SRC.search(spec.read_text(encoding='utf-8'))
        if not m:
            print('소스 표기 없음', spec.name); bad += 1; continue
        pairs.append((spec, SEQ / m.group(1)))
    tot = collections.Counter()
    for spec, puml in pairs:
        exp, got = collections.Counter(puml_branches(puml)), collections.Counter(spec_tags(spec))
        miss, extra = exp - got, got - exp
        kinds = collections.Counter(k for k, _ in spec_tags(spec))
        tot.update(kinds)
        its = len(re.findall(r'^\s*it\(', spec.read_text(encoding='utf-8'), re.M))
        print(f'{spec.name}: alt={kinds["alt"]} else={kinds["else"]} opt={kinds["opt"]} loop={kinds["loop"]} it()={its}'
              f' 누락={sum(miss.values())} 초과={sum(extra.values())}')
        for x in miss: print('   누락', x)
        for x in extra: print('   초과', x)
        bad += sum(miss.values()) + sum(extra.values())
    print('합계', dict(tot), '불일치', bad)
    return 1 if bad else 0

sys.exit(main())
