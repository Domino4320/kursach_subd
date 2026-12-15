import csv
from datetime import datetime
import io
import json
import os
from typing import Any

from fpdf import FPDF


def _format_ru_dt(val: Any) -> str:
    if not val:
        return "—"
    if isinstance(val, datetime):
        return val.strftime("%d.%m.%Y %H:%M")
    try:
        s = str(val).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        return dt.strftime("%d.%m.%Y %H:%M")
    except Exception:
        return str(val)[:16]


def _find_cyrillic_font() -> tuple[str | None, str | None]:
    candidates = [
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        (
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ),
    ]
    for reg, bold in candidates:
        if os.path.exists(reg):
            return reg, bold if os.path.exists(bold) else reg
    return None, None


CURRENCY_SYMBOLS: dict[str, str] = {
    "RUB": "₽",
    "BYN": "BYN",
    "USD": "$",
    "EUR": "€",
    "KZT": "KZT",
}


def _fmt_price(val: Any, currency: str) -> str:
    if val is None or val == "":
        return "—"
    try:
        num = float(val)
    except Exception:
        return str(val)
    cur = (currency or "RUB").upper()
    sym = CURRENCY_SYMBOLS.get(cur, cur)
    if cur in ("RUB", "KZT"):
        formatted = f"{num:,.0f}".replace(",", " ")
    else:
        formatted = f"{num:,.2f}".replace(",", " ")
    return f"{formatted} {sym}"


class AnalyticsExportGenerator:
    """
    Реализация UC-15: Экспорт истории цен и аналитики в форматах CSV, JSON и PDF.
    Генерирует файлы в оперативной памяти (BytesIO) в выбранной пользователем валюте.
    """

    @staticmethod
    def generate_csv(
        product: dict[str, Any],
        analytics: dict[str, Any],
        history: list[dict[str, Any]],
        currency: str = "RUB",
    ) -> bytes:
        cur = (currency or "RUB").upper()
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["# ОТЧЕТ АНАЛИТИЧЕСКОГО ТЕРМИНАЛА PULSEPRICE"])
        writer.writerow(["Товар", product.get("title")])
        writer.writerow(["Артикул", product.get("article")])
        writer.writerow(["Маркетплейс", product.get("marketplace_name")])
        writer.writerow(["Валюта отчета", cur])
        cur_price_val = analytics.get("current_price")
        cur_price_csv = cur_price_val if (cur_price_val and float(cur_price_val) > 0) else "Нет в наличии / недоступен"
        writer.writerow([f"Текущая цена ({cur})", cur_price_csv])
        writer.writerow([f"Минимальная цена ({cur})", analytics.get("min_price")])
        writer.writerow([f"Максимальная цена ({cur})", analytics.get("max_price")])
        writer.writerow([f"Средняя цена ({cur})", analytics.get("avg_price")])
        writer.writerow([f"Медианная цена ({cur})", analytics.get("median_price")])
        writer.writerow(["Детекция фейковой скидки", "ДА (Завышена)" if analytics.get("is_fake_discount") else "НЕТ (Честная цена)"])
        writer.writerow([])
        writer.writerow(["Дата и время", f"Фактическая цена ({cur})", f"Зачеркнутая цена ({cur})", "В наличии"])

        for pt in history:
            writer.writerow(
                [
                    _format_ru_dt(pt.get("recorded_at")),
                    pt.get("price"),
                    pt.get("original_price") or "",
                    "Да" if pt.get("in_stock") else "Нет",
                ]
            )
        return "\ufeff".encode("utf-8") + buf.getvalue().encode("utf-8")

    @staticmethod
    def generate_json(
        product: dict[str, Any],
        analytics: dict[str, Any],
        history: list[dict[str, Any]],
        currency: str = "RUB",
    ) -> bytes:
        cur = (currency or "RUB").upper()
        payload = {
            "generated_at": datetime.utcnow().strftime("%d.%m.%Y %H:%M"),
            "system": "PulsePrice — Аналитика маркетплейсов",
            "currency": cur,
            "product": {
                "id": product.get("id"),
                "article": product.get("article"),
                "marketplace": product.get("marketplace_name"),
                "title": product.get("title"),
                "brand": product.get("brand"),
                "url": product.get("url"),
            },
            "analytics_summary": {**analytics, "currency": cur},
            "price_history": history,
        }
        return json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode("utf-8")

    @staticmethod
    def generate_pdf(
        product: dict[str, Any],
        analytics: dict[str, Any],
        history: list[dict[str, Any]],
        currency: str = "RUB",
    ) -> bytes:
        """
        Формирует оформленный PDF-отчет на русском языке с таблицами и цветовой палитрой PulsePrice.
        """
        cur = (currency or "RUB").upper()
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        reg_font, bold_font = _find_cyrillic_font()
        if reg_font:
            pdf.add_font("DejaVu", "", reg_font)
            pdf.add_font("DejaVu", "B", bold_font or reg_font)
            font_family = "DejaVu"
        else:
            font_family = "Helvetica"

        pdf.set_fill_color(20, 25, 32)
        pdf.rect(0, 0, 210, 32, style="F")
        pdf.set_fill_color(229, 185, 76)
        pdf.rect(0, 32, 210, 1.5, style="F")

        pdf.set_xy(15, 9)
        pdf.set_font(font_family, "B", 16)
        pdf.set_text_color(229, 185, 76)
        pdf.cell(0, 8, "PULSEPRICE", ln=True)

        pdf.set_x(15)
        pdf.set_font(font_family, "", 10)
        pdf.set_text_color(220, 224, 230)
        pdf.cell(0, 6, f"Аналитический отчет по товару  •  Сформирован: {datetime.now().strftime('%d.%m.%Y %H:%M')}", ln=True)

        pdf.set_y(42)
        pdf.set_text_color(21, 25, 34)
        pdf.set_font(font_family, "B", 13)
        title = str(product.get("title") or "Товар")
        pdf.multi_cell(0, 6.5, title)
        pdf.ln(2)

        pdf.set_font(font_family, "", 9.5)
        pdf.set_text_color(90, 98, 112)
        mp_name = product.get("marketplace_name") or product.get("marketplace_code", "").upper()
        brand = product.get("brand") or "Не указан"
        pdf.cell(0, 5.5, f"Маркетплейс: {mp_name}   |   Артикул: #{product.get('article')}   |   Бренд: {brand}", ln=True)
        pdf.cell(0, 5.5, f"Период анализа: {analytics.get('period_days')} дн.   |   Точек данных: {analytics.get('data_points_count')}   |   Валюта: {cur}", ln=True)
        pdf.ln(5)

        pdf.set_font(font_family, "B", 11)
        pdf.set_text_color(21, 25, 34)
        pdf.cell(0, 7, f"Сводные ценовые показатели ({cur})", ln=True)
        pdf.ln(1)

        is_fake = bool(analytics.get("is_fake_discount"))
        cur_price_raw = analytics.get("current_price")
        cur_price_pdf = (
            _fmt_price(cur_price_raw, cur)
            if (cur_price_raw is not None and float(cur_price_raw) > 0)
            else "Нет в наличии / недоступен"
        )
        summary_rows = [
            ("Текущая цена", cur_price_pdf),
            ("Минимальная цена за период", _fmt_price(analytics.get("min_price"), cur)),
            ("Максимальная цена за период", _fmt_price(analytics.get("max_price"), cur)),
            ("Средняя цена", _fmt_price(analytics.get("avg_price"), cur)),
            ("Медианная цена", _fmt_price(analytics.get("median_price"), cur)),
            ("Детекция фейковой скидки", "ОБНАРУЖЕНА (цена завышена)" if is_fake else "НЕТ (честная цена)"),
        ]

        for idx, (label, val) in enumerate(summary_rows):
            fill = idx % 2 == 0
            pdf.set_fill_color(242, 244, 247) if fill else pdf.set_fill_color(255, 255, 255)
            pdf.set_draw_color(213, 217, 224)
            pdf.set_font(font_family, "", 9.5)
            pdf.set_text_color(60, 68, 82)
            pdf.cell(95, 7.5, f"  {label}", border=1, fill=True)
            pdf.set_font(font_family, "B", 9.5)
            pdf.set_text_color(180, 40, 40) if (idx == 5 and is_fake) else pdf.set_text_color(21, 25, 34)
            pdf.cell(85, 7.5, f"  {val}", border=1, fill=True, ln=True)

        pdf.ln(7)

        pdf.set_font(font_family, "B", 11)
        pdf.set_text_color(21, 25, 34)
        pdf.cell(0, 7, f"История изменения цены в {cur} (последние 25 записей)", ln=True)
        pdf.ln(1)

        pdf.set_fill_color(20, 25, 32)
        pdf.set_text_color(229, 185, 76)
        pdf.set_font(font_family, "B", 9)
        pdf.cell(55, 7.5, "  Дата и время", border=1, fill=True)
        pdf.cell(45, 7.5, "  Цена", border=1, fill=True)
        pdf.cell(45, 7.5, "  Без скидки", border=1, fill=True)
        pdf.cell(35, 7.5, "  Наличие", border=1, fill=True, ln=True)

        pdf.set_font(font_family, "", 9)
        for idx, pt in enumerate(history[-25:]):
            fill = idx % 2 == 0
            pdf.set_fill_color(246, 247, 249) if fill else pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(21, 25, 34)
            rec = _format_ru_dt(pt.get("recorded_at"))
            price_str = _fmt_price(pt.get("price"), cur)
            orig_str = _fmt_price(pt.get("original_price"), cur) if pt.get("original_price") else "—"
            stock_str = "В наличии" if pt.get("in_stock") else "Нет"

            pdf.cell(55, 7, f"  {rec}", border=1, fill=True)
            pdf.cell(45, 7, f"  {price_str}", border=1, fill=True)
            pdf.cell(45, 7, f"  {orig_str}", border=1, fill=True)
            pdf.cell(35, 7, f"  {stock_str}", border=1, fill=True, ln=True)

        return bytes(pdf.output())
