"""Download the free Kokoro voice model (about 350 MB, Apache 2.0) into voice_model/.

Run once from output_project_modified:  .venv/Scripts/python tools/get_voice_model.py
Without it, lesson scenes use the free Edge voice instead.
"""
import pathlib
import sys
import urllib.request

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {"kokoro.onnx": "kokoro-v1.0.onnx", "voices.bin": "voices-v1.0.bin"}
OUT = pathlib.Path(__file__).resolve().parent.parent / "voice_model"


def main():
    OUT.mkdir(exist_ok=True)
    for local, remote in FILES.items():
        target = OUT / local
        if target.exists():
            print(f"{local}: already here")
            continue
        print(f"{local}: downloading...")
        urllib.request.urlretrieve(RELEASE + remote, OUT / f"{local}.part")
        (OUT / f"{local}.part").rename(target)
    print("Voice model ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
