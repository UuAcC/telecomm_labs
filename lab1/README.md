
Процедура:
```SQL
CALL generate_calls_3(INTEGER); --(потому что самая быстрая);
```     

Запрос:
```SQL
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
```

| Кол-во звонков | Время создания | Время запроса |
|----------------|----------------|---------------|
|     50000      |     35.320     |     0.145     |
|     100000     |     70.545     |     0.202     |
|     200000     |    140.696     |     0.333     |
|     500000     |    366.122     |     0.649     |
|    1000000     |    731.603     |     1.119     |

Графики в файле [graphics.ods](graphics.ods).
