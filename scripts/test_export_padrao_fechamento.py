"""O ZIP preserva os quatro indicadores e o padrão visual do Fechamento."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import sys
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from indicadores_pdf import gerar_imagens_zip, gerar_imagem_indicador

row = {"indicador": "ENTREGAS NO PRAZO", "competencia": "2026-11-30",
       "valor": 42.17, "meta": 51.60,
       "observacao": '{"status_competencia":"PARCIAL","periodo_fim":"2026-11-29"}'}
with ZipFile(BytesIO(gerar_imagens_zip([row]))) as z:
    assert z.testzip() is None
    assert len(z.namelist()) == 4
    for name in z.namelist():
        with Image.open(BytesIO(z.read(name))) as im:
            assert im.size == (3508, 2480)
            assert abs(im.info["dpi"][0] - 300) < .01
            assert im.getpixel((2000, 135)) == (51, 51, 51)
            assert im.getpixel((2000, 389)) == (255, 187, 0)
            assert im.getpixel((190, 166)) == (255, 255, 255)
            assert im.getpixel((2000, 2340)) == (255, 231, 160)
            assert im.crop((195, 155, 660, 316)).getextrema()[0][0] < 85
plain = gerar_imagem_indicador(row["indicador"], [{**row, "observacao": "Histórico inicial"}], 2)
partial = gerar_imagem_indicador(row["indicador"], [row], 2)
assert partial.crop((140, 356, 2500, 428)).tobytes() != plain.crop((140, 356, 2500, 428)).tobytes()
print("GESTAO_EXPORT_PADRAO_FECHAMENTO_OK")
