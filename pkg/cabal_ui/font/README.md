# The built-in font

`NotoSans-Regular.ttf` and `NotoSans-Bold.ttf` are parts of [Noto Sans](https://github.com/notofonts/latin-greek-cyrillic), under the [SIL Open Font License 1.1](OFL.txt). Its copyright line declares no reserved font name, so changed files may keep the name.

| | |
| --- | --- |
| Release | [NotoSans-v2.015](https://github.com/notofonts/latin-greek-cyrillic/releases/tag/NotoSans-v2.015), `NotoSans-v2.015.zip` |
| SHA-256 of the archive | `0c34df072a3fa7efbb7cbf34950e1f971a4447cffe365d3a359e2d4089b958f5` |
| `NotoSans/unhinted/ttf/NotoSans-Regular.ttf` | `f3961a9cde016d41a4879aecda1474d3a36d6bf54fa0e4643de029cc2248b0e8` |
| `NotoSans/unhinted/ttf/NotoSans-Bold.ttf` | `87cb2d84472a7d66da659ee47b6cdb9552326e8c128245231f191b6ac72529d9` |
| `NotoSans-Regular.ttf` here | `934a09cd31e8545cbd0db113449593cab8924f2da3f63e0793ea7b3b5efccccb` |
| `NotoSans-Bold.ttf` here | `4faab21ca5d1f9e21814ea27baecb251ca81d8421920c81e9fd4a6786ae40ece` |

What was changed: only Basic Latin, Latin-1, Latin Extended-A, Ș ș Ț ț ẞ and `– — ‘ ’ ‚ “ ” „ † • … ‰ ′ ″ ‹ › € ™ −` are left, 355 glyphs. Hints and OpenType layout are gone. The kerning between ASCII signs moved from `GPOS` to a `kern` table. All figures are 572 thousandths of the size wide in both weights, so a running clock doesn't jiggle.

The engine reads the font from `../src/built_in_font.blood`, the same bytes in base64, because Blood can't put a file into a program.

```sh
python3 -I pkg/cabal_ui/font/cut_font.py --check      # the source has the bytes of the files here
python3 -I pkg/cabal_ui/font/cut_font.py --from DIR   # cut both again from the files of the release; needs fonttools
```
