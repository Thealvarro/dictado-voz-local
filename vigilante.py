"""
Vigilante (watchdog) del dictado por voz.

Lanza app.py y se queda mirandolo. Si la app se cae sola (crash nativo, p. ej.
el famoso access violation), la vuelve a levantar al tiro y anota la hora en
watchdog_log.txt. Si la cierras a proposito con Ctrl+Alt+Q (sale con codigo 0),
el vigilante entiende que fue intencional y se va sin reiniciar nada.

Como usarlo: ejecuta ESTE archivo con pythonw (en vez de app.py directo).
"""
import os
import sys
import time
import ctypes
import datetime
import subprocess

AQUI = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(AQUI, "app.py")
LOG = os.path.join(AQUI, "watchdog_log.txt")
# Marcador que escribe app.py al cerrarse a proposito (Ctrl+Alt+Q / menu).
# Si tras morir la app este archivo existe -> fue intencional, no revivimos.
# Si NO existe -> fue un crash, la relanzamos. NO confiamos en el codigo de
# salida: un access violation al liberar la GPU puede devolver 0 igual.
MARCADOR = os.path.join(AQUI, "cierre_limpio.flag")

# Usamos el mismo interprete con el que se lanzo el vigilante, pero forzando la
# version SIN consola (pythonw). Asi funciona lo lances como lo lances.
PYTHONW = sys.executable.replace("python.exe", "pythonw.exe")

# Si la app vive menos que esto, la contamos como "crash de arranque" (algo roto
# de raiz, no un crash ocasional de uso).
VIDA_MINIMA = 15          # segundos
MAX_FALLOS_RAPIDOS = 5    # tras 5 crashes seguidos al arranque, nos rendimos

# Candado de instancia unica. Un mutex con nombre es global a la sesion de Windows:
# el primer proceso que lo crea se queda con la llave; cualquier otro recibe "ya
# existe". Asi, si la tarea programada relanza el vigilante al despertar el PC
# mientras YA hay uno vivo, el nuevo rebota y no duplica la app sobre la GPU.
NOMBRE_MUTEX = "DictadoVozLocal_Vigilante_SICS"


def _tomar_candado(nombre):
    """Intenta quedarse con el mutex con nombre. Devuelve el handle si lo logra,
    o None si YA hay otra instancia. Hay que mantener vivo el handle todo el
    proceso (si el GC lo libera, se suelta el candado).

    OJO: kernel32 va con use_last_error=True y se lee con ctypes.get_last_error().
    El ctypes.windll.kernel32.GetLastError() NO sirve: ctypes hace llamadas
    internas que pisan el ultimo error antes de leerlo."""
    ERROR_ALREADY_EXISTS = 183
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p   # handle de 64 bits, no truncar
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    handle = k32.CreateMutexW(None, False, nombre)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return None
    return handle


def anota(msg):
    ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{ahora} | {msg}\n")
        f.flush()


def main():
    # Candado: si ya hay otro vigilante vivo (p. ej. lo relanzo la tarea al
    # despertar el PC), este sobra. Salimos sin lanzar nada.
    _candado = _tomar_candado(NOMBRE_MUTEX)
    if _candado is None:
        anota("ya hay otro vigilante vivo. este sobra, me cierro.")
        return

    anota("===== vigilante arranca =====")
    fallos_rapidos = 0

    while True:
        # Borramos cualquier marcador viejo: solo debe existir si ESTA instancia
        # de la app lo escribe al cerrarse a proposito.
        if os.path.exists(MARCADOR):
            os.remove(MARCADOR)

        inicio = time.time()
        proc = subprocess.run([PYTHONW, APP])
        vida = time.time() - inicio
        code = proc.returncode

        # La verdad NO la da el codigo de salida, la da el marcador en disco.
        if os.path.exists(MARCADOR):
            # Leemos el MOTIVO que dejo la app antes de borrarlo, para que el log
            # diga si fue Ctrl+Alt+Q de verdad o un cierre raro.
            try:
                with open(MARCADOR, "r", encoding="utf-8") as f:
                    motivo = f.read().strip() or "?"
            except Exception:
                motivo = "?"
            os.remove(MARCADOR)
            hexc = code & 0xFFFFFFFF
            anota(f"app cerro limpio tras {vida:.0f}s [motivo: {motivo}] "
                  f"(codigo 0x{hexc:08X}). vigilante termina.")
            break

        hexc = code & 0xFFFFFFFF  # codigo de Windows, en hexa (0xC0000005 = access violation)

        if vida < VIDA_MINIMA:
            fallos_rapidos += 1
            anota(f"app murio en {vida:.0f}s, codigo 0x{hexc:08X}. fallo rapido #{fallos_rapidos}")
            if fallos_rapidos >= MAX_FALLOS_RAPIDOS:
                anota("demasiadas caidas al arranque. algo esta roto de raiz. vigilante se detiene.")
                break
        else:
            fallos_rapidos = 0
            anota(f"app murio tras {vida:.0f}s de uso, codigo 0x{hexc:08X}. reiniciando...")

        time.sleep(2)  # respiro corto antes de relanzar


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        import traceback
        anota("CRASH del propio vigilante:\n" + traceback.format_exc())
