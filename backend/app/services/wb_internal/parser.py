from decimal import Decimal
from typing import Any, Optional

from app.services.wb_internal.dto import WBParsedCardResult


class WBParser:
    """
    Парсер сырых данных ответа внутреннего API Wildberries (__internal/u-card/cards/v4/detail).
    Извлекает точную цену с учетом выбранного ПВЗ (dest), логистику, зачеркнутую цену (basic),
    цену с WB Кошельком, реальные остатки по складам, рейтинг, число отзывов и варианты.
    """

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self.data: dict[str, Any] = data or {}

    def parse(self, target_nm: Optional[int] = None) -> Optional[WBParsedCardResult]:
        payload = self.data.get("response") if "response" in self.data else self.data
        if not isinstance(payload, dict):
            return None

        # В v4/detail список карточек может лежать либо в корне products, либо внутри data.products
        products = payload.get("products")
        if not products and isinstance(payload.get("data"), dict):
            products = payload["data"].get("products")

        if not isinstance(products, list) or not products:
            return None

        prod = products[0]
        if target_nm is not None:
            for cand in products:
                if int(cand.get("id") or 0) == target_nm:
                    prod = cand
                    break

        nm_id = str(prod.get("id") or target_nm or "")
        if not nm_id:
            return None

        imt_id = prod.get("root") or prod.get("imtId")
        title = (prod.get("name") or "").strip() or f"Товар Wildberries #{nm_id}"
        brand = (prod.get("brand") or "").strip() or "Без бренда"
        supplier = (prod.get("supplier") or brand).strip()
        entity_name = (prod.get("entity") or "").strip()
        subject_id = prod.get("subjectId")
        pics_count = int(prod.get("pics") or 1)

        raw_rating = prod.get("reviewRating") or prod.get("rating") or 0
        try:
            rating = min(max(Decimal(str(raw_rating)).quantize(Decimal("0.01")), Decimal("0.00")), Decimal("5.00"))
        except Exception:
            rating = Decimal("0.00")

        reviews_count = int(prod.get("feedbacks") or 0)
        total_qty = int(prod.get("totalQuantity") or 0)

        colors = [
            str(c.get("name")).strip()
            for c in (prod.get("colors") or [])
            if isinstance(c, dict) and c.get("name")
        ]

        sizes_list: list[str] = []
        best_product_kop: Optional[int] = None
        best_basic_kop: Optional[int] = None
        best_logistics_kop: int = 0
        best_wallet_kop: Optional[int] = None
        computed_stocks_qty = 0

        for sz in prod.get("sizes") or []:
            if not isinstance(sz, dict):
                continue
            sz_name = str(sz.get("name") or sz.get("origName") or "").strip()
            if sz_name and sz_name != "0":
                sizes_list.append(sz_name)

            stocks = sz.get("stocks") or []
            sz_qty = sum(int(st.get("qty") or 0) for st in stocks if isinstance(st, dict))
            computed_stocks_qty += sz_qty

            pr = sz.get("price") or {}
            if isinstance(pr, dict) and (pr.get("product") or pr.get("total")):
                prod_kop = int(pr.get("product") or pr.get("total") or 0)
                basic_kop = int(pr.get("basic") or 0)
                log_kop = int(pr.get("logistics") or 0)
                wal_kop = int(pr.get("wallet") or 0)
                # Приоритет отдаем размеру, который реально есть на складах
                if best_product_kop is None or (sz_qty > 0 and prod_kop > 0):
                    best_product_kop = prod_kop
                    best_basic_kop = basic_kop if basic_kop > 0 else None
                    best_logistics_kop = max(0, log_kop)
                    best_wallet_kop = wal_kop if wal_kop > 0 else None
                    if sz_qty > 0:
                        break

        if total_qty <= 0 and computed_stocks_qty > 0:
            total_qty = computed_stocks_qty

        in_stock = total_qty > 0 and (best_product_kop is not None and best_product_kop > 0)

        # Конечная цена покупателя на выбранном ПВЗ в карточке WB складывается из price.product + price.logistics (в копейках)
        if best_product_kop and best_product_kop > 0:
            final_kop = best_product_kop + best_logistics_kop
            current_price = Decimal(str(round(final_kop / 100.0, 2)))
        else:
            current_price = Decimal("0.00")

        original_price: Optional[Decimal] = None
        if best_basic_kop and best_basic_kop > 0:
            orig_dec = Decimal(str(round(best_basic_kop / 100.0, 2)))
            if orig_dec > current_price:
                original_price = orig_dec

        logistics_price = Decimal(str(round(best_logistics_kop / 100.0, 2)))
        wallet_price = (
            Decimal(str(round(best_wallet_kop / 100.0, 2)))
            if best_wallet_kop and best_wallet_kop > 0
            else None
        )

        t1 = int(prod.get("time1") or 0)
        t2 = int(prod.get("time2") or 0)
        delivery_hours = (t1 + t2) if (t1 + t2) > 0 else None

        return WBParsedCardResult(
            article=nm_id,
            imt_id=int(imt_id) if imt_id else None,
            title=title,
            brand=brand,
            supplier=supplier,
            current_price=current_price,
            original_price=original_price,
            wallet_price=wallet_price,
            logistics_price=logistics_price,
            total_quantity=total_qty,
            in_stock=in_stock,
            rating=rating,
            reviews_count=reviews_count,
            pics_count=pics_count,
            subject_id=int(subject_id) if subject_id else None,
            entity_name=entity_name,
            colors=colors,
            sizes=sizes_list,
            delivery_time_hours=delivery_hours,
            raw_product=prod,
        )
