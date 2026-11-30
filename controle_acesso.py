from __future__ import annotations

from pathlib import Path
from functools import lru_cache
import base64

import os
import time
from typing import Any

import streamlit as st
from supabase import Client, create_client

PROJECT_URL = "https://cuixazpxkvniqldmmnth.supabase.co"

MODULOS = {
    "indicadores": "Alimentar Indicadores",
    "historico": "Histórico",
    "equipes": "Gestão de Equipes",
    "carreira": "Plano de Carreira",
    "configuracoes": "Configurações",
}

PERFIS_PADRAO = {
    "ADMINISTRADOR": {
        modulo: {"ver": True, "editar": True} for modulo in MODULOS
    },
    "GESTOR": {
        "indicadores": {"ver": True, "editar": True},
        "historico": {"ver": True, "editar": False},
        "equipes": {"ver": True, "editar": True},
        "carreira": {"ver": True, "editar": True},
        "configuracoes": {"ver": False, "editar": False},
    },
    "OPERACIONAL": {
        "indicadores": {"ver": True, "editar": True},
        "historico": {"ver": True, "editar": False},
        "equipes": {"ver": False, "editar": False},
        "carreira": {"ver": False, "editar": False},
        "configuracoes": {"ver": False, "editar": False},
    },
    "CONSULTA": {
        "indicadores": {"ver": True, "editar": False},
        "historico": {"ver": True, "editar": False},
        "equipes": {"ver": False, "editar": False},
        "carreira": {"ver": False, "editar": False},
        "configuracoes": {"ver": False, "editar": False},
    },
    "PERSONALIZADO": {modulo: {"ver": False, "editar": False} for modulo in MODULOS},
}

SESSION_KEYS = (
    "acesso_access_token",
    "acesso_refresh_token",
    "acesso_user_id",
    "acesso_email",
    "acesso_perfil",
    "_acesso_cliente_cached",
    "_acesso_cliente_token",
    "_acesso_cliente_verificado_em",
    "_acesso_perfil_cache_user_id",
    "_acesso_perfil_verificado_em",
)

# Cache somente na sessão do navegador; nunca compartilhar o cliente
# autenticado entre usuários (st.cache_resource seria inseguro).
AUTH_VERIFY_SECONDS = 20.0
PERFIL_VERIFY_SECONDS = 15.0


def _secret(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name, default)
        if value is not None and str(value).strip():
            return str(value).strip().strip('"').strip("'")
    except Exception:
        pass
    value = os.getenv(name, default)
    return str(value or "").strip().strip('"').strip("'")


def criar_cliente_sessao() -> Client:
    url = _secret("SUPABASE_URL", PROJECT_URL)
    key = _secret("SUPABASE_KEY") or _secret("SUPABASE_ANON_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_URL/SUPABASE_KEY não configurados para autenticação.")
    return create_client(url, key)


def _salvar_tokens(response: Any) -> None:
    session = getattr(response, "session", None)
    user = getattr(response, "user", None)
    if session is not None:
        st.session_state.acesso_access_token = getattr(session, "access_token", "") or ""
        st.session_state.acesso_refresh_token = getattr(session, "refresh_token", "") or ""
    if user is not None:
        st.session_state.acesso_user_id = str(getattr(user, "id", "") or "")
        st.session_state.acesso_email = str(getattr(user, "email", "") or "")


def cliente_autenticado() -> Client | None:
    access_token = st.session_state.get("acesso_access_token")
    refresh_token = st.session_state.get("acesso_refresh_token")
    if not access_token or not refresh_token:
        return None

    # Na navegação comum (botões, abas, campos), st.session_state sobrevive
    # ao rerun. O cliente permanece isolado por sessão; não reabrimos três
    # conexões ao Supabase em cada clique. A validade é reverificada
    # periodicamente e os tokens renovados continuam sincronizados.
    agora = time.monotonic()
    cached = st.session_state.get("_acesso_cliente_cached")
    if (cached is not None
            and st.session_state.get("_acesso_cliente_token") == access_token
            and agora - float(st.session_state.get("_acesso_cliente_verificado_em") or 0) < AUTH_VERIFY_SECONDS):
        return cached
    try:
        client = cached if cached is not None else criar_cliente_sessao()
        response = client.auth.set_session(access_token, refresh_token)
        _salvar_tokens(response)
        verified = client.auth.get_user()
        user = getattr(verified, "user", None)
        if user is None:
            raise RuntimeError("Sessão não validada.")
        st.session_state.acesso_user_id = str(getattr(user, "id", "") or "")
        st.session_state.acesso_email = str(getattr(user, "email", "") or "")
        st.session_state["_acesso_cliente_cached"] = client
        st.session_state["_acesso_cliente_token"] = st.session_state.get("acesso_access_token")
        st.session_state["_acesso_cliente_verificado_em"] = agora
        return client
    except Exception:
        limpar_sessao()
        return None


def autenticar(email: str, senha: str) -> tuple[Client | None, str | None]:
    try:
        client = criar_cliente_sessao()
        response = client.auth.sign_in_with_password({"email": email.strip(), "password": senha})
        _salvar_tokens(response)
        verified = client.auth.get_user()
        user = getattr(verified, "user", None)
        if user is None:
            raise RuntimeError("Usuário não validado pelo Supabase Auth.")
        st.session_state.acesso_user_id = str(getattr(user, "id", "") or "")
        st.session_state.acesso_email = str(getattr(user, "email", "") or "")
        st.session_state["_acesso_cliente_cached"] = client
        st.session_state["_acesso_cliente_token"] = st.session_state.get("acesso_access_token")
        st.session_state["_acesso_cliente_verificado_em"] = time.monotonic()
        return client, None
    except Exception as exc:
        limpar_sessao()
        return None, str(exc)


def solicitar_acesso(nome: str, email: str, senha: str) -> tuple[bool, str]:
    try:
        client = criar_cliente_sessao()
        response = client.auth.sign_up(
            {
                "email": email.strip(),
                "password": senha,
                "options": {"data": {"nome": nome.strip()}},
            }
        )
        session = getattr(response, "session", None)
        if session is None:
            return True, "Cadastro criado. Confirme o e-mail e depois faça login para solicitar a liberação."
        _salvar_tokens(response)
        perfil = obter_ou_criar_perfil(client, nome_padrao=nome)
        if perfil:
            return True, "Cadastro criado. A solicitação de acesso foi enviada ao administrador."
        return True, "Cadastro criado. Faça login novamente para concluir a solicitação de acesso."
    except Exception as exc:
        return False, str(exc)


def obter_ou_criar_perfil(client: Client, nome_padrao: str = "") -> dict[str, Any] | None:
    user_id = str(st.session_state.get("acesso_user_id") or "")
    email = str(st.session_state.get("acesso_email") or "")
    if not user_id or not email:
        return None

    atual = time.monotonic()
    perfil_cache = st.session_state.get("acesso_perfil")
    if (isinstance(perfil_cache, dict)
            and st.session_state.get("_acesso_perfil_cache_user_id") == user_id
            and atual - float(st.session_state.get("_acesso_perfil_verificado_em") or 0) < PERFIL_VERIFY_SECONDS):
        return perfil_cache

    result = (
        client.table("almox_usuarios_acesso")
        .select("user_id,email,nome,perfil,ativo,permissoes")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    rows = result.data or []
    if rows:
        perfil = rows[0]
        st.session_state.acesso_perfil = perfil
        st.session_state["_acesso_perfil_cache_user_id"] = user_id
        st.session_state["_acesso_perfil_verificado_em"] = atual
        return perfil

    nome = (nome_padrao or email.split("@", 1)[0]).strip()
    payload = {
        "user_id": user_id,
        "email": email,
        "nome": nome,
        "perfil": "PENDENTE",
        "ativo": False,
        "permissoes": {},
    }
    try:
        created = client.table("almox_usuarios_acesso").insert(payload).execute()
        rows = created.data or []
        perfil = rows[0] if rows else payload
        st.session_state.acesso_perfil = perfil
        st.session_state["_acesso_perfil_cache_user_id"] = user_id
        st.session_state["_acesso_perfil_verificado_em"] = atual
        return perfil
    except Exception:
        return None


def permissao(perfil: dict[str, Any] | None, modulo: str, acao: str = "ver") -> bool:
    if not perfil or not perfil.get("ativo"):
        return False
    if str(perfil.get("perfil") or "").upper() == "ADMINISTRADOR":
        return True
    permissoes = perfil.get("permissoes") or {}
    item = permissoes.get(modulo) or {}
    return bool(item.get(acao, False))


def modulos_visiveis(perfil: dict[str, Any] | None) -> list[str]:
    return [modulo for modulo in MODULOS if permissao(perfil, modulo, "ver")]


def limpar_sessao() -> None:
    for key in SESSION_KEYS:
        st.session_state.pop(key, None)



_ASSETS_LOGIN = Path(__file__).resolve().parent / "login_assets"


@lru_cache(maxsize=2)
def _asset_login_b64(filename: str) -> str:
    try:
        return base64.b64encode((_ASSETS_LOGIN / filename).read_bytes()).decode("ascii")
    except OSError:
        return ""


def carregar_imagem_login() -> str:
    """Mesmo SVG oficial homologado no MRP, servido localmente."""
    raw = _asset_login_b64("setta-logo-oficial.svg")
    return "data:image/svg+xml;base64," + raw if raw else ""


def render_login() -> tuple[Client | None, dict[str, Any] | None]:
    client = cliente_autenticado()
    if client is not None:
        perfil = obter_ou_criar_perfil(client)
        if perfil and perfil.get("ativo"):
            return client, perfil
        st.warning("Seu acesso está aguardando liberação do administrador.")
        if st.button("Sair", key="acesso_logout_pendente"):
            limpar_sessao()
            st.rerun()
        st.stop()

    # SVG e fonte oficiais idênticos aos usados pelo MRP.
    image = carregar_imagem_login()
    font = _asset_login_b64("outfit-latin.woff2")

    image_html = (
        f'<div class="setta-login-image"><img src="{image}" alt="SETTA" /></div>'
        if image
        else '<div class="setta-login-image setta-login-image-empty"><div>Setta</div></div>'
    )

    st.markdown(
        f"""
        <style>
          @font-face {{
            font-family:Outfit;
            src:url(data:font/woff2;base64,{font}) format("woff2");
            font-style:normal;
            font-weight:100 900;
            font-display:swap;
          }}
          body:has(.setta-login-wrap) :is(.stApp,[data-testid="stMain"],[data-testid="stMainBlockContainer"]) {{
            background:#f0f0f0 !important; color:#333333 !important;
          }}
          .setta-login-title, .st-key-gestao_login_fields :is(p,label,input,button) {{
            font-family:Outfit,"Source Sans Pro",system-ui,sans-serif !important;
          }}
          [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stSidebar"] {{ display:none !important; }}
          .block-container {{ max-width:100% !important; min-height:100vh !important; height:100vh !important; padding:0 !important; margin:0 !important; position:relative !important; overflow:hidden !important; }}

          /* PROPORÇÕES IDÊNTICAS AO LOGIN DO MRP */
          .setta-login-wrap {{
            position:fixed !important;
            left:50% !important;
            top:50% !important;
            transform:translate(-50%,-50%) !important;
            width:min(400px,calc(100vw - 28px)) !important;
            height:500px !important;
            margin:0 !important;
            padding:0 !important;
            box-sizing:border-box !important;
            background:#fff !important;
            border:1px solid #dbe3eb !important;
            border-radius:16px !important;
            box-shadow:0 10px 30px rgba(15,23,42,.09) !important;
            overflow:visible !important;
            z-index:10 !important;
          }}

          .setta-login-image {{
            width:100% !important;
            height:140px !important;
            transform:none !important;
            overflow:hidden !important;
            background:transparent !important;
            display:flex !important;
            align-items:center !important;
            justify-content:center !important;
            padding:18px 28px 4px !important;
            box-sizing:border-box !important;
          }}
          .setta-login-image img {{
            width:auto !important;
            height:auto !important;
            max-width:220px !important;
            max-height:82px !important;
            object-fit:contain !important;
            object-position:center !important;
            display:block !important;
          }}
          .setta-login-image-empty {{
            display:flex !important;
            align-items:center !important;
            justify-content:center !important;
          }}
          .setta-login-image-empty div {{
            font-size:3.4rem !important;
            font-weight:850 !important;
            font-style:italic !important;
            line-height:1 !important;
            color:#111 !important;
          }}

          .setta-login-heading {{
            width:100% !important;
            height:66px !important;
            transform:none !important;
            margin:0 !important;
            padding:0 28px !important;
            box-sizing:border-box !important;
            display:flex !important;
            align-items:flex-start !important;
            justify-content:center !important;
            text-align:center !important;
          }}
          .setta-login-title {{
            color:#111 !important;
            font-size:18px !important;
            line-height:24px !important;
            font-weight:800 !important;
            margin:0 !important;
            padding:0 !important;
            text-align:center !important;
          }}

          div[data-testid="InputInstructions"],
          div[data-testid="stTextInput"] div[data-testid="InputInstructions"] {{
            display:none !important;
          }}

          .st-key-gestao_login_fields {{
            position:fixed !important;
            left:50% !important;
            top:calc(50% + 60px) !important;
            transform:translate(-50%,-50%) !important;
            width:min(300px,calc(100vw - 68px)) !important;
            height:auto !important;
            margin:0 !important;
            padding:0 !important;
            box-sizing:border-box !important;
            background:transparent !important;
            border:0 !important;
            border-radius:0 !important;
            box-shadow:none !important;
            z-index:20 !important;
          }}
          .st-key-gestao_login_fields label {{
            color:#202020 !important;
            font-size:12px !important;
            line-height:17px !important;
            font-weight:650 !important;
            margin-bottom:5px !important;
          }}
          .st-key-gestao_login_fields [data-testid="stTextInput"] {{
            width:100% !important;
            margin-bottom:3px !important;
          }}

          .st-key-gestao_login_fields [data-baseweb="input"] {{
            width:100% !important;
            height:35px !important;
            min-height:35px !important;
            display:flex !important;
            align-items:center !important;
            box-sizing:border-box !important;
            border:1px solid #94a3b8 !important;
            border-radius:8px !important;
            background:#f0f2f6 !important;
            box-shadow:none !important;
            overflow:hidden !important;
            color:#202020 !important;
          }}
          .st-key-gestao_login_fields [data-baseweb="input"]:focus-within {{
            outline:2px solid #315983 !important;
            outline-offset:1px !important;
          }}
          .st-key-gestao_login_fields [data-baseweb="base-input"] {{
            width:100% !important;
            height:35px !important;
            min-height:35px !important;
            border:0 !important;
            outline:0 !important;
            box-shadow:none !important;
            background:#f0f2f6 !important;
            color:#202020 !important;
          }}
          .st-key-gestao_login_fields [data-baseweb="input"] > div {{
            height:35px !important;
            min-height:35px !important;
            display:flex !important;
            align-items:center !important;
            box-sizing:border-box !important;
            background:#f0f2f6 !important;
            color:#202020 !important;
          }}
          .st-key-gestao_login_fields input {{
            width:100% !important;
            height:35px !important;
            min-height:35px !important;
            line-height:normal !important;
            padding:0 12px !important;
            margin:0 !important;
            box-sizing:border-box !important;
            border:0 !important;
            outline:none !important;
            box-shadow:none !important;
            border-radius:8px !important;
            background:#f0f2f6 !important;
            color:#202020 !important;
            -webkit-text-fill-color:#202020 !important;
            font-size:13px !important;
          }}
          .st-key-gestao_login_fields [data-testid="stTextInput"] [data-baseweb="input"] button {{
            width:38px !important;
            min-width:38px !important;
            height:35px !important;
            min-height:35px !important;
            flex:0 0 38px !important;
            margin:0 !important;
            padding:0 !important;
            position:static !important;
            top:auto !important;
            border:0 !important;
            border-radius:0 !important;
            background:transparent !important;
            color:#050505 !important;
            box-shadow:none !important;
            display:flex !important;
            align-items:center !important;
            justify-content:center !important;
            box-sizing:border-box !important;
          }}
          .st-key-gestao_login_fields [data-testid="stTextInput"] [data-baseweb="input"] button:hover {{
            background:transparent !important;
            border:0 !important;
            color:#050505 !important;
          }}
          .st-key-gestao_login_fields [data-testid="stTextInput"] [data-baseweb="input"] button svg {{
            width:17px !important;
            height:17px !important;
            margin:0 !important;
            display:block !important;
          }}
          .st-key-gestao_login_fields input::placeholder {{
            color:#656565 !important;
            opacity:1 !important;
          }}
          .st-key-gestao_login_fields input:focus {{
            outline:none !important;
            border:0 !important;
            box-shadow:none !important;
            background:#f0f2f6 !important;
            color:#202020 !important;
            -webkit-text-fill-color:#202020 !important;
          }}
          .st-key-gestao_login_fields input:-webkit-autofill,
          .st-key-gestao_login_fields input:-webkit-autofill:hover,
          .st-key-gestao_login_fields input:-webkit-autofill:focus {{
            -webkit-box-shadow:0 0 0 1000px #f0f2f6 inset !important;
            -webkit-text-fill-color:#202020 !important;
          }}

          .st-key-gestao_login_fields [data-testid="stButton"] button {{
            position:static !important;
            width:100% !important;
            height:50px !important;
            min-height:50px !important;
            margin:10px 0 0 !important;
            padding:0 !important;
            box-sizing:border-box !important;
            border-radius:10px !important;
            background:#ffbb00 !important;
            border:1px solid #ffbb00 !important;
            color:#333333 !important;
            font-size:13px !important;
            font-weight:750 !important;
            display:flex !important;
            align-items:center !important;
            justify-content:center !important;
          }}
          .st-key-gestao_login_fields [data-testid="stButton"] button:hover {{
            background:#f0af00 !important;
            border-color:#f0af00 !important;
          }}
          .st-key-gestao_login_fields [data-testid="stButton"] button p {{
            color:inherit !important;
          }}
          .st-key-gestao_login_fields [data-testid="stButton"] button:focus-visible {{
            outline:2px solid #333333 !important;
            outline-offset:2px !important;
          }}

          div[data-testid="stAlert"] {{
            position:fixed !important;
            left:50% !important;
            top:calc(50% + 270px) !important;
            transform:translateX(-50%) !important;
            width:min(400px,calc(100vw - 28px)) !important;
            box-sizing:border-box !important;
            z-index:30 !important;
          }}

          @media (max-width:480px) {{
            .setta-login-wrap {{
              width:min(360px,calc(100vw - 20px)) !important;
              height:500px !important;
            }}
            .st-key-gestao_login_fields {{
              width:min(312px,calc(100vw - 56px)) !important;
            }}
            div[data-testid="stAlert"] {{
              width:min(360px,calc(100vw - 20px)) !important;
            }}
          }}
        </style>
        <div class="setta-login-wrap">
          {image_html}
          <div class="setta-login-heading">
            <div class="setta-login-title">GESTÃO OPERACIONAL | SETTA</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # O Streamlit agrupa widgets de st.form em uma atualização única. Alguns
    # gerenciadores de senhas preenchem o DOM sem sincronizar os dois valores
    # com o estado desse formulário. Usar inputs nativos independentes
    # mantém a sincronização por campo, sem interceptar nem persistir senhas.
    # autocomplete é um indicativo ao navegador; o usuário decide se salva.
    with st.container(key="gestao_login_fields"):
        email = st.text_input(
            "Usuário", placeholder="Digite seu usuário",
            key="acesso_email_login", autocomplete="username",
        )
        senha = st.text_input(
            "Senha", type="password", placeholder="Digite sua senha",
            key="acesso_senha_login", autocomplete="current-password",
        )
        entrar = st.button("ENTRAR", use_container_width=True, key="gestao_login_submit")

    if entrar:
        client, erro = autenticar(email, senha)
        if erro:
            st.error("Não foi possível entrar. Verifique usuário e senha.")
        elif client is not None:
            obter_ou_criar_perfil(client)
            st.rerun()

    st.stop()

def _normalizar_permissoes(perfil_nome: str, atual: dict[str, Any] | None = None) -> dict[str, Any]:
    perfil_nome = str(perfil_nome or "PERSONALIZADO").upper()
    if perfil_nome in PERFIS_PADRAO and perfil_nome != "PERSONALIZADO":
        return {k: dict(v) for k, v in PERFIS_PADRAO[perfil_nome].items()}
    atual = atual or {}
    return {
        modulo: {
            "ver": bool((atual.get(modulo) or {}).get("ver", False)),
            "editar": bool((atual.get(modulo) or {}).get("editar", False)),
        }
        for modulo in MODULOS
    }



def convidar_usuario(
    client: Client,
    nome: str,
    email: str,
    perfil: str,
    ativo: bool,
    permissoes: dict[str, Any],
) -> tuple[bool, str]:
    try:
        access_token = str(st.session_state.get("acesso_access_token") or "")
        if not access_token:
            return False, "Sua sessão expirou. Entre novamente antes de criar um usuário."

        response = client.functions.invoke(
            "almox-convidar-usuario",
            invoke_options={
                "headers": {"Authorization": f"Bearer {access_token}"},
                "body": {
                    "nome": nome.strip(),
                    "email": email.strip().lower(),
                    "perfil": perfil,
                    "ativo": bool(ativo),
                    "permissoes": permissoes,
                },
            },
        )

        data = getattr(response, "data", response)
        if isinstance(data, bytes):
            import json
            data = json.loads(data.decode("utf-8"))
        elif isinstance(data, str):
            import json
            data = json.loads(data)

        if isinstance(data, dict):
            if data.get("ok"):
                return True, str(data.get("message") or "Convite enviado com sucesso.")
            if data.get("error"):
                return False, str(data.get("error"))
        return True, "Convite enviado com sucesso."
    except Exception as exc:
        mensagem = str(exc)
        if "already" in mensagem.lower() and "registered" in mensagem.lower():
            mensagem = "Este e-mail já possui uma conta no Supabase Auth. Ajuste as permissões dele na lista de usuários."
        return False, mensagem

def render_admin_usuarios(client: Client, perfil_logado: dict[str, Any]) -> None:
    if str(perfil_logado.get("perfil") or "").upper() != "ADMINISTRADOR":
        st.error("Apenas administradores podem gerenciar usuários e acessos.")
        return

    st.markdown("### Usuários e Acessos")
    st.caption("Crie novos acessos e defina o perfil e as permissões de cada usuário neste aplicativo.")

    with st.expander("+ NOVO USUÁRIO", expanded=False):
        st.caption("O usuário receberá um convite por e-mail para ativar a conta no Supabase Auth.")
        with st.form("form_novo_usuario_gestao", clear_on_submit=True):
            c_nome, c_email = st.columns(2)
            with c_nome:
                novo_nome = st.text_input("Nome", key="novo_usuario_nome")
            with c_email:
                novo_email = st.text_input("E-mail", key="novo_usuario_email")

            novo_perfil = st.selectbox(
                "Perfil",
                ["ADMINISTRADOR", "GESTOR", "OPERACIONAL", "CONSULTA", "PERSONALIZADO"],
                index=2,
                key="novo_usuario_perfil",
            )
            novo_ativo = st.toggle(
                "Liberar acesso assim que o convite for aceito",
                value=True,
                key="novo_usuario_ativo",
            )

            if novo_perfil == "PERSONALIZADO":
                st.markdown("**Permissões por aba**")
                novas_permissoes = {}
                for modulo, rotulo in MODULOS.items():
                    c1, c2, c3 = st.columns([2.2, 1, 1])
                    with c1:
                        st.write(rotulo)
                    with c2:
                        ver = st.checkbox("Visualizar", key=f"novo_{modulo}_ver")
                    with c3:
                        editar = st.checkbox("Editar", key=f"novo_{modulo}_editar")
                    if editar:
                        ver = True
                    novas_permissoes[modulo] = {"ver": bool(ver), "editar": bool(editar)}
            else:
                novas_permissoes = _normalizar_permissoes(novo_perfil)
                st.caption("As permissões padrão desse perfil serão aplicadas automaticamente.")

            enviar_convite = st.form_submit_button(
                "ENVIAR CONVITE",
                use_container_width=True,
                type="primary",
            )

        if enviar_convite:
            if not novo_nome.strip():
                st.error("Informe o nome do usuário.")
            elif "@" not in novo_email or "." not in novo_email.split("@")[-1]:
                st.error("Informe um e-mail válido.")
            else:
                ok, mensagem = convidar_usuario(
                    client,
                    novo_nome,
                    novo_email,
                    novo_perfil,
                    novo_ativo,
                    novas_permissoes,
                )
                if ok:
                    st.success(mensagem)
                    st.rerun()
                else:
                    st.error(f"Não foi possível criar o usuário: {mensagem}")

    st.markdown("#### Usuários cadastrados")

    response = (
        client.table("almox_usuarios_acesso")
        .select("user_id,email,nome,perfil,ativo,permissoes,criado_em,atualizado_em")
        .order("criado_em", desc=False)
        .execute()
    )
    usuarios = response.data or []
    if not usuarios:
        st.info("Nenhum usuário cadastrado.")
        return

    for idx, usuario in enumerate(usuarios):
        titulo = usuario.get("nome") or usuario.get("email") or "Usuário"
        situacao = "ATIVO" if usuario.get("ativo") else "PENDENTE / BLOQUEADO"
        with st.expander(f"{titulo} · {situacao}", expanded=not bool(usuario.get("ativo"))):
            st.caption(usuario.get("email") or "")
            key_base = f"usr_{usuario.get('user_id')}_{idx}"

            perfil_atual = str(usuario.get("perfil") or "PENDENTE").upper()
            opcoes = ["ADMINISTRADOR", "GESTOR", "OPERACIONAL", "CONSULTA", "PERSONALIZADO"]
            if perfil_atual not in opcoes:
                perfil_atual = "CONSULTA"
            perfil_escolhido = st.selectbox(
                "Perfil",
                opcoes,
                index=opcoes.index(perfil_atual),
                key=f"{key_base}_perfil",
            )
            ativo = st.toggle("Acesso ativo", value=bool(usuario.get("ativo")), key=f"{key_base}_ativo")

            base = _normalizar_permissoes(
                perfil_escolhido,
                usuario.get("permissoes") if perfil_escolhido == "PERSONALIZADO" else None,
            )
            permissoes = {}
            st.markdown("**Permissões por aba**")
            for modulo, rotulo in MODULOS.items():
                c1, c2, c3 = st.columns([2.2, 1, 1])
                with c1:
                    st.write(rotulo)
                with c2:
                    ver = st.checkbox(
                        "Visualizar",
                        value=bool((base.get(modulo) or {}).get("ver")),
                        key=f"{key_base}_{modulo}_ver",
                        disabled=perfil_escolhido != "PERSONALIZADO",
                    )
                with c3:
                    editar = st.checkbox(
                        "Editar",
                        value=bool((base.get(modulo) or {}).get("editar")),
                        key=f"{key_base}_{modulo}_editar",
                        disabled=perfil_escolhido != "PERSONALIZADO",
                    )
                if editar:
                    ver = True
                permissoes[modulo] = {"ver": bool(ver), "editar": bool(editar)}

            if perfil_escolhido != "PERSONALIZADO":
                permissoes = _normalizar_permissoes(perfil_escolhido)

            if st.button("Salvar acesso", key=f"{key_base}_salvar", type="primary"):
                client.table("almox_usuarios_acesso").update(
                    {
                        "perfil": perfil_escolhido,
                        "ativo": ativo,
                        "permissoes": permissoes,
                    }
                ).eq("user_id", usuario.get("user_id")).execute()
                st.success("Permissões atualizadas.")
                st.rerun()


def render_usuario_sidebar(perfil: dict[str, Any]) -> None:
    nome = perfil.get("nome") or perfil.get("email") or "Usuário"
    perfil_nome = str(perfil.get("perfil") or "").replace("_", " ")
    st.markdown(
        f"<div style='margin:8px 4px 12px;padding:10px;border:1px solid #2c3933;border-radius:10px;'>"
        f"<div style='font-size:12px;font-weight:800'>{nome}</div>"
        f"<div style='font-size:10px;color:#9aa39f;margin-top:3px'>{perfil_nome}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    if st.button("Sair", key="acesso_logout_sidebar", use_container_width=True):
        limpar_sessao()
        st.rerun()
