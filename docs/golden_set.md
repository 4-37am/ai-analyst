# Golden Set

Below are ideal examples of how the assistant should answer questions.

## Example 1

Question:

How many users opened a product by day over the last week across different countries?

Answer:

Use `f_events`, count unique users with the product detail page open event, and get country from `dim_users`.

SQL:

```sql
select
    date(e.event_timestamp) as dt,
    u.country,
    count(distinct e.user_id) as users_opened_product
from f_events e
left join dim_users u using(user_id)
where e.event_name = 'item_click'
  and e.screen_name = 'pdp'
  and date(e.event_timestamp) between date('now', '-6 day') and date('now')
group by 1, 2
order by 1, 2;
```

## Example 2

Question:

What was GMV by payment method over the last 30 days?

Answer:

Use `f_transactions` and sum `gmv_eur` by `payment_method`.

SQL:

```sql
select
    payment_method,
    round(sum(gmv_eur), 2) as gmv_eur
from f_transactions
where date(transaction_timestamp) between date('now', '-29 day') and date('now')
group by 1
order by 2 desc;
```

## Example 3

Question:

How many users started a session by day and country over the last week?

Answer:

Use `f_events`, filter to `event_name = 'start_session'`, join `dim_users` by `user_id`, and count unique users.

SQL:

```sql
select
    date(e.event_timestamp) as dt,
    u.country,
    count(distinct e.user_id) as dau
from f_events e
left join dim_users u using(user_id)
where e.event_name = 'start_session'
  and date(e.event_timestamp) between date('now', '-6 day') and date('now')
group by 1, 2
order by 1, 2;
```

## Example 4

Question:

What is the conversion between `item_click`, `checkout_click`, and `payment_click` by country?

Answer:

Use `f_events`, count unique users at each step, and calculate conversion from the previous step. Country comes from `dim_users`.

SQL:

```sql
with steps as (
    select
        u.country,
        count(distinct case when e.event_name = 'item_click' then e.user_id end) as item_users,
        count(distinct case when e.event_name = 'checkout_click' then e.user_id end) as checkout_users,
        count(distinct case when e.event_name = 'payment_click' then e.user_id end) as payment_users
    from f_events e
    left join dim_users u using(user_id)
    group by 1
)
select
    country,
    item_users,
    checkout_users,
    payment_users,
    round(checkout_users * 1.0 / nullif(item_users, 0), 4) as item_to_checkout_cr,
    round(payment_users * 1.0 / nullif(checkout_users, 0), 4) as checkout_to_payment_cr
from steps
order by country;
```

## Example 5

Question:

What is GMV by user country?

Answer:

Use `f_transactions`, join `dim_users` by `user_id`, and sum `gmv_eur` by user country.

SQL:

```sql
select
    u.country,
    round(sum(t.gmv_eur), 2) as gmv_eur
from f_transactions t
left join dim_users u using(user_id)
group by 1
order by 2 desc;
```

## Example 6

Question:

How many orders were placed by day over the last 14 days?

Answer:

Use `f_orders`, derive the date from `order_timestamp`, and count distinct `order_id`.

SQL:

```sql
select
    date(order_timestamp) as dt,
    count(distinct order_id) as orders_count
from f_orders
where date(order_timestamp) between date('now', '-13 day') and date('now')
group by 1
order by 1;
```


## Example 7

Question:

How many orders were placed with more than 1 item yesterday?

Answer:

Use `f_orders`, derive the date from `order_timestamp`, check length of `items` and count distinct `order_id` with number of items>1.

SQL:

```sql
select
    date(order_timestamp) as dt,
    count(distinct order_id) as orders_count
from f_orders
where date(order_timestamp) = date('now', '-1 day') 
and len(items)>1
group by 1
order by 1;
```