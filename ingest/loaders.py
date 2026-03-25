from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ingest.textutil import norm_line, parse_decimal

logger = logging.getLogger(__name__)


def iter_jsonl_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*.jsonl") if p.is_file())


def stream_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                logger.warning("JSON decode error %s:%s %s", path, line_no, e)


def upsert_customer(cur, row: dict[str, Any]) -> None:
    cid = str(row.get("customer") or row.get("businessPartner") or "").strip()
    if not cid:
        return
    name = row.get("businessPartnerFullName") or row.get("businessPartnerName") or ""
    cur.execute(
        """
        INSERT INTO customers (customer_id, display_name, updated_at)
        VALUES (%s, %s, now())
        ON CONFLICT (customer_id) DO UPDATE SET
          display_name = COALESCE(EXCLUDED.display_name, customers.display_name),
          updated_at = now()
        """,
        (cid, name),
    )


def upsert_product(cur, row: dict[str, Any]) -> None:
    pid = str(row.get("product") or row.get("material") or "").strip()
    if not pid:
        return
    cur.execute(
        """
        INSERT INTO products (product_id, product_old_id, base_unit, product_group, updated_at)
        VALUES (%s, %s, %s, %s, now())
        ON CONFLICT (product_id) DO UPDATE SET
          product_old_id = COALESCE(EXCLUDED.product_old_id, products.product_old_id),
          base_unit = COALESCE(EXCLUDED.base_unit, products.base_unit),
          product_group = COALESCE(EXCLUDED.product_group, products.product_group),
          updated_at = now()
        """,
        (
            pid,
            row.get("productOldId"),
            row.get("baseUnit"),
            row.get("productGroup") or row.get("materialGroup"),
        ),
    )


def upsert_address(cur, row: dict[str, Any]) -> None:
    bp = str(row.get("businessPartner") or "").strip()
    if not bp:
        return
    aid = str(row.get("addressId") or "").strip() or str(row.get("addressUuid") or "default")
    cur.execute(
        """
        INSERT INTO addresses (customer_id, address_id, city_name, country, postal_code, region, street_name, raw_json)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        ON CONFLICT (customer_id, address_id) DO UPDATE SET
          city_name = EXCLUDED.city_name,
          country = EXCLUDED.country,
          postal_code = EXCLUDED.postal_code,
          region = EXCLUDED.region,
          street_name = EXCLUDED.street_name,
          raw_json = EXCLUDED.raw_json
        """,
        (
            bp,
            aid,
            row.get("cityName"),
            row.get("country"),
            row.get("postalCode"),
            row.get("region"),
            row.get("streetName"),
            json.dumps(row),
        ),
    )


def upsert_order_header(cur, row: dict[str, Any]) -> None:
    oid = str(row.get("salesOrder") or "").strip()
    if not oid:
        return
    cust = str(row.get("soldToParty") or "").strip() or None
    if cust:
        cur.execute(
            """
            INSERT INTO customers (customer_id, display_name, updated_at)
            VALUES (%s, %s, now())
            ON CONFLICT (customer_id) DO NOTHING
            """,
            (cust, None),
        )
    cur.execute(
        """
        INSERT INTO orders (
          order_id, customer_id, total_net_amount, transaction_currency,
          overall_delivery_status, creation_date, raw_json, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s::date, %s::jsonb, now())
        ON CONFLICT (order_id) DO UPDATE SET
          customer_id = COALESCE(EXCLUDED.customer_id, orders.customer_id),
          total_net_amount = COALESCE(EXCLUDED.total_net_amount, orders.total_net_amount),
          transaction_currency = COALESCE(EXCLUDED.transaction_currency, orders.transaction_currency),
          overall_delivery_status = COALESCE(EXCLUDED.overall_delivery_status, orders.overall_delivery_status),
          creation_date = COALESCE(EXCLUDED.creation_date, orders.creation_date),
          raw_json = EXCLUDED.raw_json,
          updated_at = now()
        """,
        (
            oid,
            cust,
            parse_decimal(row.get("totalNetAmount")),
            row.get("transactionCurrency"),
            row.get("overallDeliveryStatus"),
            (row.get("creationDate") or "")[:10] or None,
            json.dumps(row),
        ),
    )


def upsert_order_item(cur, row: dict[str, Any]) -> None:
    oid = str(row.get("salesOrder") or "").strip()
    line = norm_line(str(row.get("salesOrderItem") or ""))
    mat = str(row.get("material") or "").strip()
    if not oid or not line:
        return
    if mat:
        upsert_product(cur, {"product": mat, "materialGroup": row.get("materialGroup")})
    cur.execute(
        """
        INSERT INTO order_items (order_id, line_no, product_id, net_amount, requested_qty)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (order_id, line_no) DO UPDATE SET
          product_id = COALESCE(EXCLUDED.product_id, order_items.product_id),
          net_amount = COALESCE(EXCLUDED.net_amount, order_items.net_amount),
          requested_qty = COALESCE(EXCLUDED.requested_qty, order_items.requested_qty)
        """,
        (
            oid,
            line,
            mat or None,
            parse_decimal(row.get("netAmount")),
            parse_decimal(row.get("requestedQuantity")),
        ),
    )


def upsert_delivery_header(cur, row: dict[str, Any]) -> None:
    did = str(row.get("deliveryDocument") or "").strip()
    if not did:
        return
    cur.execute(
        """
        INSERT INTO delivery_headers (delivery_id, shipping_point, creation_date, goods_mvmt_status, raw_json, updated_at)
        VALUES (%s, %s, %s::date, %s, %s::jsonb, now())
        ON CONFLICT (delivery_id) DO UPDATE SET
          shipping_point = COALESCE(EXCLUDED.shipping_point, delivery_headers.shipping_point),
          creation_date = COALESCE(EXCLUDED.creation_date, delivery_headers.creation_date),
          goods_mvmt_status = COALESCE(EXCLUDED.goods_mvmt_status, delivery_headers.goods_mvmt_status),
          raw_json = EXCLUDED.raw_json,
          updated_at = now()
        """,
        (
            did,
            row.get("shippingPoint"),
            (row.get("creationDate") or "")[:10] or None,
            row.get("overallGoodsMovementStatus"),
            json.dumps(row),
        ),
    )


def upsert_delivery_item(cur, row: dict[str, Any]) -> None:
    did = str(row.get("deliveryDocument") or "").strip()
    dline = norm_line(str(row.get("deliveryDocumentItem") or ""))
    oid = str(row.get("referenceSdDocument") or "").strip()
    oline = norm_line(str(row.get("referenceSdDocumentItem") or ""))
    mat = str(row.get("material") or "").strip()
    if not did or not dline:
        return
    if mat:
        upsert_product(cur, {"product": mat})
    cur.execute(
        """
        INSERT INTO delivery_headers (delivery_id, updated_at) VALUES (%s, now())
        ON CONFLICT (delivery_id) DO NOTHING
        """,
        (did,),
    )
    cur.execute(
        """
        INSERT INTO delivery_items (
          delivery_id, delivery_line, order_id, order_line, product_id, actual_qty
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (delivery_id, delivery_line) DO UPDATE SET
          order_id = COALESCE(EXCLUDED.order_id, delivery_items.order_id),
          order_line = COALESCE(EXCLUDED.order_line, delivery_items.order_line),
          product_id = COALESCE(EXCLUDED.product_id, delivery_items.product_id),
          actual_qty = COALESCE(EXCLUDED.actual_qty, delivery_items.actual_qty)
        """,
        (
            did,
            dline,
            oid or None,
            oline or None,
            mat or None,
            parse_decimal(row.get("actualDeliveryQuantity")),
        ),
    )


def upsert_invoice_header(cur, row: dict[str, Any]) -> None:
    iid = str(row.get("billingDocument") or "").strip()
    if not iid:
        return
    cc = str(row.get("companyCode") or "ABCD")
    fy = str(row.get("fiscalYear") or "2025")
    adoc = str(row.get("accountingDocument") or "").strip() or None
    cust = str(row.get("soldToParty") or "").strip() or None
    cancelled = bool(row.get("billingDocumentIsCancelled"))
    cur.execute(
        """
        INSERT INTO invoice_headers (
          invoice_id, company_code, fiscal_year, accounting_document, customer_id,
          total_net_amount, transaction_currency, billing_document_date, is_cancelled, raw_json, updated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::date, %s, %s::jsonb, now())
        ON CONFLICT (invoice_id) DO UPDATE SET
          accounting_document = COALESCE(EXCLUDED.accounting_document, invoice_headers.accounting_document),
          customer_id = COALESCE(EXCLUDED.customer_id, invoice_headers.customer_id),
          total_net_amount = COALESCE(EXCLUDED.total_net_amount, invoice_headers.total_net_amount),
          transaction_currency = COALESCE(EXCLUDED.transaction_currency, invoice_headers.transaction_currency),
          billing_document_date = COALESCE(EXCLUDED.billing_document_date, invoice_headers.billing_document_date),
          is_cancelled = EXCLUDED.is_cancelled,
          raw_json = EXCLUDED.raw_json,
          updated_at = now()
        """,
        (
            iid,
            cc,
            fy,
            adoc,
            cust,
            parse_decimal(row.get("totalNetAmount")),
            row.get("transactionCurrency"),
            (row.get("billingDocumentDate") or "")[:10] or None,
            cancelled,
            json.dumps(row),
        ),
    )


def upsert_invoice_item(cur, row: dict[str, Any]) -> None:
    iid = str(row.get("billingDocument") or "").strip()
    line = norm_line(str(row.get("billingDocumentItem") or ""))
    mat = str(row.get("material") or "").strip()
    ref_del = str(row.get("referenceSdDocument") or "").strip() or None
    ref_line = norm_line(str(row.get("referenceSdDocumentItem") or "")) or None
    if not iid or not line:
        return
    if mat:
        upsert_product(cur, {"product": mat})
    cur.execute(
        """
        INSERT INTO invoice_headers (invoice_id, company_code, fiscal_year, updated_at)
        VALUES (%s, 'ABCD', '2025', now())
        ON CONFLICT (invoice_id) DO NOTHING
        """,
        (iid,),
    )
    cur.execute(
        """
        INSERT INTO invoice_items (
          invoice_id, line_no, product_id, net_amount,
          reference_delivery_id, reference_delivery_line, billing_qty
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (invoice_id, line_no) DO UPDATE SET
          product_id = COALESCE(EXCLUDED.product_id, invoice_items.product_id),
          net_amount = COALESCE(EXCLUDED.net_amount, invoice_items.net_amount),
          reference_delivery_id = COALESCE(EXCLUDED.reference_delivery_id, invoice_items.reference_delivery_id),
          reference_delivery_line = COALESCE(EXCLUDED.reference_delivery_line, invoice_items.reference_delivery_line),
          billing_qty = COALESCE(EXCLUDED.billing_qty, invoice_items.billing_qty)
        """,
        (
            iid,
            line,
            mat or None,
            parse_decimal(row.get("netAmount")),
            ref_del,
            ref_line,
            parse_decimal(row.get("billingQuantity")),
        ),
    )


def upsert_payment(cur, row: dict[str, Any]) -> None:
    cc = str(row.get("companyCode") or "").strip()
    fy = str(row.get("fiscalYear") or "").strip()
    adoc = str(row.get("accountingDocument") or "").strip()
    item = str(row.get("accountingDocumentItem") or "").strip()
    if not (cc and fy and adoc and item):
        return
    cust = str(row.get("customer") or "").strip() or None
    cur.execute(
        """
        INSERT INTO payments (
          company_code, fiscal_year, accounting_document, accounting_document_item,
          customer_id, amount_in_transaction_currency, transaction_currency,
          clearing_date, posting_date, raw_json
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::date, %s::date, %s::jsonb)
        ON CONFLICT (company_code, fiscal_year, accounting_document, accounting_document_item) DO UPDATE SET
          customer_id = COALESCE(EXCLUDED.customer_id, payments.customer_id),
          amount_in_transaction_currency = COALESCE(EXCLUDED.amount_in_transaction_currency, payments.amount_in_transaction_currency),
          transaction_currency = COALESCE(EXCLUDED.transaction_currency, payments.transaction_currency),
          clearing_date = COALESCE(EXCLUDED.clearing_date, payments.clearing_date),
          posting_date = COALESCE(EXCLUDED.posting_date, payments.posting_date),
          raw_json = EXCLUDED.raw_json
        """,
        (
            cc,
            fy,
            adoc,
            item,
            cust,
            parse_decimal(row.get("amountInTransactionCurrency")),
            row.get("transactionCurrency"),
            (row.get("clearingDate") or "")[:10] or None,
            (row.get("postingDate") or "")[:10] or None,
            json.dumps(row),
        ),
    )


FOLDER_HANDLERS: dict[str, Any] = {
    "business_partners": upsert_customer,
    "products": upsert_product,
    "product_descriptions": None,
    "business_partner_addresses": upsert_address,
    "sales_order_headers": upsert_order_header,
    "sales_order_items": upsert_order_item,
    "outbound_delivery_headers": upsert_delivery_header,
    "outbound_delivery_items": upsert_delivery_item,
    "billing_document_headers": upsert_invoice_header,
    "billing_document_items": upsert_invoice_item,
    "payments_accounts_receivable": upsert_payment,
}


def ingest_folder(conn, root: Path, run_id: str) -> tuple[int, int]:
    """Returns (ok, err) record counts."""
    ok = 0
    err = 0
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingest_runs (run_id, source_path, status) VALUES (%s, %s, %s)",
                (run_id, str(root), "running"),
            )
    for folder in sorted([p for p in root.iterdir() if p.is_dir()]):
        name = folder.name
        handler = FOLDER_HANDLERS.get(name)
        if handler is None:
            continue
        for path in iter_jsonl_files(folder):
            for row in stream_jsonl(path):
                try:
                    with conn.transaction():
                        with conn.cursor() as cur:
                            handler(cur, row)
                    ok += 1
                except Exception:
                    logger.exception("Failed row in %s", path)
                    err += 1
    status = "ok" if err == 0 else "partial"
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SELECT refresh_order_derived_flags()")
            cur.execute("SELECT rebuild_graph_edges()")
            cur.execute(
                """
                UPDATE ingest_runs
                SET finished_at = now(), status = %s, records_ok = %s, records_error = %s, records_total = %s
                WHERE run_id = %s
                """,
                (status, ok, err, ok + err, run_id),
            )
    return ok, err
