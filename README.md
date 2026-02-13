# 🔍 PriceTracker

**Bot de surveillance de prix e-commerce avec alertes automatiques.**

Surveille les prix de vos produits sur **Amazon**, **eBay** et **Leboncoin**, et envoie des alertes par **Email** et **Telegram** quand les prix baissent.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Selenium-4.15+-43B02A?logo=selenium&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-3-003B57?logo=sqlite&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-blue)

---

## ✨ Fonctionnalités

- **Multi-sites** : Amazon (.fr/.com/.de), eBay (.fr/.com), Leboncoin
- **Alertes intelligentes** : prix cible atteint, baisse de prix, retour en stock
- **Notifications** : Email (SMTP) + Telegram Bot API
- **Historique** : base de données SQLite avec suivi complet des prix
- **CLI riche** : interface en ligne de commande avec tableaux formatés (Rich)
- **Export CSV** : exportation des données pour analyse externe
- **Anti-détection** : user-agent rotation, délais aléatoires, stealth mode
- **Cron ready** : script d'installation pour exécution automatique

## 🏗️ Architecture

```
pricetracker/
├── src/
│   ├── cli.py                   # Interface CLI (argparse + Rich)
│   ├── tracker.py               # Orchestrateur principal
│   ├── scrapers/
│   │   ├── base.py              # ABC avec Selenium + retry logic
│   │   ├── amazon.py            # Scraper Amazon
│   │   ├── ebay.py              # Scraper eBay
│   │   └── leboncoin.py         # Scraper Leboncoin
│   ├── notifications/
│   │   ├── base.py              # ABC Notifier
│   │   ├── email_notifier.py    # SMTP (HTML emails)
│   │   └── telegram_notifier.py # Telegram Bot API
│   ├── storage/
│   │   └── database.py          # SQLite repository
│   └── models/
│       └── product.py           # Dataclasses typées
├── tests/                       # Suite de tests pytest
├── config.yaml                  # Configuration produits
├── setup_cron.sh                # Installation cron automatique
└── requirements.txt
```

### Design Patterns

| Pattern | Utilisation |
|---------|------------|
| **Strategy** | Scrapers et Notifiers interchangeables via ABC |
| **Factory** | `ScraperFactory` route les URLs vers le bon scraper |
| **Repository** | `PriceDatabase` abstrait l'accès SQLite |
| **Context Manager** | Gestion automatique des ressources browser |

## 🚀 Installation

```bash
# Cloner le repo
git clone https://github.com/anismerabtene/pricetracker.git
cd pricetracker

# Créer l'environnement virtuel
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Installer les dépendances
pip install -r requirements.txt

# Configurer les variables d'environnement
cp .env.example .env
# Éditer .env avec vos credentials SMTP et Telegram
```

## ⚙️ Configuration

### Produits à surveiller (`config.yaml`)

```yaml
products:
  - name: "Sony WH-1000XM5"
    url: "https://www.amazon.fr/dp/B0BX4SWGXK"
    target_price: 280.00
    currency: "EUR"
```

### Notifications (`.env`)

```env
# Email (Gmail avec App Password)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=votre_email@gmail.com
SMTP_PASSWORD=votre_app_password
SMTP_FROM=votre_email@gmail.com
SMTP_TO=destinataire@gmail.com

# Telegram (via @BotFather)
TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_CHAT_ID=987654321
```

## 📖 Utilisation

```bash
# Lancer un cycle de tracking
python -m src.cli track

# Lister les produits suivis
python -m src.cli list

# Voir l'historique des prix
python -m src.cli history
python -m src.cli history -n 50  # 50 derniers records

# Exporter en CSV
python -m src.cli export
python -m src.cli export -p "Sony"  # Filtrer par nom

# Envoyer le résumé quotidien
python -m src.cli summary

# Tester les notifications
python -m src.cli test-notify

# Mode verbose (debug)
python -m src.cli -v track
```

## ⏰ Automatisation (Cron)

```bash
# Installer les tâches cron (tracking toutes les 6h + résumé à 20h)
chmod +x setup_cron.sh
./setup_cron.sh

# Vérifier les tâches installées
./setup_cron.sh --status

# Supprimer les tâches
./setup_cron.sh --remove
```

## 🧪 Tests

```bash
# Lancer tous les tests
pytest tests/ -v

# Avec couverture
pytest tests/ --cov=src --cov-report=html
```

## 🛠️ Stack Technique

| Technologie | Rôle |
|------------|------|
| **Python 3.11+** | Langage principal |
| **Selenium** | Scraping avec rendu JavaScript |
| **webdriver-manager** | Gestion automatique de ChromeDriver |
| **BeautifulSoup4** | Parsing HTML |
| **SQLite3** | Stockage local de l'historique |
| **smtplib** | Envoi d'emails SMTP |
| **Requests** | Appels API Telegram |
| **Rich** | Interface CLI avec tableaux et spinners |
| **PyYAML** | Configuration YAML |
| **pytest** | Framework de tests |

## 📄 License

MIT License - voir [LICENSE](LICENSE)

---

**Développé par [Anis Merabtene](https://github.com/anismerabtene)**
