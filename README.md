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

Usa [**faster-whisper**](https://github.com/SYSTRAN/faster-whisper), una versión optimizada del modelo **Whisper** de OpenAI, corriendo sobre tu **tarjeta gráfica (GPU)** para transcribir casi en tiempo real. Todo el procesamiento ocurre en tu máquina.

---

## 🖥️ Requisitos

| Requisito | Detalle |
|-----------|---------|
| **Sistema operativo** | Windows 10 u 11 |
| **Tarjeta gráfica** | GPU **NVIDIA** con soporte CUDA 12 (recomendado **4 GB de VRAM o más**). Probado en una **RTX 3060 de 6 GB**. |
| **Python** | 3.10 o superior (probado en 3.12) |
| **Espacio en disco** | ~3 GB (librerías CUDA + modelo de Whisper) |

> **¿No tienes GPU NVIDIA?** El proyecto igual puede correr en CPU (más lento). Mira la sección [Sin GPU](#-sin-gpu-nvidia).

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
| `MODELO` | Tamaño del modelo Whisper | `tiny`, `base`, `small`, `medium`, `large-v3` (más grande = más preciso pero más lento y más VRAM) |
| `IDIOMA` | Idioma de transcripción | `"es"`, `"en"`, etc. |

---

## 💻 Sin GPU NVIDIA

En `app.py`, busca la línea donde se carga el modelo y cámbiala a CPU:

```python
estado.modelo = WhisperModel(MODELO, device="cpu", compute_type="int8")
```

Funciona, pero la transcripción será bastante más lenta. Para CPU se recomienda usar un modelo más chico (`small` o `base`).

---

## 🛠️ Solución de problemas

- **Error `cublas64_12.dll is not found or cannot be loaded`**: faltan las librerías CUDA o no están en el PATH. El código ya las agrega automáticamente desde el venv; asegúrate de haber instalado el `requirements.txt` completo.
- **Whisper inventa frases como "Gracias por ver el video" con el silencio**: es una alucinación conocida del modelo; ya está mitigada con el filtro de voz (`vad_filter=True`).
- **La app no arranca y no ves el error**: corre `iniciar.bat` (muestra la consola) o revisa el archivo `error_log.txt`.
- **Se cierra sola de vez en cuando**: algunos crashes nativos de CUDA (*access violation*) no se pueden atrapar desde Python. Para eso está el **vigilante** (`vigilante.py`): lanza la app y, si se cae sola, la **vuelve a levantar al tiro**. Solo distingue un cierre a propósito (Ctrl+Alt+Q) de un crash mediante un marcador en disco, así que un crash nunca lo confunde. Lánzalo con `pythonw.exe vigilante.py` en vez de `app.py` directo.

---

## 👨‍💻 Autor

Desarrollado por **[SICS](https://alvarocofre.dev)** — Álvaro Cofré.

Si te sirvió, dale una ⭐ al repo y compártelo.

## 📄 Licencia

MIT — úsalo, modifícalo y compártelo libremente.
