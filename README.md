# PKM SH — Arbitrage Pokémon S-Chinese (Shanghai → Europe)

Mini-app **PWA mobile-first** conçue pour le terrain à **Shanghai** afin d'arbitrer en temps réel les cartes **Pokémon Chinois Simplifié (S-Chinese / 简中)** vers le marché français et européen.

---

## 1. Déploiement GitHub Pages en 3 commandes (Lien HTTPS prêt à envoyer)

Dans les réglages de votre dépôt GitHub (**Settings → Pages → Build and deployment**), sélectionnez **Source: GitHub Actions**, puis exécutez ces **3 commandes** à la racine du projet :

```bash
git init -b main && git add . && git commit -m "feat: initial PokéShanghai Arbitrage PWA"
git remote add origin https://github.com/<VOTRE_USER>/<VOTRE_REPO>.git
git push -u origin main
```

En ~60 secondes, le workflow GitHub Actions exécute les tests unitaires, met à jour `data.json` et publie automatiquement la PWA sur :

> **`https://<VOTRE_USER>.github.io/<VOTRE_REPO>/`**

Envoyez directement ce lien **HTTPS** par message (WhatsApp, iMessage, WeChat, Telegram).
- **Sur iPhone (Safari)** : appuyez sur **Partager** → **Sur l'écran d'accueil**.
- **Sur Android (Chrome)** : appuyez sur **⋮** → **Installer l'application**.

---

## 2. Architecture du Swarm

Le projet est structuré autour de 4 pôles complémentaires :

| Agent | Rôle | Périmètre technique |
| :--- | :--- | :--- |
| **CARBON** | Architecte, Quant & CI/CD | Référentiel `watchlist.json`, moteur quantitatif `clean_and_price.py`, orchestrateur `main.py`, tests `test_pricing.py`, workflow GitHub Actions + Pages |
| **HYDROGEN** | Data Acquisition & Filtrage | Taux FX `scraper_fx.py`, scrapers résilients `scraper_ebay.py`, `scraper_cardmarket.py`, `scraper_pricecharting.py`, filtre anti-bruit `filters.py` |
| **HELIUM** | Nettoyage, Filtrage & Pipeline Visuels | Filtre anti-bruit `filters.py`, compression locale WebP `fetch_images.py`, 21 visuels vectoriels `assets/cards/*.svg`, icônes PWA et seed `data.json` |
| **NEON** | Frontend Mobile-First iPhone & UX | Interface mobile tactile `index.html`, `styles.css`, `app.js` (Catalogue, Deal Checker boutique, Mode Vendeur CN, Panier Douane 430 €, Spots Didi/Amap), Service Worker `sw.js`, `manifest.json` |

---

## 3. Arborescence du projet

```text
poke/
├── index.html                        # Shell PWA mobile-first (4 onglets + modales)
├── styles.css                        # Design system dark-mode OLED tactile (zéro framework externe)
├── app.js                            # Logique client ES6+, Deal Checker, DP Douane 430 €, Mode Vendeur CN
├── sw.js                             # Service Worker (Cache-First assets / Network-First 3s data.json)
├── manifest.json                     # Manifeste d'installation PWA standalone
├── watchlist.json                    # Source de vérité : 21 cartes S-Chinese + 5 spots Shanghai + FX fallback
├── data.json                         # Dataset statique pré-calculé consommé par la PWA
├── requirements.txt                  # Dépendances Python du pipeline (requests, bs4, lxml, Pillow)
├── assets/
│   ├── icons/                        # Icônes PWA (192x192, 512x512 SVG)
│   └── cards/                        # 21 visuels locaux (.svg + .webp <= 80 Ko générés par le pipeline)
├── scripts/
│   ├── __init__.py
│   ├── main.py                       # Orchestrateur parallèle (ThreadPoolExecutor + écriture atomique)
│   ├── clean_and_price.py            # Filtrage IQR, médiane pondérée, EV PSA 10, DP douane française
│   ├── filters.py                    # Exclusion fakes/proxies, HP vs 280HP, lots, langues, Raw vs PSA 10
│   ├── scraper_fx.py                 # Taux EUR/CNY & USD/EUR (Frankfurter -> ER-API -> fallback)
│   ├── scraper_ebay.py               # Ventes réussies eBay Sold (Raw & PSA 10)
│   ├── scraper_cardmarket.py         # Tendance 30j, moyenne 7j et Low EU Near Mint Cardmarket
│   ├── scraper_pricecharting.py      # Cotes Ungraded / PSA 10 et score de liquidité PriceCharting
│   └── fetch_images.py               # Téléchargement et encodage WebP <= 80 Ko avec fallback SVG local
├── tests/
│   └── test_pricing.py               # Suite complète de tests unitaires (unittest)
└── .github/workflows/
    └── update-prices.yml             # Cron quotidien 02:00 UTC (10h00 Shanghai) + déploiement GitHub Pages
```

---

## 4. Résilience Anti-Great Firewall (Chine continentale)

En boutique à Shanghai (sous-sols de malls, réseau 4G/5G chinois filtré, roaming instable), les applications web classiques échouent à cause des ressources bloquées par le **Great Firewall (GFW)**. Cette PWA élimine tous les points de défaillance :

1. **Zéro CDN & zéro police externe** : aucun appel à Google Fonts, unpkg, Cloudflare CDN ou API tierce depuis le navigateur du téléphone.
2. **Zéro hotlink d'images** : eBay et les CDN occidentaux étant ralentis ou bloqués en Chine, tous les visuels résident localement dans `assets/cards/` (WebP $\le 80\text{ Ko}$ ou SVG vectoriel embarqué).
3. **Scraping déporté hors de Chine** : toute la collecte multi-sources (eBay, Cardmarket, PriceCharting, BCE/FX) tourne à **02:00 UTC (10h00 heure de Shanghai)** sur les runners `ubuntu-latest` de GitHub Actions.
4. **Fonctionnement 100 % hors-ligne** : dès la première ouverture, le Service Worker (`sw.js`) met en cache l'intégralité de l'application, les 21 visuels et `data.json`, tandis que le panier douanier est sauvegardé dans `localStorage`.

---

## 5. Modèle Quantitatif & Règles Métier

### A. Nettoyage statistique & Juste valeur EU
1. **Filtrage sémantique (`filters.py`)** : rejet automatique des proxies/customs (`假`, `高仿`, `DIY`, `proxy`), cartes abîmées (`damaged`, `HP` isolé **sans faux positif** sur les points de vie comme `280HP` ou `280 HP`), lots/accessoires, mauvaises langues (JP, EN, T-Chinese/Taiwan), et séparation stricte **Raw** vs **PSA 10** (exclusion des graders locaux ou alternatifs : CCIC, CGC, PCG, BGS, PSA 9).
2. **Élimination des outliers par IQR** (dès $n \ge 4$ ventes) : conservation uniquement de $[Q_1 - 1{,}5 \times \text{IQR},\; Q_3 + 1{,}5 \times \text{IQR}]$ avec interpolation linéaire des quartiles.
3. **Médiane pondérée multi-sources** :
   - `eBay Sold` : **55 %**
   - `Cardmarket` : **30 %**
   - `PriceCharting` : **15 %**

### B. Plafond d'achat Shanghai & Deal Checker Boutique
Avec **12 %** de frais de revente européens et une cible de **30 % de marge nette sur revenu net** :

$$\text{Revenu Net (€)} = P_{\text{revente}} \times (1 - 0{,}12) = P_{\text{revente}} \times 0{,}88$$

$$\text{Max Achat (€)} = P_{\text{revente}} \times 0{,}88 \times (1 - 0{,}30) = P_{\text{revente}} \times 0{,}616$$

$$\text{Max Achat (¥)} = \text{round}\big(\text{Max Achat (€)} \times \text{EUR\_CNY}\big)$$

En boutique, face à un prix vendeur $\text{Ask}_{\text{CNY}}$ ($\text{Coût (€)} = \text{Ask}_{\text{CNY}} / \text{EUR\_CNY}$) :
- **Marge nette $\ge 30\,\%$** → `🟢 ACHAT VALIDÉ`
- **$15\,\% \le \text{Marge nette} < 30\,\%$** → `🟠 À NÉGOCIER` (affiche la cible exacte en `¥` pour atteindre 30 %)
- **Marge nette $< 15\,\%$** → `🔴 PASSER`

### C. Espérance de gain (EV) Grading PSA 10
Hypothèses calibrées sur la qualité d'impression S-Chinese (presses japonaises Pokémon) : taux de réussite PSA 10 = **65 %**, repli PSA 9/Raw+ = **35 %** valorisé à $1{,}15 \times P_{\text{raw}}$, coût total grading + port/assurance = **28 €** :

$$\text{EV}_{\text{brute}} = 0{,}65 \times P_{\text{PSA10}} + 0{,}35 \times (P_{\text{raw}} \times 1{,}15)$$

$$\text{EV}_{\text{nette}} = \text{EV}_{\text{brute}} \times 0{,}88 - 28\,€$$

$$\text{Profit Grading Attendu} = \text{EV}_{\text{nette}} - \text{Max Achat}_{\text{raw}}$$

Une carte porte le badge **PSA 10 rentable** si $\frac{P_{\text{PSA10}}}{P_{\text{raw}}} \ge 1{,}9$ **et** $\text{Profit Grading Attendu} \ge 25\,€$.

### D. Douane française (Franchise voyageur aérien 430 €)
- **Panier total $\le 430\,€$** : exonération totale (`TVA = 0 €`).
- **Panier total $> 430\,€$** :
  - Tout article unique **$> 430\,€$ est indivisible** en droit douanier français : il ne peut jamais entrer dans la franchise et sa valeur totale est soumise aux **20 % de TVA**.
  - Sur les articles $\le 430\,€$, une **programmation dynamique exacte en centimes** sélectionne le sous-ensemble optimal maximisant la valeur exonérée $\le 430\,€$.
  - $\text{TVA à prévoir} = (\text{Total} - \text{Part exonérée}) \times 20\,\%$.

---

## 6. Ajouter une carte dans `watchlist.json`

Ajoutez une entrée dans le tableau `"cards"` de `watchlist.json` :

```json
{
  "id": "csv95c-217-umbreon-ex",
  "name_fr": "Noctali ex SAR",
  "name_en": "Umbreon ex SAR",
  "name_cn": "月亮伊布ex CSV9.5C 217",
  "set_name": "Terastal Gathering",
  "set_code": "CSV9.5C",
  "card_number": "#217/208",
  "reference": "CSV9.5C #217",
  "category": "Alt Art",
  "rarity": "SAR",
  "is_discovery": false,
  "tags": ["Alt Art", "Gros Hit"],
  "fallback_raw_eur": 310.0,
  "fallback_psa10_eur": 620.0,
  "liquidity": "Élevée",
  "sales_analyzed": 20,
  "undervalued_note": "",
  "search_query": "Pokemon S-Chinese Umbreon ex 217/208 CSV9.5C",
  "ebay_query": "Pokemon Chinese Umbreon ex 217/208 CSV9.5C",
  "cardmarket_query": "Umbreon ex CSV9.5C 217",
  "pricecharting_query": "Pokemon Chinese Umbreon ex 217",
  "image_urls": []
}
```

Puis lancez localement (Python 3.11+) ou via l'onglet **Actions → Run workflow** sur GitHub :

```bash
# Exécuter les tests unitaires
python -m unittest discover -s tests -v

# Tester le pipeline hors-ligne sans modifier data.json
python -m scripts.main --dry-run

# Mettre à jour data.json et les visuels
python -m scripts.main
```
