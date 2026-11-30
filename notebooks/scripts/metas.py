import sys
import calendar
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, List

if "__file__" in globals():
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from wegnology_adapter import carregar_json, salvar_json, carregar_contexto
except ImportError:
    pass

NOME_ARQUIVO_CONFIG = "config.json"
NOME_ARQUIVO_PROGRESSO = "progresso_meta.json"

TIPOS_CONSUMO = ("consumo-mensal", "reducao_mensal")
TIPOS_FINANCEIROS = ("gasto-maximo-mensal", "economia-mensal")


def obter_config_padrao() -> Dict[str, Any]:
    return {
        "meta_ativa": None,
        "metas_ativas_por_tipo": {},
        "metas_por_mes": {},
        "solicitacao_exclusao": None,
        "notificacoes": {
            "notificacao_prazos": True,
            "alerta_status": True
        },
        "notificacoes_usuarios": {}
    }


def carregar_config(nome_arquivo: str = NOME_ARQUIVO_CONFIG) -> Dict[str, Any]:
    try:
        config = carregar_json(nome_arquivo, padrao=obter_config_padrao())
    except Exception:
        config = obter_config_padrao()
    if not isinstance(config, dict):
        config = obter_config_padrao()

    config.setdefault("meta_ativa", None)
    if not isinstance(config.get("metas_ativas_por_tipo"), dict):
        config["metas_ativas_por_tipo"] = {}
    if not isinstance(config.get("metas_por_mes"), dict):
        config["metas_por_mes"] = {}
    config.setdefault("solicitacao_exclusao", None)

    if "notificacoes" not in config or not isinstance(config["notificacoes"], dict):
        config["notificacoes"] = {"notificacao_prazos": True, "alerta_status": True}
    config["notificacoes"].setdefault("notificacao_prazos", True)
    config["notificacoes"].setdefault("alerta_status", True)

    if not isinstance(config.get("notificacoes_usuarios"), dict):
        config["notificacoes_usuarios"] = {}

    # Sanitização: meta_ativa NUNCA pode ser financeira (ex: gasto-maximo-mensal ou economia-mensal)
    # pois meta_ativa é comparada diretamente com o consumo físico de água em m³.
    meta_ativa = config.get("meta_ativa")
    if isinstance(meta_ativa, dict):
        tipo_ma = str(meta_ativa.get("tipo", "")).strip()
        if tipo_ma in TIPOS_FINANCEIROS:
            if tipo_ma not in config["metas_ativas_por_tipo"]:
                config["metas_ativas_por_tipo"][tipo_ma] = dict(meta_ativa)
            c_cons = config["metas_ativas_por_tipo"].get("consumo-mensal") or config["metas_ativas_por_tipo"].get("reducao_mensal")
            config["meta_ativa"] = dict(c_cons) if isinstance(c_cons, dict) else None
        elif tipo_ma in TIPOS_CONSUMO:
            if tipo_ma not in config["metas_ativas_por_tipo"]:
                config["metas_ativas_por_tipo"][tipo_ma] = dict(meta_ativa)

    # Se meta_ativa for None mas existir uma de consumo ativa salva, restaura ela
    if not config.get("meta_ativa"):
        for tc in TIPOS_CONSUMO:
            if tc in config["metas_ativas_por_tipo"] and isinstance(config["metas_ativas_por_tipo"][tc], dict):
                config["meta_ativa"] = dict(config["metas_ativas_por_tipo"][tc])
                break

    return config


def salvar_config(config: Dict[str, Any], nome_arquivo: str = NOME_ARQUIVO_CONFIG) -> Path:
    return salvar_json(nome_arquivo, config)


def salvar_notificacoes(notificacao_prazos: Optional[bool] = None, alerta_status: Optional[bool] = None, salvar: bool = True) -> Dict[str, Any]:
    config = carregar_config()
    if notificacao_prazos is not None:
        config["notificacoes"]["notificacao_prazos"] = bool(notificacao_prazos)
    if alerta_status is not None:
        config["notificacoes"]["alerta_status"] = bool(alerta_status)
    if salvar:
        salvar_config(config)
    return config["notificacoes"]


def criar_meta(tipo: str, nome: str, valor: float, periodo: str, descricao: str = "", salvar: bool = True) -> Dict[str, Any]:
    config = carregar_config()
    try:
        valor = float(valor)
    except (TypeError, ValueError) as erro:
        raise ValueError("O valor da meta deve ser numerico.") from erro
    if not nome or valor <= 0 or not periodo:
        raise ValueError("Nome, valor positivo e periodo sao obrigatorios.")

    periodo_str = str(periodo).strip()
    mes_ref = periodo_str[:7] if len(periodo_str) >= 7 else datetime.now().strftime("%Y-%m")
    eh_consumo = tipo in TIPOS_CONSUMO
    valor_litros = valor * 1000.0 if eh_consumo else None

    meta = {
        "tipo": tipo,
        "unidade": "L" if eh_consumo else "R$",
        "nome": nome,
        "valor": valor,
        "valor_litros": valor_litros,
        "periodo": periodo_str,
        "mes_referencia": mes_ref,
        "data_criacao": datetime.now().strftime("%Y-%m-%d"),
        "descricao": descricao,
        "status": "ativa"
    }

    # Salva isoladamente no dicionário por tipo (PRESERVA os outros tipos intactos!)
    config["metas_ativas_por_tipo"][tipo] = meta

    # Apenas metas de consumo físico viram meta_ativa
    if eh_consumo:
        config["meta_ativa"] = meta

    # Registra no histórico do mês preservando os outros tipos
    if mes_ref not in config["metas_por_mes"] or not isinstance(config["metas_por_mes"][mes_ref], dict):
        config["metas_por_mes"][mes_ref] = {}
    reg_mes = config["metas_por_mes"][mes_ref]
    if "por_tipo" not in reg_mes or not isinstance(reg_mes["por_tipo"], dict):
        reg_mes["por_tipo"] = {}
    reg_mes["por_tipo"][tipo] = meta

    # Atualiza raiz do mês apenas se for meta de consumo ou se a raiz estiver sem valor
    if eh_consumo or "valor" not in reg_mes or reg_mes.get("tipo") not in TIPOS_CONSUMO:
        if eh_consumo:
            reg_mes["nome"] = meta["nome"]
            reg_mes["valor"] = meta["valor"]
            reg_mes["valor_litros"] = valor_litros
            reg_mes["periodo"] = periodo_str
            reg_mes["tipo"] = tipo
        elif "valor" not in reg_mes:
            reg_mes["nome"] = meta["nome"]
            reg_mes["valor"] = meta["valor"]
            reg_mes["periodo"] = periodo_str
            reg_mes["tipo"] = tipo

    config["metas_por_mes"][mes_ref] = reg_mes
    config["solicitacao_exclusao"] = None
    if salvar:
        salvar_config(config)
    return meta


def solicitar_exclusao_meta(tipo: Optional[str] = None, salvar: bool = True) -> Dict[str, Any]:
    config = carregar_config()
    meta = None
    if tipo and config.get("metas_ativas_por_tipo", {}).get(tipo):
        meta = config["metas_ativas_por_tipo"][tipo]
    else:
        meta = config.get("meta_ativa")

    if not meta:
        raise ValueError("Nao existe uma meta para excluir.")

    solicitacao = {
        "status": "pendente",
        "tipo": meta.get("tipo", "consumo-mensal"),
        "meta": meta
    }
    config["solicitacao_exclusao"] = solicitacao
    meta["status"] = "exclusao_solicitada"
    if salvar:
        salvar_config(config)
    return solicitacao


def confirmar_exclusao_meta(salvar: bool = True) -> Dict[str, Any]:
    config = carregar_config()
    solic = config.get("solicitacao_exclusao")
    if not solic:
        raise ValueError("Nao existe uma solicitacao de exclusao pendente.")
    tipo = solic.get("tipo")
    if tipo and tipo in config.get("metas_ativas_por_tipo", {}):
        del config["metas_ativas_por_tipo"][tipo]
    if config.get("meta_ativa") and (not tipo or config["meta_ativa"].get("tipo") == tipo):
        config["meta_ativa"] = None
        for tc in TIPOS_CONSUMO:
            if tc in config.get("metas_ativas_por_tipo", {}):
                config["meta_ativa"] = dict(config["metas_ativas_por_tipo"][tc])
                break
    config["solicitacao_exclusao"] = None
    if salvar:
        salvar_config(config)
    return config


def extrair_contexto_unificado(ctx: Any) -> Dict[str, Any]:
    if not isinstance(ctx, dict):
        return {}
    res = dict(ctx)
    if "data" in res and isinstance(res["data"], dict):
        for k, v in res["data"].items():
            if k not in res:
                res[k] = v
        if "body" in res["data"] and isinstance(res["data"]["body"], dict):
            for k, v in res["data"]["body"].items():
                if k not in res:
                    res[k] = v
    if "body" in res and isinstance(res["body"], dict):
        for k, v in res["body"].items():
            if k not in res:
                res[k] = v
    mapeamentos = {
        "tipo-meta": "tipo",
        "tipo_meta": "tipo",
        "nome-meta": "nome",
        "nome_meta": "nome",
        "valor-meta": "valor",
        "valor_meta": "valor",
        "periodo-meta": "periodo",
        "periodo_meta": "periodo",
        "mes-referencia": "mes_referencia",
        "mes_referencia": "mes_referencia",
        "descricao-meta": "descricao",
        "descricao_meta": "descricao"
    }
    for chave_origem, chave_destino in mapeamentos.items():
        if chave_origem in res and chave_destino not in res:
            res[chave_destino] = res[chave_origem]

    if "metas" not in res:
        if isinstance(res.get("data"), dict) and isinstance(res["data"].get("body"), dict) and "metas" in res["data"]["body"]:
            res["metas"] = res["data"]["body"]["metas"]
        elif isinstance(res.get("body"), dict) and "metas" in res["body"]:
            res["metas"] = res["body"]["metas"]

    return res


def carregar_json_com_fallback_remoto(nome_arquivo: str, padrao: Any = None) -> Any:
    """
    Tenta carregar o arquivo JSON localmente (via Input Files da WEGnology).
    Se não for encontrado, faz fallback para download da URL pública oficial da WEGnology.
    """
    try:
        dados = carregar_json(nome_arquivo, padrao=None)
        if dados is not None:
            return dados
    except Exception:
        pass

    url = f"https://files.wnology.io/6a7df1ea72e58afcb00daed0/{nome_arquivo}"
    try:
        import urllib.request
        with urllib.request.urlopen(url, timeout=5) as resp:
            if resp.status == 200:
                import json
                return json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass
    return padrao


def avaliar_progresso_meta(consumo_atual_m3: Optional[float] = None, salvar: bool = True) -> Dict[str, Any]:
    config = carregar_config()

    # Processa se o contexto recebido contiver acao de notificacoes ou metas
    try:
        ctx_bruto = carregar_contexto() if "carregar_contexto" in globals() else {}
        ctx = extrair_contexto_unificado(ctx_bruto)
        if isinstance(ctx, dict) and ctx:
            # 1. Tratamento de preferências de Notificação
            if ctx.get("acao") == "salvar_notificacoes" or "notificacao_prazos" in ctx or "alerta_status" in ctx or "notificacoes" in ctx:
                notifs = ctx.get("notificacoes")
                alterou = False
                if isinstance(notifs, dict):
                    if "notificacao_prazos" in notifs:
                        config["notificacoes"]["notificacao_prazos"] = bool(notifs["notificacao_prazos"])
                        alterou = True
                    if "alerta_status" in notifs:
                        config["notificacoes"]["alerta_status"] = bool(notifs["alerta_status"])
                        alterou = True
                if "notificacao_prazos" in ctx:
                    config["notificacoes"]["notificacao_prazos"] = bool(ctx["notificacao_prazos"])
                    alterou = True
                if "alerta_status" in ctx:
                    config["notificacoes"]["alerta_status"] = bool(ctx["alerta_status"])
                    alterou = True

                pref_usr = {
                    "notificacao_prazos": bool(config["notificacoes"]["notificacao_prazos"]),
                    "alerta_status": bool(config["notificacoes"]["alerta_status"])
                }
                chaves_usr = []
                for campo_u in ("usuario", "nome_usuario", "email", "user_id"):
                    val_u = str(ctx.get(campo_u) or "").strip().lower()
                    if val_u:
                        chaves_usr.append(val_u)
                        if "@" in val_u:
                            chaves_usr.append(val_u.split("@")[0].strip())
                if isinstance(ctx.get("chaves_usuario"), list):
                    for cu in ctx["chaves_usuario"]:
                        if cu:
                            chaves_usr.append(str(cu).strip().lower())
                for cu in set(chaves_usr):
                    if cu:
                        config["notificacoes_usuarios"][cu] = dict(pref_usr)
                        alterou = True
                if alterou and salvar:
                    salvar_config(config)

            # 2. Definição / Criação de Metas via Contexto (suporta lote com múltiplas metas ou formato individual)
            lista_metas = []
            if isinstance(ctx.get("metas"), list):
                lista_metas.extend(ctx["metas"])
            elif isinstance(ctx.get("metas"), dict):
                lista_metas.extend(ctx["metas"].values())

            # Se não veio na lista 'metas', verifica se veio uma única meta no formato clássico
            if not lista_metas and (ctx.get("acao") in ("definir_meta", "definir_metas") or ctx.get("nome")) and ctx.get("valor") is not None:
                lista_metas.append(ctx)

            if lista_metas:
                periodo_global = str(ctx.get("periodo") or ctx.get("data") or datetime.now().strftime("%Y-%m")).strip()
                mes_ref_global = periodo_global[:7] if len(periodo_global) >= 7 else datetime.now().strftime("%Y-%m")
                desc_global = str(ctx.get("descricao") or "")

                houve_alteracao = False
                for item_m in lista_metas:
                    if not isinstance(item_m, dict):
                        continue
                    val_bruto = item_m.get("valor")
                    if val_bruto is None:
                        val_bruto = item_m.get("valor_meta") or item_m.get("valor-meta")
                    if val_bruto is None:
                        continue
                    try:
                        valor_num = float(val_bruto)
                    except (ValueError, TypeError):
                        continue
                    if valor_num <= 0:
                        continue

                    tipo_m = str(item_m.get("tipo") or item_m.get("tipo_meta") or item_m.get("tipo-meta") or "consumo-mensal").strip()
                    periodo_m = str(item_m.get("periodo") or item_m.get("periodo_meta") or item_m.get("periodo-meta") or periodo_global).strip()
                    mes_ref_m = str(item_m.get("mes_referencia") or item_m.get("mes-referencia") or periodo_m[:7] or mes_ref_global).strip()
                    eh_cons = tipo_m in TIPOS_CONSUMO

                    val_litros = None
                    if eh_cons:
                        if item_m.get("valor_litros") is not None:
                            try:
                                val_litros = float(item_m["valor_litros"])
                            except (ValueError, TypeError):
                                val_litros = valor_num * 1000.0 if valor_num <= 500 else valor_num
                        else:
                            val_litros = valor_num * 1000.0 if valor_num <= 500 else valor_num

                        if valor_num > 500:
                            valor_num = valor_num / 1000.0

                    nome_m = item_m.get("nome") or item_m.get("nome_meta") or item_m.get("nome-meta")
                    if not nome_m:
                        if eh_cons:
                            nome_m = "Meta de Consumo"
                        elif tipo_m == "gasto-maximo-mensal":
                            nome_m = "Gasto Máximo Mensal"
                        elif tipo_m == "economia-mensal":
                            nome_m = "Meta de Economia"
                        else:
                            nome_m = "Meta Mensal"

                    desc_m = str(item_m.get("descricao") or item_m.get("descricao_meta") or item_m.get("descricao-meta") or desc_global)

                    nova_meta_obj = {
                        "tipo": tipo_m,
                        "unidade": item_m.get("unidade") or ("L" if eh_cons else "R$"),
                        "nome": nome_m,
                        "valor": valor_num,
                        "valor_litros": val_litros,
                        "periodo": periodo_m,
                        "mes_referencia": mes_ref_m,
                        "data_criacao": datetime.now().strftime("%Y-%m-%d"),
                        "descricao": desc_m,
                        "status": "ativa"
                    }

                    if not isinstance(config.get("metas_ativas_por_tipo"), dict):
                        config["metas_ativas_por_tipo"] = {}
                    config["metas_ativas_por_tipo"][tipo_m] = nova_meta_obj

                    # Apenas metas de consumo físico viram meta_ativa
                    if eh_cons:
                        config["meta_ativa"] = nova_meta_obj

                    if not isinstance(config.get("metas_por_mes"), dict):
                        config["metas_por_mes"] = {}
                    reg_mes = config["metas_por_mes"].get(mes_ref_m)
                    if not isinstance(reg_mes, dict):
                        reg_mes = {}
                    if not isinstance(reg_mes.get("por_tipo"), dict):
                        reg_mes["por_tipo"] = {}
                    reg_mes["por_tipo"][tipo_m] = nova_meta_obj

                    if eh_cons:
                        reg_mes["nome"] = nova_meta_obj["nome"]
                        reg_mes["valor"] = nova_meta_obj["valor"]
                        reg_mes["valor_litros"] = val_litros
                        reg_mes["periodo"] = periodo_m
                        reg_mes["tipo"] = tipo_m
                    elif "valor" not in reg_mes:
                        reg_mes["nome"] = nova_meta_obj["nome"]
                        reg_mes["valor"] = nova_meta_obj["valor"]
                        reg_mes["periodo"] = periodo_m
                        reg_mes["tipo"] = tipo_m

                    config["metas_por_mes"][mes_ref_m] = reg_mes
                    houve_alteracao = True

                if houve_alteracao:
                    config["solicitacao_exclusao"] = None
                    if salvar:
                        salvar_config(config)
    except Exception:
        pass

    # Se o consumo não for informado, tenta ler consumo_mes.json ou conta.json
    if consumo_atual_m3 is None:
        try:
            consumo_mes = carregar_json_com_fallback_remoto("consumo_mes.json", padrao={})
            consumo_atual_m3 = float(consumo_mes.get("consumo_acumulado_mes_m3", 0.0))
        except Exception:
            try:
                dados_conta = carregar_json_com_fallback_remoto("conta.json", padrao=[])
                if isinstance(dados_conta, list) and len(dados_conta) > 0:
                    consumo_atual_m3 = float(dados_conta[-1].get("consumo_m3", 0.0))
                else:
                    consumo_atual_m3 = 0.0
            except Exception:
                consumo_atual_m3 = 0.0

    consumo_val = float(consumo_atual_m3 or 0.0)

    # Carrega tarifa e faturas para avaliação de metas financeiras
    tarifa_m3 = 59.60
    try:
        prev_ml = carregar_json_com_fallback_remoto("previsao_ml.json", padrao={})
        if prev_ml and "tarifa_m3" in prev_ml and float(prev_ml["tarifa_m3"]) > 0:
            tarifa_m3 = float(prev_ml["tarifa_m3"])
    except Exception:
        pass

    dados_contas = []
    try:
        dados_contas = carregar_json_com_fallback_remoto("conta.json", padrao=[])
        if not isinstance(dados_contas, list):
            dados_contas = []
    except Exception:
        dados_contas = []

    # Gasto atual em R$ (sempre calculado como consumo atual * tarifa)
    gasto_atual_reais = round(consumo_val * tarifa_m3, 2)

    # Economia atual em R$ (avaliação inteligente multivariável)
    candidatos_economia = []

    # 1. Economia em relação ao teto de gasto máximo estipulado
    meta_gasto = config.get("metas_ativas_por_tipo", {}).get("gasto-maximo-mensal")
    if meta_gasto and meta_gasto.get("valor"):
        lim_g = float(meta_gasto["valor"])
        if lim_g > gasto_atual_reais:
            candidatos_economia.append(round(lim_g - gasto_atual_reais, 2))

    # 2. Economia em relação à meta de consumo em m³ convertida para valor financeiro
    meta_cons = config.get("meta_ativa") or config.get("metas_ativas_por_tipo", {}).get("consumo-mensal")
    if meta_cons and meta_cons.get("valor"):
        lim_c = float(meta_cons["valor"])
        if lim_c > consumo_val:
            candidatos_economia.append(round((lim_c - consumo_val) * tarifa_m3, 2))

    # 3. Economia em relação à fatura do mês anterior
    if len(dados_contas) >= 2:
        penult_conta = dados_contas[-2]
        valor_penult = float(penult_conta.get("valor_total") or (float(penult_conta.get("consumo_m3", 0.0)) * tarifa_m3))
        if valor_penult > gasto_atual_reais:
            candidatos_economia.append(round(valor_penult - gasto_atual_reais, 2))

    # 4. Economia em relação à média histórica das faturas anteriores
    if len(dados_contas) >= 3:
        valores_hist = [float(c.get("valor_total") or (float(c.get("consumo_m3", 0.0)) * tarifa_m3)) for c in dados_contas[:-1]]
        if valores_hist:
            media_hist = sum(valores_hist) / len(valores_hist)
            if media_hist > gasto_atual_reais:
                candidatos_economia.append(round(media_hist - gasto_atual_reais, 2))

    economia_atual_reais = max(candidatos_economia) if candidatos_economia else 0.0

    # Avalia e enriquece CADA meta ativa por tipo com porcentagem atingida e valor atual
    metas_avaliadas = {}
    for tipo_k, meta_obj in config.get("metas_ativas_por_tipo", {}).items():
        if not isinstance(meta_obj, dict):
            continue
        m_item = dict(meta_obj)
        v_meta = float(m_item.get("valor", 0.0) or 0.0)

        if tipo_k in TIPOS_CONSUMO:
            pct_c = round((consumo_val / v_meta) * 100, 2) if v_meta > 0 else 0.0
            m_item["valor_atual"] = round(consumo_val * 1000.0, 1)
            m_item["valor_atual_m3"] = round(consumo_val, 2)
            m_item["porcentagem"] = pct_c
            m_item["percentual_atingido"] = pct_c
            m_item["saldo_restante_m3"] = round(v_meta - consumo_val, 2)
        elif tipo_k == "gasto-maximo-mensal":
            pct_g = round((gasto_atual_reais / v_meta) * 100, 2) if v_meta > 0 else 0.0
            m_item["valor_atual"] = round(gasto_atual_reais, 2)
            m_item["porcentagem"] = pct_g
            m_item["percentual_atingido"] = pct_g
            m_item["saldo_restante_reais"] = round(v_meta - gasto_atual_reais, 2)
        elif tipo_k == "economia-mensal":
            pct_e = round((economia_atual_reais / v_meta) * 100, 2) if v_meta > 0 else 0.0
            m_item["valor_atual"] = round(economia_atual_reais, 2)
            m_item["porcentagem"] = pct_e
            m_item["percentual_atingido"] = pct_e
            m_item["saldo_restante_reais"] = round(max(0.0, v_meta - economia_atual_reais), 2)

        metas_avaliadas[tipo_k] = m_item

    # Identifica meta de consumo ativa para avaliação física
    meta = config.get("meta_ativa")
    if not meta or meta.get("tipo") in TIPOS_FINANCEIROS:
        for tc in TIPOS_CONSUMO:
            if tc in config.get("metas_ativas_por_tipo", {}):
                meta = config["metas_ativas_por_tipo"][tc]
                break

    hoje = datetime.now()
    ultimo_dia_mes = calendar.monthrange(hoje.year, hoje.month)[1]
    dias_restantes = max(0, ultimo_dia_mes - hoje.day)

    conf_notif = config.get("notificacoes", {"notificacao_prazos": True, "alerta_status": True})
    permite_status = conf_notif.get("alerta_status", True)
    permite_prazos = conf_notif.get("notificacao_prazos", True)

    alertas_ativos = []

    if not meta or meta.get("tipo") in TIPOS_FINANCEIROS:
        situacao = "NORMAL"
        relatorio = {
            "meta_ativa": len(metas_avaliadas) > 0,
            "mensagem": "Nenhuma meta de consumo ativa configurada no momento.",
            "consumo_atual_m3": consumo_val,
            "gasto_atual_reais": gasto_atual_reais,
            "economia_atual_reais": economia_atual_reais,
            "tarifa_m3": tarifa_m3,
            "situacao": situacao,
            "metas_ativas_por_tipo": metas_avaliadas
        }
    else:
        limite = float(meta.get("valor", 1.0))
        porcentagem = round((consumo_val / limite) * 100, 2) if limite > 0 else 0.0
        saldo_restante = round(limite - consumo_val, 2)
        if porcentagem >= 100:
            situacao = "ESTOURADA"
        elif porcentagem >= 80:
            situacao = "ALERTA_80"
        else:
            situacao = "NORMAL"

        relatorio = {
            "meta_ativa": True,
            "meta_nome": meta.get("nome", "Meta de Consumo"),
            "tipo": meta.get("tipo", "consumo-mensal"),
            "limite_m3": limite,
            "consumo_atual_m3": consumo_val,
            "gasto_atual_reais": gasto_atual_reais,
            "economia_atual_reais": economia_atual_reais,
            "tarifa_m3": tarifa_m3,
            "percentual_atingido": porcentagem,
            "saldo_restante_m3": saldo_restante,
            "situacao": situacao,
            "periodo": meta.get("periodo", ""),
            "mes_referencia": meta.get("mes_referencia", str(meta.get("periodo", ""))[:7]),
            "metas_ativas_por_tipo": metas_avaliadas
        }

        # 1. Alerta de Status da Meta (80% ou Ultrapassada)
        if permite_status:
            if situacao == "ESTOURADA":
                alertas_ativos.append({
                    "id": "meta_estourada",
                    "tipo": "limite_estourado",
                    "severidade": "perigo",
                    "titulo": "Meta Ultrapassada!",
                    "mensagem": f"O consumo de {consumo_val:.2f} m³ ultrapassou a meta de {limite:.2f} m³ ({porcentagem:.1f}% atingido).",
                    "timestamp": hoje.isoformat()
                })
            elif situacao == "ALERTA_80":
                alertas_ativos.append({
                    "id": "meta_80",
                    "tipo": "alerta_80",
                    "severidade": "alerta",
                    "titulo": "Atenção: 80% da Meta Atingida",
                    "mensagem": f"O consumo atingiu {porcentagem:.1f}% da meta estabelecida ({consumo_val:.2f} m³ de {limite:.2f} m³).",
                    "timestamp": hoje.isoformat()
                })

    # 2. Alerta de Prazo Próximo (48h / <= 2 dias para o fechamento do mês)
    if permite_prazos and dias_restantes <= 2:
        msg_prazo = "Faltam menos de 24h para o encerramento do ciclo mensal da sua meta." if dias_restantes <= 1 else f"Faltam {dias_restantes} dias para o encerramento do ciclo mensal da sua meta."
        alertas_ativos.append({
            "id": "prazo_fim_mes",
            "tipo": "prazo_proximo",
            "severidade": "info",
            "titulo": "Prazo de Fechamento Próximo",
            "mensagem": msg_prazo,
            "timestamp": hoje.isoformat()
        })

    relatorio["alertas_ativos"] = alertas_ativos
    relatorio["notificacoes"] = conf_notif
    relatorio["notificacoes_config"] = conf_notif
    relatorio["notificacoes_usuarios"] = config.get("notificacoes_usuarios", {})
    relatorio["dias_restantes_mes"] = dias_restantes

    if salvar:
        salvar_config(config)
        salvar_json(NOME_ARQUIVO_PROGRESSO, relatorio)
    return relatorio


if __name__ == "__main__":
    avaliar_progresso_meta()
