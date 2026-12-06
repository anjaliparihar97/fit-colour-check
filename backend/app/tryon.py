"""Optional virtual try-on through a hosted open-source model.

We do NOT train or host a try-on model (that needs a large GPU). Instead we call
the public IDM-VTON demo on Hugging Face Spaces through `gradio_client`.

* Set HF_TOKEN in your environment for higher free quota (optional).
* Set TRYON_SPACE to use a different/duplicated Space (default: yisol/IDM-VTON).
* Public Spaces can be slow, sleeping, or change their API. If the call fails we
  return a clear error and the rest of the extension keeps working.
"""

from __future__ import annotations

import base64
import os
import shutil
import tempfile
from pathlib import Path

DEFAULT_SPACE = "yisol/IDM-VTON"


class TryOnUnavailable(RuntimeError):
    pass


def try_on(person_bytes: bytes, garment_bytes: bytes, description: str = "a garment") -> str:
    """Return the try-on result as a base64 PNG/JPEG data URL."""
    try:
        from gradio_client import Client, handle_file  # imported lazily: optional dependency
    except ImportError as exc:  # pragma: no cover - depends on install
        raise TryOnUnavailable(
            "Try-on needs the optional package 'gradio_client'. "
            "Install it with: pip install -r requirements-tryon.txt"
        ) from exc

    space = os.getenv("TRYON_SPACE", DEFAULT_SPACE)
    token = os.getenv("HF_TOKEN") or None
    tmp = Path(tempfile.mkdtemp(prefix="tryon_"))
    try:
        person = tmp / "person.jpg"
        garment = tmp / "garment.jpg"
        person.write_bytes(person_bytes)
        garment.write_bytes(garment_bytes)

        client = Client(space, hf_token=token) if token else Client(space)
        result = client.predict(
            {"background": handle_file(str(person)), "layers": [], "composite": None},
            handle_file(str(garment)),
            description,
            True,   # auto-mask the body
            True,   # auto-crop
            30,     # denoising steps
            42,     # seed
            api_name="/tryon",
        )
        out_path = result[0] if isinstance(result, (list, tuple)) else result
        data = Path(out_path).read_bytes()
        mime = "image/png" if str(out_path).lower().endswith(".png") else "image/jpeg"
        return f"data:{mime};base64,{base64.b64encode(data).decode()}"
    except TryOnUnavailable:
        raise
    except Exception as exc:  # network, quota, changed API ...
        raise TryOnUnavailable(
            f"The try-on service ({space}) did not respond correctly: {exc}. "
            "Public demos can be busy – try again later or set TRYON_SPACE to your own duplicate."
        ) from exc
    finally:
        # Privacy: never keep the user's photo on disk.
        shutil.rmtree(tmp, ignore_errors=True)
