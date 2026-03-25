-- O2C logical graph in Postgres. No dynamic SQL from LLMs — application uses parameterized queries only.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------------------------------------------------------------------------
-- Core entities
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS customers (
    customer_id     TEXT PRIMARY KEY,
    display_name    TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS addresses (
    id              BIGSERIAL PRIMARY KEY,
    customer_id     TEXT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    address_id      TEXT,
    city_name       TEXT,
    country         TEXT,
    postal_code     TEXT,
    region          TEXT,
    street_name     TEXT,
    raw_json        JSONB,
    UNIQUE (customer_id, address_id)
);

CREATE TABLE IF NOT EXISTS products (
    product_id      TEXT PRIMARY KEY,
    product_old_id  TEXT,
    base_unit       TEXT,
    product_group   TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS orders (
    order_id            TEXT PRIMARY KEY,
    customer_id         TEXT REFERENCES customers(customer_id),
    total_net_amount    NUMERIC(18, 4),
    transaction_currency TEXT,
    overall_delivery_status TEXT,
    creation_date       DATE,
    raw_json            JSONB,
    -- Derived after line/link load
    is_delivered        BOOLEAN DEFAULT FALSE,
    is_invoiced         BOOLEAN DEFAULT FALSE,
    is_paid             BOOLEAN DEFAULT FALSE,
    link_missing_delivery BOOLEAN DEFAULT FALSE,
    link_missing_invoice  BOOLEAN DEFAULT FALSE,
    link_missing_payment  BOOLEAN DEFAULT FALSE,
    updated_at          TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS order_items (
    order_id        TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    line_no         TEXT NOT NULL,
    product_id      TEXT REFERENCES products(product_id),
    net_amount      NUMERIC(18, 4),
    requested_qty   NUMERIC(18, 4),
    PRIMARY KEY (order_id, line_no)
);

CREATE TABLE IF NOT EXISTS delivery_headers (
    delivery_id     TEXT PRIMARY KEY,
    shipping_point  TEXT,
    creation_date   DATE,
    goods_mvmt_status TEXT,
    raw_json        JSONB,
    updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS delivery_items (
    delivery_id         TEXT NOT NULL REFERENCES delivery_headers(delivery_id) ON DELETE CASCADE,
    delivery_line       TEXT NOT NULL,
    order_id            TEXT REFERENCES orders(order_id),
    order_line          TEXT,
    product_id          TEXT REFERENCES products(product_id),
    actual_qty          NUMERIC(18, 4),
    PRIMARY KEY (delivery_id, delivery_line)
);

CREATE INDEX IF NOT EXISTS idx_delivery_items_order ON delivery_items(order_id);

CREATE TABLE IF NOT EXISTS invoice_headers (
    invoice_id          TEXT PRIMARY KEY,
    company_code        TEXT NOT NULL DEFAULT 'ABCD',
    fiscal_year         TEXT NOT NULL DEFAULT '2025',
    accounting_document TEXT,
    customer_id         TEXT REFERENCES customers(customer_id),
    total_net_amount    NUMERIC(18, 4),
    transaction_currency TEXT,
    billing_document_date DATE,
    is_cancelled        BOOLEAN DEFAULT FALSE,
    raw_json            JSONB,
    updated_at          TIMESTAMPTZ DEFAULT now(),
    UNIQUE (company_code, fiscal_year, accounting_document)
);

CREATE TABLE IF NOT EXISTS invoice_items (
    invoice_id          TEXT NOT NULL REFERENCES invoice_headers(invoice_id) ON DELETE CASCADE,
    line_no             TEXT NOT NULL,
    product_id          TEXT REFERENCES products(product_id),
    net_amount          NUMERIC(18, 4),
    reference_delivery_id TEXT,
    reference_delivery_line TEXT,
    billing_qty         NUMERIC(18, 4),
    PRIMARY KEY (invoice_id, line_no)
);

CREATE INDEX IF NOT EXISTS idx_invoice_items_delivery
    ON invoice_items(reference_delivery_id);

CREATE TABLE IF NOT EXISTS payments (
    company_code                TEXT NOT NULL,
    fiscal_year                 TEXT NOT NULL,
    accounting_document         TEXT NOT NULL,
    accounting_document_item    TEXT NOT NULL,
    customer_id                 TEXT REFERENCES customers(customer_id),
    amount_in_transaction_currency NUMERIC(18, 4),
    transaction_currency        TEXT,
    clearing_date               DATE,
    posting_date                DATE,
    raw_json                    JSONB,
    PRIMARY KEY (company_code, fiscal_year, accounting_document, accounting_document_item)
);

CREATE INDEX IF NOT EXISTS idx_payments_customer ON payments(customer_id);
CREATE INDEX IF NOT EXISTS idx_payments_accounting ON payments(company_code, fiscal_year, accounting_document);

CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id          UUID PRIMARY KEY,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ,
    source_path     TEXT,
    status          TEXT,
    records_total   BIGINT DEFAULT 0,
    records_ok      BIGINT DEFAULT 0,
    records_error   BIGINT DEFAULT 0,
    error_log       TEXT
);

-- ---------------------------------------------------------------------------
-- Graph edge table (optional explicit edges for API / debugging)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS graph_edges (
    id              BIGSERIAL PRIMARY KEY,
    src_type        TEXT NOT NULL,
    src_id          TEXT NOT NULL,
    dst_type        TEXT NOT NULL,
    dst_id          TEXT NOT NULL,
    edge_type       TEXT NOT NULL,
    UNIQUE (src_type, src_id, dst_type, dst_id, edge_type)
);

CREATE INDEX IF NOT EXISTS idx_graph_edges_src ON graph_edges(src_type, src_id);
CREATE INDEX IF NOT EXISTS idx_graph_edges_dst ON graph_edges(dst_type, dst_id);

-- ---------------------------------------------------------------------------
-- Rebuild graph_edges from relational data (idempotent)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION rebuild_graph_edges() RETURNS void AS $$
BEGIN
    DELETE FROM graph_edges;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'customer', customer_id, 'order', order_id, 'placed_order'
    FROM orders WHERE customer_id IS NOT NULL
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'order', order_id, 'product', product_id, 'order_line'
    FROM order_items WHERE product_id IS NOT NULL
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'order', order_id, 'delivery', delivery_id, 'fulfilled_by'
    FROM delivery_items WHERE order_id IS NOT NULL
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'delivery', delivery_id, 'product', product_id, 'delivery_line'
    FROM delivery_items WHERE product_id IS NOT NULL
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'delivery', reference_delivery_id, 'invoice', invoice_id, 'billed_as'
    FROM invoice_items
    WHERE reference_delivery_id IS NOT NULL
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'invoice', invoice_id, 'product', product_id, 'invoice_line'
    FROM invoice_items WHERE product_id IS NOT NULL
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'customer', customer_id, 'invoice', invoice_id, 'billed_to'
    FROM invoice_headers WHERE customer_id IS NOT NULL
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT 'customer', customer_id, 'address', customer_id || ':' || COALESCE(address_id, id::text), 'has_address'
    FROM addresses
    ON CONFLICT DO NOTHING;

    INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, edge_type)
    SELECT DISTINCT ON (i.invoice_id, p.company_code, p.fiscal_year, p.accounting_document)
           'invoice', i.invoice_id, 'payment',
           p.company_code || '|' || p.fiscal_year || '|' || p.accounting_document,
           'cleared_by'
    FROM invoice_headers i
    JOIN payments p
      ON p.company_code = i.company_code
     AND p.fiscal_year = i.fiscal_year
     AND p.accounting_document = i.accounting_document
    ORDER BY i.invoice_id, p.company_code, p.fiscal_year, p.accounting_document
    ON CONFLICT DO NOTHING;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------------
-- Derived flags on orders (missing links explicit)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION refresh_order_derived_flags() RETURNS void AS $$
BEGIN
    UPDATE orders o
    SET
        is_delivered = EXISTS (SELECT 1 FROM delivery_items di WHERE di.order_id = o.order_id),
        link_missing_delivery = NOT EXISTS (SELECT 1 FROM delivery_items di WHERE di.order_id = o.order_id),
        updated_at = now();

    UPDATE orders o
    SET
        is_invoiced = EXISTS (
            SELECT 1
            FROM delivery_items di
            JOIN invoice_items ii ON ii.reference_delivery_id = di.delivery_id
            WHERE di.order_id = o.order_id
        ),
        link_missing_invoice = o.is_delivered AND NOT EXISTS (
            SELECT 1
            FROM delivery_items di
            JOIN invoice_items ii ON ii.reference_delivery_id = di.delivery_id
            WHERE di.order_id = o.order_id
        ),
        updated_at = now();

    UPDATE orders o
    SET
        is_paid = EXISTS (
            SELECT 1
            FROM delivery_items di
            JOIN invoice_items ii ON ii.reference_delivery_id = di.delivery_id
            JOIN invoice_headers ih ON ih.invoice_id = ii.invoice_id
            JOIN payments p
              ON p.company_code = ih.company_code
             AND p.fiscal_year = ih.fiscal_year
             AND p.accounting_document = ih.accounting_document
            WHERE di.order_id = o.order_id
        ),
        link_missing_payment = o.is_invoiced AND NOT EXISTS (
            SELECT 1
            FROM delivery_items di
            JOIN invoice_items ii ON ii.reference_delivery_id = di.delivery_id
            JOIN invoice_headers ih ON ih.invoice_id = ii.invoice_id
            JOIN payments p
              ON p.company_code = ih.company_code
             AND p.fiscal_year = ih.fiscal_year
             AND p.accounting_document = ih.accounting_document
            WHERE di.order_id = o.order_id
        ),
        updated_at = now();
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------------
-- Views: node + neighbors (application can query these)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE VIEW v_order_lifecycle AS
SELECT
    o.order_id,
    o.customer_id,
    di.delivery_id,
    ii.invoice_id,
    ih.accounting_document,
    ih.company_code,
    ih.fiscal_year,
    (p.accounting_document IS NOT NULL) AS has_payment
FROM orders o
LEFT JOIN delivery_items di ON di.order_id = o.order_id
LEFT JOIN invoice_items ii ON ii.reference_delivery_id = di.delivery_id
LEFT JOIN invoice_headers ih ON ih.invoice_id = ii.invoice_id
LEFT JOIN payments p
  ON p.company_code = ih.company_code
 AND p.fiscal_year = ih.fiscal_year
 AND p.accounting_document = ih.accounting_document;

-- Deduped path rows (one row per order–delivery–invoice–FI doc key). Prefer for analytics / tracing.
CREATE OR REPLACE VIEW v_lifecycle_trace AS
SELECT DISTINCT ON (
    o.order_id,
    di.delivery_id,
    ii.invoice_id,
    COALESCE(ih.accounting_document, '')
)
    o.order_id,
    o.customer_id,
    di.delivery_id,
    ii.invoice_id,
    ih.accounting_document,
    ih.company_code,
    ih.fiscal_year,
    CASE
        WHEN ih.accounting_document IS NULL THEN FALSE
        ELSE EXISTS (
            SELECT 1
            FROM payments p
            WHERE p.company_code = ih.company_code
              AND p.fiscal_year = ih.fiscal_year
              AND p.accounting_document = ih.accounting_document
        )
    END AS has_payment
FROM orders o
LEFT JOIN delivery_items di ON di.order_id = o.order_id
LEFT JOIN invoice_items ii ON ii.reference_delivery_id = di.delivery_id
LEFT JOIN invoice_headers ih ON ih.invoice_id = ii.invoice_id
ORDER BY
    o.order_id,
    di.delivery_id,
    ii.invoice_id,
    COALESCE(ih.accounting_document, '');

-- Stable neighbor expansion (mirrors API graph layer; useful for EXPLAIN / SQL probes).
CREATE OR REPLACE FUNCTION expand_graph_neighbors(p_kind text, p_raw_id text)
RETURNS TABLE (
    edge_type text,
    src_type text,
    src_id text,
    dst_type text,
    dst_id text
) AS $$
BEGIN
    RETURN QUERY
    SELECT ge.edge_type, ge.src_type, ge.src_id, ge.dst_type, ge.dst_id
    FROM graph_edges ge
    WHERE (ge.src_type = p_kind AND ge.src_id = p_raw_id)
       OR (ge.dst_type = p_kind AND ge.dst_id = p_raw_id);
END;
$$ LANGUAGE plpgsql STABLE;
