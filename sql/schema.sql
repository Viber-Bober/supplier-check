-- Local copy of the procurement register (Excel sheets Suppliers, Orders, Receipts, Invoices).
-- DEMO DATA: all companies, contracts and numbers are invented.
PRAGMA foreign_keys = ON;

CREATE TABLE suppliers (
    ico   TEXT PRIMARY KEY,          -- text, so leading zeros survive
    name  TEXT NOT NULL,
    iban  TEXT NOT NULL
);

-- In the flow this is a fixed list inside the matching step.
CREATE TABLE contracts (
    contract_no TEXT PRIMARY KEY,
    owner_name  TEXT NOT NULL        -- the supplier name in master data must start with this
);

CREATE TABLE orders (
    po_number    TEXT PRIMARY KEY,
    supplier_ico TEXT NOT NULL REFERENCES suppliers (ico),
    quantity     REAL NOT NULL CHECK (quantity > 0),
    unit_price   REAL NOT NULL CHECK (unit_price >= 0),
    contract_no  TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'Received'))
);

CREATE TABLE receipts (
    receipt_id        INTEGER PRIMARY KEY,
    po_number         TEXT NOT NULL REFERENCES orders (po_number),
    accepted_quantity REAL NOT NULL CHECK (accepted_quantity > 0),
    delivery_note     TEXT NOT NULL DEFAULT ''
);

-- No foreign keys to suppliers or orders: NewSupplier and NO-ORDER are valid input.
CREATE TABLE invoices (
    seq             INTEGER PRIMARY KEY,      -- register order (row order in the Excel table)
    invoice_key     TEXT NOT NULL UNIQUE,     -- ICO|invoice number; violation = DUPLICATE
    supplier_ico    TEXT NOT NULL,
    supplier_name   TEXT NOT NULL,
    invoice_no      TEXT NOT NULL,
    po              TEXT NOT NULL DEFAULT '',
    contract_no     TEXT NOT NULL DEFAULT '',
    quantity        REAL NOT NULL DEFAULT 0,
    unit_price      REAL NOT NULL DEFAULT 0,
    amount_ex_vat   REAL,
    amount_to_pay   REAL NOT NULL,
    due_date        TEXT,
    iban            TEXT NOT NULL DEFAULT '',
    file_name       TEXT NOT NULL,
    check_status    TEXT NOT NULL
                    CHECK (check_status IN ('Known', 'NewSupplier', 'AccountChanged', 'Exception')),
    approval_status TEXT NOT NULL DEFAULT 'NotStarted'
                    CHECK (approval_status IN ('NotStarted', 'NotNeeded', 'Pending', 'Approved', 'Rejected')),
    payment_status  TEXT NOT NULL DEFAULT 'Unpaid'
                    CHECK (payment_status IN ('Unpaid', 'OnHold', 'ReadyToPay', 'Paid')),
    comment         TEXT NOT NULL DEFAULT ''
);

-- A human decision on an exception. Nothing in SQL creates one.
CREATE TABLE decisions (
    invoice_key TEXT PRIMARY KEY REFERENCES invoices (invoice_key),
    decision    TEXT NOT NULL CHECK (decision IN ('Approve', 'Reject'))
);

CREATE INDEX invoices_po ON invoices (po);
CREATE INDEX receipts_po ON receipts (po_number);
