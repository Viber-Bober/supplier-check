-- Goods receipt rules (flow PR3). Kept apart from schema.sql because the recorded test
-- history holds receipts above the ordered quantity that were booked before OVER_ORDER existed.

CREATE TRIGGER receipt_over_order
BEFORE INSERT ON receipts
WHEN (SELECT COALESCE(SUM(accepted_quantity), 0) FROM receipts WHERE po_number = NEW.po_number)
     + NEW.accepted_quantity - 0.000001
     > (SELECT quantity FROM orders WHERE po_number = NEW.po_number)
BEGIN
    SELECT RAISE(ABORT, 'OVER_ORDER');
END;

CREATE TRIGGER receipt_marks_order
AFTER INSERT ON receipts
BEGIN
    UPDATE orders SET status = 'Received' WHERE po_number = NEW.po_number;
END;
