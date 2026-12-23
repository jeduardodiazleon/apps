"""Sube el video diario de Pulso Financiero a YouTube (YouTube Data API v3, permiso youtube.upload).

Uso:
  python publicar_youtube.py autorizar CODIGO
      Canjea el código que muestra youtube/callback.html por un token de renovación y lo guarda cifrado.
  python publicar_youtube.py publicar VIDEO.mp4 DESCRIPCION.txt MODO
      MODO = privado | oculto | publico   (privado = solo tú lo ves; oculto = "no listado")
      Escribe el enlace del video en youtube.txt.

Variables de entorno: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_IA (opcional: "no" para no marcar el video como
contenido alterado o sintético; por defecto se marca, porque la voz es generada con IA).
El token se guarda en youtube_token.json.gpg, cifrado con YT_CLIENT_SECRET (nunca se imprime).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

REDIRECT_URI = "https://jeduardodiazleon.github.io/apps/youtube/callback.html"
TOKEN_FILE = Path(__file__).with_name("youtube_token.json.gpg")
CLIENT_ID = os.environ.get("YT_CLIENT_ID", "").strip()
CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "").strip()
PRIVACIDAD = {"privado": "private", "oculto": "unlisted", "publico": "public"}
MB = 1024 * 1024


def fallar(msg):
    print(f"::error::{msg}")
    sys.exit(1)


def mascara(valor):
    if valor and os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{valor}")


# ---------- token cifrado ----------
def _gpg(args, entrada: bytes) -> bytes:
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write(CLIENT_SECRET)
        clave = f.name
    try:
        r = subprocess.run(["gpg", "--batch", "--quiet", "--yes", "--pinentry-mode", "loopback",
                            "--passphrase-file", clave, *args], input=entrada, capture_output=True)
    finally:
        os.remove(clave)
    if r.returncode != 0:
        fallar("gpg falló: " + r.stderr.decode(errors="replace")[:300])
    return r.stdout


def pedir_token(campos: dict) -> dict:
    if not CLIENT_ID or not CLIENT_SECRET:
        fallar("Faltan los secretos YT_CLIENT_ID y/o YT_CLIENT_SECRET.")
    r = requests.post("https://oauth2.googleapis.com/token", timeout=60,
                      data={"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, **campos})
    t = r.json() if r.content else {}
    if r.status_code != 200 or "access_token" not in t:
        fallar(f"Google rechazó el token ({r.status_code}): {t.get('error')} – {t.get('error_description')}")
    mascara(t["access_token"])
    mascara(t.get("refresh_token"))
    return t


def autorizar(codigo: str):
    t = pedir_token({"code": codigo, "grant_type": "authorization_code", "redirect_uri": REDIRECT_URI})
    if "refresh_token" not in t:
        fallar("Google no entregó token de renovación. Quita el acceso de la app en "
               "myaccount.google.com/permissions y vuelve a autorizar desde youtube/callback.html.")
    datos = {"refresh_token": t["refresh_token"], "scope": t.get("scope", ""), "guardado": int(time.time())}
    TOKEN_FILE.write_bytes(_gpg(["--symmetric", "--cipher-algo", "AES256", "-o", "-"], json.dumps(datos).encode()))
    canal = requests.get("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", timeout=60,
                         headers={"Authorization": f"Bearer {t['access_token']}"})
    nombre = ""
    if canal.ok and canal.json().get("items"):
        nombre = canal.json()["items"][0]["snippet"]["title"]
    print(f"Autorización guardada{' para el canal «' + nombre + '»' if nombre else ''}. "
          "Desde ahora el video del día se sube solo.")


def acceso() -> str:
    if not TOKEN_FILE.exists():
        fallar("Todavía no hay autorización de YouTube: corre el workflow con accion=autorizar.")
    datos = json.loads(_gpg(["-d"], TOKEN_FILE.read_bytes()))
    mascara(datos.get("refresh_token"))
    t = pedir_token({"refresh_token": datos["refresh_token"], "grant_type": "refresh_token"})
    return t["access_token"]


# ---------- textos ----------
def textos(fecha: str, descripcion: str) -> tuple[str, str, list[str]]:
    lineas = descripcion.splitlines()
    titulares = [l.strip()[1:].strip() for l in lineas if l.strip().startswith("▸")]
    dd, mm = fecha[8:10], fecha[5:7]
    if titulares:
        resto = f" y {len(titulares) - 1} noticias más" if len(titulares) > 1 else ""
        titulo = f"{titulares[0]}{resto} | Pulso Financiero {dd}/{mm}"
    else:
        titulo = f"Noticias financieras del Perú | Pulso Financiero {dd}/{mm}"
    if len(titulo) > 100:  # límite de YouTube
        titulo = f"{titulares[0][:100 - 25]}… | Pulso Financiero {dd}/{mm}"
    # YouTube no acepta < ni > en título ni descripción; máximo 5000 caracteres
    titulo = re.sub(r"[<>]", "", titulo)
    desc = re.sub(r"[<>]", "", descripcion)[:4900]
    etiquetas = ["noticias perú", "economía perú", "finanzas personales", "noticias financieras",
                 "pulso financiero", "dólar hoy perú", "tipo de cambio", "bcrp", "sbs", "cts", "afp"]
    return titulo, desc, etiquetas


# ---------- subida ----------
def publicar(video: Path, descripcion_txt: Path, modo: str):
    if modo not in PRIVACIDAD:
        fallar(f"Modo desconocido: {modo}")
    token = acceso()
    fecha = video.stem
    titulo, desc, etiquetas = textos(fecha, descripcion_txt.read_text(encoding="utf-8"))
    meta = {
        "snippet": {"title": titulo, "description": desc, "tags": etiquetas, "categoryId": "25",
                    "defaultLanguage": "es", "defaultAudioLanguage": "es-419"},
        "status": {"privacyStatus": PRIVACIDAD[modo], "selfDeclaredMadeForKids": False,
                   "embeddable": True, "containsSyntheticMedia": os.environ.get("YT_IA", "si") != "no"},
    }
    tam = video.stat().st_size
    ini = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(tam)},
        data=json.dumps(meta), timeout=60)
    if ini.status_code != 200 or "Location" not in ini.headers:
        fallar(f"YouTube rechazó la subida ({ini.status_code}): {ini.text[:400]}")
    url = ini.headers["Location"]
    for intento in range(5):
        with open(video, "rb") as f:
            r = requests.put(url, data=f, timeout=600,
                             headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4",
                                      "Content-Length": str(tam)})
        if r.status_code in (200, 201):
            break
        if r.status_code in (500, 502, 503, 504):
            print(f"  YouTube respondió {r.status_code}; reintento en {10 * (intento + 1)} s")
            time.sleep(10 * (intento + 1))
            continue
        fallar(f"Falló la subida ({r.status_code}): {r.text[:400]}")
    else:
        fallar("YouTube no aceptó el video tras 5 intentos.")
    v = r.json()
    enlace = f"https://youtu.be/{v['id']}"
    estado = v.get("status", {}).get("privacyStatus", "?")
    print(f"Subido: {enlace} (privacidad: {estado}) · {titulo}")
    if modo != "privado" and estado == "private":
        print("::warning::YouTube dejó el video en PRIVADO aunque se pidió otra cosa. Pasa con proyectos de "
              "Google Cloud no verificados: hay que pedir la auditoría de la API de YouTube.")
    Path("youtube.txt").write_text(f"{enlace} {estado} {time.strftime('%F %H:%M')}\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "autorizar":
        autorizar(sys.argv[2].strip())
    elif len(sys.argv) >= 5 and sys.argv[1] == "publicar":
        publicar(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    else:
        print(__doc__)
        sys.exit(2)
