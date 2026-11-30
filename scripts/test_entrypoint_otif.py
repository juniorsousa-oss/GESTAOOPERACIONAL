"""Executa a composição real do app sem sessão, rede ou escrita."""
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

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
            '    render_indicadores(indicadores)',
            generated,
        )

    def test_publicacao_aceita_os_dois_formatos_do_cabecalho(self):
        entry = BASE / "streamlit_app.py"
        src = entry.read_text(encoding="utf-8")
        original = BASE / "streamlit_app_original.py"
        prior = original.read_text(encoding="utf-8")
        legacy = "period=competencia_atual, logo=logo_atual)"
        self.assertIn(legacy, prior)
        without_logo = prior.replace(legacy, "period=competencia_atual)")
        tail = 'exec(compile(_source,"streamlit_app_original.py","exec"),globals(),globals())'
        read = Path.read_text
        for text in (prior, without_logo):
            with self.subTest(legacy=legacy in text):
                with patch.object(Path, "read_text", lambda path, *a, **kw: text if path == original else read(path, *a, **kw)):
                    env = {"__file__": str(entry)}
                    exec(compile(src.replace(tail, "pass"), str(entry), "exec"), env)
                    compile(env["_source"], str(original), "exec")
                    self.assertIn("account=_acesso_perfil)", env["_source"])


if __name__ == "__main__":
    main()
