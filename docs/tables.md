# Table Descriptions

## `dim_users`

User dimension table with core user attributes.

Columns:

- `user_id` - unique user hash identifier
- `country` - user's country
- `registration_date` - user registration date
- `last_activity_date` - date of the user's latest recorded activity

Granularity:

- one row per user


## `f_transactions`

Fact table with monetary transactions.

Columns:

- `transaction_id` - unique transaction hash identifier
- `user_id` - user hash identifier for the user who made the transaction
- `transaction_timestamp` - transaction date and time
- `gmv_eur` - transaction amount in EUR
- `payment_method` - payment method used. Could be: (`card`, `paypal`, `apple_pay`, `google_pay`)
- `device_platform` - device platform used for a payment (`ios`, `android`, `web`)
- `device_manufacturer` - device manufacturer used for a payment (`Apple`, `Samsung`, `Xiaomi`, `Huawei`, `Lenovo`, `Dell`, `HP`)

Granularity:

- one row per transaction


## `f_orders`

Fact table with orders placed by users. One row equals one order.

Columns:

- `order_id` - unique order hash identifier
- `order_timestamp` - order date and time
- `user_id` - user hash identifier linked to `dim_users`
- `gmv_eur` - order amount in EUR
- `items` - JSON array of `item_id` values included in the order
- `transaction_id` - linked transaction hash identifier, linked to `f_transactions`

Granularity:

- one row per order

## `f_events`

Fact table with user activity events on the website or in the app.

Columns:

- `event_name` - event name
- `screen_name` - screen where the event happened
- `event_timestamp` - event date and time
- `user_id` - user hash identifier
- `item_id` - item hash identifier; populated only when `screen_name = 'pdp'`, otherwise null/empty
- `device_platform` - device platform (`ios`, `android`, `web`)
- `device_manufacturer` - device manufacturer
- `utm_source` - marketing source (`google`, `facebook`, `instagram`, `email`, `organic`, `affiliate`)

Known `event_name` values:

- `start_session`
- `page_view`
- `search_click`
- `item_click`
- `checkout_click`
- `payment_click`
- `end_session`

Known `screen_name` values:

- `main`
- `search_results`
- `pdp`
- `basket`
- `checkout`

Granularity:

- one row per user event


## Main Relationships

- `dim_users.user_id = f_events.user_id`
- `dim_users.user_id = f_transactions.user_id`
- `dim_users.user_id = f_orders.user_id`
- `f_transactions.transaction_id = f_orders.transaction_id`

`user_id`, `transaction_id`, `order_id`, and `item_id` are stored as unique string hashes.
