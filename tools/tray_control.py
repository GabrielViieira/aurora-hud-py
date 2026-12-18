"""Enumeração e interação conservadora com ícones da bandeja do Windows."""
from __future__ import annotations

import os
from typing import Any

from aurora.config.permissions import Risk
from aurora.tools.base import ToolContext, ToolResult, ToolSpec


def _tray_buttons() -> list[dict[str, Any]]:
    if os.name != "nt":
        raise RuntimeError("A bandeja do sistema só está disponível no Windows.")
    from pywinauto import Desktop

    desktop = Desktop(backend="uia")
    records: list[dict[str, Any]] = []
    # Inclui a bandeja visível e o painel de ícones ocultos, se já estiver aberto.
    for class_name in ("Shell_TrayWnd", "NotifyIconOverflowWindow"):
        try:
            window = desktop.window(class_name=class_name)
            if not window.exists(timeout=0.25):
                continue
            for control in window.descendants(control_type="Button"):
                try:
                    name = str(control.window_text() or control.element_info.name or "").strip()
                    rect = control.rectangle()
                    if not name or rect.right <= rect.left or rect.bottom <= rect.top:
                        continue
                    records.append({
                        "nome": name[:160],
                        "janela_bandeja": class_name,
                        "esquerda": int(rect.left), "topo": int(rect.top),
                        "direita": int(rect.right), "base": int(rect.bottom),
                        "_control": control,
                    })
                except Exception:
                    continue
        except Exception:
            continue
    # Deduplica elementos repetidos sem perder nomes iguais em posições distintas.
    unique: dict[tuple[str, int, int, int, int], dict[str, Any]] = {}
    for item in records:
        key = (item["nome"].casefold(), item["esquerda"], item["topo"], item["direita"], item["base"])
        unique[key] = item
    return list(unique.values())


def list_tray_icons(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    del ctx
    try:
        icons = _tray_buttons()
        limit = min(max(int(args.get("max_resultados", 40)), 1), 100)
        public = [{k: v for k, v in item.items() if k != "_control"} for item in icons[:limit]]
        return ToolResult(
            ok=True,
            summary=f"Encontrei {len(icons)} ícone(s) com nome acessível na bandeja. Ícones sem nome não são selecionados.",
            data={"icones": public, "total": len(icons),
                  "nota": "Para interagir, use o nome acessível exato. Ícones anônimos ou ambíguos são ignorados."},
        )
    except Exception as exc:
        return ToolResult.fail(f"Não consegui enumerar a bandeja: {type(exc).__name__}: {exc}")


def interact_tray_icon(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    del ctx
    target = str(args.get("nome", "")).strip()
    action = str(args.get("acao", "duplo_clique")).strip().lower()
    if not target or len(target) > 160:
        return ToolResult.fail("Informe o nome acessível exato do ícone (até 160 caracteres).")
    if action not in {"clicar", "duplo_clique", "clique_direito"}:
        return ToolResult.fail("Ação inválida.")
    try:
        icons = _tray_buttons()
        matches = [item for item in icons if item["nome"].casefold() == target.casefold()]
        if len(matches) != 1:
            return ToolResult.fail(
                f"Não executei a ação: o nome {target!r} corresponde a {len(matches)} ícones. "
                "Use listar_icones_bandeja e escolha um nome único; nenhum ícone anônimo será clicado."
            )
        item = matches[0]
        control = item["_control"]
        if not control.is_visible() or not control.is_enabled():
            return ToolResult.fail(f"O ícone {target!r} não está visível ou está desabilitado.")
        if action == "clicar":
            control.click_input()
        elif action == "duplo_clique":
            control.double_click_input()
        else:
            control.right_click_input()
        return ToolResult(
            ok=True,
            summary=f"Enviei {action.replace('_', ' ')} ao ícone identificado {target!r}.",
            data={"nome": target, "acao": action, "janela_bandeja": item["janela_bandeja"],
                  "verificacao_pendente": True},
        )
    except Exception as exc:
        return ToolResult.fail(f"Falha ao interagir com o ícone {target!r}: {type(exc).__name__}: {exc}")


def build_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="listar_icones_bandeja",
            description="Lista ícones da bandeja do Windows que tenham nome acessível identificável, incluindo o painel de ícones ocultos se estiver aberto. Não clica em nada.",
            parameters={"type": "object", "properties": {"max_resultados": {"type": "integer", "minimum": 1, "maximum": 100}}, "additionalProperties": False},
            risk=Risk.L0, handler=list_tray_icons, category="desktop",
        ),
        ToolSpec(
            name="interagir_icone_bandeja",
            description="Interage com um ícone da bandeja somente quando o nome acessível exato identifica um único ícone. Se houver zero ou múltiplas correspondências, recusa sem clicar.",
            parameters={"type": "object", "properties": {
                "nome": {"type": "string", "minLength": 1, "maxLength": 160},
                "acao": {"type": "string", "enum": ["clicar", "duplo_clique", "clique_direito"], "default": "duplo_clique"},
            }, "required": ["nome"], "additionalProperties": False},
            risk=Risk.L1, handler=interact_tray_icon, category="desktop",
        ),
    ]
