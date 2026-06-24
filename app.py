"""
Dictado por voz local con atajo global.
- F8  -> empieza a grabar
- F8  -> corta, transcribe con la GPU y pega el texto donde este el cursor
- Ctrl + Alt + Q -> cierra la app

Transcripcion 100% local con faster-whisper sobre la GPU (RTX 3060).
"""
import os
import sys
import time
import queue
import ctypes
import threading
import datetime
import faulthandler

# --- Log de errores (compartido por todos los hilos) ---
# Como corremos con pythonw (sin consola), cualquier crash se va al vacio.
# Aqui dejamos rastro de TODO: excepciones de Python en cualquier hilo.
RUTA_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "error_log.txt")

# Marcador de "cierre intencional". Lo escribimos SOLO al salir a proposito
# (Ctrl+Alt+Q o menu de la bandeja). El vigilante lo lee para saber si debe
# revivir la app: si NO existe, fue un crash y la vuelve a levantar.
RUTA_MARCADOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cierre_limpio.flag")

# Candado de instancia unica para la app (la pieza que toca la GPU). Doble red
# por si alguna vez se lanza app.py dos veces: la segunda rebota sin tocar nada.
NOMBRE_MUTEX_APP = "DictadoVozLocal_App_SICS"


def _tomar_candado(nombre):
    """Mutex con nombre. Devuelve el handle si lo logra, o None si YA hay otra
    instancia. Mantener vivo el handle todo el proceso. Se lee el error con
    use_last_error/get_last_error (windll.GetLastError NO es fiable en ctypes)."""
    ERROR_ALREADY_EXISTS = 183
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    handle = k32.CreateMutexW(None, False, nombre)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return None
    return handle


def marcar_cierre_limpio(motivo="?"):
    """Deja en disco la senal de que el cierre fue intencional. Si la app
    crashea (access violation, etc.) este archivo NO se escribe, y por eso el
    vigilante sabe que debe relanzarla. Guardamos el MOTIVO (Ctrl+Alt+Q, menu,
    etc.) y la hora: asi, si despues vemos un 'cierre limpio' sospechoso, sabemos
    si fue de verdad intencional o un trigger raro."""
    ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(RUTA_MARCADOR, "w", encoding="utf-8") as f:
            f.write(f"{motivo} | {ahora}")
        log_nota(f"cierre intencional pedido (motivo={motivo})")
    except Exception as exc:
        log_error("marcar_cierre_limpio", exc)


def log_error(origen, exc=None):
    """Anexa un error al log con fecha/hora y de que hilo vino."""
    import traceback
    ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(RUTA_LOG, "a", encoding="utf-8") as f:
        f.write(f"\n===== {ahora} | {origen} =====\n")
        if exc is not None:
            f.write("".join(traceback.format_exception(exc)))
        else:
            f.write(traceback.format_exc())
        f.flush()


def log_nota(msg):
    """Anota una linea informativa (no es un error), para diagnostico."""
    ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(RUTA_LOG, "a", encoding="utf-8") as f:
        f.write(f"{ahora} | NOTA | {msg}\n")
        f.flush()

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
IDIOMA = "es"

# Backend segun el hardware (se elige solo en runtime, ver _elegir_backend):
# - Con GPU NVIDIA (CUDA): modelo grande y float16 -> rapido y alta calidad.
# - Sin GPU NVIDIA (cualquier PC/notebook): CPU con int8 y un modelo mas chico
#   para que sea usable. OJO: faster-whisper NO aprovecha GPUs AMD/Intel; en esas
#   maquinas tambien va por CPU.
GPU_MODELO, GPU_COMPUTE = "medium", "float16"
CPU_MODELO, CPU_COMPUTE = "small", "int8"

# --- Estado compartido ---
class Estado:
    def __init__(self):
        self.grabando = False
        self.frames = []
        self.stream = None
        self.sr_captura = SAMPLE_RATE  # tasa real a la que graba el micro (se ajusta al iniciar)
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
        # Medimos el tamano que PIDE el contenido (fiable aunque la ventana no se haya
        # dibujado todavia, a diferencia de winfo_width que puede devolver 0).
        self.win.update_idletasks()
        w = self.label.winfo_reqwidth()
        h = self.label.winfo_reqheight()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        # Centrado horizontal, y un poco mas abajo de la mitad de la pantalla.
        # POSICION_VERTICAL: 0.50 = mitad exacta, 0.60 = un poco mas abajo (ajustable).
        POSICION_VERTICAL = 0.60
        x = max(0, (sw - w) // 2)
        y = max(0, int(sh * POSICION_VERTICAL) - (h // 2))
        # Fijamos tamano Y posicion juntos, ANTES de mostrarla, para que no aparezca
        # primero en la esquina y despues salte.
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.deiconify()
        self.win.lift()
        self.win.attributes("-topmost", True)

    def ocultar(self):
        self.win.withdraw()


# --- 3) Grabacion de audio ---
def _tasa_nativa():
    """Frecuencia nativa del micro por defecto. Pedirle al micro su tasa real
    (ej. 44100) y NO 16000 directo: con MME en Windows, pedir una tasa distinta
    a la nativa entrega audio degradado y Whisper transcribe basura."""
    try:
        idx = sd.default.device[0]            # indice del dispositivo de entrada
        info = sd.query_devices(idx)
        return int(info["default_samplerate"])
    except Exception as exc:
        log_error("tasa_nativa", exc)
        return 44100


def _resample(audio, sr_in, sr_out):
    """Convierte la tasa de muestreo por interpolacion lineal. Whisper trabaja a
    16kHz, asi que llevamos lo grabado (tasa nativa) a 16kHz antes de transcribir."""
    if sr_in == sr_out or len(audio) == 0:
        return audio
    n_out = int(len(audio) * sr_out / sr_in)
    x_old = np.linspace(0.0, 1.0, len(audio), endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


def _audio_callback(indata, frames, tiempo, status):
    if status:
        # overflow/underrun del audio: lo dejamos anotado, puede ser pista del crash.
        log_error(f"audio_callback status: {status}")
    try:
        if estado.grabando:
            estado.frames.append(indata.copy())
    except Exception as exc:
        log_error("audio_callback", exc)


def empezar_a_grabar():
    estado.frames = []
    estado.grabando = True
    estado.sr_captura = _tasa_nativa()   # grabamos a la tasa real del micro
    estado.stream = sd.InputStream(
        samplerate=estado.sr_captura, channels=1, dtype="float32",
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
    try:
        if not estado.frames:
            estado.ui.put(("ocultar", None))
            return
        audio = np.concatenate(estado.frames, axis=0).flatten()
        # Lo grabado viene a la tasa nativa del micro -> lo llevamos a los 16kHz
        # que necesita Whisper.
        audio = _resample(audio, estado.sr_captura, SAMPLE_RATE)
        segundos = len(audio) / SAMPLE_RATE
        # vad_filter descarta los tramos sin voz -> evita las alucinaciones tipo
        # "Gracias por ver el video" que Whisper inventa con el silencio.
        segmentos, _info = estado.modelo.transcribe(
            audio,
            language=IDIOMA,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
            condition_on_previous_text=False,
        )
        # Iteramos a lista para poder medir cuanto cubrio el VAD vs el audio total.
        segs = list(segmentos)
        texto = "".join(s.text for s in segs).strip()
        fin_voz = segs[-1].end if segs else 0.0
        log_nota(
            f"audio={segundos:.1f}s | segmentos={len(segs)} | "
            f"ultima_voz_en={fin_voz:.1f}s | chars={len(texto)}"
        )

        if texto:
            _pegar(texto)
            estado.ui.put(("mostrar", ("✅  Listo", "#27ae60")))
        else:
            estado.ui.put(("mostrar", ("🤔  No se escucho nada", "#7f8c8d")))

        time.sleep(1.3)
        estado.ui.put(("ocultar", None))
    except Exception as exc:
        log_error("worker_transcribir", exc)
        estado.ui.put(("mostrar", ("⚠️  Error al transcribir", "#c0392b")))
        time.sleep(1.5)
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


# --- 5) El atajo F8 (toggle) ---
def alternar():
    try:
        if not estado.grabando:
            empezar_a_grabar()
        else:
            cortar_y_transcribir()
    except Exception as exc:
        log_error("alternar/hotkey", exc)
        estado.grabando = False
        estado.ui.put(("mostrar", ("⚠️  Error con el audio", "#c0392b")))


def salir():
    estado.ui.put(("salir", "Ctrl+Alt+Q"))


# --- Latido: deja en disco la hora cada pocos segundos. Si la app muere de golpe
# (crash duro o suspension del PC), el ultimo latido marca el minuto exacto en que
# dejo de vivir, sin depender de que alcance a loguear nada al morir. ---
RUTA_LATIDO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "latido.txt")


def _latido():
    while True:
        try:
            with open(RUTA_LATIDO, "w", encoding="utf-8") as f:
                f.write(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            pass
        time.sleep(30)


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
                marcar_cierre_limpio(dato or "?")   # avisa al vigilante: esto es a proposito
                if estado.icono is not None:
                    estado.icono.stop()
                root.quit()
                return
    except queue.Empty:
        pass
    except Exception as exc:
        # Un error dibujando el aviso no debe matar el loop de tkinter.
        log_error("revisar_cola/tkinter", exc)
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
        estado.ui.put(("salir", "menu bandeja"))

    menu = pystray.Menu(
        pystray.MenuItem("Dictado por voz — activo", None, enabled=False),
        pystray.MenuItem("Atajo: F8", None, enabled=False),
        pystray.MenuItem("Salir", _on_salir),
    )
    estado.icono = pystray.Icon(
        "dictado", _crear_imagen_icono(), "Dictado por voz (F8)", menu
    )
    try:
        estado.icono.run()
    except Exception as exc:
        log_error("tray/pystray", exc)


def _elegir_backend():
    """Decide si transcribir en GPU NVIDIA o en CPU. Devuelve (device, modelo,
    compute_type). Usa ctranslate2 (ya viene con faster-whisper) para contar GPUs
    CUDA sin depender de torch. Si no hay GPU NVIDIA utilizable -> CPU."""
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return ("cuda", GPU_MODELO, GPU_COMPUTE)
    except Exception as exc:
        log_error("deteccion_gpu", exc)
    return ("cpu", CPU_MODELO, CPU_COMPUTE)


def main():
    device, modelo, compute = _elegir_backend()
    print(f"Cargando modelo '{modelo}' en {device.upper()} (unos segundos)...")
    try:
        estado.modelo = WhisperModel(modelo, device=device, compute_type=compute)
    except Exception as exc:
        # La GPU se detecto pero fallo al cargar (DLLs de CUDA, poca VRAM, etc.).
        # En vez de morir, caemos a CPU para que la app igual funcione.
        if device == "cuda":
            log_error("carga GPU fallo, caigo a CPU", exc)
            device, modelo, compute = ("cpu", CPU_MODELO, CPU_COMPUTE)
            estado.modelo = WhisperModel(modelo, device=device, compute_type=compute)
        else:
            raise
    log_nota(f"backend: {device} | modelo={modelo} | compute={compute}")
    print("Modelo listo.")

    root = tk.Tk()
    root.withdraw()  # no queremos la ventana raiz, solo el aviso flotante
    aviso = Aviso(root)

    keyboard.add_hotkey("f8", alternar)
    keyboard.add_hotkey("ctrl+alt+q", salir)

    # icono en la bandeja, en su propio hilo
    threading.Thread(target=_iniciar_tray, daemon=True).start()

    # latido en su propio hilo: marca en disco que la app sigue viva
    threading.Thread(target=_latido, daemon=True).start()

    print("=" * 50)
    print("  DICTADO ACTIVO")
    print("  F8              -> grabar / cortar y pegar")
    print("  Ctrl + Alt + Q  -> salir")
    print("=" * 50)

    root.after(80, lambda: revisar_cola(root, aviso))
    root.mainloop()
    print("Cerrando dictado. Chao!")


if __name__ == "__main__":
    # Candado de instancia unica: si YA hay otra app viva tocando la GPU, esta
    # sobra. Salimos en silencio SIN escribir el marcador de cierre limpio (para
    # no confundir al vigilante de la instancia legitima). Guardamos el handle a
    # nivel modulo para que el GC no lo libere y suelte el candado.
    _CANDADO_APP = _tomar_candado(NOMBRE_MUTEX_APP)
    if _CANDADO_APP is None:
        sys.exit(0)

    # Como corremos sin consola (pythonw), guardamos cualquier crash en un archivo
    # para poder leerlo despues.

    # 1) faulthandler: caza crashes NATIVOS (segfault de CUDA, PortAudio) que se
    #    saltan los try/except de Python. Dejamos el archivo abierto toda la vida
    #    del proceso para que alcance a escribir el traceback al morir.
    _f_fault = open(RUTA_LOG, "a", encoding="utf-8")
    _f_fault.write(
        f"\n##### arranque {datetime.datetime.now():%Y-%m-%d %H:%M:%S} #####\n"
    )
    _f_fault.flush()
    faulthandler.enable(file=_f_fault, all_threads=True)

    # 2) Red global para excepciones no manejadas en CUALQUIER hilo daemon.
    def _hilo_excepthook(args):
        log_error(f"hilo no manejado: {args.thread.name}", args.exc_value)
    threading.excepthook = _hilo_excepthook

    try:
        main()
    except Exception as exc:
        log_error("main", exc)
        raise
