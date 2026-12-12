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

## Video diario (YouTube)
Cuando termina bien la rutina de noticias, el flujo **"Pulso Financiero: video del día"**
(`.github/workflows/noticias-financieras-video.yml`) arma un video vertical de ~1:45 con las 3 noticias más importantes:
1. Gemini escribe el guion hablado (`video/guion.py`; si falla, se usa un guion simple con los resúmenes),
2. la narración se genera con la voz del autor clonada (Chatterbox Multilingual, CPU), 2 semitonos más grave,
3. se dibujan las pantallas (`video/graficos.py`), se suma la música original (`video/musica.py`) y los QR de `assets/apoyo/`,
4. el video, su descripción para YouTube y el guion quedan en **Releases** con la etiqueta `video-AAAA-MM-DD`.
   La subida a YouTube es manual.

Tarda unos 25–35 minutos. Si ya existe el video de esa fecha, no lo repite (a mano: Run workflow → marcar "rehacer").

La muestra de voz va cifrada (`video/voz_ref.wav.gpg`); el flujo la descifra con el secreto **VOZ_CLAVE**.
Sin ese secreto el flujo se detiene. Para probar en local: descifrarla a `video/voz_ref.wav` (está en `.gitignore`) y correr
`python noticias-financieras/video/generar_video.py AAAA-MM-DD salida_video`.
