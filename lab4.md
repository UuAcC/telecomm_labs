#### Ряд по национальностям:

```SQL
CREATE VIEW vs_cust_nationalities AS (
	SELECT
		origin AS nationality,
		COUNT(*) AS cust_count
	FROM cust
	GROUP BY origin
	ORDER BY origin ASC
);
```

##### Вывод:

```
telecomm_database=# SELECT * FROM vs_cust_nationalities LIMIT 20;
       nationality       | cust_count 
-------------------------+------------
 Aboriginal              |          1
 Aborigional             |          1
 Africa                  |          4
 African                 |        591
 African American        |         10
 African-American        |          2
 "african,arabic"        |          1
 "african,dutch"         |          1
 "african,jamaican,ameri |          1
 Albanian                |          3
 American                |        110
 American Samoa          |          1
 Ancient Germanic        |          1
 Anglo                   |        486
 Anglo-Saxon             |        657
 Arabian                 |        172
 Arabic                  |       1185
 "arabic,african"        |          1
 Arabic French           |          1
 "arabic,hebrew"         |          1
(20 rows)
```

#### Ряд по возрастным категориям:

```SQL
CREATE VIEW vs_cust_age_categories AS (
	WITH cased AS (
    	SELECT
        	cust_id,
        	CASE
            	WHEN age IS NULL THEN 0
            	WHEN age < 18    THEN 1
            	WHEN age < 27    THEN 2
            	WHEN age < 36    THEN 3
            	WHEN age < 45    THEN 4
            	WHEN age < 54    THEN 5
            	WHEN age < 63    THEN 6
            	ELSE                  7
        	END AS c_no
    	FROM (
			SELECT
				cust_id,
				DATE_PART('year', AGE(CURRENT_DATE, dob))::int AS age
			FROM cust
		)
	)
	SELECT
		c_no AS c_num,
		CASE c_no
			WHEN 0 THEN 'не указано'
			WHEN 1 THEN '< 18'
			WHEN 2 THEN '18-26'
			WHEN 3 THEN '27-35'
			WHEN 4 THEN '36-44'
			WHEN 5 THEN '45-53'
			WHEN 6 THEN '54-62'
			WHEN 7 THEN '>= 63'
		END AS age_category,
		COUNT(*) AS cust_count
	FROM cased
	GROUP BY c_num
	ORDER BY c_num ASC
);
```

##### Вывод:

```bash
telecomm_database=# SELECT * FROM vs_cust_age_categories;
 c_num | age_category | cust_count 
-------+--------------+------------
     2 | 18-26        |       3152
     3 | 27-35        |       4123
     4 | 36-44        |       4126
     5 | 45-53        |       4062
     6 | 54-62        |       4069
     7 | >= 63        |       6361
(6 rows)
```

#### Ряд по средней длительности звонка:

```SQL
CREATE VIEW vs_cust_call_avg_duration_categories AS (
	WITH 
	avg_durs AS (
		SELECT 	cust_id,
				AVG(dur) AS avg_dur
		FROM cust
		LEFT JOIN ( 
			SELECT 	cust_from AS cust_id,
					duration AS dur
			FROM calls
		)
		USING(cust_id)
		GROUP BY cust_id
	),
	cased AS (
    	SELECT
        	cust_id,
        	CASE
            	WHEN avg_dur IS NULL 	THEN 0
            	WHEN avg_dur < 10    	THEN 1
            	WHEN avg_dur < 12.5		THEN 2
            	WHEN avg_dur < 15	    THEN 3
            	ELSE                  		 4
        	END AS c_no
    	FROM avg_durs
	)
	SELECT
		c_no AS c_num,
		CASE c_no
			WHEN 0 THEN 'no calls'
			WHEN 1 THEN '(0; 10) mins'
			WHEN 2 THEN '[10; 12.5) mins'
			WHEN 3 THEN '[12.5; 15) mins'
			WHEN 4 THEN '[15, +inf) mins'
		END AS call_avg_duration_category,
		COUNT(*) AS cust_count
	FROM cased
	GROUP BY c_num
	ORDER BY c_num ASC
);
```

##### Вывод:

```bash
telecomm_database=# SELECT * FROM vs_cust_call_avg_duration_categories;
 c_num | call_avg_duration_category | cust_count 
-------+----------------------------+------------
     0 | no calls                   |         19
     1 | (0; 10) mins               |         44
     2 | [10; 12.5) mins            |       4865
     3 | [12.5; 15) mins            |      18258
     4 | [15, +inf) mins            |       2707
(5 rows)
```
