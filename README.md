# FX Rates Collector

This Python app downloads daily FX rates from [Riksbank API](https://www.riksbank.se/en-gb/) 
and stores them into a local SQLite database.

## Features
- Fetches available FX series (USDSEK, EURSEK, etc.)
- Downloads latest daily rates
- Keeps historical data
- SQLite for storage
- Can be scheduled via cron

## Requirements
- Python 3.10.8
- Poetry

## Installation
```bash
git clone <repo_url>
cd fx_rates_app
poetry install
