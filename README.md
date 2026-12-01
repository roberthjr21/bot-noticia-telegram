# 🗞 NewsBot — tu bot de noticias en Telegram

Bot personalizable para recibir en Telegram noticias recientes sobre tecnología, programación, IA, videojuegos (incluidos PlayStation y GTA), Ingeniería de Sistemas, Colombia y Barranquilla. El menú también ofrece ciberseguridad, mundo, ciencia y economía.

Funciona con Python, SQLite y fuentes RSS públicas. Lee la Alcaldía de Barranquilla, PlayStation Latinoamérica, Xataka, BBC Mundo y búsquedas de Google News en español. **Para recibir noticias en Telegram, el equipo que ejecuta el servicio debe estar encendido y conectado a internet.**

## ✨ Funciones

- Resumen automático de **hasta 5 noticias nuevas al día** (por defecto, a las **08:00, hora Colombia**).
- `/noticias` para solicitar noticias al instante.
- Botones para activar/desactivar temas e indicar la hora del envío.
- `/categoria videojuegos` para consultar noticias de una sola categoría.
- `/hora 07:30` para elegir cualquier hora en formato de 24 horas.
- `/pausar` y `/reanudar` para suspender o reactivar las entregas.
- SQLite conserva usuarios, horarios, temas y enlaces ya enviados entre reinicios.
- Agrupa coberturas de un mismo hecho y consulta el historial del chat antes de enviar otra edición. Si detecta un cambio de fecha, cupos, versión o estado, lo indica como **Actualización**.
- **🎧 Escuchar este resumen** lee la edición que tienes abierta, aunque después hayas recibido otra.
- Funcionamiento mediante *long polling*: no necesitas abrir puertos, comprar un dominio ni configurar webhook.
- Compatible con **Windows 11** y **Linux**.

## 1. Crea el bot desde Telegram

1. Abre Telegram y entra en **[@BotFather](https://t.me/BotFather)** (cuenta oficial, con verificación).
2. Envía `/newbot`.
3. Define el nombre que quieras, por ejemplo `NewsBot Robert`.
4. Define un usuario único que termine en `bot`, por ejemplo `mi_noticiero_personal_bot` si está disponible.
5. BotFather te entregará un **token privado**. No lo envíes por chats, no lo publiques y no lo subas a GitHub.
6. Busca tu bot por su usuario y pulsa **Iniciar** (`/start`) una vez que el programa esté ejecutándose.

> Importante: el código no puede crear automáticamente tu bot en la cuenta de BotFather. Ese paso debe realizarlo el propietario de la cuenta en Telegram.

## 2A. Instalar en Windows 11

Necesitas **Python 3.11 o superior** instalado y disponible en el equipo.

1. Extrae el ZIP.
2. Dentro de la carpeta, haz doble clic en `scripts\instalar_windows.bat`.
3. Se creará el archivo `.env` en la carpeta principal del proyecto.
4. Ábrelo con Bloc de notas, reemplaza `PON_AQUI_TU_TOKEN` por tu token real de BotFather y guarda.
5. Haz doble clic en `scripts\iniciar_windows.bat` para arrancar el bot.
6. Abre Telegram, busca tu bot y escribe `/start`.

No es necesario cambiar la política de ejecución de PowerShell porque los `.bat` ejecutan el `python.exe` directamente, sin `Activate.ps1` ni `npm.ps1`.

### Instalar manualmente desde PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
.\.venv\Scripts\python.exe main.py
```

Si `.env` ya existe, omite el comando de copia para conservar tu token.

## 2B. Instalar en Linux (Fedora, Ubuntu, Debian y otros)

Instala Python 3.11+, `python3-pip` y el soporte `venv` de tu distribución. Desde la carpeta extraída:

```bash
bash scripts/instalar_linux.sh
nano .env  # pega tu TELEGRAM_BOT_TOKEN
bash scripts/iniciar_linux.sh
```

O manualmente:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
nano .env
.venv/bin/python main.py
```

**Para que lleguen las noticias diariamente, deja el equipo encendido, con internet, y el proceso `main.py` ejecutándose.** Si el computador está apagado a la hora programada, el bot no enviará en ese momento ni recuperará automáticamente todos los resúmenes perdidos. Si más adelante quieres que funcione 24/7, podrás desplegarlo en un servidor que permita procesos persistentes.

## 3. Variables de configuración

Edita el archivo `.env` (NO `.env.example`):

```dotenv
TELEGRAM_BOT_TOKEN=PON_AQUI_TU_TOKEN
BOT_TZ=America/Bogota
BOT_DAILY_TIME=08:00
ALLOWED_USER_IDS=
DATA_DIR=data
```

| Variable | Significado |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Token privado creado por BotFather, obligatorio. |
| `BOT_TZ` | Zona horaria, por defecto `America/Bogota`. |
| `BOT_DAILY_TIME` | Hora inicial para suscriptores nuevos, por defecto `08:00`. |
| `ALLOWED_USER_IDS` | Opcional: IDs numéricos separados por comas. Si está vacío, cualquier persona puede usarlo en chats privados. |
| `DATA_DIR` | Carpeta para guardar SQLite, por defecto `data`. |

**Para uso personal:** inicia el bot, envía `/miid` y copia el número que te devuelve. Ponlo en `ALLOWED_USER_IDS=123456789` y reinicia el bot. Así nadie más puede suscribirse. Si varias personas usan el bot, pueden indicarse distintos IDs separados por comas.

## 4. Comandos de Telegram

| Comando | Acción |
|---|---|
| `/start` | Registro e interfaz principal. |
| `/noticias` o `/ahora` | Mostrar hasta 5 noticias recientes según tus temas. |
| `/categoria ia` | Mostrar noticias de IA. También admite `programacion`, `tecnologia`, `videojuegos`, `ciberseguridad`, `colombia`, `barranquilla`, `sistemas`, `mundo`, `ciencia` y `economia`. |
| `/escuchar` | Oír el último resumen. Como respuesta a un resumen anterior, reproduce esa edición. |
| `/temas` | Elegir categorías mediante botones. |
| `/hora 08:00` | Establecer hora diaria. |
| `/hora` | Mostrar botones con horarios sugeridos. |
| `/estado` | Ver preferencias y estado de la suscripción. |
| `/pausar` | Dejar de recibir noticias automáticas. |
| `/reanudar` | Reactivar noticias automáticas. |
| `/fuentes` | Conocer el origen de las noticias. |
| `/miid` | Obtener tu ID de Telegram. |
| `/ayuda` | Ver lista de comandos. |

El bot selecciona hasta cinco noticias publicadas en las últimas 72 horas. Tiene en cuenta la fecha, el medio, la variedad y las oportunidades locales de estudio. Una sola noticia relevante puede formar toda la edición. Si se agotan las novedades de tus temas, el resumen puede mostrar actualidad general de Colombia o del mundo. Las consultas con `/categoria` se limitan al tema elegido.

## 🔊 Escuchar noticias en Telegram

- Pulsa **🎧 Escuchar este resumen** para oír todos sus titulares, fragmentos y explicaciones en el orden del mensaje. `/escuchar` reproduce el más reciente o aquel al que respondas. En el primer uso, si todavía no hay resumen, prepara uno.
- Envía `/voz` para activar o desactivar el audio **automático** junto al resumen diario. Se guarda en SQLite, incluso tras reiniciar el bot.
- También puedes usar los botones **🎧 Escuchar noticias** y **🔊 Activar / desactivar voz**.
- Los modos rápido, normal y detallado controlan el audio automático. El botón de cada edición y `/escuchar` leen toda esa edición con la voz y la velocidad que elegiste.
- Por defecto utiliza la voz colombiana `es-CO-SalomeNeural`. Para cambiarla a una voz masculina, añade `TTS_VOICE=es-CO-GonzaloNeural` a tu archivo privado `.env`.
- La síntesis se realiza en línea con **edge-tts** (servicio de voz de Microsoft), por lo que el texto narrado se envía a ese servicio y requiere internet. No necesita clave de API.
- Con `ffmpeg` instalado se envían notas de voz OGG/Opus; sin `ffmpeg`, el bot envía un audio MP3 reproducible en Telegram.
- Si falla la voz, las noticias siguen llegando en texto. La función de voz está desactivada por defecto.

**Actualizar en Fedora Linux:**

```bash
cd ~/Documentos/bot-noticias/bot-noticia-telegram
git pull --ff-only origin main
.venv/bin/python -m pip install -r requirements.txt
sudo dnf install -y ffmpeg-free  # Opcional: nota de voz OGG/Opus; MP3 funciona sin ffmpeg
bash scripts/iniciar_linux.sh
```

Si ya tienes un servicio systemd configurado, reinícialo en lugar de iniciar una segunda copia:

```bash
systemctl --user restart bot-noticias.service
```

## 5. Subir el código a tu repositorio GitHub

Repositorio destino: [roberthjr21/bot-noticia-telegram](https://github.com/roberthjr21/bot-noticia-telegram)

Puedes subir los archivos que están **dentro** de la carpeta `bot-noticia-telegram` al repositorio usando la interfaz de GitHub (`Add file` → `Upload files`) o Git:

```bash
git clone https://github.com/roberthjr21/bot-noticia-telegram.git
# Copia el contenido del proyecto descargado al directorio clonado.
cd bot-noticia-telegram
git add .
git commit -m "Crear bot personalizado de noticias para Telegram"
git push origin main
```

**No subas `.env`, la base de datos `data/` ni tu token.** `.gitignore` ya está configurado. GitHub almacena el código, pero por sí solo **no ejecuta** el bot 24/7.

## 6. Pruebas locales

Desde la carpeta del proyecto:

```bash
python -m unittest discover -s tests -v
python -m compileall -q bot_noticias main.py
```

Puedes comprobar la conexión real enviando `/noticias` desde Telegram cuando `main.py` esté ejecutándose. Las pruebas unitarias no requieren internet ni token; los RSS reales y Telegram necesitan acceso a internet.

## 📁 Organización

```text
bot-noticia-telegram/
├── main.py                  # punto de entrada
├── bot_noticias/
│   ├── __init__.py
│   ├── bot.py                # botones, comandos, programación diaria
│   ├── config.py             # variables de entorno
│   ├── database.py           # SQLite
│   └── news.py               # consultas RSS y selección de noticias
├── scripts/
│   ├── instalar_windows.bat
│   ├── iniciar_windows.bat
│   ├── instalar_linux.sh
│   └── iniciar_linux.sh
├── tests/
│   ├── test_news.py
│   └── test_database.py
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## ⚠️ Límites conocidos

- Necesita una conexión a internet disponible, tanto para obtener noticias como para comunicarse con Telegram.
- Google News RSS puede fallar temporalmente, limitar consultas o proporcionar menos noticias de las esperadas.
- El bot distingue el fragmento publicado por el medio de la explicación de su interés. Algunos canales solo entregan un titular o varios titulares relacionados.
- La comparación usa enlaces, titulares relacionados y coincidencias de texto durante 45 días por chat. Dos artículos con redacciones muy distintas pueden aparecer por separado.
- No hay envío de mensajes si el equipo está apagado. Para producción 24/7, conviene usar un servidor o VPS.
- No ejecutar dos copias del mismo bot con el mismo token por *long polling*, porque pueden competir por las actualizaciones.

Licencia de ejemplo: MIT (ver `LICENSE`).


## 🎧 NewsBot v2 — etapa 2: modos de audio y voces

Esta actualización añade preferencias de narración **por chat**, sin perder la hora, los temas ni el estado de voz que ya estaban guardados en SQLite.

1. Envía `/audio` o pulsa **🎙 Audio y voces** en el menú principal.
2. Selecciona un modo: **⚡ Rápido** (hasta ~1 minuto; hasta 3 titulares), **🎙 Normal** (hasta ~3 minutos; hasta 5 titulares y fragmentos) o **📖 Detallado** (hasta ~5 minutos; incluye medio y fecha cuando están disponibles).
3. Selecciona la voz: **Predeterminada** (respeta `TTS_VOICE` del `.env`), **Salomé** (`es-CO-SalomeNeural`) o **Gonzalo** (`es-CO-GonzaloNeural`).
4. Selecciona velocidad **Lenta** (-15 %), **Normal** o **Rápida** (+15 %).
5. Pulsa **🎧 Escuchar el último resumen** o envía `/escuchar`.

La duración es un **máximo aproximado**, no una duración garantizada: el bot no inventa contenido ni rellena audios cuando el RSS tiene poca información. Los modos detallados tampoco leen el artículo completo. La narración usa el servicio en línea de Microsoft mediante `edge-tts`.

La preferencia `/voz` sigue controlando si el resumen diario incluye audio. El nuevo menú permite activar o desactivar el audio diario sin cambiar las demás opciones. Los datos se guardan en la tabla `audio_preferences`, creada automáticamente sin borrar los datos anteriores.

### Actualizar con `systemd` en Fedora (después de integrar la rama de desarrollo)

**No ejecutes una segunda instancia con `bash scripts/iniciar_linux.sh` si el servicio ya está activo.** Antes de actualizar, realiza una copia de seguridad de `data/news_bot.sqlite3` con el mecanismo de backup de SQLite. Luego:

```bash
cd ~/Documentos/bot-noticias/bot-noticia-telegram
git pull --ff-only origin main
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
systemctl --user restart bot-noticias.service
systemctl --user status bot-noticias.service
journalctl --user -u bot-noticias.service -n 30 --no-pager
```

**Estado:** las preferencias de audio avanzadas ya están integradas en `main`. Actualiza Fedora con respaldo y pruebas antes de reiniciar el servicio.


## NewsBot v2 — resúmenes, alertas, semanal y diagnóstico

> **Estado:** estas funciones están integradas en `main` y han pasado las pruebas automatizadas. Haz un respaldo de SQLite y verifica el funcionamiento en Fedora antes de activar alertas o envíos semanales.

### Resúmenes trazables

`/noticias` y el resumen diario muestran titular, medio, fecha, fragmento disponible y **Por qué importa**. Para una beca, por ejemplo, puede aparecer el plazo o la dedicación que publicó el organizador. Se prefiere el enlace al artículo original. Cuando el RSS solo ofrece una redirección, el botón lo identifica como **Abrir noticia vía Google News**.

### Alertas importantes

`/alertas`, `/alertas on` y `/alertas off` permiten activar y desactivar avisos. También hay botones en el menú. **Desactivadas por defecto**.

- El bot revisa RSS cada 30 minutos cuando hay suscriptores con alertas activas.
- Solo notifica novedades de hasta 4 horas, con palabras clave relevantes y fecha/medio identificados.
- Máximo **2 avisos diarios por chat**; silencio entre **22:00 y 06:59**, hora `BOT_TZ`.
- No repite noticias que ya fueron enviadas automáticamente.
- Son selecciones heurísticas, **no noticias de última hora verificadas de forma independiente**.

### Resumen semanal

`/semanal`, `/semanal on`, `/semanal off`, `/semanal ver` y `/semanal HH:MM`.

- **Desactivado por defecto**. Al activarlo, el envío se programa para los **domingos a las 18:00**, ajustable por chat.
- Utiliza el historial SQLite de noticias entregadas durante los últimos siete días; selecciona hasta siete artículos, procurando variedad de temas.
- Si hay menos de tres noticias guardadas, informa que el historial es insuficiente.
- Si la narración diaria está activada, el resumen semanal también puede incluir audio.
- El historial empieza a guardarse cuando esta versión se ejecute; no se reconstruye contenido pasado artificialmente.

### Diagnóstico

`/diagnostico` muestra programación de tareas, preferencias, número de noticias guardadas, última entrega y estado de la última consulta RSS. Respeta el control de acceso del bot; no expone tokens ni credenciales.

### Seguridad, persistencia y despliegue

Se crean tres tablas adicionales sin eliminar las anteriores: `subscriber_features`, `news_history` y `delivery_events`. Los nuevos envíos semanales y las alertas están desactivados por defecto. El historial y los eventos de entrega se depuran tras 45 días.

**Antes de desplegar**, haz un backup consistente de SQLite y confirma que no haya cambios locales pendientes:

```bash
cd ~/Documentos/bot-noticias/bot-noticia-telegram
git status --short
.venv/bin/python - <<'PY'
from bot_noticias.config import load_config
from sqlite3 import connect
from datetime import datetime
from pathlib import Path
src = load_config().database_path
dst = src.with_name(src.stem + "-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S") + src.suffix)
with connect(src) as original, connect(dst) as backup:
    original.backup(backup)
print("Backup SQLite:", dst)
PY
```

Después de confirmar que la versión de `main` pasó las pruebas automatizadas:

```bash
git switch main
git pull --ff-only origin main
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
systemctl --user restart bot-noticias.service
journalctl --user -u bot-noticias.service -n 50 --no-pager
```

**No ejecutes otra copia de `main.py` con el mismo token** mientras `bot-noticias.service` esté activo: Telegram provocará `Conflict`. El equipo debe permanecer encendido y conectado para realizar envíos.


### Corrección de las descripciones RSS

Google News RSS suele devolver en `<description>` una lista de titulares enlazados, no un resumen del artículo. El bot ahora distingue los **fragmentos genuinos** de los **titulares relacionados**. Si solo existe un titular, muestra su enlace sin repetir «El RSS no incluye más detalles». No genera hechos ni extrae artículos completos. Esta mejora se aplica a las noticias nuevas tras actualizar y reiniciar el servicio.
