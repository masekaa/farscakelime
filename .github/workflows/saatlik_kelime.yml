name: Saatlik Farsca Kelime Botu

on:
  schedule:
    - cron: '0 * * * *'
  workflow_dispatch:

# Dosya yazma (push) yetkisi için gerekli
permissions:
  contents: write

jobs:
  run-bot:
    runs-on: ubuntu-latest
    steps:
      - name: Kodu Cek
        uses: actions/checkout@v4

      - name: Python Kur
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Kutuphaneleri Yukle
        run: pip install -r requirements.txt

      - name: Botu Calistir
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          CHAT_ID: ${{ secrets.CHAT_ID }}
        run: python bot.py

      - name: Yeni Kelimeyi Depoya Kaydet
        run: |
          git config --local user.email "action@github.com"
          git config --local user.name "GitHub Action"
          git add gecmis_kelimeler.txt
          git diff --quiet && git diff --staged --quiet || (git commit -m "Yeni kelime eklendi" && git push)
