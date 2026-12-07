# pptx-guide 6-14: pptxgenjs가 쓴 개체 틀 번호를 본 덱 `내용_단쪽`과 같게 맞춤
import re, shutil, sys, zipfile
src = sys.argv[1]; tmp = src + ".tmp"
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        if re.match(r"ppt/(slides|slideLayouts)/slide(Layout)?\d+\.xml$", item.filename):
            x = data.decode("utf8")
            x = re.sub(r'<p:ph\s+idx="\d+"\s+type="title"[^>]*/>', '<p:ph type="title"/>', x)
            x = re.sub(r'<p:ph type="sldNum" sz="quarter" idx="\d+"/>', '<p:ph type="sldNum" idx="4"/>', x)
            data = x.encode("utf8")
        zout.writestr(item, data)
shutil.move(tmp, src)
print("개체 틀 번호 정리 완료:", src)
