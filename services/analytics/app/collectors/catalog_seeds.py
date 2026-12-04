from __future__ import annotations

import datetime as dt
import math
import random
from typing import Any

import polars as pl


def _gen_fnb_coffee_orders() -> pl.DataFrame:
    rng = random.Random(202601)
    cities = [
        ("TP. Hồ Chí Minh", 0.48, 1.12),
        ("Hà Nội", 0.34, 1.04),
        ("Đà Nẵng", 0.18, 0.92),
    ]
    channels = ["Tại quán", "App giao hàng", "Mang đi"]
    payments = ["Ví điện tử", "Thẻ/QR", "Tiền mặt"]
    products = [
        ("Cà phê sữa đá", "Cà phê truyền thống", 39000),
        ("Bạc xỉu", "Cà phê truyền thống", 42000),
        ("Cold Brew Cam Sả", "Cà phê pha lạnh", 59000),
        ("Matcha Latte", "Trà & Matcha", 58000),
        ("Trà đào cam sả", "Trà trái cây", 52000),
        ("Croissant bơ Pháp", "Bánh ngọt", 45000),
        ("Combo Sáng Tỉnh Táo", "Combo", 79000),
    ]

    start_dt = dt.datetime(2026, 1, 1, 7, 0, 0)
    rows: list[dict[str, Any]] = []

    for i in range(615):
        day_offset = rng.randint(0, 119)
        hour = rng.choices(
            [7, 8, 9, 10, 12, 13, 15, 16, 19, 20, 21],
            weights=[9, 18, 15, 8, 14, 12, 9, 8, 10, 9, 5],
        )[0]
        minute = rng.randint(0, 59)
        order_dt = start_dt + dt.timedelta(days=day_offset, hours=hour - 7, minutes=minute)

        city_choice = rng.choices(cities, weights=[c[1] for c in cities])[0]
        city_name, _, city_mult = city_choice
        prod_name, category, base_price = rng.choices(
            products, weights=[24, 18, 12, 16, 15, 8, 7]
        )[0]
        channel = rng.choices(channels, weights=[46, 34, 20])[0]
        payment = rng.choices(payments, weights=[44, 38, 18])[0]

        qty = rng.choices([1, 2, 3, 4, 5], weights=[52, 28, 12, 5, 3])[0]
        discount = rng.choices([0, 5, 10, 15, 20], weights=[58, 16, 14, 8, 4])[0]
        growth_bump = 1.0 + (day_offset / 120.0) * 0.14
        revenue = round(
            (base_price * qty * city_mult * growth_bump * (1.0 - discount / 100.0)) / 1000.0
        ) * 1000

        # Intentional realistic corporate catering anomalies
        if i in (88, 241, 419, 550):
            qty = rng.randint(25, 45)
            revenue = base_price * qty
            channel = "App giao hàng"

        cust_pool = 95
        cust_idx = (
            rng.randint(1, 22) if rng.random() < 0.55 else rng.randint(23, cust_pool)
        )
        rating: int | None = rng.choices([5, 4, 3, 2, 1], weights=[46, 33, 12, 6, 3])[0]
        if rng.random() < 0.03:
            rating = None

        rows.append(
            {
                "order_id": f"ORD-{20260001 + i}",
                "customer_id": f"CUS-{cust_idx:03d}",
                "order_time": order_dt.strftime("%Y-%m-%d %H:%M:%S"),
                "city": city_name,
                "channel": channel,
                "product": prod_name,
                "category": category,
                "quantity": qty,
                "discount_pct": discount,
                "revenue_vnd": float(revenue),
                "payment_method": payment,
                "rating": rating,
            }
        )

    # Add 5 duplicate rows intentionally so Cleaning Advisor can also demonstrate deduplication
    for dup_idx in range(5):
        rows.append(dict(rows[dup_idx * 30]))

    return pl.DataFrame(rows)


def _gen_saas_likert_survey() -> pl.DataFrame:
    rng = random.Random(202602)
    likert_labels = {
        1: "Rất không hài lòng",
        2: "Không hài lòng",
        3: "Trung lập",
        4: "Hài lòng",
        5: "Rất hài lòng",
    }
    plans = [
        ("Starter", 49.0, 0.0, 9.5),
        ("Growth", 199.0, 0.45, 4.2),
        ("Enterprise", 890.0, 0.85, 1.4),
    ]
    industries = ["Fintech", "Bán lẻ", "Logistics", "EdTech", "Sản xuất"]
    rows: list[dict[str, Any]] = []

    for i in range(360):
        plan_name, base_mrr, sat_shift, base_sla = rng.choices(
            plans, weights=[44, 38, 18]
        )[0]
        industry = rng.choice(industries)

        def _pick_score(center: float) -> str:
            raw = round(rng.gauss(center, 0.85))
            clamped = max(1, min(5, int(raw)))
            return likert_labels[clamped]

        sla_hours = round(max(0.2, rng.gauss(base_sla, base_sla * 0.35)), 2)
        mrr = round(max(29.0, rng.gauss(base_mrr, base_mrr * 0.18)), 2)
        nps_raw = round(min(10, max(0, rng.gauss(6.4 + sat_shift * 2.6 - sla_hours * 0.18, 1.6))))
        seats = (
            rng.randint(2, 10)
            if plan_name == "Starter"
            else (rng.randint(8, 45) if plan_name == "Growth" else rng.randint(35, 250))
        )

        rows.append(
            {
                "respondent_id": f"SURV-{1001 + i}",
                "plan_tier": plan_name,
                "industry": industry,
                "team_seats": seats,
                "monthly_spend_usd": mrr,
                "support_response_hours": sla_hours,
                "nps_score": nps_raw,
                "q1_onboarding_ease": _pick_score(3.6 + sat_shift * 0.7),
                "q2_analytics_speed": _pick_score(3.9 + sat_shift * 0.6),
                "q3_data_reliability": _pick_score(4.0 + sat_shift * 0.5),
                "q4_support_quality": _pick_score(3.3 + sat_shift * 0.9),
                "q5_value_for_money": _pick_score(3.4 + sat_shift * 0.4),
            }
        )

    return pl.DataFrame(rows)


def _gen_vn_bluechip_ohlcv() -> pl.DataFrame:
    rng = random.Random(202603)
    tickers = [
        ("FPT", "Công nghệ", 128.5, 0.0012, 0.016, 4_200_000),
        ("VCB", "Ngân hàng", 91.0, 0.0005, 0.011, 2_100_000),
        ("HPG", "Thép & Công nghiệp", 27.4, 0.0007, 0.021, 18_500_000),
        ("MWG", "Bán lẻ", 61.2, 0.0009, 0.019, 6_800_000),
    ]

    # Generate 130 business trading days in 2026
    trading_days: list[dt.date] = []
    cur = dt.date(2026, 1, 2)
    while len(trading_days) < 130:
        if cur.weekday() < 5:
            trading_days.append(cur)
        cur += dt.timedelta(days=1)

    rows: list[dict[str, Any]] = []
    for ticker, sector, init_price, drift, vol, base_volume in tickers:
        price = init_price
        for idx, d in enumerate(trading_days):
            ret = rng.gauss(drift, vol)
            vol_mult = max(0.45, rng.lognormvariate(0.0, 0.32))

            # Inject realistic earnings / macro shock days for anomaly detection
            if (ticker == "FPT" and idx in (42, 97)) or (ticker == "HPG" and idx in (58, 111)):
                ret = 0.068 if idx % 2 == 0 else -0.064
                vol_mult = 3.9

            open_p = round(price * (1.0 + rng.gauss(0.0, 0.004)), 2)
            close_p = round(max(5.0, open_p * math.exp(ret)), 2)
            intraday_span = abs(close_p - open_p) + open_p * abs(rng.gauss(0.006, 0.004))
            high_p = round(max(open_p, close_p) + intraday_span * 0.55, 2)
            low_p = round(max(1.0, min(open_p, close_p) - intraday_span * 0.45), 2)
            volume = int(round(base_volume * vol_mult, -2))
            turnover_billion = round((close_p * 1000.0 * volume) / 1_000_000_000.0, 2)
            pct_change = round(((close_p - price) / price) * 100.0, 2)
            price = close_p

            rows.append(
                {
                    "trading_date": d.isoformat(),
                    "ticker": ticker,
                    "sector": sector,
                    "open_thousand_vnd": open_p,
                    "high_thousand_vnd": high_p,
                    "low_thousand_vnd": low_p,
                    "close_thousand_vnd": close_p,
                    "return_pct": pct_change,
                    "volume": volume,
                    "turnover_billion_vnd": turnover_billion,
                }
            )

    return pl.DataFrame(rows)


def _gen_vn_macro_provincial() -> pl.DataFrame:
    rng = random.Random(202604)
    regions: list[tuple[str, float, float, list[str]]] = [
        (
            "Đồng bằng sông Hồng",
            118.0,
            46.0,
            [
                "Hà Nội",
                "Hải Phòng",
                "Quảng Ninh",
                "Bắc Ninh",
                "Hải Dương",
                "Hưng Yên",
                "Vĩnh Phúc",
                "Thái Bình",
                "Nam Định",
                "Hà Nam",
                "Ninh Bình",
            ],
        ),
        (
            "Đông Nam Bộ",
            142.0,
            64.0,
            [
                "TP. Hồ Chí Minh",
                "Bình Dương",
                "Đồng Nai",
                "Bà Rịa - Vũng Tàu",
                "Tây Ninh",
                "Bình Phước",
            ],
        ),
        (
            "Bắc Trung Bộ & Duyên hải miền Trung",
            86.0,
            36.0,
            [
                "Đà Nẵng",
                "Thanh Hóa",
                "Nghệ An",
                "Hà Tĩnh",
                "Quảng Bình",
                "Quảng Trị",
                "Thừa Thiên Huế",
                "Quảng Nam",
                "Quảng Ngãi",
                "Bình Định",
                "Phú Yên",
                "Khánh Hòa",
                "Ninh Thuận",
                "Bình Thuận",
            ],
        ),
        (
            "Đồng bằng sông Cửu Long",
            79.0,
            31.0,
            [
                "Cần Thơ",
                "Long An",
                "Tiền Giang",
                "Bến Tre",
                "Trà Vinh",
                "Vĩnh Long",
                "Đồng Tháp",
                "An Giang",
                "Kiên Giang",
                "Hậu Giang",
                "Sóc Trăng",
                "Bạc Liêu",
                "Cà Mau",
            ],
        ),
        (
            "Trung du & Miền núi phía Bắc",
            68.0,
            24.0,
            [
                "Thái Nguyên",
                "Bắc Giang",
                "Phú Thọ",
                "Lào Cai",
                "Yên Bái",
                "Tuyên Quang",
                "Lạng Sơn",
                "Cao Bằng",
                "Bắc Kạn",
                "Hà Giang",
                "Sơn La",
                " Hòa Bình".strip(),
                "Điện Biên",
                "Lai Châu",
            ],
        ),
        (
            "Tây Nguyên",
            72.0,
            29.0,
            ["Đắk Lắk", "Lâm Đồng", "Gia Lai", "Đắk Nông", "Kon Tum"],
        ),
    ]

    major_hubs = {
        "TP. Hồ Chí Minh": (9450.0, 178.5, 81.0, 0.82),
        "Hà Nội": (8620.0, 163.2, 69.5, 0.80),
        "Bình Dương": (2850.0, 172.4, 84.5, 0.76),
        "Quảng Ninh": (1390.0, 195.0, 68.0, 0.74),
        "Hải Phòng": (2120.0, 168.0, 58.0, 0.75),
        "Đà Nẵng": (1260.0, 129.5, 87.5, 0.79),
    }

    rows: list[dict[str, Any]] = []
    idx = 1
    for region_name, base_grdp, base_urb, provs in regions:
        for prov in provs:
            if prov in major_hubs:
                pop_k, grdp_pc, urb_pct, dti = major_hubs[prov]
            else:
                pop_k = round(max(320.0, rng.gauss(1380.0, 520.0)), 1)
                urb_pct = round(min(78.0, max(14.0, rng.gauss(base_urb, 9.5))), 1)
                grdp_pc = round(
                    max(42.0, base_grdp + (urb_pct - base_urb) * 1.15 + rng.gauss(0.0, 14.0)),
                    1,
                )
                dti = round(
                    min(0.85, max(0.42, 0.48 + (grdp_pc / 280.0) * 0.42 + rng.gauss(0.0, 0.04))),
                    3,
                )

            ind_share = round(
                min(72.0, max(16.0, 22.0 + (grdp_pc - 50.0) * 0.31 + rng.gauss(0.0, 5.5))),
                1,
            )
            productivity = round(grdp_pc * rng.uniform(1.68, 2.05), 1)
            fdi_musd = round(max(12.0, (grdp_pc**1.7) * rng.uniform(0.18, 0.65)), 1)

            rows.append(
                {
                    "province_code": f"VN-{idx:02d}",
                    "province": prov,
                    "region": region_name,
                    "population_thousand": pop_k,
                    "grdp_per_capita_million_vnd": grdp_pc,
                    "urbanization_pct": urb_pct,
                    "industrial_share_pct": ind_share,
                    "labor_productivity_million_vnd": productivity,
                    "digital_transformation_index": dti,
                    "fdi_registered_million_usd": fdi_musd,
                }
            )
            idx += 1

    return pl.DataFrame(rows)


def _gen_vn_holidays_weather_fx_2026() -> pl.DataFrame:
    rng = random.Random(202605)
    holidays: dict[str, str] = {
        "2026-01-01": "Tết Dương lịch",
        "2026-02-16": "Nghỉ Tết Nguyên đán Bính Ngọ",
        "2026-02-17": "Mùng 1 Tết Nguyên đán",
        "2026-02-18": "Mùng 2 Tết Nguyên đán",
        "2026-02-19": "Mùng 3 Tết Nguyên đán",
        "2026-02-20": "Nghỉ Tết Nguyên đán",
        "2026-04-26": "Giỗ Tổ Hùng Vương",
        "2026-04-30": "Ngày Thống nhất",
        "2026-05-01": "Quốc tế Lao động",
        "2026-09-02": "Quốc khánh",
    }

    start = dt.date(2026, 1, 1)
    fx = 25420.0
    rows: list[dict[str, Any]] = []
    for day_idx in range(365):
        cur = start + dt.timedelta(days=day_idx)
        iso = cur.isoformat()
        is_wknd = cur.weekday() >= 5
        hol_name = holidays.get(iso)
        is_hol = hol_name is not None

        # Seasonal curve across the year
        seasonal = math.sin(((day_idx - 45) / 365.0) * 2.0 * math.pi)
        avg_temp = round(26.5 + 4.8 * seasonal + rng.gauss(0.0, 1.3), 1)
        rain_mm = round(
            max(0.0, (14.0 * max(0.0, seasonal) + rng.gauss(2.0, 9.0)))
            if rng.random() < (0.55 if seasonal > 0 else 0.22)
            else 0.0,
            1,
        )
        fx = round(max(24800.0, min(26500.0, fx + rng.gauss(1.2, 18.0))), 1)
        demand_idx = round(
            100.0
            + (24.0 if is_hol else (9.5 if is_wknd else 0.0))
            - (0.18 * rain_mm)
            + rng.gauss(0.0, 4.0),
            1,
        )

        rows.append(
            {
                "date": iso,
                "is_weekend": is_wknd,
                "is_public_holiday": is_hol,
                "holiday_name": hol_name or "Ngày thường",
                "avg_temp_c": avg_temp,
                "rainfall_mm": rain_mm,
                "usd_vnd_reference": fx,
                "retail_demand_index": demand_idx,
            }
        )

    return pl.DataFrame(rows)


CATALOG_REGISTRY: list[dict[str, Any]] = [
    {
        "slug": "fnb-coffee-orders-vn",
        "name": "Đơn hàng Chuỗi Quán Cà phê Việt Nam (Q1–Q2/2026)",
        "category": "domain_demo",
        "domain": "retail",
        "datasetKind": "event_log",
        "summary": "620 giao dịch bán lẻ đa kênh tại TP.HCM, Hà Nội, Đà Nẵng kèm doanh thu, chiết khấu, khách hàng lặp lại và vài đơn tiệc công ty ngoại lai.",
        "description": "Bộ dữ liệu giao dịch F&B mô phỏng thực tế vận hành chuỗi quán cà phê tại 3 thành phố lớn. Thích hợp để kiểm thử làm sạch dữ liệu (dòng trùng, thiếu đánh giá), phân tích Retail Pack (Pareto 80/20, RFM khách hàng) và kiểm định chênh lệch giá trị đơn giữa các kênh/thành phố.",
        "sourceName": "Pipeverse Controlled Retail Generator",
        "sourceUrl": None,
        "license": "CC0-1.0 (Synthetic Open Use)",
        "updateFrequency": "static",
        "coverageTemporal": "2026-01-01 → 2026-04-30",
        "coverageGeo": "TP. Hồ Chí Minh, Hà Nội, Đà Nẵng",
        "rows": 620,
        "cols": 12,
        "lastUpdatedAt": "2026-12-04T00:00:00Z",
        "tags": ["f&b", "retail", "rfm", "pareto", "cleaning-demo"],
        "recommendedTools": [
            "retail.overview",
            "compare_groups",
            "detect_anomaly",
            "suggest_cleaning",
            "build_board",
        ],
        "columnDictionary": [
            {
                "name": "order_id",
                "semanticType": "id",
                "subType": "identifier",
                "description": "Mã đơn hàng (có 5 bản ghi lặp có chủ đích để thử nghiệm khử trùng lặp).",
                "example": "ORD-20260001",
            },
            {
                "name": "customer_id",
                "semanticType": "id",
                "subType": "identifier",
                "description": "Mã định danh khách hàng thành viên phục vụ phân tích RFM.",
                "example": "CUS-012",
            },
            {
                "name": "order_time",
                "semanticType": "datetime",
                "subType": "datetime",
                "description": "Thời điểm phát sinh đơn hàng (YYYY-MM-DD HH:MM:SS).",
                "example": "2026-02-14 08:35:00",
            },
            {
                "name": "city",
                "semanticType": "geo",
                "subType": "admin_area",
                "description": "Thành phố đặt cửa hàng.",
                "example": "TP. Hồ Chí Minh",
            },
            {
                "name": "channel",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Kênh bán hàng (Tại quán, App giao hàng, Mang đi).",
                "example": "Tại quán",
            },
            {
                "name": "product",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Tên món đồ uống / bánh ngọt.",
                "example": "Cà phê sữa đá",
            },
            {
                "name": "category",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Nhóm thực đơn.",
                "example": "Cà phê truyền thống",
            },
            {
                "name": "quantity",
                "semanticType": "numeric",
                "subType": "integer",
                "description": "Số lượng sản phẩm trong đơn.",
                "example": 2,
            },
            {
                "name": "discount_pct",
                "semanticType": "numeric",
                "subType": "percentage",
                "unit": "%",
                "description": "Tỷ lệ khuyến mãi áp dụng (%).",
                "example": 10,
            },
            {
                "name": "revenue_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "VND",
                "description": "Doanh thu thực thu sau chiết khấu (VNĐ).",
                "example": 85000,
            },
            {
                "name": "payment_method",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Phương thức thanh toán.",
                "example": "Ví điện tử",
            },
            {
                "name": "rating",
                "semanticType": "ordinal",
                "subType": "likert",
                "description": "Điểm đánh giá đơn hàng từ 1 đến 5 sao (~3% khuyết thiếu).",
                "example": 5,
            },
        ],
        "generator": _gen_fnb_coffee_orders,
    },
    {
        "slug": "saas-customer-likert-survey",
        "name": "Khảo sát Hài lòng Khách hàng B2B SaaS (Thang đo Likert & NPS)",
        "category": "domain_demo",
        "domain": "survey",
        "datasetKind": "survey",
        "summary": "360 phản hồi khách hàng doanh nghiệp với 5 câu hỏi Likert 5 mức độ, gói thuê bao Starter/Growth/Enterprise, thời gian phản hồi SLA và điểm NPS.",
        "description": "Dữ liệu khảo sát CSAT & NPS chuyên biệt cho phân tích trải nghiệm khách hàng B2B: trực quan hóa tháp phân kỳ Likert, kiểm định ANOVA/Kruskal-Wallis điểm NPS giữa các hạng gói cước, và tương quan giữa tốc độ hỗ trợ SLA với mức độ hài lòng.",
        "sourceName": "Pipeverse Controlled Survey Benchmark",
        "sourceUrl": None,
        "license": "CC0-1.0 (Synthetic Open Use)",
        "updateFrequency": "static",
        "coverageTemporal": "Q3/2026",
        "coverageGeo": "APAC / Việt Nam",
        "rows": 360,
        "cols": 12,
        "lastUpdatedAt": "2026-12-04T00:00:00Z",
        "tags": ["survey", "likert", "nps", "b2b-saas", "anova"],
        "recommendedTools": [
            "compare_groups",
            "correlate",
            "build_board",
            "describe_stats",
        ],
        "columnDictionary": [
            {
                "name": "respondent_id",
                "semanticType": "id",
                "subType": "identifier",
                "description": "Mã phản hồi khảo sát.",
                "example": "SURV-1001",
            },
            {
                "name": "plan_tier",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Gói dịch vụ khách hàng đang sử dụng (Starter, Growth, Enterprise).",
                "example": "Growth",
            },
            {
                "name": "industry",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Lĩnh vực hoạt động của doanh nghiệp.",
                "example": "Fintech",
            },
            {
                "name": "team_seats",
                "semanticType": "numeric",
                "subType": "integer",
                "description": "Số lượng tài khoản người dùng hoạt động.",
                "example": 24,
            },
            {
                "name": "monthly_spend_usd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "USD",
                "description": "Chi tiêu định kỳ hằng tháng (MRR tính bằng USD).",
                "example": 199.0,
            },
            {
                "name": "support_response_hours",
                "semanticType": "numeric",
                "subType": "duration",
                "unit": "hours",
                "description": "Thời gian phản hồi hỗ trợ kỹ thuật trung bình (giờ).",
                "example": 3.8,
            },
            {
                "name": "nps_score",
                "semanticType": "numeric",
                "subType": "integer",
                "description": "Điểm Net Promoter Score (0–10).",
                "example": 8,
            },
            {
                "name": "q1_onboarding_ease",
                "semanticType": "ordinal",
                "subType": "likert",
                "description": "Đánh giá độ dễ dàng khi tích hợp ban đầu (5 mức Likert).",
                "example": "Hài lòng",
            },
            {
                "name": "q2_analytics_speed",
                "semanticType": "ordinal",
                "subType": "likert",
                "description": "Đánh giá tốc độ truy vấn và trực quan hóa dữ liệu.",
                "example": "Rất hài lòng",
            },
            {
                "name": "q3_data_reliability",
                "semanticType": "ordinal",
                "subType": "likert",
                "description": "Đánh giá độ tin cậy và minh bạch của kết quả số liệu.",
                "example": "Hài lòng",
            },
            {
                "name": "q4_support_quality",
                "semanticType": "ordinal",
                "subType": "likert",
                "description": "Đánh giá chất lượng đội ngũ hỗ trợ kỹ thuật.",
                "example": "Trung lập",
            },
            {
                "name": "q5_value_for_money",
                "semanticType": "ordinal",
                "subType": "likert",
                "description": "Đánh giá hiệu quả chi phí trên giá trị mang lại.",
                "example": "Hài lòng",
            },
        ],
        "generator": _gen_saas_likert_survey,
    },
    {
        "slug": "vn-bluechip-ohlcv-daily",
        "name": "Chuỗi Giá & Thanh khoản OHLCV Cổ phiếu Bluechip (130 Phiên)",
        "category": "domain_demo",
        "domain": "finance",
        "datasetKind": "timeseries",
        "summary": "520 bản ghi OHLCV theo phiên của 4 mã đại diện (FPT, VCB, HPG, MWG) kèm tỷ suất sinh lời ngày, giá trị giao dịch và các phiên đột biến thanh khoản.",
        "description": "Chuỗi thời gian tài chính tần suất ngày cho 4 cổ phiếu vốn hóa lớn đại diện các ngành Công nghệ, Ngân hàng, Công nghiệp và Bán lẻ. Tối ưu để chạy phát hiện phiên giao dịch bất thường (Rolling Z-Score), so sánh biến động giữa các mã và vẽ Time Series zoom.",
        "sourceName": "Pipeverse Quantitative Market Simulator (GBM + Jump Shock)",
        "sourceUrl": None,
        "license": "CC0-1.0 (Synthetic Benchmark — Non-Advisory)",
        "updateFrequency": "daily",
        "coverageTemporal": "130 phiên giao dịch năm 2026",
        "coverageGeo": "Thị trường Việt Nam",
        "rows": 520,
        "cols": 10,
        "lastUpdatedAt": "2026-12-04T00:00:00Z",
        "tags": ["ohlcv", "finance", "timeseries", "anomaly-detection", "volatility"],
        "recommendedTools": [
            "detect_anomaly",
            "compare_groups",
            "correlate",
            "build_board",
        ],
        "columnDictionary": [
            {
                "name": "trading_date",
                "semanticType": "datetime",
                "subType": "date",
                "description": "Ngày giao dịch (YYYY-MM-DD).",
                "example": "2026-03-18",
            },
            {
                "name": "ticker",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Mã chứng khoán (FPT, VCB, HPG, MWG).",
                "example": "FPT",
            },
            {
                "name": "sector",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Nhóm ngành phân loại.",
                "example": "Công nghệ",
            },
            {
                "name": "open_thousand_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "nghìn VNĐ",
                "description": "Giá mở cửa (nghìn VNĐ/cổ phiếu).",
                "example": 129.4,
            },
            {
                "name": "high_thousand_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "nghìn VNĐ",
                "description": "Giá cao nhất phiên.",
                "example": 131.8,
            },
            {
                "name": "low_thousand_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "nghìn VNĐ",
                "description": "Giá thấp nhất phiên.",
                "example": 128.6,
            },
            {
                "name": "close_thousand_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "nghìn VNĐ",
                "description": "Giá đóng cửa phiên.",
                "example": 131.2,
            },
            {
                "name": "return_pct",
                "semanticType": "numeric",
                "subType": "percentage",
                "unit": "%",
                "description": "Tỷ suất sinh lời theo phiên (%).",
                "example": 1.45,
            },
            {
                "name": "volume",
                "semanticType": "numeric",
                "subType": "integer",
                "description": "Khối lượng khớp lệnh (cổ phiếu).",
                "example": 4350000,
            },
            {
                "name": "turnover_billion_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "tỷ VNĐ",
                "description": "Giá trị giao dịch ước tính trong phiên (tỷ VNĐ).",
                "example": 570.72,
            },
        ],
        "generator": _gen_vn_bluechip_ohlcv,
    },
    {
        "slug": "vn-macro-provincial-stats",
        "name": "Chỉ số Kinh tế – Dân số – Chuyển đổi số 63 Tỉnh/Thành",
        "category": "public_benchmark",
        "domain": "macro",
        "datasetKind": "geo",
        "summary": "63 địa phương thuộc 6 vùng kinh tế - xã hội với dân số, GRDP bình quân đầu người, tỷ lệ đô thị hóa, năng suất lao động, DTI và vốn FDI.",
        "description": "Bộ chỉ tiêu chuẩn đối chiếu cấp địa phương giúp Analyst thực hành kiểm định chênh lệch vùng miền (ANOVA / Kruskal-Wallis), quét ma trận tương quan có hiệu chỉnh FDR giữa đô thị hóa – chuyển đổi số – năng suất lao động, và phát hiện các cực tăng trưởng nổi trội.",
        "sourceName": "Pipeverse Provincial Socio-Economic Benchmark Synthesis",
        "sourceUrl": None,
        "license": "CC0-1.0 (Educational & Analytical Benchmark)",
        "updateFrequency": "annual",
        "coverageTemporal": "Năm tham chiếu 2025–2026",
        "coverageGeo": "Việt Nam (63 Tỉnh/Thành phố, 6 vùng KT-XH)",
        "rows": 63,
        "cols": 10,
        "lastUpdatedAt": "2026-12-04T00:00:00Z",
        "tags": ["macro", "provincial", "benchmark", "correlation", "vietnam"],
        "recommendedTools": [
            "correlate",
            "compare_groups",
            "detect_anomaly",
            "describe_stats",
        ],
        "columnDictionary": [
            {
                "name": "province_code",
                "semanticType": "id",
                "subType": "identifier",
                "description": "Mã định danh địa phương chuẩn nội bộ.",
                "example": "VN-01",
            },
            {
                "name": "province",
                "semanticType": "geo",
                "subType": "admin_area",
                "description": "Tên Tỉnh / Thành phố trực thuộc Trung ương.",
                "example": "Hà Nội",
            },
            {
                "name": "region",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Vùng kinh tế - xã hội (6 vùng).",
                "example": "Đồng bằng sông Hồng",
            },
            {
                "name": "population_thousand",
                "semanticType": "numeric",
                "subType": "float",
                "unit": "nghìn người",
                "description": "Quy mô dân số trung bình (nghìn người).",
                "example": 8620.0,
            },
            {
                "name": "grdp_per_capita_million_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "triệu VNĐ",
                "description": "GRDP bình quân đầu người/năm (triệu VNĐ).",
                "example": 163.2,
            },
            {
                "name": "urbanization_pct",
                "semanticType": "numeric",
                "subType": "percentage",
                "unit": "%",
                "description": "Tỷ lệ dân số thành thị (%).",
                "example": 69.5,
            },
            {
                "name": "industrial_share_pct",
                "semanticType": "numeric",
                "subType": "percentage",
                "unit": "%",
                "description": "Tỷ trọng công nghiệp – xây dựng trong GRDP (%).",
                "example": 44.8,
            },
            {
                "name": "labor_productivity_million_vnd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "triệu VNĐ",
                "description": "Năng suất lao động xã hội (triệu VNĐ/lao động).",
                "example": 312.4,
            },
            {
                "name": "digital_transformation_index",
                "semanticType": "numeric",
                "subType": "float",
                "description": "Chỉ số chuyển đổi số cấp tỉnh DTI (thang 0–1).",
                "example": 0.80,
            },
            {
                "name": "fdi_registered_million_usd",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "triệu USD",
                "description": "Vốn FDI đăng ký lũy kế tham chiếu (triệu USD).",
                "example": 4120.5,
            },
        ],
        "generator": _gen_vn_macro_provincial,
    },
    {
        "slug": "vn-holidays-weather-fx-2026",
        "name": "Dữ liệu Tham chiếu: Lịch Lễ Tết, Thời tiết & Tỷ giá USD/VND 2026",
        "category": "reference",
        "domain": "reference",
        "datasetKind": "timeseries",
        "summary": "365 ngày năm 2026 kèm cờ cuối tuần, kỳ nghỉ lễ chính thức tại Việt Nam, nhiệt độ/lượng mưa trung bình, tỷ giá USD/VND và chỉ số sức cầu bán lẻ.",
        "description": "Bảng dữ liệu tham chiếu khóa theo ngày (YYYY-MM-DD) để đối chiếu mùa vụ kinh doanh, kiểm định tác động của ngày lễ/cuối tuần hoặc mưa lớn lên sức cầu tiêu dùng và biến động tỷ giá.",
        "sourceName": "Pipeverse Calendar & Macro Reference Table",
        "sourceUrl": None,
        "license": "CC0-1.0 (Public Domain Reference)",
        "updateFrequency": "daily",
        "coverageTemporal": "2026-01-01 → 2026-12-31 (365 ngày)",
        "coverageGeo": "Việt Nam",
        "rows": 365,
        "cols": 8,
        "lastUpdatedAt": "2026-12-04T00:00:00Z",
        "tags": ["reference", "holidays", "weather", "fx-rate", "calendar-2026"],
        "recommendedTools": [
            "compare_groups",
            "correlate",
            "detect_anomaly",
            "build_board",
        ],
        "columnDictionary": [
            {
                "name": "date",
                "semanticType": "datetime",
                "subType": "date",
                "description": "Ngày dương lịch chuẩn ISO (YYYY-MM-DD), dùng làm khóa đối chiếu thời gian.",
                "example": "2026-02-17",
            },
            {
                "name": "is_weekend",
                "semanticType": "boolean",
                "subType": "binary",
                "description": "Cờ đánh dấu Thứ Bảy / Chủ Nhật.",
                "example": True,
            },
            {
                "name": "is_public_holiday",
                "semanticType": "boolean",
                "subType": "binary",
                "description": "Cờ ngày nghỉ lễ chính thức tại Việt Nam.",
                "example": True,
            },
            {
                "name": "holiday_name",
                "semanticType": "categorical",
                "subType": "nominal",
                "description": "Tên kỳ nghỉ lễ hoặc 'Ngày thường'.",
                "example": "Mùng 1 Tết Nguyên đán",
            },
            {
                "name": "avg_temp_c",
                "semanticType": "numeric",
                "subType": "float",
                "unit": "°C",
                "description": "Nhiệt độ trung bình ngày tham chiếu (°C).",
                "example": 27.4,
            },
            {
                "name": "rainfall_mm",
                "semanticType": "numeric",
                "subType": "float",
                "unit": "mm",
                "description": "Lượng mưa trong ngày (mm).",
                "example": 12.5,
            },
            {
                "name": "usd_vnd_reference",
                "semanticType": "numeric",
                "subType": "currency",
                "unit": "VND",
                "description": "Tỷ giá tham chiếu USD/VND.",
                "example": 25450.0,
            },
            {
                "name": "retail_demand_index",
                "semanticType": "numeric",
                "subType": "float",
                "description": "Chỉ số sức cầu tiêu dùng bán lẻ (cơ sở = 100).",
                "example": 122.6,
            },
        ],
        "generator": _gen_vn_holidays_weather_fx_2026,
    },
]


def list_catalog_metadata() -> list[dict[str, Any]]:
    return [
        {k: v for k, v in entry.items() if k != "generator"}
        for entry in CATALOG_REGISTRY
    ]


def get_catalog_entry(slug: str) -> dict[str, Any] | None:
    for entry in CATALOG_REGISTRY:
        if entry["slug"] == slug:
            return entry
    return None


def generate_catalog_dataframe(slug: str) -> pl.DataFrame:
    entry = get_catalog_entry(slug)
    if entry is None:
        raise KeyError(f"Catalog dataset '{slug}' not found")
    gen_fn = entry["generator"]
    return gen_fn()
