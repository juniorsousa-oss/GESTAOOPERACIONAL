from pathlib import Path
# DEPLOY_VERSION: login-mrp-1to1-v2
import importlib
import sys
import re

# Não descartar e reimportar todos os módulos em cada rerun.
# Streamlit reexecuta o arquivo principal a cada clique. Reimportar 8 módulos
# em toda interação causava travamentos perceptíveis, especialmente no painel.
# Só invalidamos o módulo se seu arquivo realmente mudou em disco.
# Borda de publicação: recarregar dependências antes de seus importadores.
# Uma revisão explícita corrige processos que haviam registrado o mtime novo
# quando ainda tinham o módulo antigo em memória.
_SETTA_PRESENTATION_REVISION = "fechamento-marca-v1"
_SETTA_PRESENTATION_MODULES = frozenset({
    "ui_refinements", "gestao_shell", "indicadores_pdf",
    "indicadores_acuracia", "indicadores_dashboard",
})
for _module_name in (
    "ui_refinements",
    "gestao_shell",
    "indicadores_pdf",
    "indicadores_regras",
    "indicadores_api",
    "indicadores_historico",
    "otif_atualizacao",
    "indicadores_entregas_v2",
    "indicadores_acuracia",
    "controle_acesso",
    "indicadores_dashboard",
):
    _module = sys.modules.get(_module_name)
    if _module is None:
        continue
    _path = getattr(_module, "__file__", None)
    if not _path:
        continue
    try:
        _modificado_em = Path(_path).stat().st_mtime_ns
    except OSError:
        continue
    _carregado_em = getattr(_module, "_setta_mtime_ns", None)
    _revisao_esperada = (_SETTA_PRESENTATION_REVISION if _module_name in _SETTA_PRESENTATION_MODULES else None)
    _revisao_carregada = getattr(_module, "_setta_presentacao_rev", None)
    if (_carregado_em is not None and _carregado_em != _modificado_em) or (
        _carregado_em is not None and _revisao_esperada is not None and _revisao_carregada != _revisao_esperada
    ):
        importlib.invalidate_caches()
        _module = importlib.reload(_module)
    _module._setta_mtime_ns = _modificado_em
    if _revisao_esperada is not None:
        _module._setta_presentacao_rev = _revisao_esperada

# Executa a versão original do aplicativo aplicando otimizações e camadas de
# controle de acesso sem reescrever a base funcional preservada.
_original = Path(__file__).with_name("streamlit_app_original.py")
_source = _original.read_text(encoding="utf-8")

# -----------------------------------------------------------------------------
# Controle de acesso
# O mesmo usuário do Supabase Auth pode ser reutilizado em vários aplicativos.
# As permissões abaixo são específicas do Gestão Operacional.
# -----------------------------------------------------------------------------
_import_anchor = "from indicadores_dashboard import render_indicadores\n"
_access_import = (
    "from controle_acesso import render_login, permissao, render_admin_usuarios, render_usuario_sidebar\n"
    "from setta_visual import centralized_page_icon\n"
    "from ui_refinements import apply_ui_refinements\n"
)
if _import_anchor not in _source:
    raise RuntimeError("Ponto de importação do controle de acesso não encontrado.")
_source = _source.replace(_import_anchor, _import_anchor + _access_import, 1)

_page_config_anchor = (
    'st.set_page_config(page_title="GESTÃO | SETTA", page_icon="assets/mrp_setta_icon.png", '
    'layout="wide", initial_sidebar_state="expanded")\n'
)
if _page_config_anchor not in _source:
    raise RuntimeError("Configuração principal do Streamlit não encontrada.")
_page_config_login = 'st.set_page_config(page_title="GESTÃO | SETTA", page_icon=centralized_page_icon(), layout="wide", initial_sidebar_state="collapsed")\n'
_source = _source.replace(
    _page_config_anchor,
    _page_config_login + "\n_acesso_client,_acesso_perfil=render_login()\n",
    1,
)

_old_paginas = 'paginas_ids=["indicadores","historico","equipes","configuracoes"]'
_new_paginas = (
    'paginas_ids=[_id for _id in ["indicadores","historico","equipes","configuracoes"] '
    'if permissao(_acesso_perfil,_id,"ver")]'
)
if _old_paginas not in _source:
    raise RuntimeError("Lista de páginas do menu não encontrada.")
_source = _source.replace(_old_paginas, _new_paginas, 1)

_old_carreira = 'if st.session_state.pagina=="carreira":st.session_state.pagina="equipes"\nwith st.sidebar:'
_new_carreira = '''if st.session_state.pagina in ("carreira","dashboard"):st.session_state.pagina="equipes"
if not paginas_ids:
    st.error("Seu usuário não possui nenhuma aba liberada neste aplicativo.")
    st.stop()
if st.session_state.pagina not in paginas_ids:
    st.session_state.pagina=paginas_ids[0]
with st.sidebar:'''
if _old_carreira not in _source:
    raise RuntimeError("Ponto de inicialização do menu lateral não encontrado.")
_source = _source.replace(_old_carreira, _new_carreira, 1)

_sidebar_nav_anchor = '    render_sidebar_navigation(st, pages=paginas_ids, labels={_id:txt("menu_"+_id) for _id in paginas_ids})\n'
if _sidebar_nav_anchor not in _source:
    raise RuntimeError("Ponto da conta no menu lateral não encontrado.")
_source = _source.replace(
    _sidebar_nav_anchor,
    _sidebar_nav_anchor + '    with st.container(key="gestao_sidebar_account"):\n'
    '        render_usuario_sidebar(_acesso_perfil)\n'
    "        st.caption(txt('rodape_linha1') + ' · ' + txt('rodape_linha2'))\n",
    1,
)

# O Streamlit pode servir o entrypoint anterior até o próximo rerun.
# Aceite ambas as assinaturas no intervalo de atualização da aplicação.
for _workspace_args in ("period=competencia_atual, logo=logo_atual", "period=competencia_atual"):
    _workspace_account_anchor = _workspace_args + ")"
    if _workspace_account_anchor in _source:
        _source = _source.replace(_workspace_account_anchor, _workspace_args + ", account=_acesso_perfil)", 1)
        break
else:
    raise RuntimeError("Ponto da conta no cabeçalho não encontrado.")

_pagina_anchor = "pagina=st.session_state.pagina\n"
_pagina_guard = '''pagina=st.session_state.pagina
if not permissao(_acesso_perfil,pagina,"ver"):
    st.error("Você não possui permissão para acessar esta área.")
    st.stop()
'''
if _pagina_anchor not in _source:
    raise RuntimeError("Ponto de seleção da página não encontrado.")
_source = _source.replace(_pagina_anchor, _pagina_guard, 1)

# Rodar a parcial automática só para uma sessão com permissão de editar indicadores.
_otif_anchor = '    render_indicadores(indicadores)\n'
if _otif_anchor not in _source:
    raise RuntimeError("Painel de indicadores não encontrado.")
_source = _source.replace(
    _otif_anchor,
    '    if permissao(_acesso_perfil,"indicadores","editar"):\n'
    '        from indicadores_entregas_v2 import render_sincronizacao_otif\n'
    '        render_sincronizacao_otif(indicadores_dashboard_atuais.clear)\n'
    + _otif_anchor,
    1,
)


_config_anchor = '''elif pagina=="configuracoes":
    st.markdown(f'<div class="section">{txt("secao_configuracoes")}</div>',unsafe_allow_html=True);st.write("As configurações ficam salvas no Supabase e são carregadas novamente quando o aplicativo abre.")
'''
_config_replacement = '''elif pagina=="configuracoes":
    st.markdown(f'<div class="section">{txt("secao_configuracoes")}</div>',unsafe_allow_html=True);st.write("As configurações ficam salvas no Supabase e são carregadas novamente quando o aplicativo abre.")
    if str((_acesso_perfil or {}).get("perfil") or "").upper()=="ADMINISTRADOR":
        render_admin_usuarios(_acesso_client,_acesso_perfil)
        st.markdown("---")
'''
if _config_anchor not in _source:
    raise RuntimeError("Tela de configurações não encontrada para integração de usuários.")
_source = _source.replace(_config_anchor, _config_replacement, 1)

# Acabamento visual carregado após o CSS original para preservar o estilo próprio.
_ui_anchor = '@st.cache_data(ttl=120,show_spinner=False)\ndef rows('
if _ui_anchor not in _source:
    raise RuntimeError("Ponto de aplicação dos refinamentos visuais não encontrado.")
_source = _source.replace(
    _ui_anchor,
    'apply_ui_refinements(st, primary=PRIMARY, light=IS_LIGHT)\n\n' + _ui_anchor,
    1,
)

# -----------------------------------------------------------------------------
# Fotos de colaboradores
# Antes a tela de equipes fazia SELECT * e transferia cerca de 20 MB de fotos
# Base64 em cada leitura. Agora a listagem usa somente thumbnails pequenas.
# Para registros antigos ainda sem thumbnail, ela é criada automaticamente na
# primeira visualização e passa a ser reutilizada nas próximas consultas.
# -----------------------------------------------------------------------------
_photo_block = re.compile(
    r"def df\(data\):return pd\.DataFrame\(data\) if data else pd\.DataFrame\(\)\n\n"
    r"def foto_html\(c,tamanho=72\):\n"
    r".*?\n"
    r"def nome_curto\(nome\):",
    re.S,
)

_photo_replacement = '''def df(data):return pd.DataFrame(data) if data else pd.DataFrame()

def criar_thumb_base64(raw,max_px=180):
    if not raw:return ""
    try:
        imagem=Image.open(BytesIO(raw)).convert("RGB")
        imagem.thumbnail((max_px,max_px))
        saida=BytesIO()
        imagem.save(saida,format="JPEG",quality=72,optimize=True)
        return base64.b64encode(saida.getvalue()).decode("ascii")
    except Exception:
        return ""

@st.cache_data(ttl=86400,show_spinner=False)
def carregar_foto_visual(colaborador_id,atualizado_em=""):
    try:
        resultado=get_client().table("almox_colaboradores").select("foto_base64,foto_mime").eq("id",colaborador_id).limit(1).execute()
        if not resultado.data:return "", "image/jpeg"
        registro=resultado.data[0]
        original=registro.get("foto_base64") or ""
        mime=registro.get("foto_mime") or "image/jpeg"
        if not original:return "", mime
        try:
            thumb=criar_thumb_base64(base64.b64decode(original))
        except Exception:
            thumb=""
        if thumb:
            try:get_client().table("almox_colaboradores").update({"foto_thumb_base64":thumb}).eq("id",colaborador_id).execute()
            except Exception:pass
            return thumb, "image/jpeg"
        return original, mime
    except Exception:
        return "", "image/jpeg"

def foto_html(c,tamanho=72):
    if not c:return '<div class="ge-avatar-fallback">?</div>'
    b64=c.get("foto_thumb_base64") or ""
    mime="image/jpeg" if b64 else (c.get("foto_mime") or "image/jpeg")
    if not b64 and c.get("id"):
        b64,mime=carregar_foto_visual(str(c.get("id")),str(c.get("atualizado_em") or ""))
    if b64:return f'<img class="ge-avatar-img" style="width:{tamanho}px;height:{tamanho}px" src="data:{mime};base64,{b64}">'
    nome=(c.get("nome") or "?").strip();return f'<div class="ge-avatar-fallback" style="width:{tamanho}px;height:{tamanho}px">{nome[:1].upper()}</div>'

def nome_curto(nome):'''

_source, _n = _photo_block.subn(_photo_replacement, _source, count=1)
if _n != 1:
    raise RuntimeError("Bloco de fotos do Gestão Almoxarifado não encontrado.")

_old_team_query='colaboradores_raw=rows("almox_colaboradores",order="nome",desc=False)'
_new_team_query='colaboradores_raw=rows("almox_colaboradores",order="nome",desc=False,columns="id,nome,funcao,equipe_atual,ativo,criado_em,atualizado_em,matricula,data_admissao,equipe_id,foto_thumb_base64,foto_mime,foto_nome")'
if _old_team_query not in _source:
    raise RuntimeError("Consulta de colaboradores não encontrada para otimização.")
_source=_source.replace(_old_team_query,_new_team_query,1)

_old_new_photo='eqid=equipes_opts.get(eq_label);b64=base64.b64encode(foto.getvalue()).decode("ascii")'
_new_new_photo='eqid=equipes_opts.get(eq_label);_foto_bytes=foto.getvalue();b64=base64.b64encode(_foto_bytes).decode("ascii");thumb=criar_thumb_base64(_foto_bytes)'
if _old_new_photo not in _source:
    raise RuntimeError("Cadastro de foto não encontrado para otimização.")
_source=_source.replace(_old_new_photo,_new_new_photo,1)
_source=_source.replace('"foto_base64":b64,"foto_mime":foto.type or "image/jpeg"','"foto_base64":b64,"foto_thumb_base64":thumb,"foto_mime":foto.type or "image/jpeg"',1)

_old_edit='dados.update({"foto_base64":base64.b64encode(foto_e.getvalue()).decode("ascii"),"foto_mime":foto_e.type or "image/jpeg","foto_nome":foto_e.name})'
_new_edit='_foto_e_bytes=foto_e.getvalue();dados.update({"foto_base64":base64.b64encode(_foto_e_bytes).decode("ascii"),"foto_thumb_base64":criar_thumb_base64(_foto_e_bytes),"foto_mime":foto_e.type or "image/jpeg","foto_nome":foto_e.name})'
if _old_edit not in _source:
    raise RuntimeError("Edição de foto não encontrada para otimização.")
_source=_source.replace(_old_edit,_new_edit,1)

try:
    exec(compile(_source,"streamlit_app_original.py","exec"),globals(),globals())
finally:
    # Registrar também módulos importados durante a primeira execução (inclusive
    # login interrompido por st.stop), antes que a próxima versão chegue.
    for _loaded_name in (
        "ui_refinements", "gestao_shell", "indicadores_pdf", "indicadores_regras",
        "indicadores_api", "indicadores_historico", "otif_atualizacao",
        "indicadores_entregas_v2", "indicadores_acuracia", "controle_acesso", "indicadores_dashboard",
    ):
        _loaded = sys.modules.get(_loaded_name)
        _loaded_path = getattr(_loaded, "__file__", None)
        if _loaded_path and not hasattr(_loaded, "_setta_mtime_ns"):
            try:
                _loaded._setta_mtime_ns = Path(_loaded_path).stat().st_mtime_ns
                if _loaded_name in _SETTA_PRESENTATION_MODULES:
                    _loaded._setta_presentacao_rev = _SETTA_PRESENTATION_REVISION
            except OSError:
                pass
