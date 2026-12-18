"""Fallback OCR conservador para localizar campos de pesquisa sem UI Automation."""
from __future__ import annotations

import os
import re
from typing import Any


_SEARCH_WORDS = re.compile(r"(?i)^(search|pesquisar|pesquisa|buscar|busca|find|filter|filtro)$")


def find_search_field() -> dict[str, Any]:
    """Localiza retângulo de campo por OCR + contorno; retorna somente candidato forte."""
    if os.name != "nt":
        raise RuntimeError("OCR de desktop só é suportado no Windows.")
    try:
        import cv2
        import numpy as np
        import pytesseract
        from mss import MSS
    except ImportError as exc:
        raise RuntimeError(
            "Fallback OCR requer opencv-python, numpy, pytesseract e mss. "
            "Instale os extras de desktop e o executável Tesseract OCR."
        ) from exc

    with MSS() as sct:
        monitor = sct.monitors[0]
        shot = sct.grab(monitor)
        image = np.asarray(shot)[:, :, :3]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    data = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT, config="--psm 11")
    tokens = []
    for index, raw in enumerate(data.get("text", [])):
        word = str(raw or "").strip().strip(":")
        if not _SEARCH_WORDS.match(word):
            continue
        try:
            confidence = float(data["conf"][index])
            x, y = int(data["left"][index]), int(data["top"][index])
            w, h = int(data["width"][index]), int(data["height"][index])
        except (ValueError, TypeError, KeyError):
            continue
        if confidence >= 65 and w > 0 and h > 0:
            tokens.append({"word": word, "confidence": confidence, "x": x, "y": y, "w": w, "h": h})
    if not tokens:
        raise RuntimeError("OCR não encontrou rótulo de pesquisa com confiança suficiente.")

    edges = cv2.Canny(gray, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    rectangles = []
    height, width = gray.shape[:2]
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < 140 or h < 22 or h > 90 or w / max(h, 1) < 3.0:
            continue
        if x < 0 or y < 0 or x + w > width or y + h > height:
            continue
        rectangles.append((x, y, w, h))
    candidates = []
    for token in tokens:
        tx, ty = token["x"] + token["w"] // 2, token["y"] + token["h"] // 2
        containing = [
            rect for rect in rectangles
            if rect[0] - 8 <= tx <= rect[0] + rect[2] + 8
            and rect[1] - 8 <= ty <= rect[1] + rect[3] + 8
        ]
        if containing:
            # Contornos aninhados do mesmo campo são comuns; usa o maior retângulo
            # horizontal que contém o rótulo, evitando falsos empates.
            x, y, w, h = max(containing, key=lambda rect: rect[2] * rect[3])
            candidates.append({
                "word": token["word"], "ocr_confidence": token["confidence"],
                "left": int(x + monitor["left"]), "top": int(y + monitor["top"]),
                "right": int(x + w + monitor["left"]), "bottom": int(y + h + monitor["top"]),
                "center_x": int(x + w // 2 + monitor["left"]),
                "center_y": int(y + h // 2 + monitor["top"]),
                "area": w * h,
            })
    # Um campo único e claramente horizontal; múltiplos candidatos são ambíguos.
    deduped = {(c["left"], c["top"], c["right"], c["bottom"]): c for c in candidates}
    ranked = sorted(deduped.values(), key=lambda c: (c["ocr_confidence"], c["area"]), reverse=True)
    if not ranked:
        raise RuntimeError("OCR reconheceu texto de pesquisa, mas não encontrou um campo retangular associado.")
    if len(ranked) > 1 and ranked[0]["ocr_confidence"] - ranked[1]["ocr_confidence"] < 12:
        raise RuntimeError("OCR encontrou mais de um campo plausível; não cliquei para evitar escolher o campo errado.")
    return ranked[0]


def read_screen_text() -> str:
    """Transcreve a tela atual para confirmação de texto após digitação."""
    if os.name != "nt":
        raise RuntimeError("OCR de desktop só é suportado no Windows.")
    try:
        import numpy as np
        import pytesseract
        from mss import MSS
    except ImportError as exc:
        raise RuntimeError("OCR requer numpy, pytesseract e mss.") from exc
    with MSS() as sct:
        shot = sct.grab(sct.monitors[0])
        image = np.asarray(shot)[:, :, :3]
    return str(pytesseract.image_to_string(image, config="--psm 11"))
