# Prompt (프롬프트) — mascot provenance / 마스코트 출처

| | |
|---|---|
| Source / 원본 | `초록냥이-걷기-4장.png`, the walking picture of Prompt used on the HackNyang home page and in the cat office of MAO (supplied by the project owner, not committed) — 2337 × 1290 px, sha256 `2c084c06d8d1ef20193e199341b99bf581af7d16e1c66fd51521e6a6c78ebc85`. / 홈페이지와 MAO 사무실에서 걷는 프롬프트의 그림(프로젝트 소유자가 줌, 저장소에는 없음). |
| Identity / 정체성 | grey-white cartoon cat with brown outlines and green goggles that show `>_`. / 갈색 선으로 그린 밝은 만화 고양이, `>_` 가 켜진 초록 고글. |
| How the pictures were made / 만든 방법 | 1. The face of the second cat was cut out along its outline (pink background removed, native pixels): `docs/brand/prompt-face.png`. 2. `python3 scripts/brand_crop.py` puts that face on a mint tile `#a8e8bf` and scales it down. The cat is not redrawn, recoloured or enlarged. / 두 번째 고양이의 얼굴을 테두리를 따라 오렸고, 스크립트가 민트색 바탕에 놓아 줄입니다. 고양이를 다시 그리거나 색을 바꾸거나 키우지 않았습니다. |
| Before v1.3.1 / 이전 | v1.1.0 to v1.3.0 used a grey cat face with a black visor and green eyes, cropped from `LAC_Prompt_Official_Reference.png`. It was replaced so that the product and the home page show the same cat. / v1.1.0~v1.3.0 은 검은 바이저를 쓴 얼굴이었습니다. 홈페이지와 제품의 고양이를 같게 하려고 바꾸었습니다. |

## Files

| File | Size | sha256 | Used for |
|---|---|---|---|
| `docs/brand/prompt-face.png` | 367 × 322, transparent | `b066e5bdcb9d367176ebae5e152ebfadbdb926c40d6649b4a87d220052fffc54` | the source of all the others |
| `lac/static/img/prompt-176.png` | 176 × 176, tile | `11cf96cae6a470439f30d951a415b07428e4deeb2130ecb8e5c0689adbbd6ad2` | login (64 px), dashboard (72 px; 48 px under 560 px width), apple-touch icon |
| `lac/static/img/prompt-96.png` | 96 × 96, tile | `e809ccfea3cc113854241e3c457c69aa8d35f93b4f1c05878e7cacbeda7e21fe` | spare size |
| `lac/static/img/prompt-64.png` | 64 × 64, tile | `cf6d10c3965e65425f5d9a17d7d669ff672bde10b62906bb8840f862725848d9` | menu (30 px, 2× sharp) |
| `lac/static/img/prompt-tab-64.png` | 64 × 64, transparent | `e46d36bafa0fdac5daac1968da8de4fe54afc9a7e0b1a562fe2b11a64aa3c9de` | browser tab, 64 |
| `lac/static/img/prompt-32.png` | 32 × 32, transparent | `580c4508131d5bd2b5ced96f04c41c6f7574141124dc5f2c4fb982bb8a80794e` | browser tab, 32 |
| `docs/brand/prompt.png` | 352 × 352, round tile | `07bbf3058161a07edd306de8f78d5b5d22e5dbd46336ae846d4765f2976acca0` | README |

## Why a tile / 바탕을 넣은 이유

* The designs cut the picture round (Ember, Arena, Orbit) or as a rounded square, on light and on dark. With the background inside the file, the cat looks the same in all ten looks and no CSS had to change; the face takes 90 % of the width so that the ears stay inside a circle. / 디자인마다 그림을 둥글게도 네모나게도 자르고, 바탕이 밝기도 어둡기도 합니다. 바탕을 파일 안에 두어 열 가지 모습에서 똑같이 보입니다.
* The browser tab is 16 to 32 px: there the face alone is used, as large as possible. / 탭에서는 얼굴만 가장 크게 씁니다.

## Resolution limits / 해상도 한계

* The face has **367 × 322 px**. It is sharp up to about 180 px on a 2× (HiDPI) screen; LAC shows it at 72 px or less. / 2배율 화면에서 약 180 px 까지 선명합니다. LAC 는 72 px 까지만 씁니다.
* There is no vector (SVG) original. A larger picture must come from the source, not from enlarging this one. / 벡터 원본은 없습니다.
