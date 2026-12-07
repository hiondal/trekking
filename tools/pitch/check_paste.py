# pptx-guide 6-13 붙여넣기 호환 점검 + 10/20/30 점검(장 수, 30pt 미만 글자, 가운뎃점)
import sys, re
from pptx import Presentation
from pptx.util import Pt
p = Presentation(sys.argv[1]); err = []
if (p.slide_width, p.slide_height) != (14630400, 8229600): err.append("슬라이드 크기가 16x9인치가 아님")
if len(p.slides) != 10: err.append(f"장 수 {len(p.slides)} (10장 아님)")
for i, s in enumerate(p.slides, 1):
    if s.slide_layout.name != "내용_단쪽": err.append(f"{i}쪽 레이아웃 이름: {s.slide_layout.name}")
    if s.shapes.title is None or not s.shapes.title.text.strip(): err.append(f"{i}쪽 제목 개체 틀 비었음")
    for sh in s.shapes:
        if sh.has_text_frame:
            for para in sh.text_frame.paragraphs:
                for r in para.runs:
                    if r.font.size is not None and r.font.size < Pt(30): err.append(f"{i}쪽 30pt 미만: {r.text!r} {r.font.size.pt}")
            if "·" in sh.text_frame.text: err.append(f"{i}쪽 가운뎃점: {sh.text_frame.text[:30]}")
    if s.has_notes_slide and "·" in s.notes_slide.notes_text_frame.text: err.append(f"{i}쪽 노트 가운뎃점")
xml = "".join(s._element.xml for s in p.slides)
if "schemeClr" in xml: err.append("테마 색(schemeClr) 사용")
print("\n".join(err) or "OK")
