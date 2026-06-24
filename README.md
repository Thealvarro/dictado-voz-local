# 🎙️ Dictado por Voz Local

Habla y se convierte en texto **donde tengas el cursor**, en cualquier programa de tu PC. Aprietas un atajo de teclado, hablas, lo sueltas y el texto aparece escrito solo. Funciona en Word, navegadores, chats, editores de código, donde sea.

Lo mejor: **es 100% local y privado**. Tu voz nunca sale de tu computador, no se manda a ningún servidor en la nube. No necesita internet (salvo la primera vez, para descargar el modelo) y no tiene costo por uso.

---

## ✨ ¿Qué hace?

- **Atajo global `F8`**: lo aprietas en cualquier parte y empieza a escuchar.
- Lo aprietas de nuevo: corta, transcribe y **pega el texto donde esté tu cursor**.
- Vive discreto en la **bandeja del sistema** (al lado del reloj), con su icono de micrófono.
- Transcribe en **español** (y otros idiomas) con muy buena precisión, incluyendo acentos y puntuación.
- Funciona con cualquier variante del español (chileno, mexicano, etc.) sin cambiar la configuración de tu PC — algo que el dictado nativo de Windows **no** hace.

---

## 🧠 ¿Cómo funciona por dentro?

Usa [**faster-whisper**](https://github.com/SYSTRAN/faster-whisper), una versión optimizada del modelo **Whisper** de OpenAI. La app **detecta sola** tu hardware: si tienes una **GPU NVIDIA**, la usa para transcribir casi en tiempo real; si no, corre en la **CPU** (más lento, pero funciona en cualquier PC). Todo el procesamiento ocurre en tu máquina.

---

## 🖥️ Requisitos

| Requisito | Detalle |
|-----------|---------|
| **Sistema operativo** | Windows 10 u 11 |
| **Tarjeta gráfica** | **Opcional.** Una GPU **NVIDIA** con CUDA 12 (recomendado **4 GB de VRAM o más**, probado en **RTX 3060 de 6 GB**) acelera mucho. **Sin GPU NVIDIA igual funciona**, corriendo en CPU. |
| **Python** | 3.10 o superior (probado en 3.12) |
| **Espacio en disco** | ~1.5 GB en CPU (solo el modelo) · ~3 GB con GPU (modelo + librerías CUDA) |

> **¿No tienes GPU NVIDIA?** No hay que tocar nada: la app lo detecta sola y corre en CPU. Mira la sección [Sin GPU](#-sin-gpu-nvidia).

---

## 🚀 Instalación

**1. Clona el repositorio**
```bash
git clone https://github.com/Thealvarro/dictado-voz-local.git
cd dictado-voz-local
```

**2. Crea el entorno virtual**
```bash
python -m venv venv
```

**3. Instala las dependencias**
```bash
venv\Scripts\python.exe -m pip install -r requirements.txt
```
Esto deja la app lista para correr en **CPU**, en cualquier PC. Si tienes **GPU NVIDIA** y quieres acelerar, instala además las librerías CUDA:
```bash
venv\Scripts\python.exe -m pip install -r requirements-gpu.txt
```
(La app detecta sola si la GPU está disponible; sin esos paquetes simplemente usa la CPU.)

**4. Lánzalo**

Doble clic en `iniciar.bat`, o desde la terminal:
```bash
venv\Scripts\python.exe app.py
```

> ⏳ **La primera vez** descarga el modelo de Whisper (~1.5 GB). Es solo una vez; después queda guardado y arranca al tiro.

---

## 🎧 Cómo se usa

1. Lanza la app y espera a que aparezca el **icono de micrófono** en la bandeja del sistema.
2. Pon el cursor donde quieras escribir (Word, navegador, chat, lo que sea).
3. Aprieta **`F8`** → aparece el cartel **🎙️ Grabando...** → habla.
4. Aprieta **`F8`** de nuevo → transcribe y **pega el texto solo**.
5. Para cerrar: clic derecho en el icono de la bandeja → **Salir** (o `Ctrl + Alt + Q`).

---

## 🪄 Extra: arranque automático con Windows

Si quieres que arranque solo al prender el PC, crea un acceso directo a este comando y ponlo en la carpeta de inicio de Windows (`Win + R` → escribe `shell:startup` → Enter):

```
ruta\al\venv\Scripts\pythonw.exe  ruta\al\app.py
```

(`pythonw.exe` lo arranca **sin ventana de consola**, directo a la bandeja.)

---

## ⚙️ Configuración

Puedes ajustar estas variables al inicio de `app.py`:

| Variable | Qué hace | Valores |
|----------|----------|---------|
| `GPU_MODELO` | Modelo de Whisper cuando hay GPU NVIDIA | `tiny`, `base`, `small`, `medium`, `large-v3` (más grande = más preciso pero más lento y más VRAM). Por defecto `medium`. |
| `CPU_MODELO` | Modelo cuando corre en CPU | Por defecto `small` (buen equilibrio velocidad/calidad). Baja a `base` si tu PC es modesto. |
| `IDIOMA` | Idioma de transcripción | `"es"`, `"en"`, etc. |

La app elige sola entre GPU y CPU según tu hardware; no tienes que tocar nada para eso.

---

## 💻 Sin GPU NVIDIA

**No hay que hacer nada especial.** La app detecta sola si hay una GPU NVIDIA disponible:

- **Hay GPU NVIDIA** → usa la GPU (`medium` + `float16`), transcripción casi en tiempo real.
- **No hay** (PC sin gráfica dedicada, o con GPU AMD/Intel) → cae automáticamente a **CPU** (`small` + `int8`).

En CPU funciona en cualquier PC, solo que más lento (unos segundos por frase según el equipo). Para instalar en un PC sin NVIDIA basta el `requirements.txt` base — no necesitas `requirements-gpu.txt`.

> **Ojo:** `faster-whisper` solo acelera con GPUs **NVIDIA** (CUDA). Las gráficas **AMD o Intel no sirven** para esto; en esas máquinas se usa la CPU igual que si no hubiera GPU.

---

## 🛠️ Solución de problemas

- **Error `cublas64_12.dll is not found or cannot be loaded`**: tienes GPU NVIDIA pero faltan las librerías CUDA. Instálalas con `pip install -r requirements-gpu.txt`. El código ya las agrega al PATH automáticamente desde el venv. (Si no quieres usar la GPU, ignóralo: la app cae sola a CPU.)
- **Whisper inventa frases como "Gracias por ver el video" con el silencio**: es una alucinación conocida del modelo; ya está mitigada con el filtro de voz (`vad_filter=True`).
- **La app no arranca y no ves el error**: corre `iniciar.bat` (muestra la consola) o revisa el archivo `error_log.txt`.
- **Se cierra sola de vez en cuando**: algunos crashes nativos de CUDA (*access violation*) no se pueden atrapar desde Python. Para eso está el **vigilante** (`vigilante.py`): lanza la app y, si se cae sola, la **vuelve a levantar al tiro**. Solo distingue un cierre a propósito (Ctrl+Alt+Q) de un crash mediante un marcador en disco, así que un crash nunca lo confunde. Lánzalo con `pythonw.exe vigilante.py` en vez de `app.py` directo.

---

## 👨‍💻 Autor

Desarrollado por **[SICS](https://alvarocofre.dev)** — Álvaro Cofré.

Si te sirvió, dale una ⭐ al repo y compártelo.

## 📄 Licencia

MIT — úsalo, modifícalo y compártelo libremente.
