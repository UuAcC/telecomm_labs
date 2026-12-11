-- TRUNCATE TABLE calls;
-- CALL generate_calls(1000000);
-- CALL generate_calls_2(1000000);
-- CALL generate_calls_3(1000000);

-- SELECT count(*) FROM calls;

SELECT 	cust_id,
		cname AS cust_name,
		MIN(dur) AS min_dur,
		MAX(dur) AS max_dur,
		SUM(dur) AS sum_dur,
		AVG(dur) AS avg_dur
FROM cust
LEFT JOIN ( 
	SELECT 	cust_from AS cust_id,
			duration AS dur
	FROM calls
)
USING(cust_id)
GROUP BY cust_id;
