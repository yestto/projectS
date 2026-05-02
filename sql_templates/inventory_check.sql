/*
{
  "template_id": "inventory_check",
  "version": "v1",
  "description": "Check latest inventory for a product.",
  "parameters": {
    "product": "str",
    "window_hours": "int"
  }
}
*/
SELECT
    :product AS product,
    MIN(quantity) AS actual_value,
    0 AS expected_value,
    MAX(updated_at) AS data_timestamp
FROM inventory_snapshots
WHERE product = :product
  AND updated_at >= NOW() - (:window_hours || ' hours')::interval;
