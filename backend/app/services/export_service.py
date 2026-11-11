import csv
from datetime import datetime
import io
import json
from typing import Any


class AnalyticsExportGenerator:
    """
    Реализация UC-15: Экспорт истории цен и аналитики в форматах CSV, JSON и PDF.
    Генерирует файлы в оперативной памяти (BytesIO).
    """

    @staticmethod
    def generate_csv(product: dict[str, Any], analytics: dict[str, Any], history: list[dict[str, Any]]) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(["# ОТЧЕТ АНАЛИТИЧЕСКОГО ТЕРМИНАЛА PULSEPRICE"])
        writer.writerow(["Товар", product.get("title")])
        writer.writerow(["Артикул", product.get("article")])
        writer.writerow(["Маркетплейс", product.get("marketplace_name")])
        writer.writerow(["Текущая цена (RUB)", analytics.get("current_price")])
        writer.writerow(["Минимальная цена (RUB)", analytics.get("min_price")])
        writer.writerow(["Максимальная цена (RUB)", analytics.get("max_price")])
        writer.writerow(["Средняя цена (RUB)", analytics.get("avg_price")])
        writer.writerow(["Медианная цена (RUB)", analytics.get("median_price")])
        writer.writerow(["Детекция фейковой скидки", "ДА (Завышена)" if analytics.get("is_fake_discount") else "НЕТ (Честная цена)"])
        writer.writerow([])
        writer.writerow(["Дата и время (UTC)", "Фактическая цена (RUB)", "Зачеркнутая цена (RUB)", "В наличии"])

        for pt in history:
            writer.writerow(
                [
                    pt.get("recorded_at"),
                    pt.get("price"),
                    pt.get("original_price") or "",
                    "Да" if pt.get("in_stock") else "Нет",
                ]
            )
        # Добавляем UTF-8 BOM, чтобы Excel на Windows/macOS открывал кириллицу без искажений
        return "\ufeff".encode("utf-8") + buf.getvalue().encode("utf-8")

    @staticmethod
    def generate_json(product: dict[str, Any], analytics: dict[str, Any], history: list[dict[str, Any]]) -> bytes:
        payload = {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "system": "PulsePrice Marketplace Analytics Terminal",
            "product": {
                "id": product.get("id"),
                "article": product.get("article"),
                "marketplace": product.get("marketplace_name"),
                "title": product.get("title"),
                "brand": product.get("brand"),
                "url": product.get("url"),
            },
            "analytics_summary": analytics,
            "price_history": history,
        }
        return json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode("utf-8")

    @staticmethod
    def generate_pdf(product: dict[str, Any], analytics: dict[str, Any], history: list[dict[str, Any]]) -> bytes:
        """
        Формирует валидный одностраничный PDF-отчет (стандарт PDF 1.4) в памяти без внешних системных зависимостей.
        """
        lines = [
            "PULSEPRICE ANALYTICS TERMINAL - PRICE REPORT",
            "------------------------------------------------------------",
            f"Product ID: {product.get('id')} | Article: {product.get('article')} ({product.get('marketplace_code', '').upper()})",
            f"Brand: {product.get('brand') or 'N/A'}",
            f"Period: {analytics.get('period_days')} days | Data points: {analytics.get('data_points_count')}",
            "------------------------------------------------------------",
            f"Current Price:  {analytics.get('current_price')} RUB",
            f"Minimum Price:  {analytics.get('min_price')} RUB",
            f"Maximum Price:  {analytics.get('max_price')} RUB",
            f"Average Price:  {analytics.get('avg_price')} RUB",
            f"Median Price:   {analytics.get('median_price')} RUB",
            f"Fake Discount:  {'DETECTED (WARNING)' if analytics.get('is_fake_discount') else 'CLEAN (FAIR PRICE)'}",
            "------------------------------------------------------------",
            "RECENT PRICE HISTORY SNAPSHOTS:",
        ]
        for pt in history[-15:]:
            rec = str(pt.get("recorded_at"))[:19]
            lines.append(f"  {rec}  ->  {pt.get('price')} RUB  (Orig: {pt.get('original_price') or '-'} RUB)")

        # Экранируем скобки для PDF-потока
        content_ops = ["BT", "/F1 10 Tf", "50 770 Td", "14 TL"]
        for line in lines:
            safe_ascii = line.encode("ascii", errors="replace").decode("ascii")
            safe_ascii = safe_ascii.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            content_ops.append(f"({safe_ascii}) Tj T*")
        content_ops.append("ET")
        stream_data = "\n".join(content_ops).encode("ascii")

        objs: list[bytes] = []
        objs.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
        objs.append(b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n")
        objs.append(
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        )
        objs.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n")
        objs.append(
            f"5 0 obj << /Length {len(stream_data)} >> stream\n".encode("ascii")
            + stream_data
            + b"\nendstream endobj\n"
        )

        pdf = bytearray(b"%PDF-1.4\n")
        offsets: list[int] = []
        for obj in objs:
            offsets.append(len(pdf))
            pdf.extend(obj)

        xref_pos = len(pdf)
        pdf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
        for off in offsets:
            pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        pdf.extend(
            f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        return bytes(pdf)
