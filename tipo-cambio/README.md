# Tipo de cambio (USD/PEN) — casas de cambio online

Página: `https://jeduardodiazleon.github.io/apps/tipo-cambio/`

- **`index.html`**: tabla comparativa ordenable (compra / venta / spread), calculadora, alertas de "buen momento" para comprar o vender dólares, gráfico histórico y formas de apoyo.
- **`data/historico.csv`**: una fila por casa y por corrida (fecha_hora en hora de Lima).
- **`data/tc.json`**: lo que lee la página (lo genera el scraper).
- **`scraper/`**: scrapers con Selenium (Casas, Cocos y Lucas, BBVA T-Cambio) + `actualizar.py`.
- **`../.github/workflows/tipo-cambio.yml`**: corre `actualizar.py` cada hora en GitHub Actions y hace commit de `data/`.

## Correr a mano
En GitHub: pestaña **Actions → Tipo de cambio → Run workflow**.
En local:
```
pip install -r tipo-cambio/scraper/requirements.txt
python tipo-cambio/scraper/actualizar.py
```

## Agregar o arreglar una casa
Editar la matriz en `scraper/program/helpers.py` (selector, índice, espera). Si una web cambia, el workflow guarda screenshots del error como artefacto (3 días).

## Alertas
Se compara la mejor venta y la mejor compra actuales con las lecturas de los últimos 30 días:
- Percentil ≤ 25 % de la venta → buen momento para **comprar** $; ≥ 75 % → malo.
- Percentil ≥ 75 % de la compra → buen momento para **vender** $; ≤ 25 % → malo.
Se activan con al menos 24 lecturas en el mes. Información referencial, no asesoría financiera.

## Apoyo
Los datos de Yape, Revolut y los links de PayPal / Revolut están en el objeto `APOYO` al inicio del `<script>` de `index.html`.
