"""
Diagnostico de captura de audio.

Graba la MISMA frase de dos formas distintas y guarda un WAV de cada una para
escucharlas y comparar:

  A) test_app_16k.wav     -> como graba la app HOY (pide 16000 Hz directo al micro)
  B) test_nativo_16k.wav  -> graba a la frecuencia NATIVA del micro (44100) y la
                             convierte a 16000 por software

Si A suena mal (acelerada, distorsionada, muy baja) y B suena bien, el problema
es pedir 16k directo y la solucion es grabar nativo + resamplear.

Uso:  python diag_audio.py   (habla cuando diga "YA", la misma frase en las dos)
"""
import wave
import time
import numpy as np
import sounddevice as sd

DUR = 6  # segundos por grabacion


def resample(audio, sr_in, sr_out):
    """Resample simple por interpolacion lineal (suficiente para escuchar/diagnosticar)."""
    n_out = int(len(audio) * sr_out / sr_in)
    x_old = np.linspace(0.0, 1.0, len(audio), endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


def guardar_wav(ruta, audio_f32, sr):
    a = np.clip(audio_f32, -1.0, 1.0)
    pcm = (a * 32767).astype(np.int16)
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def stats(nombre, audio):
    rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))
    pico = float(np.max(np.abs(audio)))
    print(f"  {nombre:18s} RMS={rms:.4f}  pico={pico:.4f}")


def grabar(sr):
    for n in (3, 2, 1):
        print(f"    {n}...", end="", flush=True)
        time.sleep(1)
    print(" YA, habla!")
    audio = sd.rec(int(DUR * sr), samplerate=sr, channels=1, dtype="float32")
    sd.wait()
    print("    listo.\n")
    return audio.flatten()


if __name__ == "__main__":
    print("Dispositivo de entrada:", sd.query_devices(sd.default.device[0])["name"], "\n")

    print(">>> PRUEBA A: 16000 Hz directo (como la app). Di una frase clara.")
    a16 = grabar(16000)
    guardar_wav("test_app_16k.wav", a16, 16000)

    print(">>> PRUEBA B: 44100 Hz nativo -> 16000. Di la MISMA frase.")
    a44 = grabar(44100)
    b16 = resample(a44, 44100, 16000)
    guardar_wav("test_nativo_16k.wav", b16, 16000)

    print("Niveles (mientras mas alto el RMS, mas fuerte la voz captada):")
    stats("A 16k directo", a16)
    stats("B nativo->16k", b16)
    print("\nEscucha los dos WAV en la carpeta y dime cual suena bien.")
