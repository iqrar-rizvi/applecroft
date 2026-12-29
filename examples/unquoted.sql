SELECT r.rec_id AS "Recommendation", r.wo_id AS "Job", c.name AS "Customer", i.item_type || ' (' || i.make || ')' AS "Equipment",
       r.recommended_date AS "Recommended", r.description AS "What was recommended", r.estimate_amount AS "Estimate ($)"
FROM service_recommendations r
JOIN work_orders w ON w.wo_id = r.wo_id
JOIN customers c ON c.customer_id = w.customer_id
JOIN service_items i ON i.service_item_id = r.service_item_id
WHERE r.status = 'not_quoted'
ORDER BY r.recommended_date, r.rec_id
