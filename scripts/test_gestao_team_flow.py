"""Testa navegação e gravações de Equipes no entrypoint publicado, sem banco real."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class Query:
    def __init__(self, client, table):
        self.client, self.table = client, table
        self.fields, self.change, self.filter, self.inserting = '*', None, None, False

    def select(self, fields): self.fields = fields; return self
    def order(self, *_a, **_k): return self
    limit = order
    def eq(self, column, value): self.filter = (column, value); return self
    def update(self, change): self.change = change; return self
    def insert(self, change): self.change = change; self.inserting = True; return self

    def execute(self):
        records = self.client.records.get(self.table, [])
        if self.filter:
            k, v = self.filter
            records = [r for r in records if r.get(k) == v]
        if self.change is not None:
            self.client.writes.append((self.table, self.change))
            if not self.inserting:
                for record in records:
                    record.update(self.change)
        else:
            self.client.reads.append((self.table, self.fields))
        return SimpleNamespace(data=[dict(r) for r in records])


class Client:
    def __init__(self):
        self.records = {
            'almox_equipes': [{'id': 'e1', 'nome': 'Equipe de teste', 'ativo': True}],
            'almox_colaboradores': [
                {'id': f'c{i}', 'nome': f'Pessoa {i:02d}', 'matricula': str(i), 'ativo': True,
                 'data_admissao': '2026-10-12'} for i in range(1, 19)
            ],
        }
        self.writes, self.reads = [], []

    def table(self, table): return Query(self, table)


class TeamFlow(TestCase):
    def test_lazy_sections_paging_and_working_team_mutations(self):
        st.cache_data.clear()
        client = Client()
        with (
            patch('controle_acesso.render_login', return_value=(client, {'nome': 'Teste', 'perfil': 'ADMINISTRADOR'})),
            patch('controle_acesso.permissao', return_value=True),
            patch('supabase_client.get_client', return_value=client),
        ):
            app = AppTest.from_file(str(ROOT / 'streamlit_app.py'), default_timeout=15).run()
            self.assertFalse(app.exception, list(app.exception))
            self.assertFalse(app.selectbox)
            self.assertFalse(any(key.startswith('card_colab_') for key in [b.key or '' for b in app.button]))
            self.assertFalse(any(fields == 'foto_base64,foto_mime' for _, fields in client.reads))
            self.assertFalse(client.writes)
            nav = lambda: app.radio(key='gestao_secao_equipes')
            nav().set_value('organograma').run()
            self.assertFalse(app.exception)
            self.assertFalse(app.selectbox)
            app.toggle(key='gestao_abrir_edicao_organograma').set_value(True).run()
            self.assertEqual(len(app.selectbox), 19)
            nav().set_value('colaboradores').run()
            self.assertFalse(app.exception)
            buttons = lambda: [b for b in app.button if (b.key or '').startswith('card_colab_')]
            self.assertEqual(len(buttons()), 15)
            app.selectbox(key='gestao_pagina_colab').set_value(2).run()
            self.assertEqual(len(buttons()), 3)
            buttons()[0].click().run()
            self.assertEqual(app.session_state['colab_selecionado'], 'c16')
            self.assertTrue(any(b.label == 'EDITAR COLABORADOR' for b in app.button))
            nav().set_value('equipes').run()
            self.assertFalse(app.exception)
            app.button(key='add_e1').click().run()
            app.multiselect[0].set_value(['Pessoa 01 — 1'])
            next(b for b in app.button if b.label == 'ADICIONAR').click().run()
            self.assertFalse(app.exception, list(app.exception))
            self.assertEqual(client.records['almox_colaboradores'][0]['equipe_id'], 'e1')
            for previous in app.multiselect:
                previous.set_value([])  # AppTest can retain the removed form after st.rerun.
            app.button(key='resp_e1').click().run()
            app.selectbox[0].set_value('Pessoa 02 — Sem função')
            next(b for b in app.button if b.label == 'VINCULAR RESPONSÁVEL').click().run()
            self.assertFalse(app.exception, list(app.exception))
            self.assertEqual(client.records['almox_equipes'][0]['responsavel_id'], 'c2')
            for previous in app.selectbox:
                if previous.label == 'Responsável':
                    previous.set_value('Nenhum')
            app.button(key='edit_e1').click().run()
            next(t for t in app.text_input if t.label == 'Nome').set_value('Equipe Atualizada')
            next(b for b in app.button if b.label == 'SALVAR ALTERAÇÕES').click().run()
            self.assertFalse(app.exception, list(app.exception))
            self.assertTrue(any('Equipe Atualizada' in node.value for node in app.markdown))
            self.assertNotIn('foto_thumb_base64', {k for _, write in client.writes for k in write})


if __name__ == '__main__':
    main()
