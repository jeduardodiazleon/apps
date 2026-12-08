# Apps de J. Eduardo Díaz León

Portada y apps publicadas en **https://jeduardodiazleon.github.io/apps/**.

La portada muestra una app destacada en grande y debajo el catálogo completo, con buscador y filtros por categoría.

## Estructura

```
apps/
├── index.html              ← portada
├── apps.json               ← registro de apps (lo único que editas para añadir una)
├── assets/                 ← estilos, script y tipografías de la portada
├── normabot-sbs/           ← app web: NormaBot SBS
├── tipo-cambio/            ← app web: tipo de cambio (scraping cada hora)
├── noticias-financieras/   ← app web: Pulso Financiero (noticias diarias con IA)
├── apks/                   ← instaladores de las apps Android
├── .github/workflows/      ← acciones (p. ej. actualizar la normativa de NormaBot)
└── .nojekyll
```

Cada app vive en **su propia carpeta** con todo lo que necesita, así que una app no afecta a otra.

## Publicar en GitHub Pages
1. Sube todo el contenido de esta carpeta a la raíz del repositorio `apps`.
2. **Settings → Pages → Source: Deploy from a branch → `main` / `(root)`**.
3. En un par de minutos estará en `https://jeduardodiazleon.github.io/apps/`.

## Añadir una nueva app
1. Crea su carpeta, por ejemplo `mi-nueva-app/`, con su `index.html` (y si quieres una imagen de portada).
2. Añade un bloque en `apps.json` → `apps`:

```json
{
  "orden": 2,
  "nombre": "Calculadora de cuotas",
  "resumen": "Calcula el cronograma de pagos de un préstamo.",
  "categoria": "finanzas",
  "etiquetas": ["Créditos", "Calculadora"],
  "estado": "beta",
  "destacada": false,
  "imagen": "mi-nueva-app/portada.webp",
  "ruta": "mi-nueva-app/",
  "codigo": "https://github.com/jeduardodiazleon/apps/tree/main/mi-nueva-app"
}
```

- `categoria`: una de las claves de `categorias` (`finanzas`, `ia`, `datos`, `productividad`, `herramientas`). Puedes crear más, cada una con su nombre y color.
- `estado`: `activa`, `beta` o `en_desarrollo`.
- `destacada`: `true` para mostrarla en grande arriba (solo una). Si ninguna lo está, se destaca la última.
- `imagen`: opcional; sin imagen la tarjeta muestra la inicial de la app.
- `video`: enlace de YouTube. Añade un botón "Ver video" que lo reproduce dentro de la página y, si no hay `imagen`, usa la miniatura del video.
- `descarga`: enlace al APK (por ejemplo `https://github.com/jeduardodiazleon/apps/blob/main/apks/MiApp.apk`); se convierte solo en descarga directa. Sube los APK a la carpeta `apks/`.
- `ruta`: opcional si la app no se abre en la web (apps Android).
- `mostrar_proxima`: muestra u oculta la tarjeta "Próxima app".

Las categorías aparecen en los filtros cuando tienen al menos una app.

## Apps
| # | App | Carpeta |
|---|---|---|
| 1 | NormaBot SBS: consultas de normativa SBS con cita de la resolución | [`normabot-sbs/`](normabot-sbs/) |
| 2 | RutaSimulada (Android) | [`apks/RutaSimulada.apk`](apks/) |
| 3 | StreamTalogo (Android) | [`apks/StreamTalogo.apk`](apks/) |
| 4 | Tipo de cambio hoy: casas de cambio online, actualizado cada hora (referencial) | [`tipo-cambio/`](tipo-cambio/) |
| 5 | Pulso Financiero: boletín diario de noticias del sistema financiero (automático, con IA) | [`noticias-financieras/`](noticias-financieras/) |
