"""Executa a composição real do app sem sessão, rede ou escrita."""
from pathlib import Path
from unittest import TestCase, main

BASE = Path(__file__).resolve().parents[1]


class EntrypointTest(TestCase):
    def test_execucao_do_entrypoint_e_codigo_composto(self):
        entry = BASE / "streamlit_app.py"
        src = entry.read_text(encoding="utf-8")
        tail = 'exec(compile(_source,"streamlit_app_original.py","exec"),globals(),globals())'
        self.assertEqual(src.count(tail), 1)
        env = {"__file__": str(entry)}
        exec(compile(src.replace(tail, "pass"), str(entry), "exec"), env)
        generated = env["_source"]
        compile(generated, "streamlit_app_original.py", "exec")
        self.assertIn('_acesso_client,_acesso_perfil=render_login()', generated)
        self.assertIn(
            'if permissao(_acesso_perfil,"indicadores","editar"):\n'
            '        from indicadores_entregas_v2 import render_sincronizacao_otif\n'
            '        render_sincronizacao_otif(indicadores_dashboard_atuais.clear)\n'
            '    render_indicadores(indicadores[0], erro_acuracia=indicadores[1])',
            generated,
        )


if __name__ == "__main__":
    main()
