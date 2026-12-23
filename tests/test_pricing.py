"""Unit tests for quantitative pricing, French customs DP, and marketplace listing filters."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.clean_and_price import (  # noqa: E402
    CUSTOMS_ALLOWANCE_EUR,
    CUSTOMS_VAT_RATE,
    GRADING_COST_EUR,
    NEGOTIATE_MIN_MARGIN,
    PSA9_FACTOR,
    PSA10_HIT_RATE,
    RESALE_FEE_RATE,
    SOURCE_WEIGHTS,
    TARGET_NET_MARGIN,
    compute_french_customs,
    compute_max_buy,
    compute_psa10_ev,
    evaluate_deal,
    price_card,
    remove_outliers_iqr,
    weighted_median,
)
from scripts.filters import filter_listing  # noqa: E402


class TestOutliersIQR(unittest.TestCase):
    def test_small_lists_under_four_unchanged(self) -> None:
        self.assertEqual(remove_outliers_iqr([]), [])
        self.assertEqual(remove_outliers_iqr([42.0]), [42.0])
        self.assertEqual(remove_outliers_iqr([10.0, 5000.0]), [10.0, 5000.0])
        self.assertEqual(remove_outliers_iqr([10.0, 20.0, 999.0]), [10.0, 20.0, 999.0])

    def test_removes_high_and_low_outliers(self) -> None:
        samples = [5.0, 100.0, 102.0, 104.0, 106.0, 108.0, 550.0]
        cleaned = remove_outliers_iqr(samples)
        self.assertEqual(cleaned, [100.0, 102.0, 104.0, 106.0, 108.0])

    def test_constant_values_zero_iqr(self) -> None:
        constant = [50.0, 50.0, 50.0, 50.0]
        self.assertEqual(remove_outliers_iqr(constant), [50.0, 50.0, 50.0, 50.0])

        with_spike = [50.0, 50.0, 50.0, 50.0, 300.0]
        self.assertEqual(remove_outliers_iqr(with_spike), [50.0, 50.0, 50.0, 50.0])


class TestWeightedMedian(unittest.TestCase):
    def test_symmetric_weights(self) -> None:
        samples = [(300.0, 1.0), (100.0, 1.0), (200.0, 1.0)]
        self.assertEqual(weighted_median(samples), 200.0)

    def test_asymmetric_source_weights(self) -> None:
        # eBay (0.55) dominates at lowest value -> cumulative immediately 0.55 >= 0.50
        s1 = [(100.0, 0.55), (130.0, 0.30), (160.0, 0.15)]
        self.assertEqual(weighted_median(s1), 100.0)

        # Cardmarket (0.30) lowest, eBay (0.55) middle -> cumulative 0.30 then 0.85 >= 0.50
        s2 = [(90.0, 0.30), (110.0, 0.55), (150.0, 0.15)]
        self.assertEqual(weighted_median(s2), 110.0)

        # PriceCharting (0.15) + Cardmarket (0.30) = 0.45 < 0.50 -> reaches >= 0.50 at eBay (125.0)
        s3 = [(80.0, 0.15), (95.0, 0.30), (125.0, 0.55)]
        self.assertEqual(weighted_median(s3), 125.0)

    def test_empty_or_zero_weights_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            weighted_median([])
        with self.assertRaises(ValueError):
            weighted_median([(100.0, 0.0), (200.0, 0.0)])


class TestMaxBuyAndPSA10EV(unittest.TestCase):
    def test_constants_contract(self) -> None:
        self.assertAlmostEqual(RESALE_FEE_RATE, 0.12)
        self.assertAlmostEqual(TARGET_NET_MARGIN, 0.30)
        self.assertAlmostEqual(NEGOTIATE_MIN_MARGIN, 0.15)
        self.assertAlmostEqual(GRADING_COST_EUR, 28.0)
        self.assertAlmostEqual(PSA10_HIT_RATE, 0.65)
        self.assertAlmostEqual(PSA9_FACTOR, 1.15)
        self.assertAlmostEqual(CUSTOMS_ALLOWANCE_EUR, 430.0)
        self.assertAlmostEqual(CUSTOMS_VAT_RATE, 0.20)
        self.assertEqual(SOURCE_WEIGHTS, {"ebay_sold": 0.55, "cardmarket": 0.30, "pricecharting": 0.15})

    def test_compute_max_buy_exact_formula(self) -> None:
        # 100 EUR -> net proceeds 88.00 EUR -> max buy 61.60 EUR -> round(61.60 * 7.17) = 442 CNY
        res = compute_max_buy(100.0, 7.17)
        self.assertEqual(res["net_proceeds_eur"], 88.0)
        self.assertEqual(res["max_buy_eur"], 61.6)
        self.assertEqual(res["max_buy_cny"], 442)

        # Pikachu & Gengar 1320 EUR -> 1320 * 0.616 = 813.12 EUR -> round(813.12 * 7.17) = 5830 CNY
        pika = compute_max_buy(1320.0, 7.17)
        self.assertEqual(pika["net_proceeds_eur"], 1161.6)
        self.assertEqual(pika["max_buy_eur"], 813.12)
        self.assertEqual(pika["max_buy_cny"], 5830)

    def test_compute_psa10_ev_profitable_and_unprofitable(self) -> None:
        # Profitable: Pikachu Hope (Raw 545, PSA10 1080, MaxBuy 335.72) -> mult 1.98 >= 1.9 & profit 447.08 >= 25
        profitable = compute_psa10_ev(545.0, 1080.0, 335.72)
        self.assertEqual(profitable["psa10_multiplier"], 1.98)
        self.assertEqual(profitable["ev_net_eur"], 782.8)
        self.assertEqual(profitable["expected_profit_eur"], 447.08)
        self.assertTrue(profitable["is_profitable"])

        # Unprofitable due to multiplier < 1.9: Pikachu & Gengar (2450 / 1320 = 1.86 < 1.9)
        low_mult = compute_psa10_ev(1320.0, 2450.0, 813.12)
        self.assertEqual(low_mult["psa10_multiplier"], 1.86)
        self.assertFalse(low_mult["is_profitable"])

        # Unprofitable due to grading cost eating profit on cheap card: Bulbasaur 30th (Raw 11, PSA10 45)
        low_profit = compute_psa10_ev(11.0, 45.0, 6.78)
        self.assertEqual(low_profit["psa10_multiplier"], 4.09)
        self.assertLess(float(low_profit["expected_profit_eur"]), 25.0)
        self.assertFalse(low_profit["is_profitable"])


class TestEvaluateDeal(unittest.TestCase):
    def test_green_orange_red_verdicts_and_target_cny(self) -> None:
        # Resale = 100 EUR, FX = 7.17 -> net_proceeds = 88 EUR, target_cny = round(88 * 0.70 * 7.17) = 442 CNY
        green = evaluate_deal(ask_cny=400.0, resale_eur=100.0, eur_to_cny=7.17)
        self.assertEqual(green["verdict"], "ACHAT VALIDÉ")
        self.assertEqual(green["color"], "green")
        self.assertEqual(green["target_cny"], 442)
        self.assertGreaterEqual(float(green["net_margin_pct"]), 30.0)

        # Ask = 500 CNY -> buy_eur = 69.74 -> profit = 18.26 -> margin = 20.75% (between 15% and 30%)
        orange = evaluate_deal(ask_cny=500.0, resale_eur=100.0, eur_to_cny=7.17)
        self.assertEqual(orange["verdict"], "À NÉGOCIER")
        self.assertEqual(orange["color"], "orange")
        self.assertEqual(orange["target_cny"], 442)
        self.assertGreaterEqual(float(orange["net_margin_pct"]), 15.0)
        self.assertLess(float(orange["net_margin_pct"]), 30.0)

        # Ask = 580 CNY -> buy_eur = 80.89 -> profit = 7.11 -> margin = 8.08% (< 15%)
        red = evaluate_deal(ask_cny=580.0, resale_eur=100.0, eur_to_cny=7.17)
        self.assertEqual(red["verdict"], "PASSER")
        self.assertEqual(red["color"], "red")
        self.assertEqual(red["target_cny"], 442)
        self.assertLess(float(red["net_margin_pct"]), 15.0)


class TestFrenchCustomsDP(unittest.TestCase):
    def test_basket_within_430_allowance(self) -> None:
        res = compute_french_customs([120.0, 250.0])
        self.assertEqual(res["total_eur"], 370.0)
        self.assertEqual(res["exempt_eur"], 370.0)
        self.assertEqual(res["taxable_base_eur"], 0.0)
        self.assertEqual(res["vat_eur"], 0.0)
        self.assertFalse(res["has_indivisible_over_limit"])

    def test_multi_item_surplus_optimal_dp_beats_greedy(self) -> None:
        # Greedy largest-first picks 250 EUR (leaving 420 EUR taxed),
        # whereas exact DP picks 200 + 220 = 420 EUR exempt (leaving only 250 EUR taxed -> 50 EUR VAT).
        res = compute_french_customs([200.0, 220.0, 250.0])
        self.assertEqual(res["total_eur"], 670.0)
        self.assertEqual(res["exempt_eur"], 420.0)
        self.assertEqual(res["taxable_base_eur"], 250.0)
        self.assertEqual(res["vat_eur"], 50.0)
        self.assertFalse(res["has_indivisible_over_limit"])

    def test_single_indivisible_item_over_430(self) -> None:
        res = compute_french_customs([600.0])
        self.assertEqual(res["total_eur"], 600.0)
        self.assertEqual(res["exempt_eur"], 0.0)
        self.assertEqual(res["taxable_base_eur"], 600.0)
        self.assertEqual(res["vat_eur"], 120.0)
        self.assertTrue(res["has_indivisible_over_limit"])

    def test_mix_indivisible_over_430_and_small_items(self) -> None:
        # 600 EUR item cannot use allowance; 150 + 260 = 410 EUR fits in 430 EUR allowance
        res = compute_french_customs([600.0, 150.0, 260.0])
        self.assertEqual(res["total_eur"], 1010.0)
        self.assertEqual(res["exempt_eur"], 410.0)
        self.assertEqual(res["taxable_base_eur"], 600.0)
        self.assertEqual(res["vat_eur"], 120.0)
        self.assertTrue(res["has_indivisible_over_limit"])


class TestListingFilters(unittest.TestCase):
    def setUp(self) -> None:
        self.card = {
            "id": "cs6bc-150-giratina-v",
            "fallback_raw_eur": 250.0,
            "fallback_psa10_eur": 485.0,
        }

    def test_excludes_proxies_and_fakes(self) -> None:
        ok_en, reason_en = filter_listing("Pokemon S-Chinese Giratina V CS6bC 150 Proxy Custom", 240.0, self.card, "raw")
        self.assertFalse(ok_en)
        self.assertEqual(reason_en, "counterfeit_or_proxy")

        ok_cn, reason_cn = filter_listing("宝可梦 简中 骑拉帝纳V CS6bC 150 高仿 自制", 240.0, self.card, "raw")
        self.assertFalse(ok_cn)
        self.assertEqual(reason_cn, "counterfeit_or_proxy")

    def test_excludes_damaged_and_hp_without_280hp_false_positive(self) -> None:
        # Card hit points ("280HP" and "280 HP") must NOT trigger Heavily Played exclusion
        ok_hp1, _ = filter_listing("Pokemon S-Chinese Giratina V 280HP CS6bC 150/131 NM", 250.0, self.card, "raw")
        self.assertTrue(ok_hp1)

        ok_hp2, _ = filter_listing("Pokemon S-Chinese Giratina V 280 HP CS6bC 150/131 Mint", 250.0, self.card, "raw")
        self.assertTrue(ok_hp2)

        # True condition "HP" or "Damaged" must be rejected
        ok_cond, reason_cond = filter_listing("Pokemon S-Chinese Giratina V CS6bC 150 HP Condition", 200.0, self.card, "raw")
        self.assertFalse(ok_cond)
        self.assertEqual(reason_cond, "damaged_or_played")

        ok_dmg, reason_dmg = filter_listing("Pokemon S-Chinese Giratina V CS6bC 150 Damaged Creased", 200.0, self.card, "raw")
        self.assertFalse(ok_dmg)
        self.assertEqual(reason_dmg, "damaged_or_played")

    def test_excludes_lots_and_accessories(self) -> None:
        ok_lot, reason_lot = filter_listing("Pokemon S-Chinese Giratina V CS6bC Lot x2 Bundle", 260.0, self.card, "raw")
        self.assertFalse(ok_lot)
        self.assertEqual(reason_lot, "lot_or_accessory")

        ok_case, reason_case = filter_listing("Acrylic Case Frame for Giratina V CS6bC 150", 200.0, self.card, "raw")
        self.assertFalse(ok_case)
        self.assertEqual(reason_case, "lot_or_accessory")

    def test_excludes_wrong_languages(self) -> None:
        ok_jp, reason_jp = filter_listing("Pokemon Japanese Giratina V Lost Abyss 111/100", 250.0, self.card, "raw")
        self.assertFalse(ok_jp)
        self.assertEqual(reason_jp, "wrong_language")

        ok_tw, reason_tw = filter_listing("Pokemon Traditional Chinese Taiwan Giratina V 150", 250.0, self.card, "raw")
        self.assertFalse(ok_tw)
        self.assertEqual(reason_tw, "wrong_language_traditional")

    def test_strict_raw_vs_psa10_vs_other_graders(self) -> None:
        # Raw mode rejects PSA 10, CGC, CCIC, PCG slabs
        for graded_title in (
            "Pokemon S-Chinese Giratina V CS6bC 150 PSA 10",
            "Pokemon S-Chinese Giratina V CS6bC 150 CGC 10",
            "Pokemon S-Chinese Giratina V CS6bC 150 CCIC 10",
            "Pokemon S-Chinese Giratina V CS6bC 150 PCG 10",
        ):
            ok, reason = filter_listing(graded_title, 260.0, self.card, "raw")
            self.assertFalse(ok, msg=f"Expected raw mode to reject: {graded_title}")
            self.assertEqual(reason, "graded_listing_in_raw_mode")

        # PSA 10 mode accepts genuine PSA 10 and rejects ungraded, PSA 9, CGC 10, CCIC 10, PCG 10
        ok_psa10, _ = filter_listing("Pokemon S-Chinese Giratina V CS6bC 150/131 PSA 10 Gem Mint", 490.0, self.card, "psa10")
        self.assertTrue(ok_psa10)

        ok_raw_in_psa, _ = filter_listing("Pokemon S-Chinese Giratina V CS6bC 150/131 Raw NM", 450.0, self.card, "psa10")
        self.assertFalse(ok_raw_in_psa)

        for other_slab in (
            "Pokemon S-Chinese Giratina V CS6bC 150 CGC 10",
            "Pokemon S-Chinese Giratina V CS6bC 150 CCIC 10 (PSA 10 quality)",
            "Pokemon S-Chinese Giratina V CS6bC 150 PCG 10 (PSA 10 comp)",
            "Pokemon S-Chinese Giratina V CS6bC 150 PSA 9",
        ):
            ok_other, _ = filter_listing(other_slab, 450.0, self.card, "psa10")
            self.assertFalse(ok_other, msg=f"Expected psa10 mode to reject: {other_slab}")


class TestPriceCardAndWatchlistContract(unittest.TestCase):
    def test_watchlist_contains_22_cards_and_5_spots(self) -> None:
        watchlist_path = _PROJECT_ROOT / "watchlist.json"
        with watchlist_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)

        self.assertEqual(data["schema_version"], "1.0.0")
        self.assertEqual(len(data["spots"]), 5)
        self.assertEqual(len(data["cards"]), 22)
        self.assertEqual(sum(1 for c in data["cards"] if c["is_discovery"]), 7)

    def test_price_card_fallback_and_live_aggregation(self) -> None:
        sample_card = {
            "id": "cs4ac-173-umbreon-vmax",
            "name_fr": "Noctali VMAX",
            "name_en": "Umbreon VMAX Alt Art",
            "name_cn": "月亮伊布VMAX CS4aC 173",
            "set_name": "Nine Colors Gathering",
            "set_code": "CS4aC",
            "card_number": "#173/132",
            "reference": "CS4aC #173",
            "category": "Alt Art",
            "rarity": "HR Alt Art",
            "is_discovery": False,
            "tags": ["Alt Art", "Gros Hit"],
            "fallback_raw_eur": 740.0,
            "fallback_psa10_eur": 1320.0,
            "liquidity": "Élevée",
            "sales_analyzed": 31,
            "undervalued_note": "",
            "search_query": "Pokemon S-Chinese Umbreon VMAX 173/132 CS4aC",
        }
        fx = {"EUR_CNY": 7.17, "USD_CNY": 6.71, "USD_EUR": 0.935}

        # Fallback when scrapers are blocked
        fallback_obj = price_card(sample_card, fx, {}, {}, {}, {})
        self.assertEqual(fallback_obj["raw_eur"], 740.0)
        self.assertEqual(fallback_obj["psa10_eur"], 1320.0)
        self.assertEqual(fallback_obj["max_buy_eur"], 455.84)
        self.assertEqual(fallback_obj["max_buy_cny"], 3268)

        # Live weighted median: eBay (750.0, w=0.55), Cardmarket (730.0, w=0.30), PriceCharting (710.0, w=0.15) -> 750.0
        live_obj = price_card(
            sample_card,
            fx,
            ebay_raw={"prices_eur": [740.0, 750.0, 760.0, 2500.0, 750.0]},
            ebay_psa10={"prices_eur": [1340.0, 1350.0, 1360.0]},
            cardmarket={"composite_eur": 730.0, "trend_30d_eur": 735.0},
            pricecharting={"raw_eur": 710.0, "psa10_eur": 1300.0},
        )
        self.assertEqual(live_obj["raw_eur"], 750.0)
        self.assertEqual(live_obj["psa10_eur"], 1350.0)
        self.assertEqual(live_obj["sources"]["outliers_removed"], 1)


class TestCustomImageImport(unittest.TestCase):
    def test_custom_import_takes_priority_and_compresses_to_webp(self) -> None:
        import tempfile
        from PIL import Image
        from scripts.fetch_images import ensure_card_image

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            custom_dir = tmp_path / "cards_import"
            out_dir = tmp_path / "assets"
            custom_dir.mkdir()
            out_dir.mkdir()

            card_id = "cbb3c-02-meowth"
            src_png = custom_dir / f"{card_id}.png"
            img = Image.new("RGB", (600, 840), (36, 39, 46))
            img.save(src_png, format="PNG")

            result = ensure_card_image(
                {"id": card_id, "image_urls": []},
                output_dir=str(out_dir),
                custom_dir=str(custom_dir),
                max_bytes=80_000,
            )

            self.assertEqual(result["status"], "webp_custom")
            self.assertTrue(result["image"].endswith(f"{card_id}.webp"))
            self.assertLessEqual(result["bytes"], 80_000)
            self.assertTrue((out_dir / f"{card_id}.webp").is_file())


if __name__ == "__main__":
    unittest.main()
