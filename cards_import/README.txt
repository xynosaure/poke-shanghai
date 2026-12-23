# Dossier d'import des visuels S-Chinese (cards_import/)

Déposez vos scans officiels Pokémon Chinois Simplifié (S-Chinese) dans ce dossier.
Formats acceptés : .webp, .png, .jpg, .jpeg (insensible à la casse).

Puis lancez à la racine du projet :
    .\.venv\Scripts\python.exe -m scripts.import_custom_images

Chaque image sera compressée automatiquement en WebP léger (<= 80 Ko) dans assets/cards/
et intégrée au cache hors-ligne de la PWA (sw.js) + data.json.

Note : ce dossier (hors ce README.txt) est ignoré par Git ; seuls les .webp optimisés
dans assets/cards/ sont envoyés sur GitHub Pages.

=== LISTE DES 27 NOMS DE FICHIERS EXACTS ===
cs5bc-suicune-v             | 水君V CS5bC 156 — CS5bC #156/128
cs6ac-raikou-v              | 雷公V CS6aC 156 — CS6aC #156/131
cs6ac-entei-v               | 炎帝V CS6aC 154 — CS6aC #154/131
cs5bc-lucario-vstar         | 路卡利欧VSTAR CS5bC 158 — CS5bC #158/128
cs6ac-zamazenta-v           | 藏玛然特V CS6aC 157 — CS6aC #157/131
151c-172-pikachu-gengar     | 皮卡丘 172/151 (惊) — 151C #172/151
151c-171-pikachu-hope       | 皮卡丘 171/151 (望) — 151C #171/151
151c-170-pikachu-journey    | 皮卡丘 170/151 (旅) — 151C #170/151
151c-173-pikachu-gather     | 皮卡丘 173/151 (聚) — 151C #173/151
cs4ac-173-umbreon-vmax      | 月亮伊布VMAX CS4aC 173 — CS4aC #173/132
cs4bc-165-rayquaza-vmax     | 烈空坐VMAX CS4bC 165 — CS4bC #165/132
cs6bc-150-giratina-v        | 骑拉帝纳V CS6bC 150 — CS6bC #150/131
csv95c-234-sylveon-ex       | 仙子伊布ex CSV9.5C 234 — CSV9.5C #234/208
svp-024-magikarp            | 鲤鱼王 024/SV-P — 024/SV-P
svp-098-charmander          | 小火龙 098/SV-P — 098/SV-P
cbb7c-307-mistys-psyduck    | 小霞的可达鸭 宝石包7 307 — CBB7C #307 (03 07/07)
cbb3c-02-meowth             | 喵喵 宝石包3 CBB3C-02 — CBB3C 02 07/07
30thp-001-bulbasaur         | 妙蛙种子 001/30TH-P — 30TH-P #1
30thp-002-charmander        | 小火龙 002/30TH-P — 30TH-P #2
30thp-003-squirtle          | 杰尼龟 003/30TH-P — 30TH-P #3
cbb2c-01-eevee              | 伊布 宝石包2 01 15/15 — CBB2C 01 15/15
cbb2c-07-leafeon            | 叶伊布 宝石包2 07 15/15 — CBB2C 07 15/15
cbb2c-09-sylveon            | 仙子伊布 宝石包2 09 15/15 — CBB2C 09 15/15
cbb3c-03-gengar             | 耿鬼 宝石包3 CBB3C-03 — CBB3C 03 07/07
cbb3c-15-ceruledge          | 苍炎刃鬼 宝石包3 CBB3C-15 — CBB3C 15 07/07
svp-001-pikachu-gym         | 皮卡丘 道馆赛 001/SV-P — 001/SV-P
svp-003-mew-ex-mission      | 梦幻ex 特别任务 003/SV-P — 003/SV-P
