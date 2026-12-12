# fonts/

저장소 안의 이 폴더에는 글꼴 파일을 **중복 저장하지 않습니다**(Pretendard 가 2 MB). 글꼴은 두 곳에서 얻습니다.

* `python3 scripts/build_design_package.py --tarball` 로 만든 아카이브의 `fonts/` 에 `PretendardVariable.woff2`, `JetBrainsMono-Regular.woff2`, `JetBrainsMono-SemiBold.woff2` 와 라이선스 파일이 들어 있습니다.
* 또는 LAC 저장소의 `lac/static/vendor/fonts/` 를 그대로 복사합니다.

`css/hn-fonts.css` 가 `../fonts/` 를 가리키므로 `css/` 옆에 `fonts/` 를 두면 됩니다. 글꼴이 없어도 시스템 글꼴로 대체되어 화면은 깨지지 않습니다.
