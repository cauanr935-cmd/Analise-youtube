import io

from fastapi import HTTPException, UploadFile
from PIL import Image

MAX_BYTES = 5 * 1024 * 1024
FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def read_image(upload: UploadFile) -> tuple[bytes, str]:
    data = upload.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Imagem maior que 5 MB.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            kind, (width, height) = image.format, image.size
            if kind not in FORMATS:
                raise HTTPException(415, "Use JPEG, PNG ou WebP.")
            if width < 640 or height < 360 or width > 4096 or height > 4096:
                raise HTTPException(422, "A imagem precisa ter entre 640x360 e 4096x4096.")
            image.verify()
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(415, "Arquivo não é uma imagem válida.") from error
    return data, FORMATS[kind]
