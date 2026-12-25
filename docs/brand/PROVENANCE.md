# Prompt (프롬프트) — mascot provenance / 마스코트 출처

| | |
|---|---|
| Source / 원본 | `img/face/prompt.webp` of the HackNyang home page (https://hacknyang-back.github.io/), the picture in Prompt's card, taken unchanged on 2026-12-26: `docs/brand/prompt-card.webp`. The home page cut it from the picture of the cat office, which the project owner supplied. / 홈페이지에서 프롬프트의 카드에 쓰는 그림 파일 그대로입니다. 프로젝트 소유자가 준 냥이 사무실 그림에서 자른 것입니다. |
| Identity / 정체성 | white and green cartoon cat with green goggles that show `>_`, at a desk with a laptop. / `>_` 가 켜진 초록 고글을 쓰고 책상에서 노트북을 보는 하얀 고양이. |
| How the pictures were made / 만든 방법 | `python3 scripts/brand_crop.py` puts the picture in a ring with the measures and colours of the home page (`#2ee65c`, `#3b2519`) and scales it down. The cat is not redrawn or recoloured. / 스크립트가 홈페이지와 같은 굵기와 색의 테두리를 두르고 줄입니다. 고양이를 다시 그리거나 색을 바꾸지 않았습니다. |
| Before v1.3.1 / 이전 | v1.1.0 to v1.3.0 used a grey cat face with a black visor and green eyes, cropped from `LAC_Prompt_Official_Reference.png`. It was replaced so that the product and the home page show the same cat. / v1.1.0~v1.3.0 은 검은 바이저를 쓴 얼굴이었습니다. 홈페이지와 제품의 고양이를 같게 하려고 바꾸었습니다. |

## Files

| File | Size | sha256 | Used for |
|---|---|---|---|
| `docs/brand/prompt-card.webp` | 300 × 300, square | `153e37d188b73feb42fa6b778c5b76ffdacf3f03a244f5eb048264e1fc11ad7a` | the source of all the others |
| `lac/static/img/prompt-176.png` | 176 × 176, card | `a4ff660a0b74c0130d003d86be3294a7d43e2b928cc03728ec837335972629f0` | login (64 px), dashboard (72 px; 48 px under 560 px width) |
| `lac/static/img/prompt-96.png` | 96 × 96, card | `68626b4c138d8a873be5116cfe78aab2d99d0e8b86afbc45adaab41ab62d9a27` | menu (36 to 42 px) |
| `lac/static/img/prompt-64.png` | 64 × 64, card | `c3b417000ba29d3727a9f41e0b1c15634604f4870d01cc85a202620cb916a4ca` | the reference pages in `docs/design-system/` |
| `lac/static/img/prompt-tab-64.png` | 64 × 64, closer to the face | `3dc8a9dacebe5ad468b20e97211e405712d145bccab129999245097546bdd7bd` | browser tab, 64 |
| `lac/static/img/prompt-32.png` | 32 × 32, closer to the face | `60ab1ca161841e5a0499eaf5eed9f49dc7d40d6a47a89f266c8d504999bafd55` | browser tab, 32 |
| `lac/static/img/prompt-touch.png` | 180 × 180, square | `61ac33624860dee51ee07e5e2b97d2c0fe1ae269719f7aafe1cb3025d47bd676` | home screen of a phone |
| `docs/brand/prompt.png` | 352 × 352, card | `82e7937b9562596c99f9fc29d485764e162cc379253ad5689fed8a55aecfe8d0` | README |

## Rules / 규칙

* The picture is round and has its own ring. The designs do not cut it, frame it or put a tile behind it. / 그림이 스스로 둥글고 테두리가 있습니다. 디자인마다 따로 자르거나 선을 두르지 않습니다.
* The browser tab is 16 to 32 px: there the same picture is used closer to the face, with the whole head in the middle. / 탭은 아주 작아서 같은 그림을 얼굴 쪽으로 가까이 잡았습니다. 머리가 가운데 있고 잘리지 않습니다.

## Resolution limits / 해상도 한계

* The source has **300 × 300 px**. It is sharp up to about 170 px on a 2× (HiDPI) screen; LAC shows it at 72 px or less. / 2배율 화면에서 약 170 px 까지 선명합니다. LAC 는 72 px 까지만 씁니다.
* There is no vector (SVG) original. A larger picture must come from the source, not from enlarging this one. / 벡터 원본은 없습니다.
