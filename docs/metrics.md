# Core Metrics and Calculation Rules

## DAU

Daily Active Users. The number of unique users who triggered the `start_session` event on a given day.

Formula:

```sql
count(distinct case when event_name = 'start_session' then user_id end)
```

Source:

- `f_events`

## Screen View Users

The number of unique users who viewed a specific screen.

Formula:

```sql
count(distinct user_id)
```

Filters:

- `event_name = 'page_view'`
- optionally `screen_name = '...'`

Source:

- `f_events`

## PDP Open Users

The number of unique users who opened a product detail page.

Formula:

```sql
count(distinct user_id)
```

Filters:

- `event_name = 'item_click'`
- `screen_name = 'pdp'`

Source:

- `f_events`

## Search CTR

The share of events that reached search after a main screen view.

In this prototype, Search CTR is calculated at the event level:

```sql
count(case when event_name = 'search_click' then 1 end) * 1.0
/ nullif(count(case when event_name = 'page_view' and screen_name = 'main' then 1 end), 0)
```

Source:

- `f_events`

## Checkout Funnel Step Users

The number of unique users at each funnel step. This metric should be calculated on day level.

Steps:

- `item_click`
- `checkout_click`
- `payment_click`

Formula:

```sql
count(distinct concat(user_id,date(event_timestamp)))
```

Source:

- `f_events`

## Transactions Count

The number of transactions.

Formula:

```sql
count(transaction_id)
```

Source:

- `f_transactions`

## Orders Count

The number of orders.

Formula:

```sql
count(order_id)
```

Source:

- `f_orders`

## GMV EUR

Gross Merchandise Value in EUR.

Formula:

```sql
sum(gmv_eur)
```

Source:

- `f_transactions`

## Average Order Value

Average transaction value.

Formula:

```sql
avg(gmv_eur)
```

## Customer Retention X days

Share of customers being active after X days since registration date.

Formula:

```sql
count(distinct case
    when julianday(last_activity_date) - julianday(registration_date) > X then user_id
end) * 1.0
/ nullif(count(distinct user_id), 0)
```

Source:

- `dim_users`

## Interpretation Rules

- If the question is about users, start with `f_events` and use `dim_users` for user attributes.
- If the question is about revenue, payments, or transaction devices, use `f_transactions`.
- If the question is about orders, order composition, or items within orders, use `f_orders`.
- Because `f_transactions` now includes `user_id`, transaction metrics can be calculated by user attributes from `dim_users`, such as GMV by country.
- Use `item_id` from `f_events` only for PDP-level item analysis; it is populated only for `screen_name = 'pdp'`.
- For daily reporting, derive the date from timestamp columns using `date(...)`.
