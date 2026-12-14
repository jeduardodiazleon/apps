"""Publica el video diario de Pulso Financiero en TikTok (Content Posting API).

Uso:
  python publicar_tiktok.py autorizar CODIGO
      Canjea el código que muestra tiktok/callback.html por los tokens y los guarda cifrados.
  python publicar_tiktok.py publicar VIDEO.mp4 GUION.json MODO
      MODO = borrador  -> lo manda a la bandeja de TikTok del autor para publicarlo desde el celular (video.upload)
      MODO = directo   -> lo publica directo en el perfil (video.publish; sin auditoría sale solo en privado)

Variables de entorno: TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET.
Los tokens se guardan en tiktok_token.json.gpg, cifrados con TIKTOK_CLIENT_SECRET (nunca se imprimen).
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

API = "https://open.tiktokapis.com/v2"
REDIRECT_URI = "https://jeduardodiazleon.github.io/apps/tiktok/callback.html"
TOKEN_FILE = Path(__file__).with_name("tiktok_token.json.gpg")
CLIENT_KEY = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
CLIENT_SECRET = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
MB = 1024 * 1024


def fallar(msg):
    print(f"::error::{msg}")
    sys.exit(1)


def mascara(valor):
    if valor and os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{valor}")


# ---------- tokens cifrados ----------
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


def guardar_tokens(t: dict):
    datos = {k: t[k] for k in ("access_token", "refresh_token", "open_id", "scope") if k in t}
    datos["guardado"] = int(time.time())
    TOKEN_FILE.write_bytes(_gpg(["--symmetric", "--cipher-algo", "AES256", "-o", "-"],
                                json.dumps(datos).encode()))


def leer_tokens() -> dict:
    if not TOKEN_FILE.exists():
        fallar("Todavía no hay autorización de TikTok: corre el workflow con accion=autorizar.")
    t = json.loads(_gpg(["-d"], TOKEN_FILE.read_bytes()))
    mascara(t.get("access_token"))
    mascara(t.get("refresh_token"))
    return t


def pedir_token(campos: dict) -> dict:
    r = requests.post(f"{API}/oauth/token/", timeout=60,
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      data={"client_key": CLIENT_KEY, "client_secret": CLIENT_SECRET, **campos})
    t = r.json() if r.content else {}
    if r.status_code != 200 or "access_token" not in t:
        fallar(f"TikTok rechazó el token ({r.status_code}): {t.get('error')} – {t.get('error_description')}")
    mascara(t["access_token"])
    mascara(t.get("refresh_token"))
    return t


def autorizar(codigo: str):
    mascara(codigo)
    t = pedir_token({"code": codigo, "grant_type": "authorization_code", "redirect_uri": REDIRECT_URI})
    guardar_tokens(t)
    print(f"Autorización guardada. Permisos: {t.get('scope')}. "
          f"El acceso se renueva solo; la autorización dura ~{int(t.get('refresh_expires_in', 0)) // 86400} días.")


def renovar() -> dict:
    viejo = leer_tokens()
    t = pedir_token({"grant_type": "refresh_token", "refresh_token": viejo["refresh_token"]})
    t.setdefault("open_id", viejo.get("open_id"))
    guardar_tokens(t)
    return t


# ---------- publicación ----------
def api(token, ruta, cuerpo):
    r = requests.post(f"{API}{ruta}", json=cuerpo, timeout=60,
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"})
    d = r.json() if r.content else {}
    err = d.get("error", {})
    if r.status_code != 200 or err.get("code") not in (None, "ok"):
        fallar(f"{ruta} → {r.status_code} {err.get('code')}: {err.get('message')} (log_id {err.get('log_id')})")
    return d.get("data", {})


def texto_publicacion(guion: dict) -> str:
    notas = [e["pantalla"] for e in guion.get("escenas", []) if "pantalla" in e]
    lineas = [f"Pulso Financiero | {guion.get('fecha_escrita', '')}", "",
              f"Las {len(notas)} noticias económicas del Perú de hoy:"]
    lineas += [f"▸ {n['titulo']} ({n['fuente']})" for n in notas]
    lineas += ["", "Todas las noticias: tinyurl.com/pulsofinanciero",
               "Información referencial, no es asesoría financiera. Resumen y voz generados con IA.",
               "", "#PulsoFinanciero #Perú #Economía #Finanzas #Noticias"]
    texto = "\n".join(lineas)
    return texto if len(texto) <= 2000 else texto[:1990] + "…"


def subir(upload_url, video: Path, tamano, trozo, total):
    with video.open("rb") as f:
        for i in range(total):
            ini = i * trozo
            fin = tamano - 1 if i == total - 1 else ini + trozo - 1
            f.seek(ini)
            datos = f.read(fin - ini + 1)
            r = requests.put(upload_url, data=datos, timeout=600, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(datos)),
                "Content-Range": f"bytes {ini}-{fin}/{tamano}"})
            if r.status_code not in (200, 201, 206):
                fallar(f"Subida del trozo {i + 1}/{total} falló: {r.status_code} {r.text[:200]}")
            print(f"  trozo {i + 1}/{total} subido")


def publicar(video: Path, guion_path: Path, modo: str):
    if modo not in ("borrador", "directo"):
        fallar(f"Modo desconocido: {modo}")
    t = renovar()
    token = t["access_token"]
    tamano = video.stat().st_size
    if tamano <= 64 * MB:
        trozo, total = tamano, 1
    else:
        trozo = 10 * MB
        total = tamano // trozo
    fuente = {"source": "FILE_UPLOAD", "video_size": tamano, "chunk_size": trozo, "total_chunk_count": total}

    if modo == "directo":
        info = api(token, "/post/publish/creator_info/query/", {})
        opciones = info.get("privacy_level_options", [])
        print(f"Cuenta: {info.get('creator_nickname')} · privacidad permitida: {opciones}")
        # Pública si se puede; si no, "solo yo" (lo único que acepta TikTok mientras la app no esté auditada)
        privacidad = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in opciones else "SELF_ONLY"
        guion = json.loads(guion_path.read_text())
        post = {"title": texto_publicacion(guion), "privacy_level": privacidad,
                "disable_comment": bool(info.get("comment_disabled")), "disable_duet": bool(info.get("duet_disabled")),
                "disable_stitch": bool(info.get("stitch_disabled")), "video_cover_timestamp_ms": 1500,
                "is_aigc": True}
        print(f"Publicando directo con privacidad {privacidad}")
        d = api(token, "/post/publish/video/init/", {"post_info": post, "source_info": fuente})
    else:
        print("Enviando como borrador a la bandeja de TikTok")
        d = api(token, "/post/publish/inbox/video/init/", {"source_info": fuente})

    publish_id = d["publish_id"]
    subir(d["upload_url"], video, tamano, trozo, total)

    for _ in range(18):  # ~3 minutos; TikTok no garantiza un tiempo de procesamiento
        time.sleep(10)
        s = api(token, "/post/publish/status/fetch/", {"publish_id": publish_id})
        estado = s.get("status")
        print(f"  estado: {estado}")
        if estado == "PUBLISH_COMPLETE":
            print("✓ Publicado en TikTok.")
            return
        if estado == "SEND_TO_USER_INBOX":
            print("✓ Enviado a tu bandeja de TikTok: abre la notificación en la app para publicarlo.")
            return
        if estado == "FAILED":
            fallar(f"TikTok no pudo procesar el video: {s.get('fail_reason')}")
    print(f"::warning::El video se subió completo y TikTok lo sigue procesando (publish_id {publish_id}). "
          "Puede tardar desde minutos hasta horas; revisa tu bandeja de TikTok más tarde.")


if __name__ == "__main__":
    if not CLIENT_KEY or not CLIENT_SECRET:
        fallar("Faltan los secretos TIKTOK_CLIENT_KEY y/o TIKTOK_CLIENT_SECRET.")
    if len(sys.argv) >= 3 and sys.argv[1] == "autorizar":
        autorizar(sys.argv[2].strip())
    elif len(sys.argv) >= 5 and sys.argv[1] == "publicar":
        publicar(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    else:
        print(__doc__)
        sys.exit(2)
