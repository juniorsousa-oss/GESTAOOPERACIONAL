"""Regressões rápidas de desempenho do Streamlit Gestão Operacional.

Sem Supabase e sem credenciais: verifica que operações de alto custo não
voltem a ocorrer a cada interação do dashboard ou a cada tecla do login.
"""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]


def source(path):
    result = (ROOT / path).read_text(encoding="utf-8")
    ast.parse(result, filename=path)
    return result


login = source("controle_acesso.py")
app = source("streamlit_app_original.py")
dashboard = source("indicadores_dashboard.py")
accuracy = source("indicadores_acuracia.py")
otif = source("indicadores_entregas_v2.py")
history = source("indicadores_historico.py")

# Credenciais só na sessão do usuário, nunca em um cache de processo.
assert "st.session_state.get(\"_acesso_cliente_cached\")" in login
assert "AUTH_VERIFY_SECONDS = 20.0" in login
assert "PERFIL_VERIFY_SECONDS = 15.0" in login
assert "st.session_state.get(\"_acesso_perfil_cache_user_id\")" in login
assert 'st.session_state.pop(key, None)' in login
assert '@lru_cache(maxsize=2)' in login
assert 'image = carregar_imagem_login()' in login

# Dashboard precisa ler poucas colunas e limitar consultas em reruns.
assert '@st.cache_data(ttl=15, max_entries=2, show_spinner=False)' in app
assert 'def indicadores_dashboard_atuais():' in app
assert '.select("id,competencia,categoria,indicador,valor,meta,unidade,observacao")' in app
assert "indicadores=indicadores_dashboard_atuais()" in app
assert 'on_click=_alterar_visao_indicador' in dashboard

assert 'keys = [ACURACIA_KEY, AJUSTES_KEY]' in accuracy and '.in_("chave", keys)' in accuracy
assert "carregar_acuracia_central" not in accuracy
assert "salvar_competencias_acuracia" not in accuracy

# st.expander(expanded=False) sozinho NÃO atrasa a execução do seu corpo.
# Cada módulo deve proteger a chamada cara com um toggle explícito.
for code, gate, expensive in (
    (otif, 'key="otif_apuracao_ativa"', 'state = status_otif_central()'),
    (history, 'key="otif_historico_ativo"', 'snapshots = listar_snapshots_otif()'),
):
    assert gate in code, gate
    assert code.index(gate) < code.index(expensive), expensive

assert "sys.modules.pop(_module_name, None)" not in source("streamlit_app.py")
entry = source("streamlit_app.py")
assert "importlib.reload(_module)" in entry
reload_sequence = entry.split("for _module_name in (", 1)[1].split("):", 1)[0]
assert reload_sequence.index('"indicadores_acuracia"') < reload_sequence.index('"indicadores_dashboard"')
assert "render_detalhes_previa" not in next(
    line for line in source("indicadores_dashboard.py").splitlines()
    if line.startswith("from indicadores_acuracia import ")
)
assert "@st.cache_data(ttl=120, max_entries=1, show_spinner=False)" in app
assert "carregar_configuracoes.clear()" in app
assert "logo_sidebar_compacta(" not in app  # marca empacotada, sem decodificar upload a cada sessão
assert "official_logo_src()" in source("gestao_shell.py")

print("GESTAO_OPERACIONAL_PERFORMANCE_CONTRACT_OK")
