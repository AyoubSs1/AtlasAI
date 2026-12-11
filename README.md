# Suivi du développement AtlasAI

AtlasAI permet d’interroger les données d’une entreprise en langage naturel. Le Supervisor Agent offre un point d’entrée commun pour consulter une fiche client par `customer_id`, analyser les commandes et les paiements Olist ou interroger les documents indexés.

## Architecture actuelle

- `data/raw/` contient les neuf CSV Olist. `backend/app/database/schema.sql` définit les neuf tables PostgreSQL.
- `backend/app/config/settings.py` charge la configuration depuis les variables d’environnement et le fichier `.env` du projet. `backend/app/database/` configure le moteur SQLAlchemy, les sessions et les modèles `Customer`, `Order` et `OrderPayment`.
- `backend/app/repositories/`, `services/` et `tools/` assurent l’accès aux données, les calculs métier et l’exposition des fonctions aux agents.
- `backend/app/agents/customer_agent.py` relie Groq et `get_customer` avec LangGraph. Groq identifie la recherche à effectuer. Le graphe vérifie que le `customer_id` figure dans un message utilisateur, appelle le tool et compose la réponse en français à partir de son résultat.
- `backend/app/agents/sales_agent.py` valide les périodes, utilise Groq pour choisir entre le total, la répartition par statut et la comparaison, puis compose la réponse à partir des résultats PostgreSQL.
- `backend/app/agents/finance_agent.py` réutilise la validation des périodes du Sales Agent et expose `get_payment_summary` et `compare_payment_totals`. Les calculs monétaires utilisent `NUMERIC` dans PostgreSQL et `Decimal` côté Python. Les tools renvoient les montants sous forme de chaînes décimales pour préserver leur précision.
- `backend/app/agents/document_agent.py` orchestre la recherche documentaire et la réponse avec sources. Le service découpe les documents en passages avec recouvrement, calcule les embeddings via Ollama et les stocke dans `document_sources` et `document_chunks`. PostgreSQL classe les passages par similarité cosinus sans extension supplémentaire.
- `backend/app/agents/supervisor_agent.py` classe l’intention avec Groq et distribue les questions aux agents spécialisés via LangGraph. Il assemble leurs réponses dans l’ordre de la demande et conserve les sources documentaires.
- `backend/app/main.py` expose le Supervisor Agent via FastAPI. Il authentifie les requêtes de chat, valide les entrées et publie la réponse, le statut, les agents sollicités et les citations documentaires.
- `backend/app/web/` contient l’interface navigateur servie par FastAPI. Elle interroge l’API de la même instance et affiche les réponses, les agents sollicités et les sources.

## Fonctionnalités disponibles

### Customer Agent

L’agent affiche l’identifiant client, l’identifiant unique, la ville, l’État et le préfixe du code postal. Il demande un identifiant lorsqu’il ne peut pas lancer la recherche, signale un client introuvable et présente un message de réessai en cas d’échec de Groq ou de PostgreSQL. Les résultats client restent hors des messages transmis à Groq.

Depuis `backend/`, avec `DATABASE_URL` et `GROQ_API_KEY` configurés, on peut invoquer le graphe directement.

```bash
read -r -p 'Identifiant client Olist : ' atlas_customer_id
../.venv/bin/python - "$atlas_customer_id" <<'PY'
import sys

from langchain_core.messages import HumanMessage

from app.agents.customer_agent import build_customer_agent

customer_id = sys.argv[1]
agent = build_customer_agent()
result = agent.invoke({
    "messages": [HumanMessage(content=f"Où se trouve le client {customer_id} ?")]
})
print(result["messages"][-1].content)
PY
```

### Sales Agent

Le Sales Agent donne le total des commandes et peut le détailler selon `orders.order_status`. Le total inclut les commandes sans statut, affichées sous « Statut non renseigné » dans la répartition. Les statuts renseignés conservent les codes Olist et sont triés par volume décroissant. Le comptage utilise `orders.order_purchase_timestamp`, avec les deux dates incluses. Une période vide donne zéro. Précisez chaque période avec un mois en français et son année, ou avec deux dates au format `AAAA-MM-JJ`.

Pour comparer deux périodes, demandez par exemple « Compare les volumes de commandes de mars 2018 et avril 2018. » La première période mentionnée sert de référence. Le Sales Agent donne chaque total, l’écart entre le second et le premier et la variation en pourcentage. Lorsque la référence vaut zéro, la variation en pourcentage est indéfinie. Si les périodes se chevauchent, une commande peut compter dans les deux totaux.

Depuis `backend/`, avec `DATABASE_URL` et `GROQ_API_KEY` configurés et la table `orders` alimentée, on peut demander le total d’un mois et sa répartition.

```bash
../.venv/bin/python - <<'PY'
from langchain_core.messages import HumanMessage

from app.agents.sales_agent import build_sales_agent

result = build_sales_agent().invoke({
    "messages": [HumanMessage(content="Quel est le total et la répartition des commandes par statut en mars 2018 ?")]
})
print(result["messages"][-1].content)
PY
```

### Finance Agent

Le Finance Agent somme `order_payments.payment_value` pour les commandes achetées pendant une période inclusive, tous statuts confondus. Une commande peut avoir plusieurs lignes de paiement. Le total additionne chaque montant renseigné une fois, et la moyenne divise ce total par le nombre de commandes distinctes qui ont au moins un montant renseigné. La ventilation conserve les codes Olist et indique le montant et le nombre de lignes par mode. Les lignes sans montant sont signalées et exclues des calculs monétaires.

La date de référence est `orders.order_purchase_timestamp`. Les montants sont exprimés dans l’unité du jeu de données, dont le CSV des paiements ne comporte aucun champ de devise. Le périmètre couvre les paiements enregistrés liés aux commandes du jeu Olist. [Jeu de données publié par Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)

La comparaison conserve l’ordre des périodes et affiche les deux montants, l’écart du second par rapport au premier et sa variation en pourcentage lorsque le premier montant est non nul. Les périodes suivent les mêmes formats que le Sales Agent.

Depuis `backend/`, avec `DATABASE_URL` et `GROQ_API_KEY` configurés et les tables `orders` et `order_payments` alimentées, on peut comparer deux mois.

```bash
../.venv/bin/python - <<'PY'
from langchain_core.messages import HumanMessage

from app.agents.finance_agent import build_finance_agent

question = "Compare les montants des paiements de mars 2018 et avril 2018."
result = build_finance_agent().invoke({"messages": [HumanMessage(content=question)]})
print(result["messages"][-1].content)
PY
```

### Document Agent

Le Document Agent indexe les fichiers TXT et Markdown en UTF‑8 et les PDF disposant d’une couche de texte. Il conserve le numéro de page pour les PDF et les numéros de lignes pour les fichiers texte. Chaque réponse s’appuie sur des citations vérifiées dans les passages retrouvés. L’agent signale quand les documents indexés ne permettent pas de répondre.

L’extraction PDF utilise `pdftotext` fourni par Poppler. Les embeddings sont calculés avec Ollama et le modèle multilingue EmbeddingGemma par défaut. Démarrez Ollama si nécessaire, puis téléchargez le modèle avec `ollama pull embeddinggemma`. [API d’embeddings Ollama](https://docs.ollama.com/api/embed), [modèle EmbeddingGemma](https://ollama.com/library/embeddinggemma)

Depuis `backend/`, avec `DATABASE_URL` configurée et `GROQ_API_KEY` pour les questions, utilisez la CLI en remplaçant le chemin par celui de votre document.

```bash
../.venv/bin/python -m app.document_cli init
../.venv/bin/python -m app.document_cli ingest /chemin/vers/politique-retours.pdf
../.venv/bin/python -m app.document_cli ask 'Quel est le délai de retour ?'
```

`init` crée les deux tables documentaires si nécessaire. Réindexer le même chemin remplace ses passages en une transaction. `OLLAMA_BASE_URL` permet de configurer le serveur d’embeddings, par défaut `http://127.0.0.1:11434`. Si vous changez `OLLAMA_EMBEDDING_MODEL`, réindexez votre corpus pour que les vecteurs correspondent au modèle de recherche. Avec la configuration par défaut, Groq reçoit la question et jusqu’à cinq extraits sélectionnés. La réponse fournit aussi la liste structurée `sources` pour un appel Python à `build_document_agent().invoke(...)`.

La recherche vectorielle exacte parcourt les passages du modèle actif. Les PDF numérisés doivent disposer d’une couche de texte produite par OCR en amont.

### Supervisor Agent

Le Supervisor traite une question simple ou plusieurs questions indépendantes, à raison d’une exécution par agent et par demande. Une période explicite peut être partagée entre deux questions sur les commandes et les paiements. Une question ambiguë ou qui dépend du résultat d’une autre question déclenche une demande de précision. Les demandes hors périmètre reçoivent une réponse directe.

Le graphe renvoie `messages` pour la réponse finale, `routes` pour les agents sollicités, `sources` pour les citations documentaires et `status` pour le résultat du routage. `partial` indique qu’un agent a échoué tandis qu’un autre a répondu. `completed` indique que les agents sollicités ont répondu, y compris lorsqu’un agent demande de compléter sa question. Les autres statuts sont `clarification`, `unsupported` et `error`.

Depuis `backend/`, avec `DATABASE_URL` et `GROQ_API_KEY` configurés, on peut demander deux indicateurs en une seule requête. PostgreSQL doit contenir les commandes et les paiements Olist pour cet exemple.

```bash
../.venv/bin/python - <<'PY'
from langchain_core.messages import HumanMessage

from app.agents.supervisor_agent import build_supervisor_agent

question = "En mars 2018, combien de commandes et quel est le montant total des paiements ?"
result = build_supervisor_agent().invoke({"messages": [HumanMessage(content=question)]})
print(result["messages"][-1].content)
PY
```

Pour un suivi, ajoutez le nouveau message utilisateur à l’historique `messages`. Le routeur lit la demande en cours et jusqu’à six messages utilisateur précédents. Les réponses des agents et les résultats de leurs outils restent hors de l’entrée du routeur.

## Interface web

Lancez FastAPI comme indiqué ci-dessous, puis ouvrez [l’assistant AtlasAI](http://127.0.0.1:8000/). Renseignez la clé `ATLASAI_API_KEY` de l’instance dans **Clé API** ou à l’envoi de votre première question. La clé et la liste des conversations restent en mémoire dans l’onglet et sont effacées au rechargement.

Choisissez un exemple pour préparer une question sur les clients, les commandes, les paiements ou les documents. Vous pouvez modifier le texte avant de l’envoyer, poursuivre une conversation, ou consulter les citations en ouvrant **Voir la source**. Le statut de l’API figure au bas du menu.

## API FastAPI

Depuis `backend/`, installez les dépendances, configurez une clé `ATLASAI_API_KEY` dans l’environnement ou le `.env` existant, puis lancez le serveur local. La clé est partagée entre les clients autorisés d’une instance. Générez sa valeur avec `../.venv/bin/python -c 'from secrets import token_urlsafe; print(token_urlsafe(32))'`.

```bash
../.venv/bin/python -m pip install -r requirements.txt
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

`GET /health` confirme que le serveur HTTP répond. `GET /ready` vérifie localement la configuration des clés, la connexion PostgreSQL et la visibilité des tables `customers`, `orders` et `order_payments`. L’API interactive sur `/docs` accepte la clé via **Authorize**. [Authentification HTTP dans FastAPI](https://fastapi.tiangolo.com/reference/security/)

`POST /api/v1/chat` utilise `DATABASE_URL` et `GROQ_API_KEY`. Les questions documentaires utilisent également l’index PostgreSQL et Ollama. Pour la commande ci-dessous, chargez la même clé dans la variable shell `ATLASAI_API_KEY`.

```bash
curl --fail-with-body http://127.0.0.1:8000/api/v1/chat \
  -H "Authorization: Bearer $ATLASAI_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"question":"En mars 2018, combien de commandes et quel est le montant total des paiements ?"}'
```

Le corps attend `question` et accepte facultativement `history`, une liste de six messages utilisateur au maximum, du plus ancien au plus récent. Chaque message contient de 1 à 2 000 caractères après suppression des espaces aux extrémités. Le JSON de réponse contient `answer`, `status`, `routes` et `sources`. Chaque source conserve `source_id`, `source_name`, `locator` et `quote`.

| HTTP | Résultat |
| --- | --- |
| `200` | Réponse complète ou partielle, demande de précision ou demande hors périmètre. La valeur `status` distingue ces cas. |
| `401` | Clé Bearer absente ou invalide. |
| `422` | Corps JSON ou champs invalides. |
| `503` | Service indisponible, avec `status: "error"`. |
| `500` | Erreur interne inattendue, avec `status: "error"`. |

Chaque réponse porte un identifiant `X-Request-ID`. Le journal JSON contient cet identifiant, la route, la méthode, la durée, le code HTTP et le statut du Supervisor lorsque celui-ci a été sollicité. Les champs d’accès excluent les corps de requêtes et de réponses, les paramètres d’URL et les clés.

## Déploiement local avec Docker Compose

Depuis la racine du dépôt, placez les [fichiers Olist requis](data/raw/README.md) dans `data/raw/`. Copiez ensuite le modèle d’environnement et renseignez `ATLASAI_API_KEY`, `GROQ_API_KEY` et les deux mots de passe PostgreSQL dans `deploy/atlasai.env`. Ce fichier est ignoré par Git. Le déploiement publie l’API sur `127.0.0.1` et conserve PostgreSQL dans un volume. [Documentation Docker Compose](https://docs.docker.com/reference/compose-file/services/)

```bash
cp deploy/atlasai.env.example deploy/atlasai.env
chmod 600 deploy/atlasai.env
# Renseigner les quatre secrets, puis démarrer les services.
docker compose --env-file deploy/atlasai.env up -d --build
curl --fail-with-body http://127.0.0.1:8000/ready
docker compose --env-file deploy/atlasai.env logs --tail=30 api
```

Au premier démarrage du volume PostgreSQL, le script `deploy/init-postgres.sh` crée le schéma Olist et importe les clients, commandes et paiements requis par les agents. Le compte `atlasai_app` lit les tables Olist et écrit dans son propre schéma documentaire. Le serveur tourne sous un utilisateur non privilégié dans son conteneur. [Initialisation de l’image PostgreSQL](https://hub.docker.com/_/postgres/)

Pour activer les questions documentaires, démarrez le profil `documents`, téléchargez le modèle et indexez un fichier. Adaptez le chemin de montage au répertoire de vos documents.

```bash
docker compose --env-file deploy/atlasai.env --profile documents up -d
docker compose --env-file deploy/atlasai.env --profile documents exec ollama ollama pull embeddinggemma
docker compose --env-file deploy/atlasai.env --profile documents run --rm \
  -v "$PWD/documents:/documents:ro" api python -m app.document_cli ingest /documents/manuel.pdf
```

## Dépendances observées dans l’environnement local

| Composant | Version |
| --- | --- |
| Python | 3.12.3 |
| PostgreSQL | 16.15 |
| SQLAlchemy | 2.0.52 |
| psycopg | 3.3.5 |
| LangChain | 1.4.0 |
| LangChain Core | 1.6.2 |
| LangGraph | 1.2.11 |
| LangChain Groq | 1.1.3 |
| FastAPI | 0.167.0 |
| Uvicorn | 0.56.0 |
| pytest | 9.1.1 |
| Ollama | 0.21.0 |
| Poppler | 24.02.0 |

Les agents utilisent le modèle Groq `openai/gpt-oss-120b`. Les versions des dépendances Python directes sont fixées dans `backend/requirements.txt`.

## Tests

Depuis `backend/`, `../.venv/bin/python -m pytest -q tests/unit` exécute les tests unitaires. La commande `../.venv/bin/python -m pytest -q` ajoute les tests d’intégration et requiert une base PostgreSQL avec le schéma AtlasAI et la table `customers` alimentée. Les tests d’agent injectent un modèle simulé. Les tests d’intégration du Sales Agent utilisent une table temporaire pour vérifier les bornes incluses, la concordance entre le total et les groupes de statut, l’exclusion des commandes sans date d’achat et le comptage indépendant des périodes qui se chevauchent.

Les tests d’intégration du Finance Agent vérifient la jointure entre commandes et paiements, les paiements multiples par commande, les montants décimaux, les valeurs manquantes, les périodes vides et les comparaisons entre périodes qui se chevauchent.

Le 7 décembre 2026, les 14 tests unitaires et les 2 tests d’intégration sont passés sur une instance PostgreSQL temporaire chargée avec les 99 441 clients Olist. Une requête distincte à Groq avec un identifiant fictif a confirmé le déclenchement de `get_customer`, avec un service client simulé.

Le 8 décembre 2026, les 28 tests unitaires et les 3 tests d’intégration sont passés sur PostgreSQL temporaire avec les CSV clients et commandes Olist. Une exécution complète avec Groq et PostgreSQL a retourné 7 211 commandes pour mars 2018, le même total que le comptage direct du CSV.

Le 10 décembre 2026, les 36 tests unitaires et les 4 tests d’intégration sont passés sur PostgreSQL temporaire. Cinq formulations testées avec Groq ont sélectionné le tool attendu. Les 7 211 commandes de mars 2018 et leurs six groupes de statut correspondent au comptage direct du CSV Olist.

Avec la comparaison de périodes, les 47 tests unitaires et les 5 tests d’intégration sont passés sur PostgreSQL temporaire. Six requêtes de bout en bout ont vérifié le routage Groq, dont trois comparaisons contrôlées contre le CSV. De mars à avril 2018, le total passe de 7 211 à 6 939 commandes, soit un écart de −272 et une variation de −3,77 %.

Avec le Finance Agent, les 61 tests unitaires et les 8 tests d’intégration sont passés sur PostgreSQL temporaire chargé avec 103 886 lignes de paiement Olist. Quatre requêtes de bout en bout ont vérifié le routage Groq. Le recoupement avec les CSV donne 1 159 652,12 pour mars 2018, puis 1 160 785,48 pour avril 2018, soit +1 133,36 (+0,10 %).

Le 11 décembre 2026, les 74 tests unitaires et les 10 tests d’intégration sont passés sur PostgreSQL temporaire. Un essai avec Poppler, EmbeddingGemma et Groq a retrouvé la durée de retour à la page 2 d’un PDF de test et a signalé l’absence de source pour une question hors corpus.

Avec le Supervisor Agent, les 89 tests unitaires et les 11 tests d’intégration sont passés. Huit scénarios ont confirmé le routage avec Groq et PostgreSQL temporaire, dont une demande combinée avec une période commune et une autre avec deux périodes distinctes. Le scénario documentaire a utilisé un document synthétique et des embeddings simulés pour vérifier la transmission des citations.

Avec l’API FastAPI, les 108 tests unitaires et les 12 tests d’intégration sont passés. Un serveur Uvicorn local a confirmé les routes de santé et de documentation, le rejet d’une requête invalide et deux demandes de bout en bout avec Groq et PostgreSQL temporaire. Les réponses ont retrouvé 7 211 commandes et 1 159 652,12 de paiements pour mars 2018, puis 6 939 commandes et 1 160 785,48 de paiements pour avril 2018.

Après la finalisation, les 116 tests unitaires et les 12 tests d’intégration sont passés. Le script de déploiement a chargé les données sur PostgreSQL temporaire. Uvicorn a démarré avec le rôle applicatif restreint et a retourné 7 211 commandes via un appel authentifié. La validation a couvert le refus des appels sans clé et la corrélation des journaux avec `X-Request-ID`. La configuration Compose a été validée. La construction et le démarrage des conteneurs restent à vérifier sur un hôte disposant d’un accès au moteur Docker.

Avec l’interface web, les 117 tests unitaires et les 12 tests d’intégration sont passés. Le parcours Chrome a vérifié le formulaire de clé, le traitement d’un refus, l’historique et les citations sur des réponses de démonstration. Le rendu a été contrôlé sur ordinateur et mobile.
