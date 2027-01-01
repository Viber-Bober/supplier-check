-- Three-way match (flow PR5): invoice vs order vs goods receipt.
-- Processes every invoice with approval_status = 'NotStarted' in register order.

DROP TABLE IF EXISTS temp.match_result;

CREATE TEMP TABLE match_result AS
WITH
received AS (
    SELECT po_number, SUM(accepted_quantity) AS qty
    FROM receipts
    GROUP BY po_number
),
billed AS (     -- quantity already taken by earlier decided or pending invoices
    SELECT po, SUM(quantity) AS qty
    FROM invoices
    WHERE approval_status IN ('NotNeeded', 'Approved', 'Pending')
    GROUP BY po
),
candidates AS (
    SELECT
        i.seq, i.invoice_key, i.supplier_ico, i.po, i.contract_no, i.quantity, i.unit_price,
        i.check_status,
        o.po_number IS NOT NULL   AS has_order,
        o.supplier_ico            AS order_ico,
        o.contract_no             AS order_contract,
        o.quantity                AS ordered,
        o.unit_price              AS order_price,
        COALESCE(s.name, '')      AS master_name,
        c.owner_name,
        COALESCE(r.qty, 0)        AS received,
        COALESCE(b.qty, 0)        AS billed_in_register,
        o.po_number IS NOT NULL AND COALESCE(r.qty, 0) = 0 AS waiting,
        d.decision
    FROM invoices AS i
    LEFT JOIN orders    AS o ON o.po_number   = i.po
    LEFT JOIN suppliers AS s ON s.ico         = i.supplier_ico
    LEFT JOIN contracts AS c ON c.contract_no = i.contract_no
    LEFT JOIN received  AS r ON r.po_number   = i.po
    LEFT JOIN billed    AS b ON b.po          = i.po
    LEFT JOIN decisions AS d ON d.invoice_key = i.invoice_key
    WHERE i.approval_status = 'NotStarted'
),
running AS (
    -- Window sum: invoices earlier in the same run count too (the two-invoices-one-order case).
    -- A waiting or rejected invoice takes no quantity.
    SELECT *,
        billed_in_register + COALESCE(SUM(
            CASE WHEN waiting OR decision = 'Reject' THEN 0 ELSE quantity END
        ) OVER (
            PARTITION BY po ORDER BY seq
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ), 0) AS billed_before
    FROM candidates
)
SELECT
    invoice_key, waiting, received, billed_before, decision,
       CASE WHEN NOT has_order THEN 'NO-ORDER; ' ELSE '' END
    || CASE WHEN has_order AND order_ico <> supplier_ico THEN 'WRONG-SUPPLIER; ' ELSE '' END
    || CASE WHEN (has_order AND order_contract <> '' AND order_contract <> contract_no)
              OR (contract_no <> '' AND (owner_name IS NULL
                                         OR instr(lower(master_name), lower(owner_name)) <> 1))
            THEN 'WRONG-CONTRACT; ' ELSE '' END
    || CASE WHEN has_order AND unit_price <> order_price THEN 'PRICE-DIFF; ' ELSE '' END
    || CASE WHEN has_order AND quantity + billed_before - 0.000001 > ordered
            THEN 'QTY-OVER-ORDER; ' ELSE '' END
    || CASE WHEN has_order AND quantity + billed_before > received
            THEN 'QTY-OVER-RECEIVED; ' ELSE '' END
    || CASE WHEN check_status <> 'Known' THEN check_status || '; ' ELSE '' END
    AS reasons
FROM running;

UPDATE invoices SET
    approval_status = CASE
        WHEN m.waiting              THEN 'NotStarted'
        WHEN m.reasons = ''         THEN 'NotNeeded'
        WHEN m.decision = 'Approve' THEN 'Approved'
        WHEN m.decision = 'Reject'  THEN 'Rejected'
        ELSE 'Pending'
    END,
    payment_status = CASE
        WHEN m.waiting                                   THEN 'OnHold'
        WHEN m.reasons = '' OR m.decision = 'Approve'    THEN 'Unpaid'
        ELSE 'OnHold'
    END,
    comment = CASE
        WHEN m.waiting      THEN 'Waiting for goods receipt'
        WHEN m.reasons = '' THEN 'MATCH-OK; registry check before payment'
        ELSE m.reasons
    END
FROM match_result AS m
WHERE m.invoice_key = invoices.invoice_key;
