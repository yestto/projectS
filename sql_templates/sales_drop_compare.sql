/*
{
  "template_id": "sales_drop_compare",
  "version": "v1",
  "description": "Compare recent sales to baseline for a brand.",
  "parameters": {
    "brand": "str",
    "window_days": "int",
    "baseline_days": "int"
  },
  "allowed_identifiers": [],
  "whitelist": {}
}
*/
SELECT
    :brand AS brand,
    SUM(CASE WHEN sale_date >= CURRENT_DATE - (:window_days || ' days')::interval THEN sales ELSE 0 END) AS actual_value,
    SUM(CASE WHEN sale_date >= CURRENT_DATE - (:baseline_days || ' days')::interval THEN sales ELSE 0 END) AS expected_value,
    MAX(sale_date) AS data_timestamp
FROM sales_daily
WHERE brand = :brand;
