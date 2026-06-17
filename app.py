"""
Dictado por voz local con atajo global.
- Ctrl + H  -> empieza a grabar
- Ctrl + H  -> corta, transcribe con la GPU y pega el texto donde este el cursor
- Ctrl + Alt + Q -> cierra la app

Transcripcion 100% local con faster-whisper sobre la GPU (RTX 3060).
"""
import os
import sys
import time
import queue
import threading

# --- 1) Decirle a Windows donde estan los DLLs de CUDA (cuBLAS, cuDNN, etc.) ---
# faster-whisper es C++ por dentro y busca estos DLLs en el PATH, no basta add_dll_directory.
nvidia_root = os.path.join(sys.prefix, "Lib", "site-packages", "nvidia")
for sub in ("cuda_runtime", "cublas", "cudnn", "cuda_nvrtc"):
    dll_dir = os.path.join(nvidia_root, sub, "bin")
    if os.path.isdir(dll_dir):
        os.add_dll_directory(dll_dir)
        os.environ["PATH"] = dll_dir + os.pathsep + os.environ["PATH"]

import numpy as np
import sounddevice as sd
import keyboard
import pyperclip
import tkinter as tk
import pystray
from PIL import Image, ImageDraw
from faster_whisper import WhisperModel

# --- Configuracion ---
SAMPLE_RATE = 16000      # Whisper trabaja a 16kHz
MODELO = "medium"        # cabe comodo en los 6GB de la 3060
IDIOMA = "es"

# --- Estado compartido ---
class Estado:
    def __init__(self):
        self.grabando = False
        self.frames = []
        self.stream = None
        self.modelo = None
        self.icono = None         # icono en la bandeja del sistema
        self.ui = queue.Queue()   # mensajes hacia el aviso flotante

estado = Estado()


# --- 2) El aviso flotante (overlay propio, siempre encima) ---
class Aviso:
    def __init__(self, root):
        self.root = root
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)        # sin barra de titulo ni bordes
        self.win.attributes("-topmost", True)  # siempre encima de todo
        self.win.attributes("-alpha", 0.92)
        self.label = tk.Label(
            self.win, text="", font=("Segoe UI", 13, "bold"),
            fg="white", padx=20, pady=10
        )
        self.label.pack()
        self.win.withdraw()

    def mostrar(self, texto, color):
        self.label.config(text=texto, bg=color)
        self.win.configure(bg=color)
        self.win.deiconify()
        self.win.update()  # render completo ANTES de medir, si no el tamano sale mal
        w = self.win.winfo_width()
        h = self.win.winfo_height()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        # esquina inferior derecha, sin salirse de la pantalla
        x = max(0, sw - w - 30)
        y = max(0, sh - h - 80)
        self.win.geometry(f"+{x}+{y}")
        self.win.lift()
        self.win.attributes("-topmost", True)

    def ocultar(self):
        self.win.withdraw()


# --- 3) Grabacion de audio ---
def _audio_callback(indata, frames, tiempo, status):
    if estado.grabando:
        estado.frames.append(indata.copy())


def empezar_a_grabar():
    estado.frames = []
    estado.grabando = True
    estado.stream = sd.InputStream(
        samplerate=SAMPLE_RATE, channels=1, dtype="float32",
        callback=_audio_callback
    )
    estado.stream.start()
    estado.ui.put(("mostrar", ("🎙️  Grabando...", "#c0392b")))


def cortar_y_transcribir():
    estado.grabando = False
    if estado.stream is not None:
        estado.stream.stop()
        estado.stream.close()
        estado.stream = None
    estado.ui.put(("mostrar", ("⏳  Transcribiendo...", "#d35400")))
    # la transcripcion bloquea (usa la GPU), va en su propio hilo
    threading.Thread(target=_worker_transcribir, daemon=True).start()


def _worker_transcribir():
    if not estado.frames:
        estado.ui.put(("ocultar", None))
        return
    audio = np.concatenate(estado.frames, axis=0).flatten()
    # vad_filter descarta los tramos sin voz -> evita las alucinaciones tipo
    # "Gracias por ver el video" que Whisper inventa con el silencio.
    segmentos, _info = estado.modelo.transcribe(
        audio,
        language=IDIOMA,
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=500),
        condition_on_previous_text=False,
    )
    texto = "".join(seg.text for seg in segmentos).strip()

    if texto:
        _pegar(texto)
        estado.ui.put(("mostrar", ("✅  Listo", "#27ae60")))
    else:
        estado.ui.put(("mostrar", ("🤔  No se escucho nada", "#7f8c8d")))

    time.sleep(1.3)
    estado.ui.put(("ocultar", None))


# --- 4) Pegar el texto donde este el cursor ---
def _pegar(texto):
    # Guardamos lo que el usuario tenia en el portapapeles para devolverselo despues.
    try:
        previo = pyperclip.paste()
    except Exception:
        previo = ""
    pyperclip.copy(texto)
    time.sleep(0.05)
    keyboard.send("ctrl+v")
    time.sleep(0.3)
    try:
        pyperclip.copy(previo)
    except Exception:
        pass


# --- 5) El atajo Ctrl+H (toggle) ---
def alternar():
    if not estado.grabando:
        empezar_a_grabar()
    else:
        cortar_y_transcribir()


def salir():
    estado.ui.put(("salir", None))


# --- 6) Loop que revisa la cola y actualiza el aviso (corre en el hilo de tkinter) ---
def revisar_cola(root, aviso):
    try:
        while True:
            cmd, dato = estado.ui.get_nowait()
            if cmd == "mostrar":
                texto, color = dato
                aviso.mostrar(texto, color)
            elif cmd == "ocultar":
                aviso.ocultar()
            elif cmd == "salir":
                if estado.icono is not None:
                    estado.icono.stop()
                root.quit()
                return
    except queue.Empty:
        pass
    root.after(80, lambda: revisar_cola(root, aviso))


# --- 7) Icono en la bandeja del sistema (junto al reloj) ---
def _crear_imagen_icono():
    # Dibujamos un microfono simple con los colores de la firma (cyan sobre azul marino).
    img = Image.new("RGBA", (64, 64), (43, 49, 63, 255))   # #2B313F
    d = ImageDraw.Draw(img)
    cyan = (89, 185, 199, 255)                              # #59B9C7
    d.rounded_rectangle([26, 12, 38, 36], radius=6, fill=cyan)   # cuerpo del micro
    d.arc([21, 24, 43, 46], start=0, end=180, fill=cyan, width=3)  # soporte
    d.line([32, 46, 32, 52], fill=cyan, width=3)                 # pie
    d.line([25, 52, 39, 52], fill=cyan, width=3)                 # base
    return img


def _iniciar_tray():
    def _on_salir(icon, item):
        estado.ui.put(("salir", None))

    menu = pystray.Menu(
        pystray.MenuItem("Dictado por voz — activo", None, enabled=False),
        pystray.MenuItem("Atajo: Ctrl + Alt + H", None, enabled=False),
        pystray.MenuItem("Salir", _on_salir),
    )
    estado.icono = pystray.Icon(
        "dictado", _crear_imagen_icono(), "Dictado por voz (Ctrl+Alt+H)", menu
    )
    estado.icono.run()


def main():
    print("Cargando modelo en la GPU (unos segundos)...")
    estado.modelo = WhisperModel(MODELO, device="cuda", compute_type="float16")
    print("Modelo listo.")

    root = tk.Tk()
    root.withdraw()  # no queremos la ventana raiz, solo el aviso flotante
    aviso = Aviso(root)

    keyboard.add_hotkey("ctrl+alt+h", alternar)
    keyboard.add_hotkey("ctrl+alt+q", salir)

    # icono en la bandeja, en su propio hilo
    threading.Thread(target=_iniciar_tray, daemon=True).start()

    print("=" * 50)
    print("  DICTADO ACTIVO")
    print("  Ctrl + Alt + H  -> grabar / cortar y pegar")
    print("  Ctrl + Alt + Q  -> salir")
    print("=" * 50)

    root.after(80, lambda: revisar_cola(root, aviso))
    root.mainloop()
    print("Cerrando dictado. Chao!")


if __name__ == "__main__":
    # Como corremos sin consola (pythonw), guardamos cualquier crash en un archivo
    # para poder leerlo despues.
    try:
        main()
    except Exception:
        import traceback
        ruta_log = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "error_log.txt"
        )
        with open(ruta_log, "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        raise
