# SaveBot: descarga TikTok, Instagram, Facebook y YouTube

Web con un bot tipo chat: pegas el link, te muestra el video y lo descargas:
- **MP4** en la mejor calidad disponible (TikTok sin marca de agua).
- **MP3** a 320 kbps.
- Con links de **YouTube** aparece una **barra de velocidad** (0.5x a 2x): el MP3 y el MP4 se descargan ya a esa velocidad, sin alterar el tono de la voz.

## Cómo usarlo en Windows
1. Instala **Python** (https://www.python.org/downloads/) y marca "Add Python to PATH".
2. Doble clic en **INICIAR.bat**. La primera vez instala ffmpeg, Deno (necesario para YouTube), Flask y yt-dlp.
   Si instaló ffmpeg o Deno, **cierra la ventana y vuelve a abrir INICIAR.bat** para que Windows los reconozca.
3. Se abre http://localhost:5000. Pega el link y listo.

Desde el móvil (misma Wi‑Fi): abre `http://IP-DE-TU-PC:5000`.

## Si algo deja de funcionar
Las plataformas cambian a menudo. Vuelve a abrir INICIAR.bat (actualiza yt-dlp solo) o ejecuta `python -m pip install -U "yt-dlp[default]"`.

## Contenido privado o que pide login
Exporta tus cookies con la extensión "Get cookies.txt LOCALLY" estando logueado, guárdalas como `cookies.txt` junto a `server.py` y reinicia.

## Publicarlo en internet
Funciona en cualquier hosting con Python, ffmpeg y Deno (Render, Railway, un VPS). Comando de inicio: `python server.py` (usa la variable `PORT`). Ojo: YouTube suele bloquear las IPs de servidores en la nube, así que YouTube va mejor ejecutándolo en tu PC.

Úsalo solo con contenido tuyo o con permiso del autor.
