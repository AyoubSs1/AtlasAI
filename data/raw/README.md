# Données Olist

Téléchargez et décompressez le [jeu de données publié par Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) dans ce dossier en conservant les noms des fichiers CSV. Le démarrage via Docker Compose importe les trois fichiers utilisés par les agents Customer, Sales et Finance.

- `olist_customers_dataset.csv`
- `olist_orders_dataset.csv`
- `olist_order_payments_dataset.csv`

Les CSV sont ignorés par Git. Les documents à indexer peuvent être placés dans `data/` et transmis à la commande `document_cli ingest`.
