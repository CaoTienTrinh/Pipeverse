from __future__ import annotations

from typing import Any

from app.contracts.models import DatasetProfile


def suggest_cleaning_from_profile(profile: DatasetProfile) -> dict[str, Any]:
    suggestions: list[dict[str, Any]] = []
    caveats: list[str] = [
        "Mọi bước làm sạch sẽ tạo ra DatasetVersion Parquet mới (bất biến), không ghi đè dữ liệu gốc."
    ]

    # 1. Duplicate rows
    for warn in profile.warnings:
        if warn.code == "duplicate_rows" and (warn.count or 0) > 0:
            suggestions.append(
                {
                    "step": {"action": "drop_duplicates"},
                    "priority": "high",
                    "reason": f"Phát hiện {warn.count} dòng trùng lặp hoàn toàn ({round((warn.ratio or 0) * 100, 1)}%).",
                    "estimatedImpact": f"Loại bỏ ~{warn.count} dòng bản sao dư thừa.",
                }
            )

    # 2. Column-level suggestions
    for col in profile.columns:
        if col.missing >= 0.65:
            suggestions.append(
                {
                    "step": {"action": "drop_columns", "columns": [col.name]},
                    "priority": "high",
                    "reason": f"Cột '{col.name}' thiếu {round(col.missing * 100, 1)}% dữ liệu (> 65%).",
                    "estimatedImpact": f"Giảm nhiễu bằng cách loại bỏ cột '{col.name}'.",
                }
            )
        elif col.missing > 0.0:
            if col.type == "numeric":
                skew_val = float((col.stats or {}).get("skew") or 0.0)
                strategy = "median" if abs(skew_val) > 1.0 or (col.outliers or 0) > 0 else "mean"
                suggestions.append(
                    {
                        "step": {
                            "action": "fill_missing",
                            "column": col.name,
                            "strategy": strategy,
                        },
                        "priority": "medium" if col.missing < 0.15 else "high",
                        "reason": f"Cột số '{col.name}' thiếu {round(col.missing * 100, 1)}% giá trị.",
                        "estimatedImpact": f"Điền khuyết bằng {strategy} để bảo toàn cỡ mẫu cho phân tích.",
                    }
                )
            elif col.type in ("categorical", "ordinal", "boolean"):
                suggestions.append(
                    {
                        "step": {
                            "action": "fill_missing",
                            "column": col.name,
                            "strategy": "mode",
                        },
                        "priority": "medium",
                        "reason": f"Cột phân loại '{col.name}' thiếu {round(col.missing * 100, 1)}% giá trị.",
                        "estimatedImpact": "Điền khuyết bằng giá trị phổ biến nhất (mode).",
                    }
                )

        if col.type == "numeric" and (col.outliers or 0) > 0 and profile.rows >= 15:
            outlier_ratio = (col.outliers or 0) / max(1, profile.rows)
            if outlier_ratio >= 0.01:
                suggestions.append(
                    {
                        "step": {
                            "action": "handle_outliers",
                            "column": col.name,
                            "strategy": "clip_iqr",
                        },
                        "priority": "low" if outlier_ratio < 0.05 else "medium",
                        "reason": f"Cột '{col.name}' có {col.outliers} giá trị ngoại lai vượt ngưỡng 1.5×IQR.",
                        "estimatedImpact": f"Giới hạn (winsorize/clip) {col.outliers} điểm cực trị về biên IQR.",
                    }
                )

    for warn in profile.warnings:
        if warn.code == "constant_column" and warn.column:
            suggestions.append(
                {
                    "step": {"action": "drop_columns", "columns": [warn.column]},
                    "priority": "low",
                    "reason": f"Cột '{warn.column}' chỉ chứa một giá trị không đổi (phương sai = 0).",
                    "estimatedImpact": f"Loại bỏ cột hằng số '{warn.column}'.",
                }
            )

    summary = (
        f"Đề xuất {len(suggestions)} bước làm sạch tự động dựa trên hồ sơ dữ liệu ({profile.rows} dòng × {profile.cols} cột)."
        if suggestions
        else "Bộ dữ liệu hiện tại sạch, không phát hiện vấn đề trùng lặp hay khuyết thiếu nghiêm trọng."
    )

    return {
        "summary": summary,
        "result": {
            "totalSuggestions": len(suggestions),
            "suggestions": suggestions,
        },
        "rowsTotal": profile.rows,
        "rowsUsed": profile.rows,
        "method": "profile_rule_advisor",
        "caveats": caveats,
    }
