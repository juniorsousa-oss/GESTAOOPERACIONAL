from __future__ import annotations

import json
import unicodedata
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageFont
import streamlit as st

GROUPS = ["ACURÁCIA DE ESTOQUE", "ENTREGAS NO PRAZO", "5S", "PRODUTIVIDADE"]
ALIASES = {
    "ACURACIDADE DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
    "ACURÁCIDADE DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
    "ACURÁCIA DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
    "ACURACIA DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
    "ENTREGAS NO PRAZO": "ENTREGAS NO PRAZO",
    "5S": "5S",
    "PRODUTIVIDADE": "PRODUTIVIDADE",
}

# Sempre que o desenho da imagem mudar, altere esta versão para invalidar o cache.
EXPORT_LAYOUT_VERSION = "print-official-a4-v11-padrao-fechamento-setta"
PRINT_STANDARD = "A4_EXECUTIVO_V1"

# Repara processos que ainda tenham a adaptação global legada instalada.
# O botão atual já gera o ZIP diretamente e não precisa mais desse override.
_legacy_download = st.download_button
if (getattr(_legacy_download, "__module__", None) == __name__
        and getattr(_legacy_download, "__name__", None) == "_patched_download_button"):
    from streamlit.delta_generator_singletons import get_dg_singleton_instance

    st.download_button = get_dg_singleton_instance().main_dg.download_button
del _legacy_download

# Paleta do Fechamento Mensal (setta_excel), adaptada para a série de indicadores.
CHARCOAL = "#333333"
HEADER = "#424242"
ZEBRA = "#F0F0F0"
TOTAL = "#FFE7A0"
BG = "#FFFFFF"
PANEL = "#FFFFFF"
CARD = "#FFFFFF"
BORDER = "#D9D9D9"
GRID = "#E2E8F0"
TEXT = CHARCOAL
MUTED = "#475569"
YELLOW = "#FFBB00"
YELLOW_DARK = "#D89E00"
META = "#1E293B"
GREEN = "#149447"
RED = "#C62828"
STATUS_NEUTRAL_BG = "#F1F5F9"
STATUS_OK_BG = "#D1FAE5"
STATUS_BAD_BG = "#FEE2E2"


def _font(size, bold=False):
    """Fonte TrueType robusta para manter a escala tipográfica em produção.

    O Streamlit Cloud pode não possuir o caminho DejaVu usado localmente.
    Quando isso acontecia, Pillow caía na fonte bitmap padrão e ignorava
    completamente os tamanhos definidos no layout.
    """
    bold_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ]
    regular_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ]
    for candidate in (bold_candidates if bold else regular_candidates):
        try:
            return ImageFont.truetype(candidate, size=size)
        except Exception:
            continue

    try:
        from pathlib import Path
        import reportlab
        bundled = Path(reportlab.__file__).parent / "fonts" / ("VeraBd.ttf" if bold else "Vera.ttf")
        return ImageFont.truetype(str(bundled), size=size)
    except (ImportError, OSError):
        pass

    # Pillow recente permite escalar a fonte padrão. Isso evita voltar ao
    # bitmap minúsculo mesmo em ambientes sem fontes de sistema conhecidas.
    try:
        return ImageFont.load_default(size=size)
    except TypeError as exc:
        raise RuntimeError("Fonte escalável indisponível. Verifique a instalação do ReportLab.") from exc


def _norm_text(value):
    """Normaliza strings para NFC antes da renderização pelo Pillow."""
    if value is None:
        return ""
    return unicodedata.normalize("NFC", str(value))


def _text(draw, xy, value, *args, **kwargs):
    return draw.text(xy, _norm_text(value), *args, **kwargs)


def _pct(v):
    try:
        return f"{float(v):.2f}%".replace(".", ",")
    except Exception:
        return "—"


def _pct_signed(v):
    try:
        return f"{float(v):+.2f}%".replace(".", ",")
    except Exception:
        return "—"


def _month(value):
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        meses = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
        return f"{meses[d.month-1]}/{d.year}"
    except Exception:
        return str(value or "—")[:16].upper()


def _groups(indicadores):
    groups = {name: [] for name in GROUPS}
    for row in indicadores or []:
        raw = str(row.get("indicador") or "").strip()
        key = ALIASES.get(raw.upper(), raw.upper())
        if not key:
            continue
        groups.setdefault(key, []).append(row)
    for name in groups:
        groups[name].sort(key=lambda r: str(r.get("competencia") or ""))
    return groups


def _value_meta_diff(row):
    try:
        value = float(row.get("valor")) if row and row.get("valor") is not None else None
    except Exception:
        value = None
    try:
        meta = float(row.get("meta")) if row and row.get("meta") is not None else None
    except Exception:
        meta = None
    diff = value - meta if value is not None and meta is not None else None
    return value, meta, diff


def _rounded(draw, box, fill, outline=BORDER, radius=18, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _center(draw, text, box, font, fill):
    text = _norm_text(text)
    x1, y1, x2, y2 = box
    bb = draw.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    _text(draw, 
        ((x1 + x2 - tw) / 2, (y1 + y2 - th) / 2 - 2),
        text,
        font=font,
        fill=fill,
    )


def _status(diff):
    if diff is None:
        return "SEM HISTÓRICO", MUTED, STATUS_NEUTRAL_BG
    if diff >= 0:
        return "ACIMA DA META", GREEN, STATUS_OK_BG
    return "ABAIXO DA META", RED, STATUS_BAD_BG


def _draw_logo(canvas, box=None):
    """Usa a versão rasterizada do mesmo SVG aprovado no MRP."""
    with Image.open(Path(__file__).with_name("login_assets") / "setta-logo-oficial.png") as official:
        logo = official.convert("RGBA")
    # Caixa reservada conforme esboço aprovado.
    box = box or (1325, 38, 1692, 132)
    x1, y1, x2, y2 = box
    max_w, max_h = x2 - x1, y2 - y1
    lw, lh = logo.size
    if not lw or not lh:
        return False

    scale = min(max_w / lw, max_h / lh)
    nw, nh = max(1, int(lw * scale)), max(1, int(lh * scale))
    logo = logo.resize((nw, nh), Image.Resampling.LANCZOS)
    px = x2 - nw
    py = y1 + (max_h - nh) // 2
    canvas.paste(logo, (px, py), logo)
    return True


def _fit_font(draw, text, size, max_width, bold=False):
    """Ajusta pelo tamanho real dos glifos, inclusive para novos indicadores."""
    text = _norm_text(text)
    font = _font(size, bold)
    while size > 24 and draw.textbbox((0, 0), text, font=font)[2] > max_width:
        size -= 2
        font = _font(size, bold)
    return font


def gerar_imagem_indicador(nome, rows, indice):
    """Arte A4 paisagem, renderizada nativamente a 300 dpi."""
    from math import ceil, isfinite
    from zoneinfo import ZoneInfo

    W, H = 3508, 2480
    im = Image.new("RGB", (W, H), BG)
    im.info["dpi"] = (300, 300)
    d = ImageDraw.Draw(im)
    left, right = 140, W - 140  # Margem de aproximadamente 12 mm.
    rows = list(rows or [])
    latest = rows[-1] if rows else None
    value, meta, diff = _value_meta_diff(latest)
    status, status_color, status_bg = _status(diff)
    if value is not None and meta is None:
        status = "SEM META"
    elif diff == 0:
        status = "NA META"
    selected_month = _month(latest.get("competencia")) if latest else "Sem lançamento"

    # Mesmo padrão do Fechamento: marca à esquerda, título branco sobre
    # grafite e faixa amarela de contexto. Os gráficos e o A4 são preservados.
    d.rounded_rectangle((left, 112, right, 356), radius=24, fill=CHARCOAL)
    d.rectangle((left, 320, right, 356), fill=CHARCOAL)
    d.rounded_rectangle((left + 26, 137, left + 616, 331), radius=10, fill=BG)
    _draw_logo(im, box=(left + 68, 153, left + 532, 314))
    d.line((left + 647, 150, left + 647, 317), fill="#777777", width=2)
    _text(d, (left + 690, 147), "GESTÃO DE EQUIPES  /  INDICADORES",
          font=_font(35, True), fill="#F0F0F0")
    title = f"{indice:02d} · {nome}"
    title_font = _fit_font(d, title, 93, right - left - 750, True)
    _text(d, (left + 690, 205), title, font=title_font, fill=BG)
    if rows:
        first_month = _month(rows[0].get("competencia"))
        period = selected_month if first_month == selected_month else f"{first_month} até {selected_month}"
    else:
        period = "Sem histórico no período selecionado"
    obs = (latest or {}).get("observacao") or {}
    if isinstance(obs, str):
        try:
            obs = json.loads(obs)
        except ValueError:
            obs = {}
    metadata = obs if isinstance(obs, dict) else {}
    state = str(metadata.get("status_competencia") or metadata.get("status") or "").upper()
    cutoff = metadata.get("periodo_fim")
    context = f"SETTA  |  {period}"
    if state in {"PARCIAL", "FECHADO"}:
        label = state
        if cutoff:
            try:
                label += " ATÉ " + datetime.fromisoformat(str(cutoff)).strftime("%d/%m/%Y")
            except ValueError:
                pass
        context += "  |  " + label
    d.rectangle((left, 356, right, 428), fill=YELLOW)
    _text(d, (left + 34, 366), context, font=_fit_font(d, context, 42, right - left - 68, True), fill=CHARCOAL)

    # Os números são o foco; as quatro caixas têm a mesma malha e respiro.
    gap = 28
    card_width = (right - left - 3 * gap) / 4
    top, bottom = 473, 788
    difference = f"{diff:+.2f}".replace(".", ",") if diff is not None else "—"
    cards = [
        ("RESULTADO PARCIAL" if state == "PARCIAL" else "RESULTADO", _pct(value), selected_month, TEXT),
        ("META DO PERÍODO", _pct(meta), "Referência do período", TEXT),
        ("DIFERENÇA", difference, "Pontos percentuais • resultado − meta", status_color),
        ("STATUS", status, selected_month, status_color),
    ]
    for i, (label, main, sub, color) in enumerate(cards):
        x = left + i * (card_width + gap)
        end = x + card_width
        _rounded(d, (x, top, end, bottom), BG if i % 2 == 0 else ZEBRA, radius=20, width=2)
        d.rounded_rectangle((x, top, end, top + 87), radius=18, fill=HEADER)
        d.rectangle((x, top + 50, end, top + 87), fill=HEADER)
        _text(d, (x + 38, top + 20), label, font=_font(34, True), fill=BG)
        if i == 3:
            # Badge executivo: destaca o status sem competir com os KPIs numéricos.
            badge = (x + 34, top + 112, end - 34, top + 238)
            _rounded(d, badge, status_bg, outline=None, radius=36, width=0)
            status_font = _fit_font(d, main, 48, card_width - 116, True)
            _center(d, main, badge, status_font, color)
        else:
            f = _fit_font(d, main, 116, card_width - 76, True)
            _text(d, (x + 38, top + 112), main, font=f, fill=color)
        sub_font = _fit_font(d, sub, 32, card_width - 76)
        _text(d, (x + 38, bottom - 72), sub, font=sub_font, fill=MUTED)

    # Gráfico amplo; legenda na mesma linha do título.
    _text(d, (left, 865), "Evolução mensal do indicador", font=_font(58, True), fill=TEXT)
    _text(d, (left, 940), "Último lançamento disponível de cada mês", font=_font(38), fill=MUTED)
    d.rectangle((right - 640, 898, right - 592, 924), fill=YELLOW)
    _text(d, (right - 570, 886), "Resultado", font=_font(36), fill=TEXT)
    d.line((right - 300, 910, right - 220, 910), fill=META, width=4)
    d.ellipse((right - 266, 904, right - 254, 916), fill=BG, outline=META, width=3)
    _text(d, (right - 192, 886), "Meta", font=_font(36), fill=TEXT)

    plot_l, plot_r = left + 145, right - 22
    plot_t, plot_b = 1100, 2100
    plot_h, plot_w = plot_b - plot_t, plot_r - plot_l
    parsed = [_value_meta_diff(row) for row in rows]
    finite_values = [v for pair in parsed for v in pair[:2] if v is not None and isfinite(v)]
    high = max([100.0] + finite_values)
    tick_step = max(20, ceil(high / 100) * 20)
    tick_max = ceil(high / tick_step) * tick_step
    scale_max = tick_max * 1.12
    def ypos(v):
        return plot_b - plot_h * max(0, v) / scale_max
    for tick in range(0, int(tick_max) + 1, tick_step):
        y = ypos(tick)
        d.line((plot_l, y, plot_r, y), fill=GRID, width=2)
        _text(d, (plot_l - 28, y), f"{tick}%", anchor="rm", font=_font(34), fill=MUTED)

    if not rows:
        _center(d, "Nenhum lançamento no período selecionado", (plot_l, plot_t, plot_r, plot_b), _font(44), MUTED)
    else:
        step = plot_w / len(rows)
        bar_width = min(156, step * .52)
        points, labels = [], []
        for i, (row, (val, met, _)) in enumerate(zip(rows, parsed)):
            x = plot_l + (i + .5) * step
            if val is not None and isfinite(val):
                top_y = ypos(val)
                if val > 0:
                    d.rectangle((x - bar_width / 2, top_y, x + bar_width / 2, plot_b), fill=YELLOW)
                labels.append((x, top_y, _pct(val)))
            else:
                labels.append((x, plot_b, "—"))
            points.append((x, ypos(met)) if met is not None and isfinite(met) else None)
            label = _month(row.get("competencia"))
            month, _, year = label.partition("/")
            _text(d, (x, plot_b + 52), month, anchor="mt", font=_font(40, True), fill=TEXT)
            _text(d, (x, plot_b + 108), year, anchor="mt", font=_font(32), fill="#334155")
        # Ausência de meta interrompe a linha, em vez de inventar uma meta zero.
        for a, b in zip(points, points[1:]):
            if a is not None and b is not None:
                d.line((a, b), fill=META, width=4)
        for point in points:
            if point:
                x, y = point
                d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=BG, outline=META, width=4)
        # Rótulos sobre fundo branco permanecem legíveis perto da linha de meta.
        for x, y, label in labels:
            f = _fit_font(d, label, 42, step - 12, True)
            box = d.textbbox((x, y - 24), label, font=f, anchor="mb")
            d.rectangle((box[0] - 8, box[1] - 5, box[2] + 8, box[3] + 5), fill=BG)
            _text(d, (x, y - 24), label, font=f, fill=TEXT, anchor="mb")

    d.rectangle((left, 2300, right, 2390), fill=TOTAL)
    now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    _text(d, (left + 29, 2322), f"Gestão de Equipes  |  Gerado em {now:%d/%m/%Y às %H:%M}", font=_font(32), fill="#334155")
    _text(d, (right - 29, 2322), "INDICADORES MENSAIS", anchor="rt", font=_font(32, True), fill="#334155")
    return im


def gerar_imagens_zip(indicadores):

    groups = _groups(indicadores)
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as zf:
        for idx, (name, rows) in enumerate(groups.items(), 1):
            img = gerar_imagem_indicador(
                name,
                rows,
                idx,
            )
            png = BytesIO()
            img.save(png, format="PNG", optimize=True, dpi=(300, 300))
            safe = (
                name.lower()
                .replace(" ", "_")
                .replace("á", "a")
                .replace("ã", "a")
                .replace("é", "e")
                .replace("í", "i")
                .replace("ó", "o")
                .replace("ú", "u")
                .replace("ç", "c")
            )
            zf.writestr(f"{idx:02d}_{safe}.png", png.getvalue())
    return buffer.getvalue()


def gerar_pdf_indicadores(indicadores, logo_base64=None, logo_mime=None) -> bytes:
    # Parâmetros legados: rejeitar a sobreposição da marca, não a chamada.
    return gerar_imagens_zip(list(indicadores or []))
