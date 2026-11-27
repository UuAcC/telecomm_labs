### Обновленная структура таблицы cust:

```bash
telecomm_database=# \d+ cust
                                                          Table "public.cust"
      Column      |            Type             | Collation | Nullable | Default | Storage  | Compression | Stats target | Description 
------------------+-----------------------------+-----------+----------+---------+----------+-------------+--------------+-------------
 cust_id          | integer                     |           | not null |         | plain    |             |              | 
 cname            | text                        |           |          |         | extended |             |              | 
 gender           | text                        |           |          |         | extended |             |              | 
 origin           | text                        |           |          |         | extended |             |              | 
 dob              | date                        |           |          |         | plain    |             |              | 
 tariff           | character varying(255)      |           |          |         | extended |             |              | 
 period_timestamp | timestamp without time zone |           |          |         | plain    |             |              | 
 balance          | bigint                      |           |          |         | plain    |             |              | 
Indexes:
    "cust_pkey" PRIMARY KEY, btree (cust_id)
Foreign-key constraints:
    "fk_tariff" FOREIGN KEY (tariff) REFERENCES tariffs(tariff) ON UPDATE CASCADE ON DELETE RESTRICT
Referenced by:
    TABLE "calls" CONSTRAINT "fk_cust_from" FOREIGN KEY (cust_from) REFERENCES cust(cust_id) ON UPDATE CASCADE ON DELETE CASCADE
    TABLE "calls" CONSTRAINT "fk_cust_to" FOREIGN KEY (cust_to) REFERENCES cust(cust_id) ON UPDATE CASCADE ON DELETE CASCADE
    TABLE "payments" CONSTRAINT "payments_cust_id_fkey" FOREIGN KEY (cust_id) REFERENCES cust(cust_id)
Not-null constraints:
    "cust_cust_id_not_null" NOT NULL "cust_id"
Access method: heap
```

### Структура таблицы payments:

```bash
telecomm_database=# \d+ payments
                                                                       Table "public.payments"
   Column   |            Type             | Collation | Nullable |                   Default                    | Storage | Compression | Stats target | Description 
------------+-----------------------------+-----------+----------+----------------------------------------------+---------+-------------+--------------+-------------
 id_payment | integer                     |           | not null | nextval('payments_id_payment_seq'::regclass) | plain   |             |              | 
 cust_id    | integer                     |           | not null |                                              | plain   |             |              | 
 timestamp  | timestamp without time zone |           | not null |                                              | plain   |             |              | 
 amount     | bigint                      |           | not null |                                              | plain   |             |              | 
Indexes:
    "payments_pkey" PRIMARY KEY, btree (id_payment)
Foreign-key constraints:
    "payments_cust_id_fkey" FOREIGN KEY (cust_id) REFERENCES cust(cust_id)
Not-null constraints:
    "payments_id_payment_not_null" NOT NULL "id_payment"
    "payments_cust_id_not_null" NOT NULL "cust_id"
    "payments_timestamp_not_null" NOT NULL "timestamp"
    "payments_amount_not_null" NOT NULL "amount"
Access method: heap
```

### Код процедуры:

```SQL
DECLARE
	tst_from_cust TIMESTAMP;
	tst_for_checks TIMESTAMP;
	curr_tst TIMESTAMP;
	curr_balance BIGINT;
	sum_ams BIGINT;
	monthfee NUMERIC;
BEGIN
	SELECT period_timestamp 
		INTO tst_from_cust 
		FROM cust 
		WHERE cust_id = custid;
	curr_tst = LOCALTIMESTAMP;
	tst_for_checks = tst_from_cust + INTERVAL '30 days';
	IF (tst_for_checks <= curr_tst) OR (tst_for_checks IS NULL) THEN
		SELECT COALESCE(balance, 0),
			   COALESCE(month_fee, 0)
			INTO curr_balance, 
				 monthfee
			FROM cust LEFT JOIN tariffs USING(tariff)
			WHERE cust_id = custid;
			
		SELECT COALESCE(SUM(amount), 0)
			INTO sum_ams
			FROM payments
			WHERE payments.timestamp > tst_from_cust AND payments.timestamp <= curr_tst AND cust_id = custid;
			
		curr_balance = curr_balance + sum_ams - monthfee;
		
		UPDATE cust
			SET period_timestamp = curr_tst,
				balance = curr_balance
			WHERE cust_id = custid;
	END IF;
END;
```
