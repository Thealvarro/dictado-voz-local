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


def anota(msg):
    ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{ahora} | {msg}\n")
        f.flush()


def main():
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
            os.remove(MARCADOR)
            anota(f"app cerro limpio tras {vida:.0f}s (Ctrl+Alt+Q). vigilante termina.")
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
