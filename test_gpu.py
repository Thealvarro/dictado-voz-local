"""
Prueba rapida: confirma que faster-whisper carga el modelo en la GPU (RTX 3060)
y ejecuta una transcripcion de prueba sobre audio generado.
Si esto corre sin errores, el corazon del proyecto funciona.
"""
import os
import sys

# Decirle a Windows donde estan los DLLs de CUDA (cuBLAS y cuDNN) que instalamos con pip.
# Estan dentro del venv, en Lib/site-packages/nvidia/.../bin
nvidia_root = os.path.join(sys.prefix, "Lib", "site-packages", "nvidia")
for sub in ("cuda_runtime", "cublas", "cudnn", "cuda_nvrtc"):
    dll_dir = os.path.join(nvidia_root, sub, "bin")
    if os.path.isdir(dll_dir):
        os.add_dll_directory(dll_dir)
        os.environ["PATH"] = dll_dir + os.pathsep + os.environ["PATH"]
        print(f"   [DLL] Carpeta agregada: {dll_dir}")
    else:
        print(f"   [DLL] NO existe: {dll_dir}")

import numpy as np
from faster_whisper import WhisperModel

print("1) Cargando modelo 'medium' en la GPU (esto descarga ~1.5GB la primera vez)...")
model = WhisperModel("medium", device="cuda", compute_type="float16")
print("   -> Modelo cargado en GPU OK")

print("2) Generando 3 segundos de audio de prueba (silencio)...")
audio = np.zeros(16000 * 3, dtype=np.float32)  # 16kHz, 3 segundos

print("3) Ejecutando transcripcion en la GPU (esto fuerza el uso real de CUDA)...")
segments, info = model.transcribe(audio, language="es")
texto = " ".join(seg.text for seg in segments).strip()
print(f"   -> Transcripcion ejecutada OK (idioma detectado: {info.language})")
print(f"   -> Texto: '{texto}' (vacio es normal, era silencio)")

print("\nTODO OK: la GPU funciona con faster-whisper. Listos para armar la app.")
