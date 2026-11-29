#### Созданные таблицы:

```bash
telecomm_database=# SELECT * FROM all_attributes;
 attr_id |   attr_name    | attr_datatype 
---------+----------------+---------------
       3 | favorite snack | text
       4 | favorite book  | text
(2 rows)

telecomm_database=# SELECT * FROM cust_attributes;
 cust_id | attr_id |        attr_value        
---------+---------+--------------------------
   28282 |       3 | bread
   28283 |       4 | Большая книга смешариков
```

#### Код процедуры add_attribute:

```SQL
DECLARE
	
BEGIN
    INSERT INTO all_attributes (attr_name, attr_datatype)
    VALUES (p_name, p_datatype);
EXCEPTION
    WHEN unique_violation THEN
        RAISE NOTICE 'Атрибут "%" уже существует.', p_name;
END;
```

#### Код процедуры set_cust_attribute:

```SQL
DECLARE
    v_attr_id INTEGER;
BEGIN
    IF NOT EXISTS (SELECT * FROM cust WHERE cust_id = p_cust_id) THEN
        RAISE EXCEPTION 'Абонент с ID % не найден', p_cust_id;
    END IF;

    SELECT attr_id 
		INTO v_attr_id 
		FROM all_attributes 
		WHERE attr_name = p_attr_name;
	
    IF v_attr_id IS NULL THEN
        RAISE EXCEPTION 'Атрибут "%" не найден', p_attr_name;
    END IF;

    INSERT INTO cust_attributes (cust_id, attr_id, attr_value)
    	VALUES (p_cust_id, v_attr_id, p_value)
    	ON CONFLICT (cust_id, attr_id)
    	DO UPDATE SET attr_value = p_value;
END;
```

#### Код view:

```SQL
CREATE VIEW cust_full_attributes AS
	SELECT	cust.*,
			favorite_book,
			favorite_snack
	FROM cust
	LEFT JOIN (
		SELECT *
		FROM crosstab(
			'SELECT cust_id,
					attr_name,
					attr_value
			 FROM cust_attributes
			 LEFT JOIN all_attributes
			 USING(attr_id)
			 ORDER BY 1, 2',
			$$VALUES ('favorite book'::text), ('favorite snack'::text)$$
		) AS ct (
			cust_id INTEGER,
			favorite_book TEXT,
			favorite_snack TEXT
		)
	)
	USING(cust_id)
	ORDER BY cust_id ASC;
```
