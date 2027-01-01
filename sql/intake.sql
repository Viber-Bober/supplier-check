-- Invoice intake (flow PR4): one parsed ISDOC file -> one register row with its supplier check.
INSERT INTO invoices (
    invoice_key, supplier_ico, supplier_name, invoice_no, po, contract_no, quantity, unit_price,
    amount_ex_vat, amount_to_pay, due_date, iban, file_name, check_status)
SELECT
    :ico || '|' || :invoice_no, :ico, :name, :invoice_no, :po, :contract, :quantity, :unit_price,
    :amount_ex_vat, :amount_to_pay, :due_date, :iban, :file_name,
    CASE
        WHEN :lines > 1    THEN 'Exception'
        WHEN s.ico IS NULL THEN 'NewSupplier'
        WHEN upper(replace(s.iban, ' ', '')) = upper(replace(:iban, ' ', '')) THEN 'Known'
        ELSE 'AccountChanged'
    END
FROM (SELECT 1) AS one
LEFT JOIN suppliers AS s ON s.ico = :ico;
