/* ==========================================================================
   [PKM] XYNO — Arbitrage Pokémon S-Chinese (Shanghai)
   Vanilla JS ES6+, Zero CDN, Offline-First PWA, XSS-Safe
   ========================================================================== */

(() => {
  'use strict';

  const STORAGE_PURCHASES_KEY = 'pkm_sh_purchases_v1';
  const STORAGE_DATA_CACHE_KEY = 'pkm_sh_data_cache_v1';
  const IS_PRO_MODE = new URLSearchParams(window.location.search).get('pro') === '1';

  const POKECARDEX_SET_MAP = {
    '151C': '151C',
    '30TH-P': '30THP',
    'CBB2C': 'CBB2C',
    'CBB3C': 'CBB3C',
    'CBB7C': 'CBB7C',
    'CS4AC': 'CS4AC',
    'CS4BC': 'CS4BC',
    'CS5BC': 'CS5BC',
    'CS6AC': 'CS6AC',
    'CS6BC': 'CS6BC',
    'CSV9.5C': 'CSV95C',
    'SV-P': 'SVP'
  };

  function getPokecardexUrl(card) {
    const code = String((card && card.set_code) || '').toUpperCase().trim();
    const slug = POKECARDEX_SET_MAP[code] || code.replace(/[^A-Z0-9]/g, '');
    return slug
      ? `https://www.pokecardex.com/series/chn/${encodeURIComponent(slug)}`
      : 'https://www.pokecardex.com/series?zone=chn';
  }
  const CUSTOMS_LIMIT_EUR = 430;
  const CUSTOMS_LIMIT_CENTS = 43000;
  const VAT_RATE = 0.20;
  const RESALE_FEE_RATE = 0.12;
  const DEFAULT_FX_EUR_CNY = 7.17;
  const DEFAULT_GRADING_COST_EUR = 28; // Coût moyen grading PSA + port A/R si non fourni par data.json

  const JIHUANSHE_IMAGES = {
    'cs6ac-raikou-v': './assets/jihuanshe/cs6ac-raikou-v.webp',
    'cs5bc-lucario-vstar': './assets/jihuanshe/cs5bc-lucario-vstar.webp',
    'cs5bc-suicune-v': './assets/jihuanshe/cs5bc-suicune-v.webp',
    'cs6ac-entei-v': './assets/jihuanshe/cs6ac-entei-v.webp',
    'cs6ac-zamazenta-v': './assets/jihuanshe/cs6ac-zamazenta-v.webp',
    'svp-001-pikachu-gym': './assets/jihuanshe/svp-001-pikachu-gym.webp',
    'cbb3c-15-ceruledge': './assets/jihuanshe/cbb3c-15-ceruledge.webp'
  };

  const FALLBACK_SPOTS = [
    {
      id: 'baimixiangxie',
      name: 'Baimixiangxie Hobby Street (百米香榭商业街)',
      name_cn: '百米香榭商业街',
      district: 'Huangpu',
      metro: "People's Square (Ligne 1/2/8, Sortie 14)",
      type: 'Hobby Mall & Singles Hub',
      address_cn: '上海市黄浦区广西北路248号 百米香榭商业街',
      address_en: '248 Guangxi North Road, Huangpu (incl. JE Pokemon Cards 208/212)',
      lat: 31.2392,
      lng: 121.4744,
      maps_query: '百米香榭商业街 上海市黄浦区广西北路248号',
      highlights: 'Épicentre TCG de Shanghai : concentration de boutiques spécialisées singles S-Chinese (notamment JE Pokemon Cards 208/212), slabs PSA/CCIC et vitrines de dépôt-vente.',
      negotiation_tip: 'Négociation directe possible (-5% à -12% via Alipay/WeChat Pay sur achats groupés de singles raw).'
    },
    {
      id: 'm3-card-club',
      name: 'M3 Card Club',
      name_cn: 'M3 Card Club',
      district: "Jing'an",
      metro: 'Zhongxing Road (Ligne 8)',
      type: 'Card Club & High-End Singles',
      address_cn: '上海市静安区宝昌路825-1号 M3 Card Club',
      address_en: "825-1 Baochang Road, Jing'an",
      lat: 31.2528,
      lng: 121.4651,
      maps_query: '上海市静安区宝昌路825-1号 M3 Card Club',
      highlights: 'Club spécialisé fréquenté par les collectionneurs et graders shanghaïens : belles vitrines Alt Art, 151 Collect exclusives et cartes raw triées.',
      negotiation_tip: 'Inspecter le centrage et le whitening sous lampe avant achat pour maximiser le hit rate PSA 10.'
    },
    {
      id: 'bailian-zx',
      name: 'Bailian ZX Creative Arena (百联ZX创趣场)',
      name_cn: '百联ZX创趣场',
      district: 'Huangpu',
      metro: 'East Nanjing Road (Ligne 2/10)',
      type: 'ACG Flagship Mall',
      address_cn: '上海市黄浦区南京东路340-372号 百联ZX创趣场',
      address_en: '340-372 Nanjing Road East, Huangpu',
      lat: 31.2389,
      lng: 121.4831,
      maps_query: '百联ZX创趣场 上海市黄浦区南京东路340号',
      highlights: 'Centre commercial 100% ACG sur Nanjing Road East (à 10 min à pied de Baimixiangxie). Plusieurs étages avec corners TCG, vitrines singles premium et mystery packs.',
      negotiation_tip: "Loyers élevés = prix affichés souvent +10-15% au-dessus de Baimixiangxie ; toujours vérifier le plafond d'achat ¥ avant de payer."
    },
    {
      id: 'jingan-joy-city',
      name: "Jing'an Joy City (上海静安大悦城)",
      name_cn: '上海静安大悦城',
      district: "Jing'an",
      metro: 'Qufu Road (Ligne 8/12)',
      type: 'ACG Mall & Collectibles',
      address_cn: '上海市静安区西藏北路166号 上海静安大悦城',
      address_en: "166 Xizang North Road, Jing'an",
      lat: 31.2444,
      lng: 121.4724,
      maps_query: '上海静安大悦城 上海市静安区西藏北路166号',
      highlights: '',
      negotiation_tip: ''
    },
    {
      id: 'global-harbor',
      name: 'Global Harbor (上海环球港)',
      name_cn: '上海环球港',
      district: 'Putuo',
      metro: 'Jinshajiang Road (Ligne 3/4/13)',
      type: 'Mega Mall & Pop-ups',
      address_cn: '上海市普陀区中山北路3300号 上海环球港',
      address_en: '3300 North Zhongshan Road, Putuo',
      lat: 31.2342,
      lng: 121.4079,
      maps_query: '上海环球港 上海市普陀区中山北路3300号',
      highlights: '',
      negotiation_tip: ''
    },
    {
      id: 'cloud-nine-gym',
      name: 'Pokémon Card Gym – Cloud Nine / Longemont (龙之梦)',
      name_cn: '龙之梦宝可梦卡牌道馆',
      district: 'Changning',
      metro: 'Zhongshan Park (Ligne 2/3/4)',
      type: 'Official Pokémon Card Gym',
      address_cn: '上海市长宁区长宁路1018号 龙之梦城市生活中心3楼红中庭 宝可梦卡牌道馆',
      address_en: '3F Red Atrium, 1018 Changning Road',
      lat: 31.2218,
      lng: 121.4172,
      maps_query: '龙之梦城市生活中心 上海市长宁区长宁路1018号',
      highlights: 'Gym officiel Pokémon Shanghai (3F Red Atrium) : événements officiels, promos Gym SV-P, produits scellés au MSRP et communauté locale active pour échanges/achats.',
      negotiation_tip: "Prix fixes en caisse officielle ; excellentes opportunités d'échanges/achats avec les joueurs autour des tables."
    },
    {
      id: 'wujiaochang-wanda',
      name: 'Pokémon Card Gym – Wujiaochang Wanda (五角场万达)',
      name_cn: '五角场万达宝可梦卡牌道馆',
      district: 'Yangpu',
      metro: 'Wujiaochang (Ligne 10)',
      type: 'Official Pokémon Card Gym',
      address_cn: '上海市杨浦区淞沪路77号 五角场万达广场B1层 宝可梦卡牌道馆',
      address_en: 'B1, 77 Songhu Road, Yangpu',
      lat: 31.3036,
      lng: 121.5144,
      maps_query: '五角场万达广场 上海市杨浦区淞沪路77号',
      highlights: 'Second grand Gym officiel de Shanghai (niveau B1), quartier universitaire Fudan/Tongji : forte rotation de promos Gym Battle et tournois quotidiens.',
      negotiation_tip: 'Idéal pour sourcer des promos Gym SV-P fraîches et des cartes Gem Pack auprès des joueurs locaux.'
    }
  ];

  // =========================================================================
  // ÉTAT GLOBAL
  // =========================================================================
  const state = {
    fxRate: DEFAULT_FX_EUR_CNY,
    updatedAtShanghai: '--',
    cards: [],
    cardsById: new Map(),
    spots: FALLBACK_SPOTS,
    purchases: [],

    activeTab: 'catalogue',
    searchQuery: '',
    activeFilter: 'all',
    sortBy: 'default',

    // Deal Checker (onglet Check)
    checkCardId: null,
    checkMode: 'raw',
    checkAskCny: '',

    // Modale Fiche Carte
    modalCardId: null,
    miniCheckMode: 'raw',
    miniCheckAskCny: '',

    // Modale Achat
    purchaseMode: 'raw',

    toastTimer: null
  };

  // =========================================================================
  // SÉCURITÉ & UTILITAIRES DE FORMATAGE
  // =========================================================================
  function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeExternalUrl(url) {
    if (typeof url !== 'string') return '#';
    const trimmed = url.trim();
    if (/^https?:\/\//i.test(trimmed)) return trimmed;
    return '#';
  }

  function safeLocalImagePath(path, fallbackId) {
    const fallback = `./assets/cards/${encodeURIComponent(fallbackId || 'placeholder')}.svg`;
    if (typeof path !== 'string' || !path.trim()) return fallback;
    const clean = path.trim();
    // Autorise uniquement les chemins locaux relatifs (zéro hotlink externe Chine/GFW)
    if (/^https?:\/\//i.test(clean) || clean.startsWith('//') || clean.startsWith('javascript:')) {
      return fallback;
    }
    return clean.startsWith('./') || clean.startsWith('/') ? clean : `./${clean}`;
  }

  function normalizeText(str) {
    if (!str) return '';
    return String(str)
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  }

  function toNum(v, fallback = 0) {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  }

  function parseDecimalInput(raw) {
    if (typeof raw !== 'string') return NaN;
    const cleaned = raw.replace(/\s+/g, '').replace(',', '.');
    if (!cleaned) return NaN;
    const num = Number(cleaned);
    return Number.isFinite(num) && num >= 0 ? num : NaN;
  }

  function fmtEur(val, decimals = 0) {
    if (!Number.isFinite(val)) return '-- €';
    const opts = decimals > 0
      ? { minimumFractionDigits: decimals, maximumFractionDigits: decimals }
      : { maximumFractionDigits: 0 };
    return `${val.toLocaleString('fr-FR', opts)} €`;
  }

  function fmtCny(val) {
    if (!Number.isFinite(val)) return '-- ¥';
    return `${Math.round(val).toLocaleString('fr-FR')} ¥`;
  }

  function fmtCompactDate(rawStr) {
    if (!rawStr) return 'MAJ --';
    const s = String(rawStr).trim();
    // Ex: "2026-12-23 10:39 CST" ou ISO -> format compact "23/12 10:39"
    const m = s.match(/(\d{4})-(\d{2})-(\d{2})[T\s](\d{2}):(\d{2})/);
    if (m) {
      return `MAJ ${m[3]}/${m[2]} ${m[4]}:${m[5]}`;
    }
    return s.length > 18 ? s.slice(0, 18) : s;
  }

  function showToast(message) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = message;
    el.classList.remove('hidden');
    if (state.toastTimer) clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      el.classList.add('hidden');
    }, 2200);
  }

  async function copyToClipboard(text, successMsg) {
    const str = String(text || '');
    if (!str) return false;

    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(str);
        showToast(successMsg || 'Copié !');
        return true;
      }
    } catch (_) {
      // Fallback textarea pour iOS Safari / HTTP local
    }

    try {
      const ta = document.createElement('textarea');
      ta.value = str;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '-9999px';
      ta.style.left = '-9999px';
      ta.style.fontSize = '16px';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, str.length);
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      if (ok) {
        showToast(successMsg || 'Copié !');
        return true;
      }
    } catch (_) {
      // ignore
    }

    showToast('Copie impossible — sélectionnez le texte');
    return false;
  }

  // =========================================================================
  // NORMALISATION DU SCHÉMA DATA.JSON (ROBUSTE & RÉTROCOMPATIBLE)
  // =========================================================================
  function extractFxRate(data) {
    if (!data || typeof data !== 'object') return DEFAULT_FX_EUR_CNY;
    const candidates = [
      data.fx && data.fx.EUR_CNY,
      data.fx && data.fx.eur_cny,
      data.fx_rate && data.fx_rate.EUR_CNY,
      data.fx_rate,
      data.eur_cny,
      data.EUR_CNY,
      data.fx_fallback && data.fx_fallback.EUR_CNY
    ];
    for (const c of candidates) {
      const n = Number(c);
      if (Number.isFinite(n) && n > 1 && n < 20) return n;
    }
    return DEFAULT_FX_EUR_CNY;
  }

  function normalizeCard(raw, fxRate) {
    const id = String(raw.id || 'unknown');
    const rawEur = toNum(raw.raw_eur ?? raw.fallback_raw_eur ?? raw.prices?.raw_eur, 0);
    const psa10Eur = toNum(raw.psa10_eur ?? raw.fallback_psa10_eur ?? raw.prices?.psa10_eur, 0);
    const rawCny = toNum(raw.raw_cny, Math.round(rawEur * fxRate));
    const psa10Cny = toNum(raw.psa10_cny, Math.round(psa10Eur * fxRate));

    // Max buy CNY (-30 % net) : priorité au champ data.json exact, sinon formule cohérente Carbon
    const computedMaxBuyRaw = Math.floor(rawEur * (1 - RESALE_FEE_RATE) * 0.70 * fxRate);
    const maxBuyCny = toNum(raw.max_buy_cny, computedMaxBuyRaw);
    const computedMaxBuyPsa10 = Math.floor(psa10Eur * (1 - RESALE_FEE_RATE) * 0.70 * fxRate);
    const psa10MaxBuyCny = toNum(raw.psa10_max_buy_cny, computedMaxBuyPsa10);

    const psaMultiplier = toNum(
      raw.psa10_multiplier ?? raw.psa_multiplier ?? raw.psa10?.multiplier,
      rawEur > 0 ? +(psa10Eur / rawEur).toFixed(2) : 0
    );

    const gradingCostEur = toNum(raw.psa10_grading_cost_eur ?? raw.psa10?.grading_cost_eur, DEFAULT_GRADING_COST_EUR);
    const psa10EvEur = toNum(
      raw.psa10_ev_net_eur ?? raw.psa10_ev_eur ?? raw.psa10?.ev_eur ?? raw.psa10_net_ev_eur,
      Math.round(psa10Eur * (1 - RESALE_FEE_RATE) - gradingCostEur)
    );
    const psa10ProfitEur = toNum(
      raw.psa10_expected_profit_eur ?? raw.psa10_profit_eur ?? raw.psa10_net_profit_eur ?? raw.psa10?.net_profit_eur,
      Math.round(psa10EvEur - rawEur)
    );

    const psa10Profitable = typeof raw.psa10_profitable === 'boolean'
      ? raw.psa10_profitable
      : typeof raw.is_psa10_profitable === 'boolean'
        ? raw.is_psa10_profitable
        : (psaMultiplier >= 2.0 && psa10ProfitEur > 20);

    const tags = Array.isArray(raw.tags) ? raw.tags.map(String) : [];
    const undervaluedNote = typeof raw.undervalued_note === 'string' ? raw.undervalued_note.trim() : '';
    const isUndervalued = Boolean(
      raw.is_undervalued ||
      raw.undervalued ||
      raw.is_discovery ||
      undervaluedNote ||
      tags.some((t) => normalizeText(t).includes('sous-cot'))
    );

    const fallbackImage = safeLocalImagePath(raw.fallback_image || `./assets/cards/${id}.svg`, id);
    const image = safeLocalImagePath(raw.image || fallbackImage, id);

    // Sources (eBay, Cardmarket, PriceCharting)
    const src = raw.sources || {};
    const ebay = src.ebay || raw.ebay || {};
    const cm = src.cardmarket || raw.cardmarket || {};
    const pc = src.pricecharting || raw.pricecharting || {};

    const refText = String(raw.reference || raw.ref || `${raw.set_code || ''} ${raw.card_number || ''}`.trim());
    const searchQuery = String(
      raw.search_query ||
      `${refText} ${raw.name_en || ''} S-Chinese Pokemon`.trim()
    );

    const ebayQuery = raw.ebay_query || searchQuery;
    const cmQuery = raw.cardmarket_query || `${raw.name_en || ''} ${raw.set_code || ''}`.trim();
    const pcQuery = raw.pricecharting_query || searchQuery;

    const links = raw.links || raw.urls || {};
    const ebayUrl = safeExternalUrl(
      links.ebay_sold || links.ebay || ebay.url ||
      `https://www.ebay.com/sch/i.html?_nkw=${encodeURIComponent(ebayQuery)}&LH_Sold=1&LH_Complete=1`
    );
    const cmUrl = safeExternalUrl(
      links.cardmarket || cm.url ||
      `https://www.cardmarket.com/en/Pokemon/Products/Search?searchString=${encodeURIComponent(cmQuery)}`
    );
    const pcUrl = safeExternalUrl(
      links.pricecharting || pc.url ||
      `https://www.pricecharting.com/search-products?q=${encodeURIComponent(pcQuery)}&type=prices`
    );

    const liquidityRaw = typeof raw.liquidity === 'object' && raw.liquidity !== null
      ? (raw.liquidity.label || raw.liquidity.level || 'Moyenne')
      : (raw.liquidity || 'Moyenne');

    return {
      id,
      name_fr: String(raw.name_fr || raw.name_en || id),
      name_en: String(raw.name_en || raw.name_fr || id),
      name_cn: String(raw.name_cn || ''),
      set_name: String(raw.set_name || ''),
      set_code: String(raw.set_code || ''),
      card_number: String(raw.card_number || ''),
      reference: refText,
      category: String(raw.category || ''),
      rarity: String(raw.rarity || ''),
      tags,
      image,
      fallback_image: fallbackImage,

      raw_eur: rawEur,
      raw_cny: rawCny,
      max_buy_cny: maxBuyCny,

      psa10_eur: psa10Eur,
      psa10_cny: psa10Cny,
      psa10_max_buy_cny: psa10MaxBuyCny,
      psa10_multiplier: psaMultiplier,
      psa10_ev_eur: psa10EvEur,
      psa10_profit_eur: psa10ProfitEur,
      psa10_profitable: psa10Profitable,

      liquidity: String(liquidityRaw),
      undervalued_note: undervaluedNote,
      is_undervalued: isUndervalued,

      sources: {
        ebay_raw_median_eur: src.ebay_sold_raw_eur ?? ebay.raw_median_eur ?? ebay.raw_eur ?? raw.ebay_raw_eur ?? null,
        ebay_raw_count: src.ebay_count_raw ?? ebay.raw_count ?? ebay.raw_sales ?? raw.sales_analyzed ?? null,
        ebay_psa10_median_eur: src.ebay_sold_psa10_eur ?? ebay.psa10_median_eur ?? ebay.psa10_eur ?? raw.ebay_psa10_eur ?? null,
        ebay_psa10_count: src.ebay_count_psa10 ?? ebay.psa10_count ?? ebay.psa10_sales ?? null,
        cm_trend_30d_eur: src.cardmarket_trend_30d_eur ?? cm.trend_30d_eur ?? cm.avg30_eur ?? cm.trend_eur ?? raw.cardmarket_trend_eur ?? null,
        cm_avg_7d_eur: src.cardmarket_avg_7d_eur ?? cm.avg_7d_eur ?? cm.avg7_eur ?? null,
        cm_low_eu_nm_eur: src.cardmarket_low_nm_eur ?? cm.low_eu_nm_eur ?? cm.from_eur ?? cm.low_eur ?? null,
        pc_raw_eur: src.pricecharting_raw_eur ?? pc.raw_eur ?? pc.loose_eur ?? raw.pricecharting_raw_eur ?? null,
        pc_psa10_eur: src.pricecharting_psa10_eur ?? pc.psa10_eur ?? pc.graded_10_eur ?? raw.pricecharting_psa10_eur ?? null,
        outliers_removed: raw.outliers_removed ?? src.outliers_removed ?? ebay.outliers_removed ?? 0,
        updated_at: raw.updated_at_shanghai || raw.updated_at || null
      },

      search_query: searchQuery,
      links: {
        ebay: ebayUrl,
        cardmarket: cmUrl,
        pricecharting: pcUrl
      },

      _searchBlob: normalizeText([
        raw.name_fr,
        raw.name_en,
        raw.name_cn,
        refText,
        raw.set_code,
        raw.set_name,
        raw.category,
        raw.rarity,
        tags.join(' ')
      ].join(' '))
    };
  }

  // =========================================================================
  // LOGIQUE MÉTIER 1 : DEAL CHECKER (IDENTIQUE CARBON)
  // =========================================================================
  function evaluateDeal(card, mode, askCny) {
    const resaleEur = mode === 'psa10' ? card.psa10_eur : card.raw_eur;
    const fx = state.fxRate || DEFAULT_FX_EUR_CNY;
    const buyEur = askCny / fx;
    const feesEur = resaleEur * RESALE_FEE_RATE;
    const netProceedsEur = resaleEur * (1 - RESALE_FEE_RATE);
    const netProfitEur = netProceedsEur - buyEur;
    const netMarginPct = netProceedsEur > 0 ? (netProfitEur / netProceedsEur) * 100 : -100;

    // Prix cible CNY pour 30 % de marge nette (et seuil 15 %)
    const targetBuyEur30 = netProceedsEur * 0.70;
    const targetCny30 = Math.max(0, Math.floor(targetBuyEur30 * fx));
    const maxNegoCny15 = Math.max(0, Math.floor(netProceedsEur * 0.85 * fx));

    let verdictCode = 'pass';
    let verdictText = '🔴 PASSER';
    if (netMarginPct >= 30) {
      verdictCode = 'buy';
      verdictText = '🟢 ACHAT VALIDÉ';
    } else if (netMarginPct >= 15) {
      verdictCode = 'nego';
      verdictText = '🟠 À NÉGOCIER';
    }

    return {
      mode,
      askCny,
      buyEur,
      resaleEur,
      feesEur,
      netProceedsEur,
      netProfitEur,
      netMarginPct,
      targetCny30,
      maxNegoCny15,
      verdictCode,
      verdictText
    };
  }

  // =========================================================================
  // LOGIQUE MÉTIER 2 : FRANCHISE DOUANIÈRE 430 € (DP ARTICLES INDIVISIBLES)
  // =========================================================================
  function computeCustomsSummary(purchases, fxRate) {
    const fx = fxRate || DEFAULT_FX_EUR_CNY;
    const itemsWithMeta = purchases.map((p) => {
      const cny = toNum(p.price_cny, 0);
      const eur = cny / fx;
      const cents = Math.max(0, Math.round(eur * 100));
      return {
        ...p,
        eur,
        cents,
        customsStatus: 'exempt' // 'exempt' | 'taxed' | 'indivisible'
      };
    });

    const eligibleIndices = [];
    let totalCny = 0;
    let totalCents = 0;
    let eligibleSumCents = 0;

    itemsWithMeta.forEach((item, idx) => {
      totalCny += toNum(item.price_cny, 0);
      totalCents += item.cents;
      if (item.cents > CUSTOMS_LIMIT_CENTS) {
        // Article unique > 430 € : indivisible, taxé sur sa valeur totale
        item.customsStatus = 'indivisible';
      } else {
        eligibleIndices.push(idx);
        eligibleSumCents += item.cents;
      }
    });

    let exemptCents = 0;

    if (eligibleSumCents <= CUSTOMS_LIMIT_CENTS) {
      // Tous les articles <= 430 € tiennent ensemble sous la franchise
      exemptCents = eligibleSumCents;
      eligibleIndices.forEach((idx) => {
        itemsWithMeta[idx].customsStatus = 'exempt';
      });
    } else {
      // 0/1 Knapsack DP en centimes : sous-ensemble optimal <= 43000 centimes
      const dp = new Int16Array(CUSTOMS_LIMIT_CENTS + 1);
      dp.fill(-1);
      dp[0] = -2; // Sentinelle somme 0 atteignable

      let bestSum = 0;
      for (let i = 0; i < eligibleIndices.length; i++) {
        const itemIdx = eligibleIndices[i];
        const w = itemsWithMeta[itemIdx].cents;
        if (w <= 0) continue;
        for (let s = CUSTOMS_LIMIT_CENTS; s >= w; s--) {
          if (dp[s] === -1 && dp[s - w] !== -1) {
            dp[s] = itemIdx;
            if (s > bestSum) bestSum = s;
          }
        }
      }

      // Backtrack du sous-ensemble exonéré optimal
      const exemptSet = new Set();
      let cur = bestSum;
      while (cur > 0) {
        const chosenIdx = dp[cur];
        if (chosenIdx < 0) break;
        exemptSet.add(chosenIdx);
        cur -= itemsWithMeta[chosenIdx].cents;
      }

      exemptCents = bestSum;
      eligibleIndices.forEach((idx) => {
        if (itemsWithMeta[idx].cents === 0 || exemptSet.has(idx)) {
          itemsWithMeta[idx].customsStatus = 'exempt';
        } else {
          itemsWithMeta[idx].customsStatus = 'taxed';
        }
      });
    }

    const taxableCents = Math.max(0, totalCents - exemptCents);
    const totalEur = totalCents / 100;
    const exemptEur = exemptCents / 100;
    const taxableEur = taxableCents / 100;
    const vatEur = taxableEur * VAT_RATE;
    const totalWithVatEur = totalEur + vatEur;
    const progressPct = (totalEur / CUSTOMS_LIMIT_EUR) * 100;

    return {
      count: itemsWithMeta.length,
      totalCny,
      totalEur,
      exemptEur,
      taxableEur,
      vatEur,
      totalWithVatEur,
      progressPct,
      isOver: totalEur > CUSTOMS_LIMIT_EUR || vatEur > 0,
      isWarn: totalEur <= CUSTOMS_LIMIT_EUR && vatEur === 0 && progressPct > 85,
      items: itemsWithMeta
    };
  }

  // =========================================================================
  // PERSISTANCE LOCALSTORAGE
  // =========================================================================
  function loadPurchases() {
    try {
      const raw = localStorage.getItem(STORAGE_PURCHASES_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return [];
      return parsed.filter((p) => p && typeof p === 'object' && p.id && p.card_id);
    } catch (_) {
      return [];
    }
  }

  function savePurchases() {
    try {
      localStorage.setItem(STORAGE_PURCHASES_KEY, JSON.stringify(state.purchases));
    } catch (_) {
      showToast('Stockage local plein (iOS)');
    }
  }

  // =========================================================================
  // CHARGEMENT DATA.JSON (NETWORK + CACHE LOCAL FALLBACK)
  // =========================================================================
  async function loadData() {
    let payload = null;
    try {
      const res = await fetch('./data.json', { cache: 'no-cache' });
      if (res.ok) {
        payload = await res.json();
        try {
          localStorage.setItem(STORAGE_DATA_CACHE_KEY, JSON.stringify(payload));
        } catch (_) {
          // ignore quota error
        }
      }
    } catch (_) {
      // Hors-ligne ou timeout : fallback localStorage
    }

    if (!payload) {
      try {
        const cached = localStorage.getItem(STORAGE_DATA_CACHE_KEY);
        if (cached) payload = JSON.parse(cached);
      } catch (_) {
        // ignore
      }
    }

    if (!payload) {
      // Dernier secours : tentative watchlist.json si data.json pas encore généré
      try {
        const resWl = await fetch('./watchlist.json');
        if (resWl.ok) payload = await resWl.json();
      } catch (_) {
        // ignore
      }
    }

    if (!payload || !Array.isArray(payload.cards)) {
      document.getElementById('catalogue-count').textContent = 'Données indisponibles';
      document.getElementById('cards-grid').innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <p class="empty-title">Impossible de charger data.json</p>
          <p class="empty-sub">Vérifiez votre connexion initiale pour mettre les cotes en cache hors-ligne.</p>
          <button type="button" class="btn btn-primary" id="retry-load-btn">Réessayer</button>
        </div>
      `;
      const retryBtn = document.getElementById('retry-load-btn');
      if (retryBtn) retryBtn.addEventListener('click', () => loadData());
      return;
    }

    state.fxRate = extractFxRate(payload);
    state.updatedAtShanghai = payload.updated_at_shanghai || payload.updated_at || '--';
    state.cards = payload.cards.map((c) => normalizeCard(c, state.fxRate));
    state.cardsById = new Map(state.cards.map((c) => [c.id, c]));
    const fallbackSpotsById = new Map(FALLBACK_SPOTS.map((s) => [s.id, s]));
    state.spots = Array.isArray(payload.spots) && payload.spots.length > 0
      ? payload.spots.map((s) => ({ ...(fallbackSpotsById.get(s.id) || {}), ...s }))
      : FALLBACK_SPOTS;

    if (!state.checkCardId && state.cards.length > 0) {
      state.checkCardId = state.cards[0].id;
    }

    renderHeaderMeta();
    renderCustomsUI();
    renderCatalogue();
    populateCardSelectors();
    renderCheckView();
    renderSpots();
  }

  // =========================================================================
  // RENDU HEADER & BARRE FRANCHISE 430 €
  // =========================================================================
  function updateNetworkIndicator() {
    const pill = document.getElementById('net-status');
    const lbl = document.getElementById('net-label');
    if (!pill || !lbl) return;
    const online = navigator.onLine !== false;
    pill.classList.toggle('offline', !online);
    lbl.textContent = online ? 'En ligne' : 'Hors-ligne';
  }

  function renderHeaderMeta() {
    const rateEl = document.getElementById('header-fx-rate');
    const dateEl = document.getElementById('header-updated-at');
    if (rateEl) rateEl.textContent = `1 € = ${state.fxRate.toFixed(2)} ¥`;
    if (dateEl) dateEl.textContent = fmtCompactDate(state.updatedAtShanghai);
  }

  function renderCustomsUI() {
    if (!document.getElementById('header-customs-btn') && !document.getElementById('douane-summary-panel')) {
      return;
    }
    const summary = computeCustomsSummary(state.purchases, state.fxRate);

    // 1. Header progress bar
    const btn = document.getElementById('header-customs-btn');
    const valuesEl = document.getElementById('header-customs-values');
    const fillEl = document.getElementById('header-customs-fill');
    const alertEl = document.getElementById('header-customs-alert');

    if (valuesEl) {
      valuesEl.innerHTML = `
        <span class="cny-val">${escapeHtml(fmtCny(summary.totalCny))}</span>
        <span class="sep">·</span>
        <span class="eur-val">${escapeHtml(fmtEur(summary.totalEur, summary.totalEur > 0 ? 1 : 0))} / 430 €</span>
      `;
    }

    if (fillEl) {
      const widthPct = Math.min(100, Math.max(0, summary.progressPct));
      fillEl.style.width = `${widthPct.toFixed(1)}%`;
      fillEl.classList.toggle('warn', summary.isWarn);
      fillEl.classList.toggle('over', summary.isOver);
    }

    if (btn) {
      btn.classList.toggle('state-warn', summary.isWarn);
      btn.classList.toggle('state-over', summary.isOver);
    }

    if (alertEl) {
      if (summary.isOver) {
        alertEl.classList.remove('hidden');
        alertEl.innerHTML = `
          <span><strong>TVA 20 % est. : ${escapeHtml(fmtEur(summary.vatEur, 2))}</strong> (base ${escapeHtml(fmtEur(summary.taxableEur, 2))})</span>
          <span>Gardez reçus &amp; captures Alipay/WeChat</span>
        `;
      } else {
        alertEl.classList.add('hidden');
        alertEl.innerHTML = '';
      }
    }

    // 2. Badge bottom nav Douane
    const navBadge = document.getElementById('nav-douane-badge');
    if (navBadge) {
      if (summary.count > 0) {
        navBadge.textContent = String(summary.count);
        navBadge.classList.remove('hidden');
        navBadge.classList.toggle('over', summary.isOver);
      } else {
        navBadge.classList.add('hidden');
      }
    }

    // 3. Onglet Douane
    renderDouaneView(summary);
  }

  // =========================================================================
  // ONGLET 1 : CATALOGUE
  // =========================================================================
  function matchesFilter(card, filterKey) {
    const catNorm = normalizeText(`${card.category} ${card.set_name} ${card.set_code} ${card.tags.join(' ')}`);
    switch (filterKey) {
      case 'priority':
        return card.tags.some((t) => normalizeText(t) === 'prioritaire');
      case 'promo':
        return card.category === 'Promo' || card.set_code.toUpperCase() === 'SV-P';
      case 'budget':
        return card.max_buy_cny > 0 && card.max_buy_cny < 500;
      case 'gempack':
        return catNorm.includes('gem pack') || card.set_code.toUpperCase().startsWith('CBB');
      case '151':
        return catNorm.includes('151 collect') || card.set_code.toUpperCase() === '151C';
      case '30th':
        return catNorm.includes('30th') || card.set_code.toUpperCase().includes('30TH');
      case 'psa10':
        return card.psa10_profitable;
      case 'undervalued':
        return card.is_undervalued;
      default:
        return true;
    }
  }

  function getFilteredCards() {
    const q = normalizeText(state.searchQuery.trim());
    let list = state.cards.filter((card) => {
      if (!matchesFilter(card, state.activeFilter)) return false;
      if (q && !card._searchBlob.includes(q)) return false;
      return true;
    });

    if (state.sortBy !== 'default') {
      list = [...list];
      if (state.sortBy === 'max_buy_desc') list.sort((a, b) => b.max_buy_cny - a.max_buy_cny);
      else if (state.sortBy === 'max_buy_asc') list.sort((a, b) => a.max_buy_cny - b.max_buy_cny);
      else if (state.sortBy === 'psa_mult_desc') list.sort((a, b) => b.psa10_multiplier - a.psa10_multiplier);
      else if (state.sortBy === 'raw_eur_desc') list.sort((a, b) => b.raw_eur - a.raw_eur);
    }

    return list;
  }

  function renderCatalogue() {
    const grid = document.getElementById('cards-grid');
    const emptyEl = document.getElementById('catalogue-empty');
    const countEl = document.getElementById('catalogue-count');
    if (!grid) return;

    const list = getFilteredCards();
    if (countEl) {
      countEl.textContent = `${list.length} / ${state.cards.length} cartes`;
    }

    if (list.length === 0) {
      grid.innerHTML = '';
      if (emptyEl) emptyEl.classList.remove('hidden');
      return;
    }

    if (emptyEl) emptyEl.classList.add('hidden');

    grid.innerHTML = list.map((card) => {
      const badges = [];
      if (card.rarity) {
        badges.push(`<span class="chip chip-rarity">${escapeHtml(card.rarity)}</span>`);
      }
      if (card.is_undervalued) {
        badges.push('<span class="chip chip-undervalued">Sous-cotée</span>');
      }
      if (card.psa10_profitable) {
        badges.push('<span class="chip chip-psa">PSA 10+</span>');
      }

      return `
        <article class="card-tile" data-card-id="${escapeHtml(card.id)}">
          <button type="button" class="card-tile-tap" data-open-card="${escapeHtml(card.id)}" aria-label="Ouvrir la fiche ${escapeHtml(card.name_fr)}">
            <div class="card-art-wrap">
              <img
                class="card-art-img js-card-img"
                src="${escapeHtml(card.image)}"
                data-fallback="${escapeHtml(card.fallback_image)}"
                alt="${escapeHtml(card.name_fr)} (${escapeHtml(card.reference)})"
                loading="lazy"
                decoding="async"
              >
              <div class="card-badges-top">${badges.join('')}</div>
            </div>
            <div class="card-info">
              <div class="card-ref-row">
                <span class="card-ref">${escapeHtml(card.reference)}</span>
              </div>
              <div class="card-name-fr">${escapeHtml(card.name_fr)}</div>
              <div class="card-pricing-box">
                <div class="card-prices-col">
                  ${IS_PRO_MODE ? `<span class="card-resale-eur">Revente ~${escapeHtml(fmtEur(card.raw_eur))}</span>` : ''}
                  <span class="card-max-buy-label">${IS_PRO_MODE ? 'Max achat (-30%)' : 'Budget max'}</span>
                  <span class="card-max-buy-cny">${escapeHtml(fmtCny(card.max_buy_cny))}</span>
                </div>
              </div>
            </div>
          </button>
        </article>
      `;
    }).join('');

    bindImageFallbacks(grid);
  }

  function bindImageFallbacks(root) {
    const imgs = root.querySelectorAll('img.js-card-img');
    imgs.forEach((img) => {
      img.addEventListener('error', () => {
        if (img.dataset.fallbackApplied === '1') return;
        img.dataset.fallbackApplied = '1';
        const fb = img.dataset.fallback;
        if (fb && img.getAttribute('src') !== fb) {
          img.src = fb;
        }
      });
    });
  }

  // =========================================================================
  // FICHE DÉTAILLÉE PAR CARTE (MODALE PLEIN ÉCRAN)
  // =========================================================================
  function getLiquidityBadgeClass(liq) {
    const norm = normalizeText(liq);
    if (norm.includes('elev')) return 'chip-liq-high';
    if (norm.includes('faib')) return 'chip-liq-low';
    return 'chip-liq-med';
  }

  function openCardModal(cardId) {
    const card = state.cardsById.get(cardId);
    if (!card) return;

    state.modalCardId = card.id;
    state.miniCheckMode = 'raw';
    state.miniCheckAskCny = '';

    const modal = document.getElementById('card-modal');
    const titleEl = document.getElementById('modal-card-title');
    const bodyEl = document.getElementById('card-modal-body');
    if (!modal || !bodyEl) return;

    if (titleEl) titleEl.textContent = card.name_fr;

    const src = card.sources;
    const sourceRows = [];
    if (src.ebay_raw_median_eur != null) {
      sourceRows.push({
        k: 'eBay Sold (Raw)',
        v: `${fmtEur(toNum(src.ebay_raw_median_eur))}${src.ebay_raw_count != null ? ` (${src.ebay_raw_count} ventes)` : ''}`
      });
    }
    if (src.ebay_psa10_median_eur != null) {
      sourceRows.push({
        k: 'eBay Sold (PSA 10)',
        v: `${fmtEur(toNum(src.ebay_psa10_median_eur))}${src.ebay_psa10_count != null ? ` (${src.ebay_psa10_count} ventes)` : ''}`
      });
    }
    if (src.cm_trend_30d_eur != null || src.cm_avg_7d_eur != null || src.cm_low_eu_nm_eur != null) {
      const cmTrend = src.cm_trend_30d_eur != null ? fmtEur(toNum(src.cm_trend_30d_eur)) : '--';
      const cmAvg7 = src.cm_avg_7d_eur != null ? fmtEur(toNum(src.cm_avg_7d_eur)) : '--';
      const cmLow = src.cm_low_eu_nm_eur != null ? fmtEur(toNum(src.cm_low_eu_nm_eur)) : '--';
      sourceRows.push({ k: 'Cardmarket (30j / 7j / NM)', v: `${cmTrend} / ${cmAvg7} / ${cmLow}` });
    }
    if (src.pc_raw_eur != null || src.pc_psa10_eur != null) {
      const pcText = `Raw ${src.pc_raw_eur != null ? fmtEur(toNum(src.pc_raw_eur)) : '--'} · PSA 10 ${src.pc_psa10_eur != null ? fmtEur(toNum(src.pc_psa10_eur)) : '--'}`;
      sourceRows.push({ k: 'PriceCharting', v: pcText });
    }
    if (sourceRows.length === 0) {
      sourceRows.push({ k: 'Source', v: 'Estimation marché (référence)' });
    }
    if (IS_PRO_MODE && (src.outliers_removed ?? 0) > 0) {
      sourceRows.push({ k: 'Outliers retirés', v: String(src.outliers_removed) });
    }
    const updatedLabel = src.updated_at || state.updatedAtShanghai || '--';
    sourceRows.push({ k: 'Dernière MAJ', v: updatedLabel });

    const pokecardexUrl = getPokecardexUrl(card);
    const profitClass = card.psa10_profit_eur > 0 ? 'pos' : 'neg';
    const maxBuyLbl = IS_PRO_MODE ? 'Max achat (-30%)' : 'Budget max';

    bodyEl.innerHTML = `
      <div class="detail-hero">
        <button type="button" class="detail-art-btn" id="detail-zoom-trigger" aria-label="Agrandir le visuel de la carte">
          <img
            class="detail-art-img js-card-img"
            src="${escapeHtml(card.image)}"
            data-fallback="${escapeHtml(card.fallback_image)}"
            alt="${escapeHtml(card.name_fr)}"
          >
          <span class="zoom-hint-badge">Zoom</span>
        </button>

        <div class="detail-head-info">
          <div class="detail-name-fr">${escapeHtml(card.name_fr)}</div>
          <div class="detail-name-en">${escapeHtml(card.name_en)}</div>
          ${card.name_cn ? `<div class="detail-name-cn">${escapeHtml(card.name_cn)}</div>` : ''}
          <span class="detail-ref-badge">${escapeHtml(card.reference)}</span>
          <div class="detail-badges-row">
            ${card.rarity ? `<span class="chip chip-rarity">${escapeHtml(card.rarity)}</span>` : ''}
            ${IS_PRO_MODE ? `
              <span class="chip ${getLiquidityBadgeClass(card.liquidity)}">Liquidité : ${escapeHtml(card.liquidity)}</span>
              ${card.psa10_profitable ? '<span class="chip chip-psa">PSA 10 rentable</span>' : ''}
              ${card.is_undervalued ? '<span class="chip chip-undervalued">Sous-cotée</span>' : ''}
            ` : ''}
          </div>
        </div>
      </div>

      <!-- Cotes / Budgets Raw & PSA 10 côte à côte -->
      <div class="price-compare-grid">
        <div class="price-card">
          <div class="price-card-head">Raw (Loose)</div>
          ${IS_PRO_MODE ? `
            <div class="price-main-eur">${escapeHtml(fmtEur(card.raw_eur))}</div>
            <div class="price-sub-cny">≈ ${escapeHtml(fmtCny(card.raw_cny))}</div>
            <div class="price-max-box">
              <div class="price-max-lbl">${maxBuyLbl}</div>
              <div class="price-max-val">${escapeHtml(fmtCny(card.max_buy_cny))}</div>
            </div>
          ` : `
            <div class="price-max-lbl">${maxBuyLbl}</div>
            <div class="price-max-val" style="font-size: 22px; margin-top: 2px;">${escapeHtml(fmtCny(card.max_buy_cny))}</div>
            <div class="price-sub-cny" style="margin-bottom: 0;">≈ ${escapeHtml(fmtEur(card.max_buy_eur))}</div>
          `}
        </div>

        <div class="price-card psa-card">
          <div class="price-card-head">PSA 10</div>
          ${IS_PRO_MODE ? `
            <div class="price-main-eur">${escapeHtml(fmtEur(card.psa10_eur))}</div>
            <div class="price-sub-cny">≈ ${escapeHtml(fmtCny(card.psa10_cny))}</div>
            <div class="price-max-box">
              <div class="price-max-lbl">${maxBuyLbl}</div>
              <div class="price-max-val">${escapeHtml(fmtCny(card.psa10_max_buy_cny))}</div>
            </div>
          ` : `
            <div class="price-max-lbl">${maxBuyLbl}</div>
            <div class="price-max-val" style="font-size: 22px; margin-top: 2px;">${escapeHtml(fmtCny(card.psa10_max_buy_cny))}</div>
            <div class="price-sub-cny" style="margin-bottom: 0;">≈ ${escapeHtml(fmtEur(card.psa10_max_buy_eur))}</div>
          `}
        </div>
      </div>

      ${IS_PRO_MODE && card.undervalued_note ? `
        <div class="undervalued-banner">
          <strong>Note Sous-cotée :</strong> ${escapeHtml(card.undervalued_note)}
        </div>
      ` : ''}

      ${IS_PRO_MODE ? `
      <!-- Grading PSA 10 : Multiplicateur, EV nette & Profit -->
      <div class="psa-ev-grid">
        <div class="ev-box">
          <div class="ev-lbl">Mult. PSA 10</div>
          <div class="ev-val" style="color: var(--psa-blue);">x${escapeHtml(card.psa10_multiplier.toFixed(2))}</div>
        </div>
        <div class="ev-box">
          <div class="ev-lbl">EV nette PSA 10</div>
          <div class="ev-val">${escapeHtml(fmtEur(card.psa10_ev_eur))}</div>
        </div>
        <div class="ev-box">
          <div class="ev-lbl">Profit grad. est.</div>
          <div class="ev-val ${profitClass}">${card.psa10_profit_eur >= 0 ? '+' : ''}${escapeHtml(fmtEur(card.psa10_profit_eur))}</div>
        </div>
      </div>
      ` : ''}

      <!-- Mini Check intégré dans la modale -->
      <div class="mini-checker-panel">
        <h3 class="sub-block-title">${IS_PRO_MODE ? 'Mini Deal Checker (en boutique)' : 'Vérifier un prix en ¥'}</h3>
        <div class="mini-checker-controls">
          <div class="segmented-control" id="mini-mode-toggle">
            <button type="button" class="seg-btn active" data-mode="raw">Raw</button>
            <button type="button" class="seg-btn" data-mode="psa10">PSA 10</button>
          </div>
          <div class="big-input-wrap" style="min-height: 46px; padding: 2px 10px;">
            <span class="currency-prefix" style="font-size: 18px;">¥</span>
            <input
              type="text"
              inputmode="decimal"
              pattern="[0-9.,]*"
              id="mini-ask-cny"
              class="big-num-input"
              style="font-size: 20px;"
              placeholder="Prix ¥"
              autocomplete="off"
            >
          </div>
        </div>
        <div class="mini-verdict-out" id="mini-verdict-out">
          <div class="verdict-placeholder" style="padding: 6px 0; font-size: 12px;">
            ${IS_PRO_MODE ? 'Tapez le prix vendeur en ¥ pour voir la marge nette (-12 % frais).' : 'Tapez le prix affiché en ¥ pour vérifier s’il rentre dans le budget.'}
          </div>
        </div>
      </div>

      ${IS_PRO_MODE ? `
      <!-- Détail des sources de marché -->
      <div class="sources-panel">
        <h3 class="sub-block-title">Sources &amp; Fraîcheur</h3>
        ${sourceRows.map((r) => `
          <div class="source-row">
            <span class="source-key">${escapeHtml(r.k)}</span>
            <span class="source-val">${escapeHtml(r.v)}</span>
          </div>
        `).join('')}
      </div>
      ` : ''}

      <!-- Boutons d'action -->
      <div class="modal-actions-grid">
        ${JIHUANSHE_IMAGES[card.id] ? '<button type="button" class="btn btn-primary btn-full" id="modal-jihuanshe-btn">Voir prix Chine (集换社) (azy c’est un peu bof ce module, faut que je revoit ca)</button>' : ''}
        <button type="button" class="btn btn-secondary" id="modal-copy-query-btn">Copier la recherche</button>
        <button type="button" class="btn btn-blue" id="modal-open-check-btn">Tester dans Check</button>
      </div>

      <!-- Liens externes de vérification -->
      <div class="ext-links-row">
        <a class="ext-link-btn" href="${escapeHtml(card.links.ebay)}" target="_blank" rel="noopener noreferrer">eBay Sold ↗</a>
        <a class="ext-link-btn" href="${escapeHtml(card.links.cardmarket)}" target="_blank" rel="noopener noreferrer">Cardmarket ↗</a>
        <a class="ext-link-btn" href="${escapeHtml(card.links.pricecharting)}" target="_blank" rel="noopener noreferrer">PriceCharting ↗</a>
        <a class="ext-link-btn" href="${escapeHtml(pokecardexUrl)}" target="_blank" rel="noopener noreferrer">Pokécardex ↗</a>
      </div>
    `;

    bindImageFallbacks(bodyEl);
    bindModalInnerEvents(card);

    modal.classList.remove('hidden');
    document.body.classList.add('modal-open');
    bodyEl.scrollTop = 0;
  }

  function bindModalInnerEvents(card) {
    const zoomBtn = document.getElementById('detail-zoom-trigger');
    if (zoomBtn) {
      zoomBtn.addEventListener('click', () => openZoomOverlay(card));
    }

    const jhsBtn = document.getElementById('modal-jihuanshe-btn');
    if (jhsBtn && JIHUANSHE_IMAGES[card.id]) {
      jhsBtn.addEventListener('click', () => {
        const overlay = document.getElementById('zoom-overlay');
        const img = document.getElementById('zoom-img');
        const caption = document.getElementById('zoom-caption');
        if (!overlay || !img) return;
        img.dataset.fallbackApplied = '1';
        img.src = JIHUANSHE_IMAGES[card.id];
        img.alt = `Jihuanshe — ${card.name_fr}`;
        if (caption) caption.textContent = `Cote Chine (集换社) — ${card.name_cn}`;
        overlay.classList.remove('hidden');
        document.body.classList.add('modal-open');
      });
    }

    const copyBtn = document.getElementById('modal-copy-query-btn');
    if (copyBtn) {
      copyBtn.addEventListener('click', () => {
        copyToClipboard(card.search_query, 'Recherche copiée !');
      });
    }

    const checkBtn = document.getElementById('modal-open-check-btn');
    if (checkBtn) {
      checkBtn.addEventListener('click', () => {
        const preAsk = state.miniCheckAskCny;
        const preMode = state.miniCheckMode;
        closeCardModal();
        state.checkCardId = card.id;
        state.checkMode = preMode;
        state.checkAskCny = preAsk;
        switchTab('check');
        syncCheckControls();
        renderCheckView();
      });
    }

    const addBtn = document.getElementById('modal-add-purchase-btn');
    if (addBtn) {
      addBtn.addEventListener('click', () => {
        const parsed = parseDecimalInput(state.miniCheckAskCny);
        const defaultPrice = Number.isFinite(parsed) && parsed > 0 ? Math.round(parsed) : '';
        openPurchaseModal({
          cardId: card.id,
          mode: state.miniCheckMode,
          priceCny: defaultPrice
        });
      });
    }

    const miniToggle = document.getElementById('mini-mode-toggle');
    const miniInput = document.getElementById('mini-ask-cny');
    if (miniToggle) {
      miniToggle.querySelectorAll('.seg-btn').forEach((b) => {
        b.addEventListener('click', () => {
          state.miniCheckMode = b.dataset.mode === 'psa10' ? 'psa10' : 'raw';
          miniToggle.querySelectorAll('.seg-btn').forEach((x) => {
            x.classList.toggle('active', x.dataset.mode === state.miniCheckMode);
          });
          renderMiniChecker(card);
        });
      });
    }
    if (miniInput) {
      miniInput.addEventListener('input', () => {
        state.miniCheckAskCny = miniInput.value;
        renderMiniChecker(card);
      });
    }
  }

  function renderMiniChecker(card) {
    const out = document.getElementById('mini-verdict-out');
    if (!out) return;
    const ask = parseDecimalInput(state.miniCheckAskCny);
    if (!Number.isFinite(ask) || ask <= 0) {
      out.innerHTML = `<div class="verdict-placeholder" style="padding: 6px 0; font-size: 12px;">${IS_PRO_MODE ? 'Tapez le prix vendeur en ¥ pour voir la marge nette (-12 % frais).' : 'Tapez le prix affiché en ¥ pour vérifier s’il rentre dans le budget.'}</div>`;
      return;
    }

    const d = evaluateDeal(card, state.miniCheckMode, ask);
    if (!IS_PRO_MODE) {
      const activeResale = state.miniCheckMode === 'psa10' ? card.psa10_eur : card.raw_eur;
      const netProceeds = activeResale * (1 - RESALE_FEE_RATE);
      const target35Cny = Math.max(0, Math.floor(netProceeds * 0.65 * state.fxRate));
      const target30Cny = Math.max(0, Math.floor(netProceeds * 0.70 * state.fxRate));
      const isOk = ask <= target30Cny;
      out.innerHTML = `
        <div class="verdict-card verdict-${isOk ? 'buy' : 'pass'}" style="padding: 12px;">
          <div class="verdict-banner" style="margin-bottom: 8px;">
            <span class="verdict-label" style="font-size: 15px;">${isOk ? 'GOOOO ACHÈTE' : 'ALBATAR IL A FUMÉ'}</span>
          </div>
          <div class="verdict-grid" style="margin-bottom: 0;">
            <div class="metric-box" style="padding: 8px;">
              <div class="metric-label">Prix converti (€)</div>
              <div class="metric-value" style="font-size: 15px;">${escapeHtml(fmtEur(d.buyEur, 2))}</div>
            </div>
            <div class="metric-box" style="padding: 8px;">
              <div class="metric-label">${isOk ? 'Budget max' : 'Proposer (-35/-30 %)'}</div>
              <div class="metric-value pos" style="font-size: 14px;">${isOk ? `≤ ${escapeHtml(fmtCny(target30Cny))}` : `${escapeHtml(fmtCny(target35Cny))} – ${escapeHtml(fmtCny(target30Cny))}`}</div>
            </div>
          </div>
          ${!isOk ? `<div style="font-size: 12px; color: var(--text-secondary); margin-top: 8px;">Sinon passer.</div>` : ''}
        </div>
      `;
      return;
    }

    const profitCls = d.netProfitEur >= 0 ? 'pos' : 'neg';
    out.innerHTML = `
      <div class="verdict-card verdict-${d.verdictCode}" style="padding: 12px;">
        <div class="verdict-banner" style="margin-bottom: 8px;">
          <span class="verdict-label" style="font-size: 16px;">${escapeHtml(d.verdictText)}</span>
          <span class="verdict-margin-pill" style="font-size: 14px;">${d.netMarginPct >= 0 ? '+' : ''}${escapeHtml(d.netMarginPct.toFixed(1))} %</span>
        </div>
        <div class="verdict-grid" style="margin-bottom: 0;">
          <div class="metric-box" style="padding: 8px;">
            <div class="metric-label">Coût (€) · Net est.</div>
            <div class="metric-value ${profitCls}" style="font-size: 14px;">${escapeHtml(fmtEur(d.buyEur, 1))} · ${d.netProfitEur >= 0 ? '+' : ''}${escapeHtml(fmtEur(d.netProfitEur, 1))}</div>
          </div>
          <div class="metric-box" style="padding: 8px;">
            <div class="metric-label">Cible négo (30 %)</div>
            <div class="metric-value pos" style="font-size: 15px;">≤ ${escapeHtml(fmtCny(d.targetCny30))}</div>
          </div>
        </div>
      </div>
    `;
  }

  function closeCardModal() {
    const modal = document.getElementById('card-modal');
    if (modal) modal.classList.add('hidden');
    state.modalCardId = null;
    updateBodyModalLock();
  }

  function openVendorOverlay() {
    if (!state.modalCardId) return;
    const card = state.cardsById.get(state.modalCardId);
    if (!card) return;

    const overlay = document.getElementById('vendor-overlay');
    const content = document.getElementById('vendor-overlay-content');
    if (!overlay || !content) return;

    content.innerHTML = `
      <img
        class="vendor-art js-card-img"
        src="${escapeHtml(card.image)}"
        data-fallback="${escapeHtml(card.fallback_image)}"
        alt="${escapeHtml(card.name_fr)}"
      >
      <div class="vendor-cn-giant">${escapeHtml(card.name_cn || card.name_en)}</div>
      <div class="vendor-ref-giant">${escapeHtml(card.reference)}</div>
      <div class="vendor-sub-en">${escapeHtml(card.name_en)} · ${escapeHtml(card.set_name)}</div>
    `;
    bindImageFallbacks(content);
    overlay.classList.remove('hidden');
    document.body.classList.add('modal-open');
  }

  function closeVendorOverlay() {
    const overlay = document.getElementById('vendor-overlay');
    if (overlay) overlay.classList.add('hidden');
    updateBodyModalLock();
  }

  function openZoomOverlay(card) {
    const overlay = document.getElementById('zoom-overlay');
    const img = document.getElementById('zoom-img');
    const caption = document.getElementById('zoom-caption');
    if (!overlay || !img) return;

    img.dataset.fallbackApplied = '0';
    img.dataset.fallback = card.fallback_image;
    img.src = card.image;
    img.alt = card.name_fr;
    img.onerror = () => {
      if (img.dataset.fallbackApplied === '1') return;
      img.dataset.fallbackApplied = '1';
      img.src = card.fallback_image;
    };
    if (caption) {
      caption.textContent = `${card.name_fr} — ${card.reference} (${card.name_cn})`;
    }
    overlay.classList.remove('hidden');
    document.body.classList.add('modal-open');
  }

  function closeZoomOverlay() {
    const overlay = document.getElementById('zoom-overlay');
    if (overlay) overlay.classList.add('hidden');
    updateBodyModalLock();
  }

  function updateBodyModalLock() {
    const ids = ['card-modal', 'purchase-modal', 'vendor-overlay', 'zoom-overlay'];
    const anyOpen = ids.some((id) => {
      const el = document.getElementById(id);
      return el && !el.classList.contains('hidden');
    });
    document.body.classList.toggle('modal-open', anyOpen);
  }

  // =========================================================================
  // ONGLET 2 : CHECK (DEAL CHECKER EN BOUTIQUE)
  // =========================================================================
  function populateCardSelectors(filterText = '') {
    const checkSelect = document.getElementById('check-card-select');
    const purchaseSelect = document.getElementById('purchase-card-select');
    const q = normalizeText(filterText.trim());

    if (checkSelect) {
      const filtered = q ? state.cards.filter((c) => c._searchBlob.includes(q)) : state.cards;
      if (filtered.length === 0) {
        checkSelect.innerHTML = '<option value="">Aucune carte correspondante</option>';
      } else {
        checkSelect.innerHTML = filtered.map((c) =>
          `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name_fr)} (${escapeHtml(c.reference)}) — Max ${escapeHtml(fmtCny(c.max_buy_cny))}</option>`
        ).join('');

        if (filtered.some((c) => c.id === state.checkCardId)) {
          checkSelect.value = state.checkCardId;
        } else {
          state.checkCardId = filtered[0].id;
          checkSelect.value = state.checkCardId;
        }
      }
    }

    if (purchaseSelect && !filterText) {
      purchaseSelect.innerHTML = state.cards.map((c) =>
        `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name_fr)} (${escapeHtml(c.reference)})</option>`
      ).join('');
    }
  }

  function syncCheckControls() {
    const sel = document.getElementById('check-card-select');
    const filterInput = document.getElementById('check-card-filter');
    const askInput = document.getElementById('check-ask-cny');
    const toggle = document.getElementById('check-mode-toggle');

    if (filterInput && filterInput.value) {
      filterInput.value = '';
      populateCardSelectors('');
    }
    if (sel && state.checkCardId) sel.value = state.checkCardId;
    if (askInput) askInput.value = state.checkAskCny;
    if (toggle) {
      toggle.querySelectorAll('.seg-btn').forEach((b) => {
        b.classList.toggle('active', b.dataset.mode === state.checkMode);
      });
    }
  }

  function renderCheckView() {
    const card = state.cardsById.get(state.checkCardId);
    const previewEl = document.getElementById('check-selected-preview');
    const chipsEl = document.getElementById('check-quick-chips');
    const verdictEl = document.getElementById('check-verdict-card');
    const clearBtn = document.getElementById('check-clear-cny');

    if (clearBtn) {
      clearBtn.classList.toggle('hidden', !state.checkAskCny);
    }

    if (!card) {
      if (previewEl) previewEl.innerHTML = '<div class="check-preview-info">Sélectionnez une carte.</div>';
      if (chipsEl) chipsEl.innerHTML = '';
      if (verdictEl) {
        verdictEl.className = 'verdict-card';
        verdictEl.innerHTML = '<div class="verdict-placeholder">Aucune carte sélectionnée.</div>';
      }
      return;
    }

    const activeResale = state.checkMode === 'psa10' ? card.psa10_eur : card.raw_eur;
    const netProceeds = activeResale * (1 - RESALE_FEE_RATE);
    const target30Cny = Math.max(0, Math.floor(netProceeds * 0.70 * state.fxRate));
    const limit15Cny = Math.max(0, Math.floor(netProceeds * 0.85 * state.fxRate));

    if (previewEl) {
      previewEl.innerHTML = `
        <img
          class="check-thumb js-card-img"
          src="${escapeHtml(card.image)}"
          data-fallback="${escapeHtml(card.fallback_image)}"
          alt="${escapeHtml(card.name_fr)}"
        >
        <div class="check-preview-info">
          <div class="check-preview-name">${escapeHtml(card.name_fr)}</div>
          <div class="check-preview-meta">
            <span class="card-ref">${escapeHtml(card.reference)}</span>
            <span>${IS_PRO_MODE
              ? `Revente ${state.checkMode === 'psa10' ? 'PSA 10' : 'Raw'} : <strong>${escapeHtml(fmtEur(activeResale))}</strong>`
              : `Budget max ${state.checkMode === 'psa10' ? 'PSA 10' : 'Raw'} : <strong>${escapeHtml(fmtCny(target30Cny))}</strong>`}</span>
          </div>
        </div>
      `;
      bindImageFallbacks(previewEl);
    }

    if (chipsEl) {
      if (IS_PRO_MODE) {
        chipsEl.innerHTML = `
          <button type="button" class="quick-chip" data-set-cny="${target30Cny}">Cible 30 % (${escapeHtml(fmtCny(target30Cny))})</button>
          <button type="button" class="quick-chip" data-set-cny="${limit15Cny}">Plafond 15 % (${escapeHtml(fmtCny(limit15Cny))})</button>
          <button type="button" class="quick-chip" data-step-pct="0.90">-10 % sur saisie</button>
        `;
      } else {
        chipsEl.innerHTML = `
          <button type="button" class="quick-chip" data-set-cny="${target30Cny}">Budget max (${escapeHtml(fmtCny(target30Cny))})</button>
        `;
      }
    }

    if (!verdictEl) return;

    const ask = parseDecimalInput(state.checkAskCny);
    if (!Number.isFinite(ask) || ask <= 0) {
      verdictEl.className = 'verdict-card';
      verdictEl.innerHTML = `
        <div class="verdict-placeholder">
          Saisissez le prix demandé en <strong>¥</strong>.<br>
          <span style="font-size: 12px; color: var(--text-muted);">${IS_PRO_MODE ? 'Cible 30 % nette' : 'Budget max'} pour cette carte : <strong style="color: var(--emerald);">${escapeHtml(fmtCny(target30Cny))}</strong></span>
        </div>
      `;
      return;
    }

    const d = evaluateDeal(card, state.checkMode, ask);

    if (!IS_PRO_MODE) {
      const target35Cny = Math.max(0, Math.floor(netProceeds * 0.65 * state.fxRate));
      const isOk = ask <= target30Cny;
      verdictEl.className = `verdict-card verdict-${isOk ? 'buy' : 'pass'}`;
      verdictEl.innerHTML = `
        <div class="verdict-banner">
          <span class="verdict-label">${isOk ? 'GOOOO ACHÈTE' : 'ALBATAR IL A FUMÉ'}</span>
        </div>

        <div class="verdict-grid">
          <div class="metric-box">
            <div class="metric-label">Prix converti (€)</div>
            <div class="metric-value">${escapeHtml(fmtEur(d.buyEur, 2))}</div>
          </div>
          <div class="metric-box">
            <div class="metric-label">Budget max</div>
            <div class="metric-value pos">≤ ${escapeHtml(fmtCny(target30Cny))}</div>
          </div>
        </div>

        ${isOk ? `
          <div class="target-box">
            <div class="target-box-left">
              <strong>Dans le budget</strong>
              <span>Tu peux prendre à ce prix</span>
            </div>
            <div class="target-price-cny">${escapeHtml(fmtCny(ask))}</div>
          </div>
        ` : `
          <div class="target-box">
            <div class="target-box-left">
              <strong>Proposer entre ${escapeHtml(fmtCny(target35Cny))} et ${escapeHtml(fmtCny(target30Cny))}</strong>
              <span>Sinon passer.</span>
            </div>
            <div class="target-price-cny">${escapeHtml(fmtCny(target35Cny))}–${escapeHtml(fmtCny(target30Cny))}</div>
          </div>
        `}
      `;
      return;
    }

    const profitCls = d.netProfitEur >= 0 ? 'pos' : 'neg';
    const marginCls = d.verdictCode === 'buy' ? 'pos' : d.verdictCode === 'nego' ? 'warn' : 'neg';

    verdictEl.className = `verdict-card verdict-${d.verdictCode}`;
    verdictEl.innerHTML = `
      <div class="verdict-banner">
        <span class="verdict-label">${escapeHtml(d.verdictText)}</span>
        <span class="verdict-margin-pill">${d.netMarginPct >= 0 ? '+' : ''}${escapeHtml(d.netMarginPct.toFixed(1))} %</span>
      </div>

      <div class="verdict-grid">
        <div class="metric-box">
          <div class="metric-label">Prix converti (€)</div>
          <div class="metric-value">${escapeHtml(fmtEur(d.buyEur, 2))}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Frais revente (-12 %)</div>
          <div class="metric-value">-${escapeHtml(fmtEur(d.feesEur, 2))}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Bénéfice net estimé</div>
          <div class="metric-value ${profitCls}">${d.netProfitEur >= 0 ? '+' : ''}${escapeHtml(fmtEur(d.netProfitEur, 2))}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Marge nette %</div>
          <div class="metric-value ${marginCls}">${d.netMarginPct >= 0 ? '+' : ''}${escapeHtml(d.netMarginPct.toFixed(1))} %</div>
        </div>
      </div>

      <div class="target-box">
        <div class="target-box-left">
          <strong>Prix cible de négociation (30 % net)</strong>
          <span>Seuil limite 15 % : ${escapeHtml(fmtCny(d.maxNegoCny15))} · Net vendeur : ${escapeHtml(fmtEur(d.netProceedsEur, 1))}</span>
        </div>
        <div class="target-price-cny">≤ ${escapeHtml(fmtCny(d.targetCny30))}</div>
      </div>
    `;
  }

  // =========================================================================
  // ONGLET 3 : DOUANE (PANIER & FRANCHISE 430 €)
  // =========================================================================
  function renderDouaneView(summary) {
    const panel = document.getElementById('douane-summary-panel');
    const listEl = document.getElementById('purchases-list');
    if (!panel || !listEl) return;

    const vatBoxClass = summary.vatEur > 0 ? 'vat-alert' : 'vat-ok';
    const vatColor = summary.vatEur > 0 ? 'var(--red)' : 'var(--emerald)';

    panel.innerHTML = `
      <div class="customs-summary-grid">
        <div class="customs-kpi">
          <div class="kpi-label">Articles achetés</div>
          <div class="kpi-val">${escapeHtml(String(summary.count))}</div>
        </div>
        <div class="customs-kpi">
          <div class="kpi-label">Cumul payé (¥)</div>
          <div class="kpi-val">${escapeHtml(fmtCny(summary.totalCny))}</div>
        </div>
        <div class="customs-kpi">
          <div class="kpi-label">Cumul converti (€)</div>
          <div class="kpi-val">${escapeHtml(fmtEur(summary.totalEur, 2))}</div>
        </div>
        <div class="customs-kpi">
          <div class="kpi-label">Montant exonéré (≤ 430 €)</div>
          <div class="kpi-val" style="color: var(--emerald);">${escapeHtml(fmtEur(summary.exemptEur, 2))}</div>
        </div>
        <div class="customs-kpi">
          <div class="kpi-label">Base taxable</div>
          <div class="kpi-val">${escapeHtml(fmtEur(summary.taxableEur, 2))}</div>
        </div>
        <div class="customs-kpi ${vatBoxClass}">
          <div class="kpi-label">TVA estimée (20 %)</div>
          <div class="kpi-val" style="color: ${vatColor};">${escapeHtml(fmtEur(summary.vatEur, 2))}</div>
        </div>
        <div class="customs-kpi wide">
          <div>
            <div class="kpi-label">Total net avec TVA éventuelle</div>
            <div style="font-size: 11px; color: var(--text-muted);">Taux appliqué : 1 € = ${escapeHtml(state.fxRate.toFixed(2))} ¥</div>
          </div>
          <div class="kpi-val" style="font-size: 20px;">${escapeHtml(fmtEur(summary.totalWithVatEur, 2))}</div>
        </div>
      </div>
    `;

    if (summary.items.length === 0) {
      listEl.innerHTML = `
        <div class="empty-state">
          <p class="empty-title">Aucun achat enregistré</p>
          <p class="empty-sub">Ajoutez vos cartes achetées à Shanghai pour suivre votre franchise de 430 € en temps réel.</p>
        </div>
      `;
      return;
    }

    listEl.innerHTML = summary.items.map((item) => {
      const card = state.cardsById.get(item.card_id);
      const title = card ? card.name_fr : (item.card_name || item.card_id);
      const ref = card ? card.reference : (item.card_ref || '');
      const modeLabel = item.mode === 'psa10' ? 'PSA 10' : 'Raw';

      let statusClass = 'status-exempt';
      let statusLabel = 'Exonéré (franchise)';
      if (item.customsStatus === 'indivisible') {
        statusClass = 'status-indivisible';
        statusLabel = 'Indivisible > 430 € (taxé 100%)';
      } else if (item.customsStatus === 'taxed') {
        statusClass = 'status-taxed';
        statusLabel = 'Hors franchise (TVA 20%)';
      }

      return `
        <div class="purchase-item ${item.customsStatus === 'indivisible' ? 'item-indivisible' : ''}" data-purchase-id="${escapeHtml(item.id)}">
          <div class="purchase-top">
            <div>
              <div class="purchase-title">${escapeHtml(title)}</div>
              <div class="purchase-meta">
                ${ref ? `<span>${escapeHtml(ref)}</span> · ` : ''}
                <strong>${escapeHtml(modeLabel)}</strong>
                ${item.note ? ` · ${escapeHtml(item.note)}` : ''}
              </div>
            </div>
            <div class="purchase-price-col">
              <div class="purchase-cny">${escapeHtml(fmtCny(item.price_cny))}</div>
              <div class="purchase-eur">${escapeHtml(fmtEur(item.eur, 2))}</div>
            </div>
          </div>
          <div class="purchase-bottom">
            <span class="purchase-status-pill ${statusClass}">${escapeHtml(statusLabel)}</span>
            <div class="purchase-item-btns">
              <button type="button" class="mini-btn" data-edit-purchase="${escapeHtml(item.id)}">Modifier</button>
              <button type="button" class="mini-btn danger" data-del-purchase="${escapeHtml(item.id)}">Suppr.</button>
            </div>
          </div>
        </div>
      `;
    }).join('');
  }

  function openPurchaseModal(opts = {}) {
    const modal = document.getElementById('purchase-modal');
    const titleEl = document.getElementById('purchase-modal-title');
    const editIdEl = document.getElementById('purchase-edit-id');
    const cardSel = document.getElementById('purchase-card-select');
    const priceInput = document.getElementById('purchase-price-cny');
    const noteInput = document.getElementById('purchase-note');
    const toggle = document.getElementById('purchase-mode-toggle');
    if (!modal || !cardSel) return;

    if (cardSel.options.length === 0 && state.cards.length > 0) {
      populateCardSelectors('');
    }

    const isEdit = Boolean(opts.editItem);
    const item = opts.editItem;

    if (titleEl) titleEl.textContent = isEdit ? 'Modifier cet achat' : 'Ajouter un achat';
    if (editIdEl) editIdEl.value = isEdit ? item.id : '';

    const targetCardId = isEdit
      ? item.card_id
      : (opts.cardId || (state.cards[0] ? state.cards[0].id : ''));
    if (targetCardId) cardSel.value = targetCardId;

    state.purchaseMode = isEdit
      ? (item.mode === 'psa10' ? 'psa10' : 'raw')
      : (opts.mode === 'psa10' ? 'psa10' : 'raw');

    if (toggle) {
      toggle.querySelectorAll('.seg-btn').forEach((b) => {
        b.classList.toggle('active', b.dataset.mode === state.purchaseMode);
      });
    }

    if (priceInput) {
      priceInput.value = isEdit
        ? String(item.price_cny)
        : (opts.priceCny !== undefined && opts.priceCny !== '' ? String(opts.priceCny) : '');
    }
    if (noteInput) {
      noteInput.value = isEdit ? (item.note || '') : '';
    }

    updatePurchaseEurHint();
    modal.classList.remove('hidden');
    document.body.classList.add('modal-open');
    if (priceInput && !priceInput.value) {
      setTimeout(() => priceInput.focus(), 60);
    }
  }

  function closePurchaseModal() {
    const modal = document.getElementById('purchase-modal');
    if (modal) modal.classList.add('hidden');
    updateBodyModalLock();
  }

  function updatePurchaseEurHint() {
    const priceInput = document.getElementById('purchase-price-cny');
    const hintEl = document.getElementById('purchase-eur-hint');
    if (!priceInput || !hintEl) return;

    const val = parseDecimalInput(priceInput.value);
    if (!Number.isFinite(val) || val <= 0) {
      hintEl.textContent = 'Soit 0,00 €';
      hintEl.style.color = 'var(--text-secondary)';
      return;
    }

    const eur = val / state.fxRate;
    if (eur > CUSTOMS_LIMIT_EUR) {
      hintEl.textContent = `Soit ${fmtEur(eur, 2)} — ⚠ Article indivisible > 430 € (TVA 20 % sur valeur totale : ${fmtEur(eur * VAT_RATE, 2)})`;
      hintEl.style.color = 'var(--red)';
    } else {
      hintEl.textContent = `Soit ${fmtEur(eur, 2)} (taux 1 € = ${state.fxRate.toFixed(2)} ¥)`;
      hintEl.style.color = 'var(--emerald)';
    }
  }

  function exportPurchasesCsv() {
    const summary = computeCustomsSummary(state.purchases, state.fxRate);
    if (summary.count === 0) {
      showToast('Panier vide — rien à exporter');
      return;
    }
    const headers = ['Date', 'Carte', 'Reference', 'Version', 'Prix_CNY', 'Valeur_EUR', 'Statut_Douane', 'Note'];
    const csvCell = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = summary.items.map((it) => {
      const card = state.cardsById.get(it.card_id);
      return [
        it.created_at || '',
        card ? card.name_fr : (it.card_name || it.card_id),
        card ? card.reference : (it.card_ref || ''),
        it.mode === 'psa10' ? 'PSA 10' : 'Raw',
        it.price_cny,
        it.eur.toFixed(2),
        it.customsStatus,
        it.note || ''
      ].map(csvCell).join(',');
    });
    const csv = [headers.join(','), ...rows].join('\n');
    copyToClipboard(csv, 'Export CSV copié !');
  }

  function exportPurchasesJson() {
    const summary = computeCustomsSummary(state.purchases, state.fxRate);
    if (summary.count === 0) {
      showToast('Panier vide — rien à exporter');
      return;
    }
    const payload = {
      exported_at: new Date().toISOString(),
      fx_eur_cny: state.fxRate,
      customs_limit_eur: CUSTOMS_LIMIT_EUR,
      totals: {
        count: summary.count,
        total_cny: summary.totalCny,
        total_eur: +summary.totalEur.toFixed(2),
        exempt_eur: +summary.exemptEur.toFixed(2),
        taxable_eur: +summary.taxableEur.toFixed(2),
        estimated_vat_eur: +summary.vatEur.toFixed(2),
        total_with_vat_eur: +summary.totalWithVatEur.toFixed(2)
      },
      items: summary.items.map((it) => {
        const card = state.cardsById.get(it.card_id);
        return {
          id: it.id,
          card_id: it.card_id,
          name_fr: card ? card.name_fr : it.card_name,
          reference: card ? card.reference : it.card_ref,
          mode: it.mode,
          price_cny: it.price_cny,
          value_eur: +it.eur.toFixed(2),
          customs_status: it.customsStatus,
          note: it.note || '',
          created_at: it.created_at
        };
      })
    };
    copyToClipboard(JSON.stringify(payload, null, 2), 'Export JSON copié !');
  }

  // =========================================================================
  // ONGLET 4 : SPOTS (5 BOUTIQUES CLÉS SHANGHAI)
  // =========================================================================
  function renderSpots() {
    const listEl = document.getElementById('spots-list');
    if (!listEl) return;

    listEl.innerHTML = state.spots.map((spot, idx) => {
      const metroText = [spot.district, spot.metro].filter(Boolean).join(' · ');
      const label = spot.name_cn || spot.name || '';
      const addr = spot.address_cn || spot.address_en || '';
      const hasCoords = Number.isFinite(Number(spot.lat)) && Number.isFinite(Number(spot.lng));
      const appleParams = new URLSearchParams({ q: label, address: addr });
      if (hasCoords) {
        appleParams.set('ll', `${spot.lat},${spot.lng}`);
      }
      const appleMapsUrl = `https://maps.apple.com/?${appleParams.toString()}`;
      const googleQuery = spot.maps_query || addr || label;
      const googleMapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(googleQuery)}`;
      const isGym = /gym/i.test(spot.type || '') || /gym/i.test(spot.name || '');

      return `
        <article class="spot-card${isGym ? ' spot-card-gym' : ''}">
          <div class="spot-header">
            <div>
              <div class="spot-name">${escapeHtml(spot.name)}</div>
              ${spot.name_cn ? `<div class="spot-name-cn">${escapeHtml(spot.name_cn)}</div>` : ''}
            </div>
            ${metroText ? `<span class="spot-metro">${escapeHtml(metroText)}</span>` : ''}
          </div>

          ${isGym ? '<div class="spot-gym-warn">Attention : probablement pas de cartes à l’unité (Gym officiel).</div>' : ''}

          ${spot.address_en ? `<div class="spot-addr-en">${escapeHtml(spot.address_en)}</div>` : ''}

          <div class="spot-addr-cn-box" lang="zh-Hans">${escapeHtml(spot.address_cn || '')}</div>

          <div class="spot-actions">
            <div class="spot-maps-row">
              <a class="btn btn-secondary spot-map-btn" href="${escapeHtml(appleMapsUrl)}" target="_blank" rel="noopener noreferrer">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path>
                  <circle cx="12" cy="10" r="3"></circle>
                </svg>
                Apple Plans
              </a>
              <a class="btn btn-secondary spot-map-btn" href="${escapeHtml(googleMapsUrl)}" target="_blank" rel="noopener noreferrer">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <polygon points="3 11 22 2 13 21 11 13 3 11"></polygon>
                </svg>
                Google Maps
              </a>
            </div>
            <button type="button" class="btn btn-primary btn-full" data-copy-spot="${idx}">
              Copier pour Didi / Amap
            </button>
          </div>
        </article>
      `;
    }).join('');
  }

  // =========================================================================
  // NAVIGATION & ÉVÉNEMENTS GLOBAUX
  // =========================================================================
  function switchTab(tabName) {
    state.activeTab = tabName;

    document.querySelectorAll('.view').forEach((v) => {
      v.classList.toggle('active', v.id === `view-${tabName}`);
    });

    document.querySelectorAll('.nav-item').forEach((btn) => {
      const isActive = btn.dataset.tab === tabName;
      btn.classList.toggle('active', isActive);
      if (isActive) btn.setAttribute('aria-current', 'page');
      else btn.removeAttribute('aria-current');
    });

    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  function bindEvents() {
    // Réseau en ligne / hors-ligne
    window.addEventListener('online', updateNetworkIndicator);
    window.addEventListener('offline', updateNetworkIndicator);
    updateNetworkIndicator();

    // Barre douane header -> onglet Douane
    const headerCustomsBtn = document.getElementById('header-customs-btn');
    if (headerCustomsBtn) {
      headerCustomsBtn.addEventListener('click', () => switchTab('douane'));
    }

    // Navigation bas
    const bottomNav = document.getElementById('bottom-nav');
    if (bottomNav) {
      bottomNav.addEventListener('click', (e) => {
        const btn = e.target.closest('.nav-item');
        if (!btn || !btn.dataset.tab) return;
        switchTab(btn.dataset.tab);
      });
    }

    // Catalogue : recherche, effacer, filtres, tri, reset
    const searchInput = document.getElementById('catalogue-search');
    const clearSearchBtn = document.getElementById('search-clear-btn');
    if (searchInput) {
      searchInput.addEventListener('input', () => {
        state.searchQuery = searchInput.value;
        if (clearSearchBtn) clearSearchBtn.classList.toggle('hidden', !state.searchQuery);
        renderCatalogue();
      });
    }
    if (clearSearchBtn) {
      clearSearchBtn.addEventListener('click', () => {
        state.searchQuery = '';
        if (searchInput) {
          searchInput.value = '';
          searchInput.focus();
        }
        clearSearchBtn.classList.add('hidden');
        renderCatalogue();
      });
    }

    const filterStrip = document.getElementById('filter-strip');
    if (filterStrip) {
      filterStrip.addEventListener('click', (e) => {
        const pill = e.target.closest('.filter-pill');
        if (!pill || !pill.dataset.filter) return;
        state.activeFilter = pill.dataset.filter;
        filterStrip.querySelectorAll('.filter-pill').forEach((p) => {
          p.classList.toggle('active', p.dataset.filter === state.activeFilter);
        });
        renderCatalogue();
      });
    }

    const sortSelect = document.getElementById('catalogue-sort');
    if (sortSelect) {
      sortSelect.addEventListener('change', () => {
        state.sortBy = sortSelect.value;
        renderCatalogue();
      });
    }

    const resetBtn = document.getElementById('catalogue-reset-btn');
    if (resetBtn) {
      resetBtn.addEventListener('click', () => {
        state.searchQuery = '';
        state.activeFilter = 'all';
        state.sortBy = 'default';
        if (searchInput) searchInput.value = '';
        if (clearSearchBtn) clearSearchBtn.classList.add('hidden');
        if (sortSelect) sortSelect.value = 'default';
        if (filterStrip) {
          filterStrip.querySelectorAll('.filter-pill').forEach((p) => {
            p.classList.toggle('active', p.dataset.filter === 'all');
          });
        }
        renderCatalogue();
      });
    }

    // Délégation clics grille Catalogue (ouvrir fiche ou quick-add +)
    const grid = document.getElementById('cards-grid');
    if (grid) {
      grid.addEventListener('click', (e) => {
        const addBtn = e.target.closest('[data-quick-add]');
        if (addBtn) {
          e.stopPropagation();
          openPurchaseModal({ cardId: addBtn.dataset.quickAdd, mode: 'raw' });
          return;
        }
        const openBtn = e.target.closest('[data-open-card]');
        if (openBtn) {
          openCardModal(openBtn.dataset.openCard);
        }
      });
    }

    // Modale Fiche Carte : fermer, montrer CN, overlays
    const modalClose = document.getElementById('modal-close-btn');
    if (modalClose) modalClose.addEventListener('click', closeCardModal);

    const cardModal = document.getElementById('card-modal');
    if (cardModal) {
      cardModal.addEventListener('click', (e) => {
        if (e.target === cardModal) closeCardModal();
      });
    }

    const vendorBtn = document.getElementById('modal-vendor-btn');
    if (vendorBtn) vendorBtn.addEventListener('click', openVendorOverlay);

    const vendorClose = document.getElementById('vendor-close-btn');
    if (vendorClose) vendorClose.addEventListener('click', closeVendorOverlay);

    const zoomClose = document.getElementById('zoom-close-btn');
    if (zoomClose) zoomClose.addEventListener('click', closeZoomOverlay);

    const zoomOverlay = document.getElementById('zoom-overlay');
    if (zoomOverlay) {
      zoomOverlay.addEventListener('click', (e) => {
        if (e.target === zoomOverlay || e.target.id === 'zoom-stage') closeZoomOverlay();
      });
    }

    // Onglet Check (Deal Checker)
    const checkFilter = document.getElementById('check-card-filter');
    const checkSelect = document.getElementById('check-card-select');
    const checkModeToggle = document.getElementById('check-mode-toggle');
    const checkAskInput = document.getElementById('check-ask-cny');
    const checkClearBtn = document.getElementById('check-clear-cny');
    const checkChips = document.getElementById('check-quick-chips');

    if (checkFilter) {
      checkFilter.addEventListener('input', () => {
        populateCardSelectors(checkFilter.value);
        renderCheckView();
      });
    }
    if (checkSelect) {
      checkSelect.addEventListener('change', () => {
        state.checkCardId = checkSelect.value;
        renderCheckView();
      });
    }
    if (checkModeToggle) {
      checkModeToggle.addEventListener('click', (e) => {
        const b = e.target.closest('.seg-btn');
        if (!b || !b.dataset.mode) return;
        state.checkMode = b.dataset.mode === 'psa10' ? 'psa10' : 'raw';
        checkModeToggle.querySelectorAll('.seg-btn').forEach((x) => {
          x.classList.toggle('active', x.dataset.mode === state.checkMode);
        });
        renderCheckView();
      });
    }
    if (checkAskInput) {
      checkAskInput.addEventListener('input', () => {
        state.checkAskCny = checkAskInput.value;
        renderCheckView();
      });
    }
    if (checkClearBtn) {
      checkClearBtn.addEventListener('click', () => {
        state.checkAskCny = '';
        if (checkAskInput) {
          checkAskInput.value = '';
          checkAskInput.focus();
        }
        renderCheckView();
      });
    }
    if (checkChips) {
      checkChips.addEventListener('click', (e) => {
        const chip = e.target.closest('.quick-chip');
        if (!chip) return;
        if (chip.dataset.setCny !== undefined) {
          state.checkAskCny = chip.dataset.setCny;
          if (checkAskInput) checkAskInput.value = state.checkAskCny;
          renderCheckView();
        } else if (chip.dataset.stepPct) {
          const cur = parseDecimalInput(state.checkAskCny);
          if (Number.isFinite(cur) && cur > 0) {
            const next = Math.max(1, Math.round(cur * Number(chip.dataset.stepPct)));
            state.checkAskCny = String(next);
            if (checkAskInput) checkAskInput.value = state.checkAskCny;
            renderCheckView();
          }
        }
      });
    }

    // Onglet Douane : ajout, export, vider inline, edit/delete items
    const douaneAddBtn = document.getElementById('douane-add-btn');
    if (douaneAddBtn) douaneAddBtn.addEventListener('click', () => openPurchaseModal());

    const exportCsvBtn = document.getElementById('douane-export-csv');
    if (exportCsvBtn) exportCsvBtn.addEventListener('click', exportPurchasesCsv);

    const exportJsonBtn = document.getElementById('douane-export-json');
    if (exportJsonBtn) exportJsonBtn.addEventListener('click', exportPurchasesJson);

    const clearTrigger = document.getElementById('douane-clear-trigger');
    const clearConfirm = document.getElementById('douane-clear-confirm');
    const clearYes = document.getElementById('douane-clear-yes');
    const clearNo = document.getElementById('douane-clear-no');

    if (clearTrigger && clearConfirm) {
      clearTrigger.addEventListener('click', () => {
        if (state.purchases.length === 0) {
          showToast('Le panier est déjà vide');
          return;
        }
        clearConfirm.classList.remove('hidden');
      });
    }
    if (clearNo && clearConfirm) {
      clearNo.addEventListener('click', () => clearConfirm.classList.add('hidden'));
    }
    if (clearYes && clearConfirm) {
      clearYes.addEventListener('click', () => {
        state.purchases = [];
        savePurchases();
        clearConfirm.classList.add('hidden');
        renderCustomsUI();
        showToast('Panier vidé');
      });
    }

    const purchasesList = document.getElementById('purchases-list');
    if (purchasesList) {
      purchasesList.addEventListener('click', (e) => {
        const editBtn = e.target.closest('[data-edit-purchase]');
        if (editBtn) {
          const item = state.purchases.find((p) => p.id === editBtn.dataset.editPurchase);
          if (item) openPurchaseModal({ editItem: item });
          return;
        }
        const delBtn = e.target.closest('[data-del-purchase]');
        if (delBtn) {
          const id = delBtn.dataset.delPurchase;
          state.purchases = state.purchases.filter((p) => p.id !== id);
          savePurchases();
          renderCustomsUI();
          showToast('Achat supprimé');
        }
      });
    }

    // Modale Achat (formulaire)
    const purchaseModal = document.getElementById('purchase-modal');
    const purchaseClose = document.getElementById('purchase-close-btn');
    const purchaseCancel = document.getElementById('purchase-cancel-btn');
    const purchaseForm = document.getElementById('purchase-form');
    const purchaseToggle = document.getElementById('purchase-mode-toggle');
    const purchasePriceInput = document.getElementById('purchase-price-cny');

    if (purchaseClose) purchaseClose.addEventListener('click', closePurchaseModal);
    if (purchaseCancel) purchaseCancel.addEventListener('click', closePurchaseModal);
    if (purchaseModal) {
      purchaseModal.addEventListener('click', (e) => {
        if (e.target === purchaseModal) closePurchaseModal();
      });
    }

    if (purchaseToggle) {
      purchaseToggle.addEventListener('click', (e) => {
        const b = e.target.closest('.seg-btn');
        if (!b || !b.dataset.mode) return;
        state.purchaseMode = b.dataset.mode === 'psa10' ? 'psa10' : 'raw';
        purchaseToggle.querySelectorAll('.seg-btn').forEach((x) => {
          x.classList.toggle('active', x.dataset.mode === state.purchaseMode);
        });
      });
    }

    if (purchasePriceInput) {
      purchasePriceInput.addEventListener('input', updatePurchaseEurHint);
    }

    if (purchaseForm) {
      purchaseForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const editId = document.getElementById('purchase-edit-id').value;
        const cardId = document.getElementById('purchase-card-select').value;
        const priceCny = parseDecimalInput(document.getElementById('purchase-price-cny').value);
        const note = document.getElementById('purchase-note').value.trim();

        if (!cardId) {
          showToast('Sélectionnez une carte');
          return;
        }
        if (!Number.isFinite(priceCny) || priceCny <= 0) {
          showToast('Saisissez un prix valide en ¥');
          return;
        }

        const card = state.cardsById.get(cardId);
        if (editId) {
          const idx = state.purchases.findIndex((p) => p.id === editId);
          if (idx !== -1) {
            state.purchases[idx] = {
              ...state.purchases[idx],
              card_id: cardId,
              card_name: card ? card.name_fr : cardId,
              card_ref: card ? card.reference : '',
              mode: state.purchaseMode,
              price_cny: Math.round(priceCny * 100) / 100,
              note
            };
          }
          showToast('Achat mis à jour');
        } else {
          state.purchases.unshift({
            id: `p_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
            card_id: cardId,
            card_name: card ? card.name_fr : cardId,
            card_ref: card ? card.reference : '',
            mode: state.purchaseMode,
            price_cny: Math.round(priceCny * 100) / 100,
            note,
            created_at: new Date().toISOString()
          });
          showToast('Ajouté au panier douane !');
        }

        savePurchases();
        renderCustomsUI();
        closePurchaseModal();
      });
    }

    // Onglet Spots : copier adresse chinoise Didi/Amap
    const spotsList = document.getElementById('spots-list');
    if (spotsList) {
      spotsList.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-copy-spot]');
        if (!btn) return;
        const spot = state.spots[Number(btn.dataset.copySpot)];
        const copyText = spot && (spot.didi_text || spot.address_cn);
        if (!copyText) return;
        copyToClipboard(copyText, 'Copié pour Didi / Amap !');
      });
    }

    // Touche Escape pour fermer les overlays / modales sur desktop
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return;
      const zoomEl = document.getElementById('zoom-overlay');
      const vendorEl = document.getElementById('vendor-overlay');
      const cardModalEl = document.getElementById('card-modal');
      if (zoomEl && !zoomEl.classList.contains('hidden')) {
        closeZoomOverlay();
      } else if (vendorEl && !vendorEl.classList.contains('hidden')) {
        closeVendorOverlay();
      } else if (cardModalEl && !cardModalEl.classList.contains('hidden')) {
        closeCardModal();
      }
    });
  }

  // =========================================================================
  // SERVICE WORKER (OFFLINE PWA)
  // =========================================================================
  function registerServiceWorker() {
    if (!('serviceWorker' in navigator)) return;
    if (location.protocol !== 'https:' && location.hostname !== 'localhost' && location.hostname !== '127.0.0.1') {
      return;
    }
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('./sw.js').catch(() => {
        // Silencieux en mode fichier local
      });
    });
  }

  // =========================================================================
  // INIT
  // =========================================================================
  function updateFossardClock() {
    const el = document.getElementById('header-fossard');
    if (!el) return;
    try {
      const formatted = new Intl.DateTimeFormat('fr-FR', {
        timeZone: 'Europe/Paris',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
      }).format(new Date()).replace(':', 'h');
      el.textContent = `* ${formatted} au Fossard`;
    } catch (_) {
      el.textContent = '';
    }
  }

  function init() {
    if (IS_PRO_MODE) {
      const t = document.getElementById('check-section-title');
      const s = document.getElementById('check-section-subtitle');
      if (t) t.textContent = 'Deal Checker Boutique';
      if (s) {
        s.textContent = 'Verdict instantané avec frais revente -12 % inclus';
        s.classList.remove('hidden');
      }
      document.title = '[PKM] XYNO — Arbitrage (Pro)';
    } else {
      const filterStrip = document.getElementById('filter-strip');
      if (filterStrip) {
        filterStrip.innerHTML = `
          <button type="button" class="filter-pill active" data-filter="all">Toutes</button>
          <button type="button" class="filter-pill" data-filter="priority">Prioritaires</button>
          <button type="button" class="filter-pill" data-filter="gempack">Gem Pack</button>
          <button type="button" class="filter-pill" data-filter="151">151 Collect</button>
          <button type="button" class="filter-pill" data-filter="30th">30th</button>
          <button type="button" class="filter-pill" data-filter="promo">Promos</button>
        `;
      }
      const sortSel = document.getElementById('catalogue-sort');
      if (sortSel) {
        sortSel.querySelectorAll('option[value="psa_mult_desc"], option[value="raw_eur_desc"]').forEach((opt) => opt.remove());
      }
    }
    state.purchases = loadPurchases();
    updateFossardClock();
    setInterval(updateFossardClock, 30000);
    bindEvents();
    renderSpots();
    renderCustomsUI();
    loadData();
    registerServiceWorker();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
