/*
{
  "template_id": "anomaly_zscore",
  "version": "v1",
  "description": "Calculate z-score for a metric over a rolling window.",
  "parameters": {
    "metric": "str",
    "window_days": "int"
  }
}
*/
WITH recent AS (
  SELECT value, observed_at
  FROM metric_observations
  WHERE metric = :metric
    AND observed_at >= NOW() - (:window_days || ' days')::interval
),
stats AS (
  SELECT AVG(value) AS avg_value, STDDEV_POP(value) AS stddev_value
  FROM recent
),
latest AS (
  SELECT value AS actual_value, observed_at AS data_timestamp
  FROM recent
  ORDER BY observed_at DESC
  LIMIT 1
)
SELECT
  :metric AS metric,
  latest.actual_value,
  stats.avg_value AS expected_value,
  stats.stddev_value,
  (latest.actual_value - stats.avg_value) / NULLIF(stats.stddev_value, 0) AS zscore,
  latest.data_timestamp
FROM latest, stats;
