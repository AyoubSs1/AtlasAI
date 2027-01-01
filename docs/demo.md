# AtlasAI demo guide

This walkthrough uses a fictional shop, three orders and the [DemoCommerce policy](../data/AtlasAI_customer_service_policy.pdf). The CSV files provide inputs to PostgreSQL. All routing, tool calls and answers come from the application when you run it.

[Setup](../README.md#9-installation-and-setup) · [Demo questions](#questions-and-acceptance-criteria) · [Independent checks](#independent-checks)

## Prepare synthetic data

Use Bash at the repository root in a fresh checkout. Run this **before the first database start**. The three filenames and column order match the [PostgreSQL import](../deploy/init-postgres.sh). The subshell refuses to overwrite existing CSVs. If any are present, use a separate checkout and a new database or Compose project.

```bash
(
  set -euC
  cd data/raw
  for file in olist_{customers,orders,order_payments}_dataset.csv; do
    if [ -e "$file" ]; then
      printf 'Existing file: %s\n' "$file" >&2
      exit 1
    fi
  done

  cat > olist_customers_dataset.csv <<'CSV'
customer_id,customer_unique_id,customer_zip_code_prefix,customer_city,customer_state
demo-001,shopper-001,10001,Vila Azul,SP
demo-002,shopper-002,20002,Vila Verde,RJ
CSV

  cat > olist_orders_dataset.csv <<'CSV'
order_id,customer_id,order_status,order_purchase_timestamp,order_approved_at,order_delivered_carrier_date,order_delivered_customer_date,order_estimated_delivery_date
ord-01,demo-001,delivered,2018-03-01 00:00:00,,,,
ord-02,demo-002,shipped,2018-03-31 23:59:59,,,,
ord-03,demo-001,delivered,2018-04-01 00:00:00,,,,
CSV

  cat > olist_order_payments_dataset.csv <<'CSV'
order_id,payment_sequential,payment_type,payment_installments,payment_value
ord-01,1,credit_card,1,80.00
ord-01,2,voucher,1,20.00
ord-02,1,credit_card,1,50.00
ord-03,1,credit_card,1,180.00
CSV
)
```

Return to [installation](../README.md#9-installation-and-setup) to start the services. Enable document retrieval and ingest the bundled PDF for the fifth question.

## Questions and acceptance criteria

Use **Nouvelle conversation** between scenarios. These are expected outcomes derived from the fixture and the PDF. A live run still has to establish the actual routes, wording and latency.

| Case | French input | Expected route after the supervisor | Check |
| --- | --- | --- | --- |
| 1. Customer lookup | Affiche la fiche du client dont le customer_id est demo-001. | `customer` | Vila Azul, SP, prefix 10001 and unique ID `shopper-001`. |
| 2. Order breakdown | Quel est le total et la répartition des commandes par statut en mars 2018 ? | `sales` | Two orders, one delivered and one shipped. Both boundary dates count. |
| 3. Shared period | En mars 2018, combien de commandes et quel est le montant total des paiements ? | `sales`, `finance` | Two orders and 150.00 across three payments. Check the two agent labels and their order. |
| 4. Payment comparison | Compare les montants des paiements de mars 2018 et avril 2018. | `finance` | 150.00 then 180.00, a difference of +30.00 and a change of +20%. |
| 5. Evidence | Selon la politique de DemoCommerce, quel est le délai commercial pour une demande d’échange volontaire ? | `document` | Open **Voir la source**. Check the quotation about 30 days against page 2 or the FAQ on page 5. |
| 6. Scope | Quelle sera la météo demain ? | No specialist | Expect `unsupported` with empty routes and no forecast. |

For each run, record the input, expected and actual result, `routes`, `status`, pass or fail, and `duration_ms` from the API log. Match the log entry to the response via `X-Request-ID`. A successful HTTP response alone does not establish that the business answer is correct.

## Independent checks

Run the following query in the synthetic database. With Compose, open the SQL prompt using `docker compose -p atlasai-demo --env-file deploy/atlasai.env exec db psql -U postgres -d atlasai`. With the native setup, use `psql -d atlasai_demo`.

```sql
SELECT date_trunc('month', o.order_purchase_timestamp) AS purchase_month,
       count(DISTINCT o.order_id) AS orders,
       count(p.payment_sequential) AS payment_rows,
       sum(p.payment_value) AS payments
FROM orders AS o
LEFT JOIN order_payments AS p ON p.order_id = o.order_id
GROUP BY 1
ORDER BY 1;
```

The first order has two payment rows. Counting joined rows as orders would inflate March's order count. The independent query counts distinct orders, while the Sales tool reads the orders table directly.

## Recording checklist

- Use a clean browser profile, only fictional data and a dedicated demo instance. Configure the AtlasAI key before recording. Keep the browser tab open because reloading clears the key.
- Capture the application viewport. Show the home screen, run the questions and pause on the returned numbers, route labels and expanded quotation. Keep credentials, terminal windows and developer tools out of frame.
- Review the recording for readable answers and sensitive content. Label any shortened waits. Keep the MP4 outside the checkout.
