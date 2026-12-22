-- Each outbound shipment message carries a unique event key and increasing revision.
-- Compute OTIF per order, never per parcel. An exact duplicate must have the same payload.
WITH versions AS (
    SELECT *, ROW_NUMBER() OVER (
        PARTITION BY event_id ORDER BY revision DESC, ingestion DESC
    ) AS rn
    FROM scans
    WHERE observed_day <= :as_of
), due AS (
    SELECT * FROM orders
    WHERE promised_day <= :as_of AND (cancel_day IS NULL OR cancel_day > :as_of)
), counted AS (
    SELECT o.id, o.depot, o.promised_day, o.ordered,
           SUM(CASE WHEN v.arrival_day <= o.promised_day THEN v.units ELSE 0 END) AS timely,
           COALESCE(SUM(v.units), 0) AS received
    FROM due o
    LEFT JOIN versions v ON v.order_id = o.id AND v.rn = 1 AND v.arrival_day <= :as_of
    GROUP BY o.id, o.depot, o.promised_day, o.ordered
)
SELECT id, depot, promised_day, ordered, timely, received,
       CASE WHEN timely >= ordered THEN 'on_time'
            WHEN received >= ordered THEN 'late'
            WHEN received > 0 THEN 'partial'
            ELSE 'missing' END AS outcome,
       MAX(0, ordered - timely) AS due_gap
FROM counted
ORDER BY id;
