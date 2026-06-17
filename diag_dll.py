"""Diagnostico: intenta cargar cada DLL de CUDA a mano para ver el error real de Windows."""
import os
import sys
import ctypes

nvidia_root = os.path.join(sys.prefix, "Lib", "site-packages", "nvidia")
for sub in ("cuda_runtime", "cublas", "cudnn", "cuda_nvrtc"):
    dll_dir = os.path.join(nvidia_root, sub, "bin")
    if os.path.isdir(dll_dir):
        os.add_dll_directory(dll_dir)
        os.environ["PATH"] = dll_dir + os.pathsep + os.environ["PATH"]

# Orden de dependencia: runtime -> cublas
pruebas = [
    ("cuda_runtime", "cudart64_12.dll"),
    ("cublas", "cublasLt64_12.dll"),
    ("cublas", "cublas64_12.dll"),
]
for sub, dll in pruebas:
    ruta = os.path.join(nvidia_root, sub, "bin", dll)
    print(f"\nIntentando cargar: {dll}")
    print(f"  Existe el archivo: {os.path.isfile(ruta)}")
    try:
        ctypes.WinDLL(ruta)
        print("  -> CARGADO OK")
    except OSError as e:
        print(f"  -> FALLO: {e}")
