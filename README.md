# Car Parts Price 

ETL pipeline scraping automotive spare parts, cleaning data into Bronze/Silver/Gold layers, loading PostgreSQL via Docker, and exporting handover datasets.

## Quick Start with Docker
```bash
docker compose up -d --build
```

## Excel Note for Arabic CSVs
Open CSV files via **Data > From Text/CSV** and select **65001: Unicode (UTF-8)** to preserve Arabic text.
