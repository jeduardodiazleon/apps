# Pulso Financiero: noticias del sistema financiero peruano

Página: https://jeduardodiazleon.github.io/apps/noticias-financieras/

Boletín diario automático: cada mañana (07:41, hora Lima) GitHub Actions
1. lee los feeds RSS de `scripts/fuentes.json` (Gestión, El Comercio, Revista Microfinanzas, etc.),
2. filtra las notas de las últimas 36 h sobre banca, cajas, cooperativas, SBS, BCRP, fintech…,
3. le pide a Gemini que elija las 10 más relevantes y las resuma (titular, resumen breve, cifra clave, tema, entidad, importancia),
4. guarda el día en `data/dias/AAAA-MM-DD.json` y actualiza `data/indice.json` y `data/busqueda.json` (índice de búsqueda).

El enlace y el nombre del medio de cada noticia salen siempre del feed, nunca de la IA.

## Configuración (una sola vez)
Agregar el secreto **GEMINI_API_KEY** en GitHub: Settings → Secrets and variables → Actions → New repository secret
(puede ser la misma clave gratuita de https://aistudio.google.com/apikey que usa NormaBot).

## Correr a mano
Actions → "Pulso Financiero: noticias del día" → Run workflow.

## Ajustes
- Fuentes: `scripts/fuentes.json`.
- Cantidad de noticias, ventana de horas, modelo: constantes al inicio de `scripts/actualizar_noticias.py`
  (o variable `GEMINI_MODEL`).
